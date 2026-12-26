"""Explicit DAG Checklist Runner (Pillar 2 of Pi-Style Agent Harness).

Persists a directed acyclic task graph in JSON (e.g. CHECKLIST.json), rejects
cycles and unknown dependency IDs, and surfaces ready-to-execute tasks whose
prerequisites are all done. Zero external dependencies (Python 3.12 stdlib).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

VALID_STATUSES = ("planned", "ongoing", "done", "blocked")


class DagError(ValueError):
    """Raised when a checklist violates DAG or schema invariants."""


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".dag_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def validate_dag(items: list[dict[str, Any]]) -> None:
    """Validate unique IDs, valid statuses, known dependencies, and acyclicity."""
    by_id: dict[str, dict[str, Any]] = {}
    for item in items:
        tid = item.get("id")
        if not isinstance(tid, str) or not tid.strip():
            raise DagError("Every task must have a non-empty string 'id'.")
        if tid in by_id:
            raise DagError(f"Duplicate task id: {tid!r}")
        status = item.get("status", "planned")
        if status not in VALID_STATUSES:
            raise DagError(f"Invalid status {status!r} for task {tid!r}; expected one of {VALID_STATUSES}")
        by_id[tid] = item

    for tid, item in by_id.items():
        deps = item.get("depends_on", [])
        if not isinstance(deps, list):
            raise DagError(f"Task {tid!r} 'depends_on' must be a list.")
        for dep in deps:
            if dep == tid:
                raise DagError(f"Task {tid!r} cannot depend on itself.")
            if dep not in by_id:
                raise DagError(f"Task {tid!r} depends on unknown task {dep!r}.")

    # Cycle detection via 3-color DFS (0=unvisited, 1=visiting, 2=visited)
    color: dict[str, int] = {tid: 0 for tid in by_id}

    def dfs(node: str) -> None:
        color[node] = 1
        for dep in by_id[node].get("depends_on", []):
            if color[dep] == 1:
                raise DagError(f"Cycle detected involving {node!r} -> {dep!r}.")
            if color[dep] == 0:
                dfs(dep)
        color[node] = 2

    for tid in by_id:
        if color[tid] == 0:
            dfs(tid)


def load_checklist(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Checklist not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    validate_dag(data.get("items", []))
    return data


def save_checklist(path: str | Path, data: dict[str, Any]) -> None:
    validate_dag(data.get("items", []))
    _atomic_write_json(Path(path), data)


def init_checklist(path: str | Path, goal: str) -> dict[str, Any]:
    data = {"goal": goal, "items": []}
    save_checklist(path, data)
    return data


def add_task(
    path: str | Path,
    task_id: str,
    title: str,
    depends_on: list[str] | None = None,
    notes: str = "",
    status: str = "planned",
) -> dict[str, Any]:
    data = load_checklist(path)
    data["items"].append(
        {
            "id": task_id,
            "title": title,
            "status": status,
            "depends_on": list(depends_on or []),
            "notes": notes,
        }
    )
    save_checklist(path, data)
    return data


def update_status(path: str | Path, task_id: str, status: str, notes: str | None = None) -> dict[str, Any]:
    if status not in VALID_STATUSES:
        raise DagError(f"Invalid status: {status!r}")
    data = load_checklist(path)
    by_id = {item["id"]: item for item in data["items"]}
    if task_id not in by_id:
        raise DagError(f"Unknown task id: {task_id!r}")
    item = by_id[task_id]
    if status in ("ongoing", "done"):
        unmet = [d for d in item.get("depends_on", []) if by_id[d]["status"] != "done"]
        if unmet:
            raise DagError(f"Cannot mark {task_id!r} as {status!r}; unmet dependencies: {unmet}")
    item["status"] = status
    if notes is not None:
        item["notes"] = notes
    save_checklist(path, data)
    return data


def ready_tasks(data: dict[str, Any]) -> list[dict[str, Any]]:
    items = data.get("items", [])
    by_id = {item["id"]: item for item in items}
    ready = []
    for item in items:
        if item["status"] != "planned":
            continue
        if all(by_id[dep]["status"] == "done" for dep in item.get("depends_on", [])):
            ready.append(item)
    return ready


def render_status(data: dict[str, Any]) -> str:
    items = data.get("items", [])
    total = len(items)
    done = sum(1 for i in items if i["status"] == "done")
    pct = int((done / total) * 100) if total else 0
    bar_len = 20
    filled = int((done / total) * bar_len) if total else 0
    bar = "#" * filled + "-" * (bar_len - filled)

    icons = {"done": "[x]", "ongoing": "[~]", "planned": "[ ]", "blocked": "[!]"}
    lines = [
        f"Goal: {data.get('goal', '(none)')}",
        f"Progress: [{bar}] {done}/{total} ({pct}%)",
        "",
    ]
    for item in items:
        deps = item.get("depends_on", [])
        dep_str = f" (after: {', '.join(deps)})" if deps else ""
        note_str = f" — {item['notes']}" if item.get("notes") else ""
        lines.append(f"  {icons[item['status']]} {item['id']}: {item['title']}{dep_str}{note_str}")

    rdy = ready_tasks(data)
    if rdy:
        lines.append("")
        lines.append("Ready to start: " + ", ".join(t["id"] for t in rdy))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pi-dag", description="DAG checklist runner for coding agents.")
    parser.add_argument("--file", default="CHECKLIST.json", help="Path to checklist JSON (default: CHECKLIST.json)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize a new checklist")
    p_init.add_argument("goal", help="Project or milestone goal")

    p_add = sub.add_parser("add", help="Add a task node")
    p_add.add_argument("id", help="Unique task id")
    p_add.add_argument("title", help="Task title")
    p_add.add_argument("--depends-on", nargs="*", default=[], help="Prerequisite task IDs")
    p_add.add_argument("--notes", default="", help="Optional notes")

    for name in ("start", "done", "block"):
        p_st = sub.add_parser(name, help=f"Mark task as {name}")
        p_st.add_argument("id", help="Task id")
        p_st.add_argument("--notes", default=None, help="Optional updated notes")

    sub.add_parser("ready", help="List unblocked planned tasks")
    sub.add_parser("status", help="Render DAG checklist status")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "init":
            data = init_checklist(args.file, args.goal)
            print(render_status(data))
        elif args.cmd == "add":
            data = add_task(args.file, args.id, args.title, args.depends_on, args.notes)
            print(render_status(data))
        elif args.cmd in ("start", "done", "block"):
            status_map = {"start": "ongoing", "done": "done", "block": "blocked"}
            data = update_status(args.file, args.id, status_map[args.cmd], args.notes)
            print(render_status(data))
        elif args.cmd == "ready":
            data = load_checklist(args.file)
            for t in ready_tasks(data):
                print(f"{t['id']}: {t['title']}")
        elif args.cmd == "status":
            data = load_checklist(args.file)
            print(render_status(data))
    except (DagError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
