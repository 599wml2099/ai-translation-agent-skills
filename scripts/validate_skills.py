#!/usr/bin/env python3
"""Validate ``skills/*/SKILL.md`` frontmatter.

The parser is a YAML subset implemented with the standard library (no PyYAML):

- opening and closing ``---`` fences
- flat keys only (no nested maps or lists)
- plain or quoted scalars
- block scalars ``>``, ``>-``, ``>+``, ``|``, ``|-``, ``|+``

A skill passes when:

- the frontmatter parses
- ``name`` equals the parent directory name
- ``description`` is non-empty
- the Markdown body after the frontmatter is non-empty
"""

from __future__ import annotations

import sys
from pathlib import Path


class FrontmatterError(ValueError):
    """The frontmatter is missing or outside the supported subset."""


_BLOCK = {
    ">": (">", "clip"),
    ">-": (">", "strip"),
    ">+": (">", "keep"),
    "|": ("|", "clip"),
    "|-": ("|", "strip"),
    "|+": ("|", "keep"),
}


def split_frontmatter(text: str) -> tuple[str, str]:
    if text.startswith("\ufeff"):
        text = text[1:]
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise FrontmatterError("missing opening frontmatter fence")
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end = index
            break
    if end is None:
        raise FrontmatterError("missing closing frontmatter fence")
    frontmatter = "".join(lines[1:end])
    body = "".join(lines[end + 1 :])
    return frontmatter, body


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        quote = value[0]
        inner = value[1:-1]
        if quote == "'":
            return inner.replace("''", "'")
        out: list[str] = []
        index = 0
        while index < len(inner):
            if inner[index] == "\\" and index + 1 < len(inner):
                mapping = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}
                out.append(mapping.get(inner[index + 1], inner[index + 1]))
                index += 2
                continue
            out.append(inner[index])
            index += 1
        return "".join(out)
    if " #" in value:
        value = value.split(" #", 1)[0].rstrip()
    return value


def _chomp(text: str, mode: str) -> str:
    if mode == "strip":
        return text.rstrip("\n")
    if mode == "clip":
        core = text.rstrip("\n")
        if not core:
            return ""
        return core + "\n"
    if mode == "keep":
        if text == "" or text.endswith("\n"):
            return text
        return text + "\n"
    raise FrontmatterError(f"unknown chomp mode {mode}")


def _decode_block(raw_lines: list[str], style: str, chomp: str) -> str:
    if any(line.startswith("\t") for line in raw_lines if line.strip()):
        raise FrontmatterError("tabs are not allowed in block scalars")
    indents = [
        len(line) - len(line.lstrip(" ")) for line in raw_lines if line.strip() != ""
    ]
    base = min(indents) if indents else 0
    stripped: list[str] = []
    for line in raw_lines:
        if line.strip() == "":
            stripped.append("")
            continue
        if len(line) - len(line.lstrip(" ")) < base or not line.startswith(" " * base):
            raise FrontmatterError("inconsistent block scalar indentation")
        stripped.append(line[base:])
    if style == ">":
        paragraphs: list[str] = []
        buffer: list[str] = []
        for line in stripped:
            if line.strip() == "":
                if buffer:
                    paragraphs.append(" ".join(part.strip() for part in buffer))
                    buffer = []
                if not paragraphs or paragraphs[-1] != "":
                    paragraphs.append("")
            else:
                buffer.append(line)
        if buffer:
            paragraphs.append(" ".join(part.strip() for part in buffer))
        while paragraphs and paragraphs[-1] == "":
            paragraphs.pop()
        text = "\n".join(paragraphs)
    else:
        while stripped and stripped[-1] == "":
            stripped.pop()
        text = "\n".join(stripped)
    return _chomp(text, chomp)


def parse_frontmatter(frontmatter: str) -> dict[str, str]:
    lines = frontmatter.splitlines()
    parsed: dict[str, str] = {}
    index = 0
    total = len(lines)
    while index < total:
        line = lines[index]
        if line.strip() == "" or line.lstrip().startswith("#"):
            if line.startswith((" ", "\t")) and line.strip() != "":
                raise FrontmatterError(
                    f"unexpected indented line {index + 1} outside a block scalar"
                )
            index += 1
            continue
        if line.startswith((" ", "\t")):
            raise FrontmatterError(f"unexpected indented line {index + 1}")
        if ":" not in line:
            raise FrontmatterError(f"expected key on line {index + 1}")
        key, raw_rest = line.split(":", 1)
        key = key.strip()
        compact = key.replace("-", "").replace("_", "")
        if compact == "" or not compact.isalnum() or key[0].isdigit():
            raise FrontmatterError(f"unsupported key {key!r}")
        if key in parsed:
            raise FrontmatterError(f"duplicate key {key!r}")
        rest = raw_rest.strip()
        if rest in _BLOCK:
            style, chomp = _BLOCK[rest]
            index += 1
            block: list[str] = []
            while index < total:
                nxt = lines[index]
                if nxt.strip() == "" or nxt.startswith((" ", "\t")):
                    block.append(nxt)
                    index += 1
                    continue
                break
            parsed[key] = _decode_block(block, style, chomp)
            continue
        if rest == "":
            raise FrontmatterError(
                f"{key} has no value; use a quoted scalar or a block scalar"
            )
        if rest in {">", "|"} or rest.startswith(">") or rest.startswith("|"):
            raise FrontmatterError(f"unsupported block indicator on {key}")
        parsed[key] = _unquote(rest)
        index += 1
    return parsed


def validate_skill(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"{path}: {exc}"]
    try:
        frontmatter, body = split_frontmatter(text)
        data = parse_frontmatter(frontmatter)
    except FrontmatterError as exc:
        return [f"{path}: {exc}"]
    errors: list[str] = []
    name = data.get("name")
    if name is None or name.strip() == "":
        errors.append(f"{path}: missing name")
    elif name != path.parent.name:
        errors.append(
            f"{path}: name {name!r} does not match directory {path.parent.name!r}"
        )
    description = data.get("description")
    if description is None or description.strip() == "":
        errors.append(f"{path}: description is empty")
    if body.strip() == "":
        errors.append(f"{path}: markdown body is empty")
    return errors


def validate_root(root: Path) -> list[str]:
    skills = root / "skills"
    if not skills.is_dir():
        return [f"{skills}: skills directory not found"]
    paths = sorted(path for path in skills.glob("*/SKILL.md") if path.is_file())
    if not paths:
        return [f"{skills}: no SKILL.md files found"]
    errors: list[str] = []
    for path in paths:
        errors.extend(validate_skill(path))
    return errors


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    root = Path(args[0]) if args else Path.cwd()
    errors = validate_root(root)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    count = len(list((root / "skills").glob("*/SKILL.md")))
    print(f"OK: {count} skill(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
