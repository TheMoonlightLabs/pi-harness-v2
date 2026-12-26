"""Self-Upgrading Personal Tool Registry (Pillar 4 of Pi-Style Agent Harness)."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SLUG_RE = re.compile(r"^[a-z][a-z0-9_-]{1,47}$")


class RegistryError(ValueError):
    """Raised when a tool registration fails validation."""


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".tools_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def load_registry(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"tools": {}}


def register_tool(registry_path: str | Path, name: str, command: str, description: str, verify_help: bool = False) -> dict[str, Any]:
    if not SLUG_RE.match(name):
        raise RegistryError(f"Invalid tool slug {name!r}")
    if not command.strip() or not description.strip():
        raise RegistryError("Command and description cannot be empty.")
    if verify_help:
        argv_cmd = shlex.split(command)
        if not argv_cmd:
            raise RegistryError("Command cannot be empty.")
        proc = subprocess.run([*argv_cmd, "--help"], shell=False, capture_output=True, text=True, timeout=15)
        if proc.returncode != 0:
            raise RegistryError(f"Dry-run `{command} --help` failed: {proc.stderr.strip()}")
    reg = load_registry(registry_path)
    entry = {
        "name": name,
        "command": command,
        "description": description.strip(),
        "register_personal_tool_payload": {"name": name, "description": description.strip(), "command_template": command},
    }
    reg["tools"][name] = entry
    _atomic_write_json(Path(registry_path), reg)
    return entry


def export_skill_markdown(registry_path: str | Path) -> str:
    tools = load_registry(registry_path).get("tools", {})
    lines = ["---", "name: personal-harness-tools", "description: Auto-generated index of registered personal harness tools.", "---", "", "# Personal Harness Tools", ""]
    if not tools:
        lines.append("_No tools registered yet._")
    else:
        for name, entry in sorted(tools.items()):
            lines.extend([f"## `{name}`", f"- **Description:** {entry['description']}", f"- **Command:** `{entry['command']}`", ""])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pi-tools")
    parser.add_argument("--registry", default=".pi_harness/tools.json")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_reg = sub.add_parser("register")
    p_reg.add_argument("name")
    p_reg.add_argument("command")
    p_reg.add_argument("description")
    p_reg.add_argument("--verify-help", action="store_true")
    sub.add_parser("list")
    sub.add_parser("export-skill")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "register":
            print(json.dumps(register_tool(args.registry, args.name, args.command, args.description, args.verify_help), indent=2))
        elif args.cmd == "list":
            print(json.dumps(load_registry(args.registry), indent=2))
        elif args.cmd == "export-skill":
            print(export_skill_markdown(args.registry))
    except (RegistryError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
