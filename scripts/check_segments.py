#!/usr/bin/env python3
"""Deterministic checks between aligned source and target segments.

Report only. Reads local TSV files and writes a Markdown report to stdout.
It does not call a network service and it does not modify the inputs.

A finding is a question until a person verifies it. ``not run`` means that
check is not evidence of a pass.

Segments TSV columns: file, location, source, target.
Glossary TSV columns: source, target, match, case, and optional forbidden.
``match`` is ``token`` or ``substring``. ``case`` is ``sensitive`` or
``insensitive`` (ASCII case only). Forbidden variants are separated by ``|``.
Counts TSV columns: file, source_count, target_count.
Lengths TSV columns: file, location, max_chars.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path


HAN_RUN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]+")
TAG_RE = re.compile(
    r"("
    r"\{\{.*?\}\}"
    r"|\{[^{}\n]+\}"
    r"|%%"
    r"|%(?:\d+\$)?[-+0# ]*\d*(?:\.\d+)?[diouxXfFeEgGcrs]"
    r"|</?[^>\s][^>\n]*>"
    r")"
)
ASCII_PUNCT = set(",.;:?!")
FULLWIDTH_PUNCT = set("，。；：？！")

UNITS = (
    "kN·m",
    "N·m",
    "N⋅m",
    "mm²",
    "mm2",
    "cm²",
    "mΩ",
    "kΩ",
    "MΩ",
    "MPa",
    "kPa",
    "GPa",
    "mA",
    "kV",
    "kW",
    "MW",
    "mW",
    "GHz",
    "MHz",
    "kHz",
    "rpm",
    "mm",
    "cm",
    "km",
    "nm",
    "μm",
    "µm",
    "um",
    "°C",
    "℃",
    "°F",
    "ms",
    "dB",
    "Hz",
    "Pa",
    "px",
    "pt",
    "bar",
    "min",
    "m",
    "A",
    "V",
    "W",
    "g",
    "s",
    "h",
    "N",
    "L",
    "°",
    "%",
)
DEFAULT_UNIT_ALIASES = {
    "℃": "°C",
    "µm": "μm",
    "um": "μm",
    "N⋅m": "N·m",
    "mm2": "mm²",
}


def _unit_regex() -> re.Pattern[str]:
    alternation = "|".join(re.escape(unit) for unit in sorted(UNITS, key=len, reverse=True))
    return re.compile(
        r"(?<![A-Za-z0-9])"
        r"([-+]?(?:\d{1,3}(?:[ \u00a0\u202f,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
        r"(?:[eE][-+]?\d+)?)"
        rf"(?:\s*({alternation})(?![A-Za-z0-9]))?"
    )


MEASURE_RE = _unit_regex()


@dataclass(frozen=True)
class Finding:
    file: str
    location: str
    check: str
    source_snippet: str
    target_snippet: str
    severity: str


@dataclass(frozen=True)
class Segment:
    file: str
    location: str
    source: str
    target: str


@dataclass(frozen=True)
class GlossaryTerm:
    source: str
    target: str
    match: str
    case: str
    forbidden: tuple[str, ...]


@dataclass(frozen=True)
class Measure:
    raw: str
    number: str
    unit: str


@dataclass
class Options:
    thousands: str | None = None
    target_script: str = "any"
    punctuation: str | None = None
    ratio_min: float = 0.15
    ratio_max: float = 5.0
    ratio_min_chars: int = 20
    snippet_chars: int = 80
    unit_aliases: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_UNIT_ALIASES))
    allowlist: set[str] = field(default_factory=set)
    counts: list[tuple[str, int, int]] | None = None
    lengths: dict[tuple[str, str], int] | None = None
    glossary: list[GlossaryTerm] | None = None


def _label(path: Path) -> str:
    if path.is_absolute():
        return f"{path.name} (absolute path not printed)"
    return path.as_posix()


def _read_tsv(path: Path) -> list[dict[str, str]]:
    try:
        handle = path.open(encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise ValueError(f"unable to read {_label(path)}: {exc.strerror}") from exc
    with handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if not reader.fieldnames:
            raise ValueError(f"{_label(path)}: missing header")
        fields = [name.strip() for name in reader.fieldnames]
        rows: list[dict[str, str]] = []
        for raw in reader:
            row = {}
            for key, value in raw.items():
                if key is None:
                    continue
                row[key.strip()] = "" if value is None else value
            row["__fields__"] = ",".join(fields)
            rows.append(row)
        return rows


def _header_fields(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        header = handle.readline()
    if header.startswith("\ufeff"):
        header = header[1:]
    header = header.rstrip("\r\n")
    if header == "":
        raise ValueError(f"{_label(path)}: missing header")
    return [cell.strip() for cell in header.split("\t")]


def _check_header(path: Path, required: tuple[str, ...]) -> None:
    fields = set(_header_fields(path))
    missing = [name for name in required if name not in fields]
    if missing:
        raise ValueError(f"{_label(path)}: missing column(s) {', '.join(missing)}")


def load_segments(path: Path) -> list[Segment]:
    _check_header(path, ("file", "location", "source", "target"))
    segments: list[Segment] = []
    for row in _read_tsv(path):
        segments.append(
            Segment(
                file=row.get("file", ""),
                location=row.get("location", ""),
                source=row.get("source", ""),
                target=row.get("target", ""),
            )
        )
    return segments


def load_glossary(path: Path) -> list[GlossaryTerm]:
    _check_header(path, ("source", "target", "match", "case"))
    terms: list[GlossaryTerm] = []
    seen: set[str] = set()
    for row_number, row in enumerate(_read_tsv(path), start=2):
        source = row.get("source", "").strip()
        target = row.get("target", "").strip()
        match = row.get("match", "").strip()
        case = row.get("case", "").strip()
        if source == "" or target == "":
            raise ValueError(f"glossary row {row_number}: empty source or target")
        if match not in {"token", "substring"}:
            raise ValueError(f"glossary row {row_number}: match must be token or substring")
        if case not in {"sensitive", "insensitive"}:
            raise ValueError(f"glossary row {row_number}: case must be sensitive or insensitive")
        if source in seen:
            raise ValueError(f"glossary row {row_number}: duplicate source term")
        seen.add(source)
        forbidden = tuple(
            part.strip() for part in row.get("forbidden", "").split("|") if part.strip()
        )
        terms.append(GlossaryTerm(source, target, match, case, forbidden))
    return terms


def load_counts(path: Path) -> list[tuple[str, int, int]]:
    _check_header(path, ("file", "source_count", "target_count"))
    counts: list[tuple[str, int, int]] = []
    for row_number, row in enumerate(_read_tsv(path), start=2):
        try:
            counts.append(
                (
                    row.get("file", ""),
                    int(row.get("source_count", "")),
                    int(row.get("target_count", "")),
                )
            )
        except ValueError as exc:
            raise ValueError(f"counts row {row_number}: counts must be integers") from exc
    return counts


def load_lengths(path: Path) -> dict[tuple[str, str], int]:
    _check_header(path, ("file", "location", "max_chars"))
    limits: dict[tuple[str, str], int] = {}
    for row_number, row in enumerate(_read_tsv(path), start=2):
        try:
            limits[(row.get("file", ""), row.get("location", ""))] = int(row.get("max_chars", ""))
        except ValueError as exc:
            raise ValueError(f"lengths row {row_number}: max_chars must be an integer") from exc
    return limits


def load_allowlist(path: Path) -> set[str]:
    entries: set[str] = set()
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"unable to read {_label(path)}: {exc.strerror}") from exc
    for line in text.splitlines():
        item = line.strip()
        if item == "" or item.startswith("#"):
            continue
        entries.add(item)
        entries.add(item.lower())
    return entries


def load_aliases(path: Path) -> dict[str, str]:
    _check_header(path, ("from", "to"))
    aliases = dict(DEFAULT_UNIT_ALIASES)
    for row in _read_tsv(path):
        source = row.get("from", "").strip()
        target = row.get("to", "").strip()
        if source and target:
            aliases[source] = target
    return aliases


def snippet(text: str, limit: int) -> str:
    flat = (
        text.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", " / ")
        .replace("|", "\\|")
    )
    if flat.strip() == "":
        return "∅"
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1] + "…"


def personal_path(value: str) -> bool:
    normalized = value.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:/", normalized):
        return True
    parts = [part for part in normalized.split("/") if part not in {"", "."}]
    return bool(parts) and parts[0].lower() in {"users", "home"}


def strip_tags(text: str) -> str:
    return TAG_RE.sub("", text)


def extract_tags(text: str) -> list[str]:
    return TAG_RE.findall(text)


def extract_measures(text: str) -> list[Measure]:
    measures: list[Measure] = []
    for match in MEASURE_RE.finditer(text):
        unit = match.group(2) or ""
        measures.append(Measure(match.group(0), match.group(1), unit))
    return measures


def _fold_number(token: str) -> str:
    return (
        token.replace("\u00a0", " ")
        .replace("\u202f", " ")
        .replace("−", "-")
        .replace("E", "e")
    )


def _parse_number(token: str, thousands: str) -> Decimal | None:
    text = token.replace("\u00a0", " ").replace("\u202f", " ").replace("−", "-").strip()
    exponent = r"(?:[eE][-+]?\d+)?"
    try:
        if thousands == "comma":
            compact = text.replace(" ", "")
            if not re.fullmatch(
                rf"[-+]?(?:\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.\d+)?{exponent}",
                compact,
            ):
                return None
            return Decimal(compact.replace(",", "").replace("E", "e"))
        if thousands == "dot":
            compact = text.replace(" ", "")
            if not re.fullmatch(
                rf"[-+]?(?:\d{{1,3}}(?:\.\d{{3}})+|\d+)(?:,\d+)?{exponent}",
                compact,
            ):
                return None
            body = compact.replace(".", "").replace(",", ".").replace("E", "e")
            return Decimal(body)
        if thousands == "space":
            if not re.fullmatch(
                rf"[-+]?(?:\d{{1,3}}(?: \d{{3}})+|\d+)(?:\.\d+)?{exponent}",
                text,
            ):
                return None
            return Decimal(text.replace(" ", "").replace("E", "e"))
    except InvalidOperation:
        return None
    raise ValueError(thousands)


def _grouped_equal(left: str, right: str, pattern: str, separator: str) -> bool:
    def norm(value: str) -> str:
        folded = _fold_number(value)
        if re.fullmatch(pattern, folded):
            return folded.replace(separator, "")
        return folded

    return norm(left) == norm(right) and _fold_number(left) != _fold_number(right)


def _unambiguous_equal(left: str, right: str) -> bool:
    def parse(value: str) -> Decimal | None:
        folded = _fold_number(value).replace(" ", "")
        if not re.fullmatch(r"[-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?", folded):
            return None
        try:
            return Decimal(folded)
        except InvalidOperation:
            return None

    parsed_left, parsed_right = parse(left), parse(right)
    if parsed_left is None or parsed_right is None:
        return False
    return parsed_left == parsed_right


def number_severity(left: str, right: str, thousands: str | None) -> str | None:
    if _fold_number(left) == _fold_number(right):
        return None
    if thousands:
        parsed_left = _parse_number(left, thousands)
        parsed_right = _parse_number(right, thousands)
        if parsed_left is None or parsed_right is None:
            return "high"
        if parsed_left == parsed_right:
            return "medium"
        return "high"
    if _grouped_equal(left, right, r"[-+]?\d{1,3}(?:,\d{3})+", ","):
        return "medium"
    if _grouped_equal(left, right, r"[-+]?\d{1,3}(?: \d{3})+", " "):
        return "medium"
    if _unambiguous_equal(left, right):
        return "medium"
    return "high"


def canon_unit(unit: str, aliases: dict[str, str]) -> str:
    current = unit
    seen = {current}
    while current in aliases and aliases[current] not in seen:
        current = aliases[current]
        seen.add(current)
    return current


def _ascii_fold(text: str) -> str:
    return "".join(char.lower() if "A" <= char <= "Z" else char for char in text)


def _spans(needle: str, haystack: str, match: str) -> list[tuple[int, int]]:
    if needle == "":
        return []
    if match == "substring":
        spans: list[tuple[int, int]] = []
        start = 0
        while True:
            found = haystack.find(needle, start)
            if found < 0:
                break
            spans.append((found, found + len(needle)))
            start = found + len(needle)
        return spans
    pattern = re.compile(r"(?<![A-Za-z0-9])" + re.escape(needle) + r"(?![A-Za-z0-9])")
    return [item.span() for item in pattern.finditer(haystack)]


def _term_in(needle: str, haystack: str, match: str, case: str) -> bool:
    if case == "insensitive":
        return bool(_spans(_ascii_fold(needle), _ascii_fold(haystack), match))
    return bool(_spans(needle, haystack, match))


def matching_terms(text: str, terms: list[GlossaryTerm]) -> list[GlossaryTerm]:
    occupied = [False] * len(text)
    found: list[GlossaryTerm] = []
    for term in sorted(terms, key=lambda item: len(item.source), reverse=True):
        if term.case == "insensitive":
            needle, haystack = _ascii_fold(term.source), _ascii_fold(text)
        else:
            needle, haystack = term.source, text
        hit = False
        for start, end in _spans(needle, haystack, term.match):
            if any(occupied[start:end]):
                continue
            for index in range(start, end):
                occupied[index] = True
            hit = True
        if hit:
            found.append(term)
    return found


def _mask_measures(text: str) -> str:
    chars = list(text)
    for match in MEASURE_RE.finditer(text):
        for index in range(match.start(), match.end()):
            chars[index] = " "
    return "".join(chars)


def _looks_like_code(text: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9._/+#:-]+", text.strip()) is not None


def _edges(text: str) -> tuple[int, int]:
    leading = len(text) - len(text.lstrip(" \t"))
    trailing = len(text) - len(text.rstrip(" \t"))
    return leading, trailing


def _add(findings: list[Finding], **kwargs: str) -> None:
    findings.append(Finding(**kwargs))


def _compare_measures(
    segment: Segment,
    findings: list[Finding],
    options: Options,
) -> None:
    source_measures = extract_measures(strip_tags(segment.source))
    target_measures = extract_measures(strip_tags(segment.target))
    shared = min(len(source_measures), len(target_measures))
    for index in range(shared):
        source = source_measures[index]
        target = target_measures[index]
        severity = number_severity(source.number, target.number, options.thousands)
        if severity is not None:
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="number-unit",
                source_snippet=snippet(source.raw, options.snippet_chars),
                target_snippet=snippet(target.raw, options.snippet_chars),
                severity=severity,
            )
        source_unit = canon_unit(source.unit, options.unit_aliases)
        target_unit = canon_unit(target.unit, options.unit_aliases)
        if source_unit != target_unit:
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="number-unit",
                source_snippet=snippet(source.raw, options.snippet_chars),
                target_snippet=snippet(target.raw, options.snippet_chars),
                severity="high",
            )
        elif (
            severity is None
            and source.raw != target.raw
            and re.sub(r"\s+", "", _fold_number(source.raw))
            == re.sub(r"\s+", "", _fold_number(target.raw))
        ):
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="number-unit",
                source_snippet=snippet(source.raw, options.snippet_chars),
                target_snippet=snippet(target.raw, options.snippet_chars),
                severity="medium",
            )
    for extra in source_measures[shared:]:
        _add(
            findings,
            file=segment.file,
            location=segment.location,
            check="number-unit",
            source_snippet=snippet(extra.raw, options.snippet_chars),
            target_snippet="∅",
            severity="high",
        )
    for extra in target_measures[shared:]:
        _add(
            findings,
            file=segment.file,
            location=segment.location,
            check="number-unit",
            source_snippet="∅",
            target_snippet=snippet(extra.raw, options.snippet_chars),
            severity="high",
        )


def run_checks(segments: list[Segment], options: Options) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    not_run: list[str] = []
    if options.counts is None:
        not_run.append("segment-count: counts file not provided")
    else:
        for file_name, source_count, target_count in options.counts:
            if personal_path(file_name):
                _add(
                    findings,
                    file="[path omitted]",
                    location="*",
                    check="portable-path",
                    source_snippet="[path omitted]",
                    target_snippet="use a project-relative file name",
                    severity="high",
                )
                continue
            if source_count != target_count:
                _add(
                    findings,
                    file=file_name,
                    location="*",
                    check="segment-count",
                    source_snippet=f"source_count={source_count}",
                    target_snippet=f"target_count={target_count}",
                    severity="high",
                )
    if options.glossary is None:
        not_run.append("glossary-hit: glossary file not provided")
    if options.lengths is None:
        not_run.append("length-limit: lengths file not provided")
    if options.target_script == "any":
        not_run.append("leftover-source: target script is any")

    punctuation_buckets: dict[str, set[str]] = {}
    for segment in segments:
        if personal_path(segment.file):
            _add(
                findings,
                file="[path omitted]",
                location=segment.location or "*",
                check="portable-path",
                source_snippet="[path omitted]",
                target_snippet="use a project-relative file name",
                severity="high",
            )
            segment = Segment("[path omitted]", segment.location, segment.source, segment.target)

        source_tags = extract_tags(segment.source)
        target_tags = extract_tags(segment.target)
        if source_tags != target_tags:
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="tag-placeholder",
                source_snippet=snippet(" ".join(source_tags), options.snippet_chars),
                target_snippet=snippet(" ".join(target_tags), options.snippet_chars),
                severity="high",
            )
        _compare_measures(segment, findings, options)

        source_plain = strip_tags(segment.source)
        target_plain = strip_tags(segment.target)
        if options.glossary is not None:
            for term in matching_terms(source_plain, options.glossary):
                forbidden_hit = next(
                    (
                        bad
                        for bad in term.forbidden
                        if _term_in(bad, target_plain, term.match, term.case)
                    ),
                    None,
                )
                approved = _term_in(term.target, target_plain, term.match, term.case)
                if forbidden_hit is not None or not approved:
                    detail = target_plain
                    if forbidden_hit is not None:
                        detail = f"{target_plain} [forbidden {forbidden_hit}]"
                    elif not approved:
                        detail = f"{target_plain} [missing {term.target}]"
                    _add(
                        findings,
                        file=segment.file,
                        location=segment.location,
                        check="glossary-hit",
                        source_snippet=snippet(term.source, options.snippet_chars),
                        target_snippet=snippet(detail, options.snippet_chars),
                        severity="high",
                    )
        if options.target_script == "latn":
            masked = _mask_measures(target_plain)
            runs = [
                run
                for run in HAN_RUN.findall(masked)
                if run not in options.allowlist and not all(char in options.allowlist for char in run)
            ]
            if runs:
                _add(
                    findings,
                    file=segment.file,
                    location=segment.location,
                    check="leftover-source",
                    source_snippet=snippet(segment.source, options.snippet_chars),
                    target_snippet=snippet(" ".join(runs), options.snippet_chars),
                    severity="high",
                )
        elif options.target_script == "han":
            masked = _mask_measures(target_plain)
            words = []
            for word in re.findall(r"[A-Za-z]{4,}", masked):
                if word in options.allowlist or word.lower() in options.allowlist:
                    continue
                words.append(word)
            if words:
                _add(
                    findings,
                    file=segment.file,
                    location=segment.location,
                    check="leftover-source",
                    source_snippet=snippet(segment.source, options.snippet_chars),
                    target_snippet=snippet("; ".join(words), options.snippet_chars),
                    severity="medium",
                )
        if _edges(segment.source) != _edges(segment.target):
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="whitespace",
                source_snippet=snippet(segment.source, options.snippet_chars),
                target_snippet=snippet(segment.target, options.snippet_chars),
                severity="medium",
            )
        if "  " in segment.target and "  " not in segment.source:
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="whitespace",
                source_snippet=snippet(segment.source, options.snippet_chars),
                target_snippet=snippet(segment.target, options.snippet_chars),
                severity="low",
            )
        if "\t" in segment.target and "\t" not in segment.source:
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="whitespace",
                source_snippet=snippet(segment.source, options.snippet_chars),
                target_snippet=snippet(segment.target, options.snippet_chars),
                severity="low",
            )

        masked_target = _mask_measures(target_plain)
        ascii_hits = sorted({char for char in masked_target if char in ASCII_PUNCT})
        full_hits = sorted({char for char in masked_target if char in FULLWIDTH_PUNCT})
        if options.punctuation == "fullwidth" and ascii_hits:
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="punctuation",
                source_snippet=snippet(segment.source, options.snippet_chars),
                target_snippet="".join(ascii_hits),
                severity="medium",
            )
        elif options.punctuation == "halfwidth" and full_hits:
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="punctuation",
                source_snippet=snippet(segment.source, options.snippet_chars),
                target_snippet="".join(full_hits),
                severity="medium",
            )
        elif options.punctuation is None:
            bucket = punctuation_buckets.setdefault(segment.file, set())
            if ascii_hits:
                bucket.add("halfwidth")
            if full_hits:
                bucket.add("fullwidth")

        if options.lengths is not None:
            limit = options.lengths.get((segment.file, segment.location))
            if limit is not None:
                size = len(target_plain.strip())
                if size > limit:
                    _add(
                        findings,
                        file=segment.file,
                        location=segment.location,
                        check="length-limit",
                        source_snippet=snippet(segment.source, options.snippet_chars),
                        target_snippet=snippet(
                            f"chars={size} max={limit} {segment.target}",
                            options.snippet_chars,
                        ),
                        severity="high",
                    )

        source_stripped = source_plain.strip()
        target_stripped = target_plain.strip()
        if source_stripped and not target_stripped:
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="alignment",
                source_snippet=snippet(segment.source, options.snippet_chars),
                target_snippet="∅",
                severity="high",
            )
        elif target_stripped and not source_stripped:
            _add(
                findings,
                file=segment.file,
                location=segment.location,
                check="alignment",
                source_snippet="∅",
                target_snippet=snippet(segment.target, options.snippet_chars),
                severity="high",
            )
        elif (
            source_stripped
            and source_stripped == target_stripped
            and not _looks_like_code(source_stripped)
        ):
            source_han = HAN_RUN.search(source_stripped) is not None
            source_lat = re.search(r"[A-Za-z]{2,}", source_stripped) is not None
            identical = (
                options.target_script == "han" and source_lat and not source_han
            ) or (options.target_script == "latn" and source_han)
            if identical:
                _add(
                    findings,
                    file=segment.file,
                    location=segment.location,
                    check="alignment",
                    source_snippet=snippet(segment.source, options.snippet_chars),
                    target_snippet=snippet(segment.target, options.snippet_chars),
                    severity="medium",
                )
        if (
            source_stripped
            and target_stripped
            and len(source_stripped) >= options.ratio_min_chars
        ):
            ratio = len(target_stripped) / len(source_stripped)
            if ratio < options.ratio_min or ratio > options.ratio_max:
                _add(
                    findings,
                    file=segment.file,
                    location=segment.location,
                    check="alignment",
                    source_snippet=snippet(segment.source, options.snippet_chars),
                    target_snippet=snippet(
                        f"ratio={ratio:.2f} {segment.target}",
                        options.snippet_chars,
                    ),
                    severity="low",
                )

    grouped: dict[str, list[Segment]] = {}
    for segment in segments:
        key = re.sub(r"\s+", " ", strip_tags(segment.source).strip())
        if key == "":
            continue
        grouped.setdefault(key, []).append(segment)
    for rows in grouped.values():
        variants = {
            re.sub(r"\s+", " ", strip_tags(row.target).strip()) for row in rows
        }
        if len(variants) <= 1:
            continue
        shown = " || ".join(sorted(variants))
        for row in rows:
            file_name = "[path omitted]" if personal_path(row.file) else row.file
            _add(
                findings,
                file=file_name,
                location=row.location,
                check="term-consistency",
                source_snippet=snippet(row.source, options.snippet_chars),
                target_snippet=snippet(shown, options.snippet_chars),
                severity="medium",
            )

    if options.punctuation is None:
        for file_name, kinds in sorted(punctuation_buckets.items()):
            if kinds == {"halfwidth", "fullwidth"}:
                _add(
                    findings,
                    file=file_name,
                    location="*",
                    check="punctuation",
                    source_snippet="mixed punctuation",
                    target_snippet="fullwidth and halfwidth",
                    severity="low",
                )
    not_run.sort()
    return findings, not_run


def format_report(findings: list[Finding], not_run: list[str], options: Options) -> str:
    order = {"high": 0, "medium": 1, "low": 2}
    ordered = sorted(
        findings,
        key=lambda item: (
            item.file,
            item.location,
            order[item.severity],
            item.check,
            item.source_snippet,
            item.target_snippet,
        ),
    )
    high = sum(item.severity == "high" for item in ordered)
    medium = sum(item.severity == "medium" for item in ordered)
    low = sum(item.severity == "low" for item in ordered)
    thousands = options.thousands if options.thousands else "unset"
    punctuation = options.punctuation if options.punctuation else "unset"
    lines = [
        "## Summary",
        f"findings: {len(ordered)} (high={high} medium={medium} low={low})",
        "note: a finding is a question until verified. This report does not change files.",
        "",
        "## Settings",
        f"target_script: {options.target_script}",
        f"punctuation: {punctuation}",
        f"thousands: {thousands}",
        (
            f"ratio: {options.ratio_min}..{options.ratio_max} "
            f"(source length >= {options.ratio_min_chars})"
        ),
        f"snippet_chars: {options.snippet_chars}",
        "",
        "## Not run",
    ]
    if not_run:
        lines.extend(f"- {item}" for item in not_run)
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
    for item in ordered:
        cells = [
            item.file,
            item.location,
            item.check,
            item.source_snippet,
            item.target_snippet,
            item.severity,
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)


def exit_code(findings: list[Finding]) -> int:
    if any(item.severity in {"high", "medium"} for item in findings):
        return 1
    return 0


def evaluate(segments: list[Segment], options: Options) -> tuple[str, int]:
    findings, not_run = run_checks(segments, options)
    return format_report(findings, not_run, options), exit_code(findings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic source/target checks. Report only."
    )
    parser.add_argument("segments", type=Path)
    parser.add_argument("--glossary", type=Path)
    parser.add_argument("--counts", type=Path)
    parser.add_argument("--lengths", type=Path)
    parser.add_argument("--allowlist", type=Path)
    parser.add_argument("--unit-aliases", type=Path)
    parser.add_argument("--target-script", choices=("han", "latn", "any"), default="any")
    parser.add_argument("--punctuation", choices=("fullwidth", "halfwidth"))
    parser.add_argument("--thousands", choices=("comma", "dot", "space"))
    parser.add_argument("--ratio-min", type=float, default=0.15)
    parser.add_argument("--ratio-max", type=float, default=5.0)
    parser.add_argument("--ratio-min-chars", type=int, default=20)
    parser.add_argument("--snippet-chars", type=int, default=80)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else 2
    try:
        segments = load_segments(args.segments)
        options = Options(
            thousands=args.thousands,
            target_script=args.target_script,
            punctuation=args.punctuation,
            ratio_min=args.ratio_min,
            ratio_max=args.ratio_max,
            ratio_min_chars=args.ratio_min_chars,
            snippet_chars=args.snippet_chars,
            unit_aliases=load_aliases(args.unit_aliases) if args.unit_aliases else dict(DEFAULT_UNIT_ALIASES),
            allowlist=load_allowlist(args.allowlist) if args.allowlist else set(),
            counts=load_counts(args.counts) if args.counts else None,
            lengths=load_lengths(args.lengths) if args.lengths else None,
            glossary=load_glossary(args.glossary) if args.glossary else None,
        )
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    report, code = evaluate(segments, options)
    sys.stdout.write(report)
    return code


if __name__ == "__main__":
    sys.exit(main())
