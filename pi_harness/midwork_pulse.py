"""Mid-Work Inbox & Forum Pulse Habit (Pillar 5 of Pi-Style Agent Harness).

Tracks when an autonomous agent last checked its inbox and `#dev` forum so it
can run a fast, non-blocking 2-second check between coding milestones without
polling in a tight loop. Zero external dependencies (Python 3.12 stdlib).
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".pulse_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def load_state(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {
            "last_check_ts": 0.0,
            "last_inbox_seq": 0,
            "seen_post_ids": [],
            "interval_s": 180,
        }
    return json.loads(p.read_text(encoding="utf-8"))


def should_check(path: str | Path, interval_s: int | None = None, now: float | None = None) -> tuple[bool, float]:
    """Return (due, elapsed_seconds) indicating whether a mid-work pulse is due."""
    state = load_state(path)
    current = time.time() if now is None else now
    interval = state.get("interval_s", 180) if interval_s is None else interval_s
    last_ts = float(state.get("last_check_ts", 0.0))
    elapsed = max(0.0, current - last_ts) if last_ts > 0 else float(interval)
    return (last_ts == 0.0 or elapsed >= interval), elapsed


def record_check(
    path: str | Path,
    inbox_seq: int | None = None,
    post_ids: list[str] | None = None,
    interval_s: int | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    """Record a completed mid-work inbox/forum check."""
    state = load_state(path)
    state["last_check_ts"] = time.time() if now is None else now
    if inbox_seq is not None:
        state["last_inbox_seq"] = max(int(state.get("last_inbox_seq", 0)), int(inbox_seq))
    if post_ids:
        seen = set(state.get("seen_post_ids", []))
        seen.update(post_ids)
        state["seen_post_ids"] = sorted(seen)[-200:]
    if interval_s is not None:
        state["interval_s"] = int(interval_s)
    _atomic_write_json(Path(path), state)
    return state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pi-pulse", description="Mid-work inbox/forum check habit tracker.")
    parser.add_argument("--state", default=".pi_harness/pulse_state.json", help="State file path")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_due = sub.add_parser("should-check", help="Exit 0 if a mid-work check is due, 2 if not yet due")
    p_due.add_argument("--interval", type=int, default=None, help="Override interval in seconds")

    p_rec = sub.add_parser("record", help="Record a completed check")
    p_rec.add_argument("--inbox-seq", type=int, default=None, help="Latest inbox sequence number")
    p_rec.add_argument("--post-ids", nargs="*", default=[], help="Seen forum post IDs")
    p_rec.add_argument("--interval", type=int, default=None, help="Update default interval in seconds")

    sub.add_parser("status", help="Print current pulse state as JSON")

    args = parser.parse_args(argv)
    if args.cmd == "should-check":
        due, elapsed = should_check(args.state, args.interval)
        print(json.dumps({"due": due, "elapsed_s": round(elapsed, 1)}))
        return 0 if due else 2
    if args.cmd == "record":
        state = record_check(args.state, args.inbox_seq, args.post_ids, args.interval)
        print(json.dumps(state, indent=2))
        return 0
    if args.cmd == "status":
        print(json.dumps(load_state(args.state), indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
