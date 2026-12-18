"""Repository layout, hygiene, and skill-snippet checks."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EXPECTED_SKILLS = {
    "deterministic-translation-checks",
    "parallel-batch-with-shared-glossary",
    "reviewer-comment-resolution-log",
    "drawing-text-placement",
    "subtitle-ppt-localization-qa",
    "verify-user-feedback",
}

BANNED = [
    re.compile(r"/Users/"),
    re.compile(r"/home/"),
    re.compile(r"[A-Za-z]:\\Users\\"),
    re.compile(r"api[_-]?key", re.IGNORECASE),
    re.compile(r"secret[_-]?key", re.IGNORECASE),
    re.compile(r"password\s*[:=]", re.IGNORECASE),
    re.compile(r"BEGIN [A-Z ]*PRIVATE"),
    re.compile(r"ghp_[A-Za-z0-9]"),
    re.compile(r"x-access-token"),
    re.compile(r"599wml"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
]

PYTHON_FENCE = re.compile(r"```python\n(.*?)```", re.DOTALL)


class RepoLayoutTests(unittest.TestCase):
    def test_skill_set_and_readme(self) -> None:
        found = {path.parent.name for path in (ROOT / "skills").glob("*/SKILL.md")}
        self.assertEqual(found, EXPECTED_SKILLS)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("中文概览", readme)
        for name in EXPECTED_SKILLS:
            self.assertIn(f"skills/{name}/SKILL.md", readme)
        license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", license_text)
        self.assertIn("Permission is hereby granted", license_text)

    def test_skills_keep_chinese_rules_and_english_descriptions(self) -> None:
        for name in EXPECTED_SKILLS:
            text = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("## 中文规则", text)
            description = text.split("---", 2)[1]
            self.assertIn("description:", description)
            self.assertNotIn("中文", description)

    def test_python_fences_compile(self) -> None:
        for path in sorted((ROOT / "skills").glob("*/SKILL.md")):
            text = path.read_text(encoding="utf-8")
            for index, block in enumerate(PYTHON_FENCE.findall(text), start=1):
                try:
                    compile(block, f"{path.parent.name}#{index}", "exec")
                except SyntaxError as exc:
                    self.fail(f"{path} python block {index}: {exc}")

    def test_no_personal_paths_or_secrets(self) -> None:
        suffixes = {".md", ".py", ".txt", ".tsv"}
        files = [ROOT / "README.md", ROOT / "LICENSE", ROOT / ".gitignore"]
        files.extend((ROOT / "skills").rglob("*"))
        files.extend((ROOT / "scripts").rglob("*"))
        files.extend((ROOT / "tests").rglob("*"))
        for path in files:
            if path.name == "test_repo_layout.py":
                continue
            if not path.is_file() or path.suffix not in suffixes and path.name != ".gitignore":
                continue
            text = path.read_text(encoding="utf-8")
            for pattern in BANNED:
                match = pattern.search(text)
                self.assertIsNone(match, f"{path} matches {pattern.pattern}")


if __name__ == "__main__":
    unittest.main()
