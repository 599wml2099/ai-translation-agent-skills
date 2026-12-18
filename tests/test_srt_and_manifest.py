"""Tests for SRT checks and the SHA-256 manifest."""

from __future__ import annotations

import hashlib
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import sha256_manifest  # noqa: E402
import srt_checks  # noqa: E402


class SrtChecksTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_srt(self, text: str, extra: list[str] | None = None) -> tuple[int, str]:
        path = self.root / "course.srt"
        path.write_text(text, encoding="utf-8")
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = srt_checks.main([str(path), *(extra or [])])
        return code, stdout.getvalue()

    def test_clean_cue_exits_zero(self) -> None:
        code, report = self.run_srt(
            "1\n00:00:00,000 --> 00:00:02,000\nHi\n\n"
        )
        self.assertEqual(code, 0, report)
        self.assertIn("findings: 0", report)
        self.assertIn("a finding is a question until verified", report)
        self.assertIn("| file | location | check | source snippet | target snippet | severity |", report)

    def test_overlap_index_cps_and_lines(self) -> None:
        text = (
            "1\n00:00:00,000 --> 00:00:02,000\nHi\n\n"
            "3\n00:00:01,000 --> 00:00:01,000\n"
            "This is a fairly long subtitle line indeed\n\n"
            "4\n00:00:03,000 --> 00:00:05,000\none\ntwo\nthree\n\n"
            "5\n00:00:05,000 --> 00:00:06,000\n这是一个很长的字幕句子用来测试阅读速度是否超限\n"
        )
        code, report = self.run_srt(text)
        self.assertEqual(code, 1, report)
        self.assertIn("srt-index", report)
        self.assertIn("srt-overlap", report)
        self.assertIn("srt-time", report)
        self.assertIn("srt-cps", report)
        self.assertIn("srt-line-count", report)
        self.assertIn("srt-line-length", report)

    def test_dot_separator_is_low_and_does_not_fail(self) -> None:
        code, report = self.run_srt("1\n00:00:00.000 --> 00:00:02.000\nHi\n")
        self.assertEqual(code, 0, report)
        self.assertIn("| low |", report)
        self.assertIn("millisecond separator", report)

    def test_empty_file_exits_two(self) -> None:
        path = self.root / "empty.srt"
        path.write_text("", encoding="utf-8")
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = srt_checks.main([str(path)])
        self.assertEqual(code, 2)
        self.assertIn("empty", stderr.getvalue())


class ManifestTests(unittest.TestCase):
    def test_relative_hash_and_no_home_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "course.srt"
            target.write_bytes(b"abc")
            manifest = root / "sha256.tsv"
            previous = Path.cwd()
            try:
                os.chdir(root)
                code = sha256_manifest.main(["-o", "sha256.tsv", "course.srt"])
            finally:
                os.chdir(previous)
            self.assertEqual(code, 0)
            text = manifest.read_text(encoding="utf-8")
            digest = hashlib.sha256(b"abc").hexdigest()
            self.assertEqual(text, f"filename\tbytes\tsha256\ncourse.srt\t3\t{digest}\n")
            self.assertNotIn("/" + "home/", text)
            self.assertNotIn(str(root), text)

    def test_absolute_input_is_reduced_to_basename(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "notes.txt"
            target.write_bytes(b"abc")
            previous = Path.cwd()
            try:
                os.chdir(root.parent)
                text = sha256_manifest.build_manifest([target])
            finally:
                os.chdir(previous)
            self.assertNotIn(str(root), text)
            self.assertIn("notes.txt", text)


if __name__ == "__main__":
    unittest.main()
