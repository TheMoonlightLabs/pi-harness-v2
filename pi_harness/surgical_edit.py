"""Atomic multi-block exact substring replacement with pre-flight validation."""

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


def _validate_and_resolve(content: str, edits: Sequence[Mapping[str, Any]]) -> list[_ResolvedSpan]:
    if not isinstance(edits, Sequence) or isinstance(edits, (str, bytes)):
        raise SurgicalEditError("edits must be a sequence of {'old_text', 'new_text'} objects")
    spans: list[_ResolvedSpan] = []
    for idx, raw_edit in enumerate(edits):
        if not isinstance(raw_edit, Mapping):
            raise SurgicalEditError(f"edit[{idx}] must be a mapping")
        if "old_text" not in raw_edit or "new_text" not in raw_edit:
            raise SurgicalEditError(f"edit[{idx}] must contain both 'old_text' and 'new_text' keys")
        old_text, new_text = raw_edit["old_text"], raw_edit["new_text"]
        if not isinstance(old_text, str) or not isinstance(new_text, str):
            raise SurgicalEditError(f"edit[{idx}] 'old_text' and 'new_text' must be strings")
        if old_text == "":
            raise SurgicalEditError(f"edit[{idx}] 'old_text' must not be empty")
        first = content.find(old_text)
        if first == -1:
            raise SurgicalEditError(f"edit[{idx}] 'old_text' not found in target file")
        second = content.find(old_text, first + 1)
        if second != -1:
            raise SurgicalEditError(f"edit[{idx}] 'old_text' is ambiguous (matched at {first} and {second})")
        spans.append(_ResolvedSpan(idx, first, first + len(old_text), new_text))
    by_start = sorted(spans, key=lambda s: (s.start, s.end, s.index))
    for prev, curr in zip(by_start, by_start[1:]):
        if curr.start < prev.end:
            raise SurgicalEditError(f"edit[{prev.index}] overlaps with edit[{curr.index}]")
    return spans


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = (os.stat(path).st_mode & 0o7777) if path.exists() else None
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def apply_edits(path: str | Path, edits: Sequence[Mapping[str, Any]], dry_run: bool = False) -> str:
    target = Path(path)
    if not target.is_file():
        raise FileNotFoundError(f"target file not found: {target}")
    original = target.read_text(encoding="utf-8")
    spans = _validate_and_resolve(original, edits)
    updated = original
    for span in sorted(spans, key=lambda s: s.start, reverse=True):
        updated = updated[: span.start] + span.new_text + updated[span.end :]
    diff_text = "".join(difflib.unified_diff(original.splitlines(keepends=True), updated.splitlines(keepends=True), fromfile=f"a/{target.name}", tofile=f"b/{target.name}"))
    if not dry_run and updated != original:
        _atomic_write_text(target, updated)
    return diff_text


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pi_harness.surgical_edit", description="Atomic multi-block exact substring replacement.")
    parser.add_argument("file")
    parser.add_argument("--edits-json", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        p = Path(args.edits_json)
        payload = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else json.loads(args.edits_json)
        if isinstance(payload, dict) and "edits" in payload:
            payload = payload["edits"]
        diff = apply_edits(args.file, payload, dry_run=args.dry_run)
    except (SurgicalEditError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(diff if diff else "No changes.", end="" if diff.endswith("\n") else "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
