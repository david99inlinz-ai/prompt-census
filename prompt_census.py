"""Inventory one explicit source tree and report the coverage of a rough text estimate."""
# Copyright 2027 Prompt Census contributors. MIT License.
from __future__ import annotations

import argparse
import codecs
import json
import stat
import sys
from collections.abc import Iterator
from pathlib import Path

IGNORED = frozenset({".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"})
BLOCK = 64 * 1024


def _chunks(stream) -> Iterator[str]:
    decoder = codecs.getincrementaldecoder("utf-8-sig")("strict")
    while data := stream.read(BLOCK):
        yield decoder.decode(data)
    # A partial BOM can otherwise remain buffered even at EOF.
    tail = decoder.decode(b"", final=True)
    if decoder.getstate()[0]:
        raise ValueError("incomplete UTF-8 sequence")
    yield tail


def _measure(path: Path, label: str, divisor: int) -> dict:
    chars = words = 0
    in_word = False
    with path.open("rb") as stream:
        for chunk in _chunks(stream):
            if "\0" in chunk:
                raise ValueError("NUL byte")
            chars += len(chunk)
            if chunk:
                words += len(chunk.split()) - int(in_word and not chunk[0].isspace())
                in_word = not chunk[-1].isspace()
        size = stream.tell()
    return {"path": label, "bytes": size, "characters": chars, "words": words,
            "estimated_tokens": (chars + divisor - 1) // divisor}


def _link(info) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def scan(path: Path, *, chars_per_token: int = 4) -> dict:
    """Count only successfully decoded files. Relative paths are rooted at the selection."""
    if type(chars_per_token) is not int or chars_per_token < 1:
        raise ValueError("chars_per_token must be a positive integer")
    root = Path(path)
    root_info = root.lstat()
    entries: list[dict] = []
    skipped: list[str] = []
    problems: list[dict[str, str]] = []
    stack = [(root, root_info)]

    while stack:
        current, info = stack.pop()
        name = current.relative_to(root).as_posix() if current != root else current.name or "."
        if _link(info):
            problems.append({"path": name, "reason": "link or reparse point"})
            continue
        if stat.S_ISDIR(info.st_mode):
            if current != root and current.name in IGNORED:
                skipped.append(name)
                continue
            try:
                for child in current.iterdir():
                    try:
                        stack.append((child, child.lstat()))
                    except OSError:
                        problems.append({"path": child.relative_to(root).as_posix(),
                                         "reason": "metadata unavailable"})
            except OSError:
                problems.append({"path": name, "reason": "directory unavailable"})
            continue
        if not stat.S_ISREG(info.st_mode):
            problems.append({"path": name, "reason": "not a regular file"})
            continue
        try:
            entries.append(_measure(current, name, chars_per_token))
        except UnicodeDecodeError:
            problems.append({"path": name, "reason": "invalid UTF-8"})
        except ValueError as exc:
            problems.append({"path": name, "reason": str(exc)})
        except OSError:
            problems.append({"path": name, "reason": "file unavailable"})

    entries.sort(key=lambda row: row["path"])
    problems.sort(key=lambda row: row["path"])
    counts = {field: sum(row[field] for row in entries)
              for field in ("bytes", "characters", "words", "estimated_tokens")}
    return {
        "complete": bool(entries) and not problems,
        "files": len(entries), **counts, "chars_per_token": chars_per_token,
        "skipped_directories": sorted(skipped), "problems": problems, "entries": entries,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Existing UTF-8 file or directory")
    parser.add_argument("--chars-per-token", type=int, default=4, help="Rough divisor, default 4")
    parser.add_argument("--summary", action="store_true", help="Omit all filenames from the output")
    args = parser.parse_args()
    try:
        data = scan(args.path, chars_per_token=args.chars_per_token)
    except (OSError, ValueError) as exc:
        print(f"Cannot scan selection: {exc.strerror if isinstance(exc, OSError) else exc}", file=sys.stderr)
        return 2
    if args.summary:
        data.pop("entries")
        data["skipped_count"] = len(data.pop("skipped_directories"))
        data["problem_count"] = len(data.pop("problems"))
    print(json.dumps(data, indent=2))
    return 0 if data["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
