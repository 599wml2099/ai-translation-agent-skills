#!/usr/bin/env python3
"""Local OOXML delivery helpers for course handouts and slide decks.

``repack`` copies a docx/pptx zip and writes ``[Content_Types].xml`` first and
``_rels/.rels`` second. It does not rewrite XML.

``audit`` counts WordprocessingML traps. A non-zero count is a question, not
proof of a visible defect. This command does not modify the package.

``clear-compression``, ``ensure-east-asia``, and ``fix-cols`` edit one XML
part on a copy. They leave every other zip entry byte-identical, then repack
in the same order as ``repack``.

``ppt-text`` and ``media-diff`` read slide text and media hashes locally.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import re
import sys
import zipfile
from pathlib import Path


HAN_RE = re.compile(r"[\u3400-\u9fff]")
RUN_RE = re.compile(r"<w:r\b[^>]*>.*?</w:r>", re.DOTALL)
RPR_RE = re.compile(r"<w:rPr\b[^>]*>.*?</w:rPr>", re.DOTALL)
NEGATIVE_SPACING_RE = re.compile(
    r"<w:spacing\b[^>]*\bw:val=\"-\d+\"[^>]*/>"
    r"|<w:spacing\b[^>]*\bw:val=\"-\d+\"[^>]*>\s*</w:spacing>"
)
CONDENSED_RE = re.compile(r"<w:w\b[^>]*\bw:val=\"(-?\d+)\"[^>]*(?:/>|>\s*</w:w>)")
COLS_RE = re.compile(r"<w:cols\b[^>]*\bw:num=\"2\"")
FONT_RE = re.compile(r"[A-Za-z0-9 .+-]{1,80}")

AUDIT_KEYS = (
    "black_square_chars",
    "keepNext",
    "keepLines",
    "negative_run_spacing",
    "condensed_run_scale",
    "cjk_runs_missing_eastAsia",
    "two_column_sections",
    "floating_anchors",
    "vml_lines",
    "vml_polylines",
)


def _rank(name: str) -> tuple[int, str]:
    if name == "[Content_Types].xml":
        return (0, name)
    if name == "_rels/.rels":
        return (1, name)
    return (2, name)


def _date(info: zipfile.ZipInfo) -> tuple[int, int, int, int, int, int]:
    try:
        year = info.date_time[0]
    except (TypeError, IndexError):
        return (1980, 1, 1, 0, 0, 0)
    if year < 1980:
        return (1980, 1, 1, 0, 0, 0)
    return info.date_time


def _safe_part(name: str) -> str:
    parts = name.split("/")
    if name.startswith("/") or ".." in parts or name.startswith("word/") is False:
        raise ValueError("part must stay inside word/")
    if not name.endswith(".xml"):
        raise ValueError("part must be a word/*.xml path")
    return name


def audit_xml(xml: str) -> dict[str, int]:
    missing = 0
    for run in RUN_RE.findall(xml):
        if HAN_RE.search(run) is None:
            continue
        fonts = re.search(r"<w:rFonts\b[^>]*?/?>", run)
        if fonts is None or "w:eastAsia=" not in fonts.group(0):
            missing += 1
    negative = 0
    condensed = 0
    for block in RPR_RE.findall(xml):
        negative += len(NEGATIVE_SPACING_RE.findall(block))
        for match in CONDENSED_RE.finditer(block):
            if int(match.group(1)) < 100:
                condensed += 1

    def flag_count(tag: str) -> int:
        count = 0
        for match in re.finditer(rf"<{tag}\b[^>]*?/?>", xml):
            if re.search(r'w:val="(?:0|false)"', match.group(0)):
                continue
            count += 1
        return count

    return {
        "black_square_chars": (
            xml.count("■") + xml.count("▪") + xml.count("\uf0a7") + xml.count("\uf0b7")
        ),
        "keepNext": flag_count("w:keepNext"),
        "keepLines": flag_count("w:keepLines"),
        "negative_run_spacing": negative,
        "condensed_run_scale": condensed,
        "cjk_runs_missing_eastAsia": missing,
        "two_column_sections": len(COLS_RE.findall(xml)),
        "floating_anchors": len(re.findall(r"<wp:anchor\b", xml)),
        "vml_lines": len(re.findall(r"<v:line\b", xml)),
        "vml_polylines": len(re.findall(r"<v:polyline\b", xml)),
    }


def clear_run_compression(xml: str) -> str:
    def repl_block(match: re.Match[str]) -> str:
        block = NEGATIVE_SPACING_RE.sub("", match.group(0))

        def repl_width(width_match: re.Match[str]) -> str:
            if int(width_match.group(1)) < 100:
                return ""
            return width_match.group(0)

        return CONDENSED_RE.sub(repl_width, block)

    return RPR_RE.sub(repl_block, xml)


def ensure_east_asia(xml: str, font: str) -> str:
    if FONT_RE.fullmatch(font) is None:
        raise ValueError("font name must be plain text without quotes or markup")

    def insert_attribute(tag: str) -> str:
        if tag.endswith("/>"):
            return tag[:-2] + f' w:eastAsia="{font}"/>'
        return tag[:-1] + f' w:eastAsia="{font}">'

    def repl_run(match: re.Match[str]) -> str:
        run = match.group(0)
        if HAN_RE.search(run) is None:
            return run
        fonts = re.search(r"<w:rFonts\b[^>]*?/?>", run)
        if fonts and "w:eastAsia=" in fonts.group(0):
            return run
        if fonts:
            new_tag = insert_attribute(fonts.group(0))
            return run[: fonts.start()] + new_tag + run[fonts.end() :]
        element = f'<w:rFonts w:eastAsia="{font}"/>'
        end_props = re.search(r"</w:rPr>", run)
        if end_props:
            return run[: end_props.start()] + element + run[end_props.start() :]
        open_end = run.find(">") + 1
        return run[:open_end] + f"<w:rPr>{element}</w:rPr>" + run[open_end:]

    return RUN_RE.sub(repl_run, xml)


def source_has_two_columns(source_xml: str) -> bool:
    return COLS_RE.search(source_xml) is not None


def fix_unintended_two_cols(target_xml: str, source_xml: str) -> str:
    """Set ``w:cols w:num="2"`` to 1 when the source document is not two-column.

    If the source has any two-column section, the target is left unchanged.
    This does not try to guess which section was intentional.
    """

    if source_has_two_columns(source_xml):
        return target_xml

    def repl(match: re.Match[str]) -> str:
        return re.sub(r'\bw:num="2"', 'w:num="1"', match.group(0))

    return re.sub(r"<w:cols\b[^>]*>", repl, target_xml)


def write_zip(items: list[tuple[zipfile.ZipInfo, bytes]], dest: Path) -> None:
    ordered = sorted(items, key=lambda item: _rank(item[0].filename))
    if dest.exists():
        dest.unlink()
    with zipfile.ZipFile(dest, "w") as package:
        for info, data in ordered:
            new_info = zipfile.ZipInfo(filename=info.filename, date_time=_date(info))
            new_info.compress_type = info.compress_type
            new_info.external_attr = info.external_attr
            package.writestr(new_info, data)


def load_zip(path: Path) -> list[tuple[zipfile.ZipInfo, bytes]]:
    if not path.is_file():
        raise ValueError("package not found")
    try:
        with zipfile.ZipFile(path) as package:
            return [(info, package.read(info.filename)) for info in package.infolist()]
    except zipfile.BadZipFile as exc:
        raise ValueError("file is not a zip package") from exc


def repack(src: Path, dest: Path) -> None:
    if src.resolve() == dest.resolve():
        raise ValueError("output must be a different file")
    write_zip(load_zip(src), dest)


def transform_part(src: Path, dest: Path, part: str, transform) -> None:
    part = _safe_part(part)
    if src.resolve() == dest.resolve():
        raise ValueError("output must be a different file")
    items = load_zip(src)
    names = [info.filename for info, _data in items]
    if part not in names:
        raise ValueError("part not found in package")
    updated: list[tuple[zipfile.ZipInfo, bytes]] = []
    for info, data in items:
        if info.filename == part:
            text = data.decode("utf-8")
            data = transform(text).encode("utf-8")
        updated.append((info, data))
    write_zip(updated, dest)


def audit_package(path: Path) -> dict[str, dict[str, int]]:
    items = load_zip(path)
    found: dict[str, dict[str, int]] = {}
    for info, data in items:
        if info.filename in {"word/document.xml", "word/styles.xml"}:
            found[info.filename] = audit_xml(data.decode("utf-8"))
    if "word/document.xml" not in found:
        raise ValueError("word/document.xml not found")
    return found


def format_audit(report: dict[str, dict[str, int]]) -> str:
    lines = [
        "note: a non-zero count is a question until verified. This command does not change the file.",
        "",
    ]
    for part in sorted(report):
        lines.append(f"## {part}")
        for key in AUDIT_KEYS:
            lines.append(f"{key}: {report[part][key]}")
        lines.append("")
    return "\n".join(lines)


def extract_drawing_text(xml: str) -> list[str]:
    chunks = re.findall(r"<a:t\b[^>]*>(.*?)</a:t>", xml, flags=re.DOTALL)
    return [html.unescape(chunk) for chunk in chunks]


def ppt_text(path: Path) -> list[tuple[str, list[str]]]:
    items = load_zip(path)
    rows: list[tuple[str, list[str]]] = []
    for info, data in items:
        name = info.filename
        if re.fullmatch(r"ppt/slides/slide\d+\.xml", name) or re.fullmatch(
            r"ppt/notesSlides/notesSlide\d+\.xml", name
        ):
            rows.append((name, extract_drawing_text(data.decode("utf-8"))))
    rows.sort(key=lambda row: row[0])
    return rows


def format_ppt_text(rows: list[tuple[str, list[str]]]) -> str:
    lines = [
        "note: formulas stored as images do not appear here. Hash those media files.",
        "",
    ]
    if not rows:
        lines.append("no slide or notes parts found")
        return "\n".join(lines) + "\n"
    for name, texts in rows:
        lines.append(f"## {name}")
        if texts:
            lines.extend(f"- {text.replace(chr(10), ' / ')}" for text in texts)
        else:
            lines.append("- ∅")
        lines.append("")
    return "\n".join(lines)


def media_hashes(path: Path, prefix: str = "ppt/media/") -> dict[str, str]:
    hashes: dict[str, str] = {}
    for info, data in load_zip(path):
        if info.filename.startswith(prefix) and not info.filename.endswith("/"):
            hashes[info.filename] = hashlib.sha256(data).hexdigest()
    return hashes


def diff_media(source: Path, target: Path, prefix: str = "ppt/media/") -> dict[str, list[str] | int]:
    source_hashes = media_hashes(source, prefix)
    target_hashes = media_hashes(target, prefix)
    changed = sorted(
        name
        for name in source_hashes
        if name in target_hashes and source_hashes[name] != target_hashes[name]
    )
    missing = sorted(name for name in source_hashes if name not in target_hashes)
    extra = sorted(name for name in target_hashes if name not in source_hashes)
    unchanged = sum(
        1
        for name in source_hashes
        if name in target_hashes and source_hashes[name] == target_hashes[name]
    )
    return {
        "unchanged": unchanged,
        "changed": changed,
        "missing": missing,
        "extra": extra,
    }


def format_media_diff(diff: dict[str, list[str] | int]) -> str:
    lines = [f"unchanged: {diff['unchanged']}"]
    for key in ("changed", "missing", "extra"):
        values = diff[key]
        assert isinstance(values, list)
        if values:
            lines.append(f"{key}:")
            lines.extend(f"- {name}" for name in values)
        else:
            lines.append(f"{key}: none")
    lines.append("")
    return "\n".join(lines)


def _read_part(path: Path, part: str) -> str:
    for info, data in load_zip(path):
        if info.filename == part:
            return data.decode("utf-8")
    raise ValueError(f"{part} not found")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local OOXML delivery helpers.")
    sub = parser.add_subparsers(dest="command", required=True)

    repack_cmd = sub.add_parser("repack", help="rewrite zip entry order only")
    repack_cmd.add_argument("src", type=Path)
    repack_cmd.add_argument("-o", "--output", type=Path, required=True)

    audit_cmd = sub.add_parser("audit", help="count WordprocessingML traps")
    audit_cmd.add_argument("src", type=Path)

    clear_cmd = sub.add_parser("clear-compression", help="remove run-level CJK squeeze")
    clear_cmd.add_argument("src", type=Path)
    clear_cmd.add_argument("-o", "--output", type=Path, required=True)
    clear_cmd.add_argument("--part", default="word/document.xml")

    font_cmd = sub.add_parser("ensure-east-asia", help="set w:eastAsia on CJK runs")
    font_cmd.add_argument("src", type=Path)
    font_cmd.add_argument("-o", "--output", type=Path, required=True)
    font_cmd.add_argument("--font", required=True)
    font_cmd.add_argument("--part", default="word/document.xml")

    cols_cmd = sub.add_parser("fix-cols", help="clear unintended w:cols num=2")
    cols_cmd.add_argument("src", type=Path)
    cols_cmd.add_argument("--source", type=Path, required=True)
    cols_cmd.add_argument("-o", "--output", type=Path, required=True)

    text_cmd = sub.add_parser("ppt-text", help="extract a:t text from slides and notes")
    text_cmd.add_argument("src", type=Path)

    media_cmd = sub.add_parser("media-diff", help="compare ppt/media SHA-256 hashes")
    media_cmd.add_argument("source", type=Path)
    media_cmd.add_argument("target", type=Path)
    media_cmd.add_argument("--prefix", default="ppt/media/")

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else 2
    try:
        if args.command == "repack":
            repack(args.src, args.output)
            return 0
        if args.command == "audit":
            sys.stdout.write(format_audit(audit_package(args.src)))
            return 0
        if args.command == "clear-compression":
            transform_part(args.src, args.output, args.part, clear_run_compression)
            return 0
        if args.command == "ensure-east-asia":
            transform_part(
                args.src,
                args.output,
                args.part,
                lambda xml: ensure_east_asia(xml, args.font),
            )
            return 0
        if args.command == "fix-cols":
            source_xml = _read_part(args.source, "word/document.xml")
            transform_part(
                args.src,
                args.output,
                "word/document.xml",
                lambda xml: fix_unintended_two_cols(xml, source_xml),
            )
            return 0
        if args.command == "ppt-text":
            sys.stdout.write(format_ppt_text(ppt_text(args.src)))
            return 0
        if args.command == "media-diff":
            diff = diff_media(args.source, args.target, args.prefix)
            sys.stdout.write(format_media_diff(diff))
            if diff["changed"] or diff["missing"] or diff["extra"]:
                return 1
            return 0
    except (OSError, ValueError, UnicodeDecodeError, zipfile.BadZipFile) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print("unknown command", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
