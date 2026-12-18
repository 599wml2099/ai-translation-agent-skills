#!/usr/bin/env python3
"""Mechanical SRT checks. Report only; this script does not rewrite cues.

Defaults for reading speed and line length are starting points. A project
specification replaces them. A finding is a question until someone checks it
against that specification and against the course slides. Slide formulas and
symbols are outside this script: align those with ``check_segments.py``.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path


TIME_RE = re.compile(
    r"(?P<sh>\d{2}):(?P<sm>\d{2}):(?P<ss>\d{2})(?P<sep>[,.])(?P<sms>\d{3})"
    r"\s*-->\s*"
    r"(?P<eh>\d{2}):(?P<em>\d{2}):(?P<es>\d{2})(?P<esep>[,.])(?P<ems>\d{3})"
)
HAN_RE = re.compile(r"[\u3400-\u9fff]")


@dataclass(frozen=True)
class Cue:
    index: int
    start_ms: int
    end_ms: int
    text: str
    dot_separator: bool
    location: str


@dataclass(frozen=True)
class Finding:
    file: str
    location: str
    check: str
    source_snippet: str
    target_snippet: str
    severity: str


def _ms(hours: int, minutes: int, seconds: int, millis: int) -> int:
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis


def _clock_ok(minutes: int, seconds: int) -> bool:
    return minutes <= 59 and seconds <= 59


def parse_srt(text: str) -> tuple[list[Cue], list[str]]:
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if text == "":
        return [], ["file is empty"]
    cues: list[Cue] = []
    errors: list[str] = []
    blocks = re.split(r"\n\s*\n", text)
    for block_number, block in enumerate(blocks, start=1):
        lines = block.split("\n")
        if len(lines) < 2:
            errors.append(f"block {block_number}: missing index or timestamp")
            continue
        index_line = lines[0].strip()
        if not re.fullmatch(r"\d+", index_line):
            errors.append(f"block {block_number}: index is not an integer")
            continue
        match = TIME_RE.fullmatch(lines[1].strip())
        if match is None:
            errors.append(f"block {block_number}: timestamp is not SubRip")
            continue
        parts = {key: int(match.group(key)) for key in ("sh", "sm", "ss", "sms", "eh", "em", "es", "ems")}
        if not _clock_ok(parts["sm"], parts["ss"]) or not _clock_ok(parts["em"], parts["es"]):
            errors.append(f"block {block_number}: clock field is out of range")
            continue
        body = "\n".join(lines[2:]).strip()
        cues.append(
            Cue(
                index=int(index_line),
                start_ms=_ms(parts["sh"], parts["sm"], parts["ss"], parts["sms"]),
                end_ms=_ms(parts["eh"], parts["em"], parts["es"], parts["ems"]),
                text=body,
                dot_separator=match.group("sep") == "." or match.group("esep") == ".",
                location=str(block_number),
            )
        )
    return cues, errors


def _visible_len(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


def _snippet(text: str, limit: int = 80) -> str:
    flat = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", " / ").replace("|", "\\|")
    if flat.strip() == "":
        return "∅"
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1] + "…"


def check_cues(
    cues: list[Cue],
    *,
    file_label: str,
    latin_cps: float,
    cjk_cps: float,
    latin_line: int,
    cjk_line: int,
    max_lines: int,
) -> list[Finding]:
    findings: list[Finding] = []
    if any(cue.dot_separator for cue in cues):
        findings.append(
            Finding(
                file_label,
                "*",
                "srt-time",
                "separator",
                "millisecond separator is '.'; SubRip canonical is ','",
                "low",
            )
        )
    for position, cue in enumerate(cues, start=1):
        if cue.index != position:
            findings.append(
                Finding(
                    file_label,
                    cue.location,
                    "srt-index",
                    f"expected {position}",
                    f"index {cue.index}",
                    "high",
                )
            )
        if cue.end_ms <= cue.start_ms:
            findings.append(
                Finding(
                    file_label,
                    cue.location,
                    "srt-time",
                    f"start_ms={cue.start_ms}",
                    f"end_ms={cue.end_ms}",
                    "high",
                )
            )
        if cue.text.strip() == "":
            findings.append(
                Finding(file_label, cue.location, "srt-empty", "text", "∅", "medium")
            )
        lines = cue.text.split("\n") if cue.text != "" else []
        if len(lines) > max_lines:
            findings.append(
                Finding(
                    file_label,
                    cue.location,
                    "srt-line-count",
                    f"max_lines={max_lines}",
                    f"lines={len(lines)}",
                    "medium",
                )
            )
        cjk = HAN_RE.search(cue.text) is not None
        line_cap = cjk_line if cjk else latin_line
        for line in lines:
            if len(line) > line_cap:
                findings.append(
                    Finding(
                        file_label,
                        cue.location,
                        "srt-line-length",
                        f"max={line_cap}",
                        _snippet(line),
                        "medium",
                    )
                )
                break
        duration_ms = cue.end_ms - cue.start_ms
        if duration_ms > 0 and cue.text.strip() != "":
            speed = _visible_len(cue.text) / (duration_ms / 1000)
            cap = cjk_cps if cjk else latin_cps
            if speed > cap:
                findings.append(
                    Finding(
                        file_label,
                        cue.location,
                        "srt-cps",
                        f"max_cps={cap}",
                        f"cps={speed:.2f} {_snippet(cue.text, 40)}",
                        "medium",
                    )
                )
    for earlier, later in zip(cues, cues[1:]):
        if earlier.end_ms > later.start_ms:
            findings.append(
                Finding(
                    file_label,
                    later.location,
                    "srt-overlap",
                    f"previous_end_ms={earlier.end_ms}",
                    f"start_ms={later.start_ms}",
                    "high",
                )
            )
        if earlier.start_ms > later.start_ms:
            findings.append(
                Finding(
                    file_label,
                    later.location,
                    "srt-time",
                    f"previous_start_ms={earlier.start_ms}",
                    f"start_ms={later.start_ms}",
                    "medium",
                )
            )
    return findings


def format_report(
    findings: list[Finding],
    parse_errors: list[str],
    *,
    latin_cps: float,
    cjk_cps: float,
    latin_line: int,
    cjk_line: int,
    max_lines: int,
) -> str:
    order = {"high": 0, "medium": 1, "low": 2}
    findings = sorted(
        findings,
        key=lambda item: (item.file, item.location, order[item.severity], item.check),
    )
    high = sum(item.severity == "high" for item in findings)
    medium = sum(item.severity == "medium" for item in findings)
    low = sum(item.severity == "low" for item in findings)
    lines = [
        "## Summary",
        f"findings: {len(findings)} (high={high} medium={medium} low={low})",
        "note: a finding is a question until verified. This report does not change the SRT.",
        "",
        "## Settings",
        f"latin_cps: {latin_cps}",
        f"cjk_cps: {cjk_cps}",
        f"latin_line: {latin_line}",
        f"cjk_line: {cjk_line}",
        f"max_lines: {max_lines}",
        "",
        "## Parse errors",
    ]
    if parse_errors:
        lines.extend(f"- {error}" for error in parse_errors)
    else:
        lines.append("none")
    lines.extend(
        [
            "",
            "## Findings",
            "| file | location | check | source snippet | target snippet | severity |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for item in findings:
        cells = [
            item.file.replace("|", "\\|"),
            item.location.replace("|", "\\|"),
            item.check,
            item.source_snippet.replace("|", "\\|"),
            item.target_snippet.replace("|", "\\|"),
            item.severity,
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)


def _label(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return path.name


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mechanical SRT checks. Report only.")
    parser.add_argument("srt", type=Path)
    parser.add_argument("--latin-cps", type=float, default=17)
    parser.add_argument("--cjk-cps", type=float, default=9)
    parser.add_argument("--latin-line", type=int, default=42)
    parser.add_argument("--cjk-line", type=int, default=18)
    parser.add_argument("--max-lines", type=int, default=2)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else 2
    if not args.srt.is_file():
        print("srt file not found", file=sys.stderr)
        return 2
    try:
        text = args.srt.read_text(encoding="utf-8")
    except OSError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    cues, errors = parse_srt(text)
    if not cues and errors:
        print("\n".join(errors), file=sys.stderr)
        return 2
    findings = check_cues(
        cues,
        file_label=_label(args.srt),
        latin_cps=args.latin_cps,
        cjk_cps=args.cjk_cps,
        latin_line=args.latin_line,
        cjk_line=args.cjk_line,
        max_lines=args.max_lines,
    )
    for error in errors:
        findings.append(
            Finding(_label(args.srt), "*", "srt-parse", "block", error, "high")
        )
    sys.stdout.write(
        format_report(
            findings,
            errors,
            latin_cps=args.latin_cps,
            cjk_cps=args.cjk_cps,
            latin_line=args.latin_line,
            cjk_line=args.cjk_line,
            max_lines=args.max_lines,
        )
    )
    if any(item.severity in {"high", "medium"} for item in findings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
