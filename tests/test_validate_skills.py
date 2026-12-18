"""Tests for the skill frontmatter validator."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_skills  # noqa: E402


def _skill(frontmatter: str, body: str) -> str:
    return f"---\n{frontmatter}\n---\n{body}"


class ValidateSkillsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_skill(self, name: str, text: str) -> None:
        directory = self.root / "skills" / name
        directory.mkdir(parents=True)
        (directory / "SKILL.md").write_text(text, encoding="utf-8")

    def test_folded_description_and_directory_name(self) -> None:
        self.write_skill(
            "demo-skill",
            _skill(
                "name: demo-skill\ndescription: >-\n  Check rows\n  and units.\n",
                "\n# Demo\n\nDo the check.\n",
            ),
        )
        self.assertEqual(validate_skills.validate_root(self.root), [])
        data = validate_skills.parse_frontmatter(
            "name: demo-skill\ndescription: >-\n  Check rows\n  and units.\n"
        )
        self.assertEqual(data["description"], "Check rows and units.")

    def test_literal_and_quoted_description(self) -> None:
        literal = validate_skills.parse_frontmatter('description: |\n  one\n  two\n')
        self.assertEqual(literal["description"], "one\ntwo\n")
        quoted = validate_skills.parse_frontmatter('description: "a \\"quoted\\" line"\n')
        self.assertEqual(quoted["description"], 'a "quoted" line')

    def test_name_mismatch(self) -> None:
        self.write_skill(
            "demo-skill",
            _skill("name: other-name\ndescription: Does a thing.\n", "Body\n"),
        )
        errors = validate_skills.validate_root(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("does not match directory", errors[0])

    def test_empty_description_empty_body_and_missing_fences(self) -> None:
        self.write_skill(
            "empty-desc",
            _skill('name: empty-desc\ndescription: ""\n', "Body\n"),
        )
        self.write_skill(
            "empty-body",
            _skill("name: empty-body\ndescription: Present.\n", "   \n"),
        )
        self.write_skill("no-fence", "name: no-fence\n\n# No fence\n")
        (self.root / "skills" / "unclosed").mkdir()
        (self.root / "skills" / "unclosed" / "SKILL.md").write_text(
            "---\nname: unclosed\ndescription: x\n",
            encoding="utf-8",
        )
        errors = validate_skills.validate_root(self.root)
        joined = "\n".join(errors)
        self.assertIn("description is empty", joined)
        self.assertIn("markdown body is empty", joined)
        self.assertIn("missing opening frontmatter fence", joined)
        self.assertIn("missing closing frontmatter fence", joined)

    def test_missing_name_and_bom(self) -> None:
        self.write_skill(
            "bom-skill",
            "\ufeff---\nname: bom-skill\ndescription: Has a BOM.\n---\n\n# Title\n",
        )
        self.assertEqual(validate_skills.validate_root(self.root), [])
        self.write_skill(
            "missing-name",
            _skill("description: No name here.\n", "Body\n"),
        )
        errors = validate_skills.validate_root(self.root)
        self.assertTrue(any("missing name" in error for error in errors))

    def test_main_exit_codes(self) -> None:
        self.write_skill(
            "demo-skill",
            _skill("name: demo-skill\ndescription: Present.\n", "Body\n"),
        )
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(validate_skills.main([str(self.root)]), 0)
        self.assertIn("OK: 1 skill(s)", stdout.getvalue())
        self.write_skill(
            "bad-skill",
            _skill("name: wrong\ndescription: Present.\n", "Body\n"),
        )
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(validate_skills.main([str(self.root)]), 1)
        self.assertIn("does not match directory", stderr.getvalue())

    def test_repository_skills(self) -> None:
        errors = validate_skills.validate_root(ROOT)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
