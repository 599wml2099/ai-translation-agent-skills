"""Tests for deterministic segment checks."""

from __future__ import annotations

import ast
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_segments  # noqa: E402


STDLIB = {
    "__future__",
    "argparse",
    "csv",
    "dataclasses",
    "decimal",
    "pathlib",
    "re",
    "sys",
}


def _write(directory: Path, name: str, text: str) -> Path:
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


class CheckSegmentsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_check(self, argv: list[str]) -> tuple[int, str]:
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = check_segments.main(argv)
        return code, stdout.getvalue()

    def test_module_is_stdlib_only(self) -> None:
        tree = ast.parse((ROOT / "scripts" / "check_segments.py").read_text(encoding="utf-8"))
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.add(node.module.split(".")[0])
        self.assertLessEqual(modules, STDLIB)

    def test_clean_pair_exit_zero(self) -> None:
        segments = _write(
            self.root,
            "segments.tsv",
            "file\tlocation\tsource\ttarget\n"
            "a.txt\t1\tTightening torque: 25 N·m\t拧紧扭矩：25 N·m\n"
            "a.txt\t2\tCN12\tCN12\n",
        )
        glossary = _write(
            self.root,
            "glossary.tsv",
            "source\ttarget\tmatch\tcase\tforbidden\n"
            "torque\t扭矩\ttoken\tinsensitive\t力矩\n"
            "torque wrench\t扭矩扳手\ttoken\tsensitive\t\n",
        )
        before = segments.read_bytes()
        code, report = self.run_check(
            [
                str(segments),
                "--glossary",
                str(glossary),
                "--target-script",
                "han",
                "--punctuation",
                "fullwidth",
            ]
        )
        self.assertEqual(segments.read_bytes(), before)
        self.assertEqual(code, 0, report)
        self.assertIn("findings: 0", report)
        self.assertIn("| file | location | check | source snippet | target snippet | severity |", report)
        self.assertIn("a finding is a question until verified", report)

    def test_number_glossary_tags_and_counts(self) -> None:
        segments = _write(
            self.root,
            "segments.tsv",
            "file\tlocation\tsource\ttarget\n"
            "a.txt\t1\tTightening torque: 25 N·m\t拧紧力矩: 40 N·m\n"
            "a.txt\t2\tHello {name} %s\t你好 %s {name}\n"
            "a.txt\t3\tUse a torque wrench.\t使用扭矩扳手。\n"
            "a.txt\t4\tLength limit example\t超长译文\n"
            "a.txt\t5\tKeep 1,000 mm\t保留 1000 mm\n"
            "a.txt\t6\tTemperature 25°C\t温度 25℃\n"
            "a.txt\t7\tGap 25mm\t间隙 25 mm\n"
            "a.txt\t8\tHello world\tHello world\n"
            "a.txt\t9\tSame source\t甲\n"
            "a.txt\t10\tSame source\t乙\n"
            "a.txt\t11\tMissing target\t\n",
        )
        glossary = _write(
            self.root,
            "glossary.tsv",
            "source\ttarget\tmatch\tcase\tforbidden\n"
            "torque\t扭矩\ttoken\tinsensitive\t力矩\n"
            "torque wrench\t扭矩扳手\ttoken\tsensitive\t\n",
        )
        counts = _write(
            self.root,
            "counts.tsv",
            "file\tsource_count\ttarget_count\na.txt\t12\t11\n",
        )
        lengths = _write(
            self.root,
            "lengths.tsv",
            "file\tlocation\tmax_chars\na.txt\t4\t2\n",
        )
        code, report = self.run_check(
            [
                str(segments),
                "--glossary",
                str(glossary),
                "--counts",
                str(counts),
                "--lengths",
                str(lengths),
                "--target-script",
                "han",
                "--punctuation",
                "fullwidth",
            ]
        )
        self.assertEqual(code, 1, report)
        self.assertIn("| a.txt | 1 | number-unit | 25 N·m | 40 N·m | high |", report)
        self.assertIn("| a.txt | 1 | glossary-hit |", report)
        self.assertIn("forbidden 力矩", report)
        self.assertIn("| a.txt | 2 | tag-placeholder |", report)
        self.assertNotIn("| a.txt | 3 | glossary-hit |", report)
        self.assertIn("| a.txt | 4 | length-limit |", report)
        self.assertIn("| a.txt | 5 | number-unit | 1,000 mm | 1000 mm | medium |", report)
        self.assertNotIn("| a.txt | 6 | number-unit |", report)
        self.assertIn("| a.txt | 7 | number-unit | 25mm | 25 mm | medium |", report)
        self.assertIn("| a.txt | 8 | alignment |", report)
        self.assertIn("| a.txt | 8 | leftover-source |", report)
        self.assertIn("| a.txt | 9 | term-consistency |", report)
        self.assertIn("| a.txt | 11 | alignment |", report)
        self.assertIn("| a.txt | * | segment-count | source_count=12 | target_count=11 | high |", report)
        self.assertIn("| a.txt | 1 | punctuation |", report)

    def test_percent_is_not_a_tag_and_not_equal_to_a_decimal(self) -> None:
        segments = _write(
            self.root,
            "segments.tsv",
            "file\tlocation\tsource\ttarget\n"
            "a.txt\t1\tYield 25%\t成品率 0.25\n"
            "a.txt\t2\tValue {1}\t数值 {1}\n",
        )
        code, report = self.run_check([str(segments)])
        self.assertEqual(code, 1, report)
        self.assertIn("| a.txt | 1 | number-unit |", report)
        self.assertNotIn("| a.txt | 2 | tag-placeholder |", report)
        self.assertNotIn("| a.txt | 2 | number-unit |", report)

    def test_not_run_does_not_fail_and_absolute_path_is_omitted(self) -> None:
        segments = _write(
            self.root,
            "segments.tsv",
            "file\tlocation\tsource\ttarget\n"
            "/" + "home/someone/job.txt\t1\tTorque 10\t扭矩 10\n",
        )
        code, report = self.run_check([str(segments), "--target-script", "any"])
        self.assertEqual(code, 1, report)
        self.assertIn("portable-path", report)
        self.assertNotIn("/" + "home/", report)
        self.assertNotIn("someone", report)
        self.assertIn("segment-count: counts file not provided", report)
        self.assertIn("glossary-hit: glossary file not provided", report)
        self.assertIn("length-limit: lengths file not provided", report)
        self.assertIn("leftover-source: target script is any", report)

    def test_low_only_whitespace_exits_zero(self) -> None:
        segments = _write(
            self.root,
            "segments.tsv",
            "file\tlocation\tsource\ttarget\nnotes.txt\t1\tAlpha beta\tAlpha  beta\n",
        )
        code, report = self.run_check([str(segments)])
        self.assertEqual(code, 0, report)
        self.assertIn("| notes.txt | 1 | whitespace |", report)
        self.assertIn("| low |", report)

    def test_bad_header_exits_two(self) -> None:
        segments = _write(self.root, "segments.tsv", "foo\tbar\n1\t2\n")
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code, _report = self.run_check([str(segments)])
        self.assertEqual(code, 2)
        self.assertIn("missing column", stderr.getvalue())

    def test_edge_whitespace_and_han_leftover_in_latin_target(self) -> None:
        segments = _write(
            self.root,
            "segments.tsv",
            "file\tlocation\tsource\ttarget\n"
            "a.txt\t1\t扭矩\t torque \n"
            "a.txt\t2\t标题\tTitle 扭矩\n",
        )
        code, report = self.run_check([str(segments), "--target-script", "latn"])
        self.assertEqual(code, 1, report)
        self.assertIn("| a.txt | 1 | whitespace |", report)
        self.assertIn("| a.txt | 2 | leftover-source |", report)
        self.assertIn("扭矩", report)

    def test_version_string_matches_and_code_is_not_an_identical_hit(self) -> None:
        measures = check_segments.extract_measures("Rev 1.2.3")
        self.assertEqual([item.number for item in measures], ["1.2", "3"])
        self.assertTrue(check_segments._looks_like_code("CN12"))


if __name__ == "__main__":
    unittest.main()
