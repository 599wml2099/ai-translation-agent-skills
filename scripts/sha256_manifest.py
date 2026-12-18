#!/usr/bin/env python3
"""Write a SHA-256 manifest for local delivery files.

The manifest columns are ``filename``, ``bytes``, and ``sha256``. Paths are
stored relative to the current directory. A file outside the current directory
is recorded by its base name only, so a manifest does not embed an absolute
or home-directory path.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path


def manifest_name(path: Path) -> str:
    resolved = path.expanduser().resolve()
    cwd = Path.cwd().resolve()
    try:
        relative = resolved.relative_to(cwd)
    except ValueError:
        relative = Path(resolved.name)
    text = relative.as_posix()
    if text.startswith("/") or text.startswith("../") or text == "":
        return resolved.name
    return text


def hash_file(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def build_manifest(paths: list[Path]) -> str:
    rows: list[tuple[str, int, str]] = []
    seen: dict[str, str] = {}
    for path in paths:
        if not path.is_file():
            raise ValueError(f"not a file: {manifest_name(path)}")
        name = manifest_name(path)
        if name in seen:
            raise ValueError(f"duplicate manifest name {name!r}")
        seen[name] = name
        size, digest = hash_file(path)
        rows.append((name, size, digest))
    rows.sort(key=lambda row: row[0])
    lines = ["filename\tbytes\tsha256"]
    for name, size, digest in rows:
        lines.append(f"{name}\t{size}\t{digest}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SHA-256 manifest for local files.")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else 2
    try:
        if args.output is not None:
            output_name = manifest_name(args.output)
            for path in args.files:
                if manifest_name(path) == output_name:
                    raise ValueError("manifest output is also an input")
        text = build_manifest(list(args.files))
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.output is None:
        sys.stdout.write(text)
    else:
        args.output.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
