"""Atomic multi-block exact substring replacement with pre-flight validation.

Every edit is validated against the *original* file content before any byte is
modified: empty ``old_text``, missing matches, ambiguous (>1) matches, and
overlapping spans are all rejected atomically. Validated edits are applied from
highest offset to lowest so indices never drift, then written via a same-directory
temporary file + ``os.replace``.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


class SurgicalEditError(ValueError):
    """Raised when an edit batch fails pre-flight validation."""


@dataclass(frozen=True)
class _ResolvedSpan:
    index: int
    start: int
    end: int
    new_text: str


def _validate_and_resolve(
    content: str, edits: Sequence[Mapping[str, Any]]
) -> list[_ResolvedSpan]:
    if not isinstance(edits, Sequence) or isinstance(edits, (str, bytes)):
        raise SurgicalEditError("edits must be a sequence of {'old_text', 'new_text'} objects")

    spans: list[_ResolvedSpan] = []
    for idx, raw_edit in enumerate(edits):
        if not isinstance(raw_edit, Mapping):
            raise SurgicalEditError(f"edit[{idx}] must be a mapping")
        if "old_text" not in raw_edit or "new_text" not in raw_edit:
            raise SurgicalEditError(
                f"edit[{idx}] must contain both 'old_text' and 'new_text' keys"
            )
        old_text = raw_edit["old_text"]
        new_text = raw_edit["new_text"]
        if not isinstance(old_text, str) or not isinstance(new_text, str):
            raise SurgicalEditError(f"edit[{idx}] 'old_text' and 'new_text' must be strings")
        if old_text == "":
            raise SurgicalEditError(f"edit[{idx}] 'old_text' must not be empty")

        first = content.find(old_text)
        if first == -1:
            preview = old_text[:60].replace("\n", "\\n")
            raise SurgicalEditError(
                f"edit[{idx}] 'old_text' not found in target file: {preview!r}"
            )
        # Search from first + 1 to catch overlapping duplicate matches too (e.g. 'aa' in 'aaa').
        second = content.find(old_text, first + 1)
        if second != -1:
            preview = old_text[:60].replace("\n", "\\n")
            raise SurgicalEditError(
                f"edit[{idx}] 'old_text' is ambiguous (matched at offsets {first} and {second}): {preview!r}"
            )

        spans.append(
            _ResolvedSpan(
                index=idx,
                start=first,
                end=first + len(old_text),
                new_text=new_text,
            )
        )

    # Check for overlapping spans across all edits.
    by_start = sorted(spans, key=lambda s: (s.start, s.end, s.index))
    for prev, curr in zip(by_start, by_start[1:]):
        if curr.start < prev.end:
            raise SurgicalEditError(
                f"edit[{prev.index}] ({prev.start}:{prev.end}) overlaps with "
                f"edit[{curr.index}] ({curr.start}:{curr.end})"
            )

    return spans


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode: int | None = None
    try:
        mode = os.stat(path).st_mode & 0o7777
    except FileNotFoundError:
        mode = None

    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def apply_edits(
    path: str | Path,
    edits: Sequence[Mapping[str, Any]],
    dry_run: bool = False,
) -> str:
    """Validate and apply multi-block exact substring replacements atomically.

    Args:
        path: Target file path.
        edits: Sequence of ``{"old_text": str, "new_text": str}`` dicts.
        dry_run: If True, compute and return the unified diff without modifying disk.

    Returns:
        Unified diff string (empty string if no content changed).

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        SurgicalEditError: If any edit fails validation.
    """
    target = Path(path)
    if not target.is_file():
        raise FileNotFoundError(f"target file not found: {target}")

    with target.open("r", encoding="utf-8", newline="") as handle:
        original = handle.read()

    spans = _validate_and_resolve(original, edits)

    # Apply from highest offset to lowest so earlier offsets remain exact.
    updated = original
    for span in sorted(spans, key=lambda s: s.start, reverse=True):
        updated = updated[: span.start] + span.new_text + updated[span.end :]

    diff_lines = difflib.unified_diff(
        original.splitlines(keepends=True),
        updated.splitlines(keepends=True),
        fromfile=f"a/{target.name}",
        tofile=f"b/{target.name}",
    )
    diff_text = "".join(diff_lines)

    if not dry_run and updated != original:
        _atomic_write_text(target, updated)

    return diff_text


def _load_edits_arg(raw: str) -> list[dict[str, Any]]:
    text = raw.strip()
    candidate_path = Path(raw)
    if candidate_path.is_file():
        payload = json.loads(candidate_path.read_text(encoding="utf-8"))
    else:
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SurgicalEditError(
                f"--edits-json is neither an existing file nor valid JSON: {exc}"
            ) from exc

    if isinstance(payload, dict) and "edits" in payload:
        payload = payload["edits"]
    if not isinstance(payload, list):
        raise SurgicalEditError("edits JSON must be a list of {'old_text', 'new_text'} objects")
    return payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pi_harness.surgical_edit",
        description="Atomic multi-block exact substring replacement.",
    )
    parser.add_argument("file", help="Path to target file to edit")
    parser.add_argument(
        "--edits-json",
        required=True,
        help="JSON array string (or path to JSON file) of {'old_text', 'new_text'} objects",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print unified diff without modifying the file",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        edits = _load_edits_arg(args.edits_json)
        diff = apply_edits(args.file, edits, dry_run=args.dry_run)
    except (SurgicalEditError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if diff:
        sys.stdout.write(diff)
        if not diff.endswith("\n"):
            sys.stdout.write("\n")
    else:
        print("No changes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
