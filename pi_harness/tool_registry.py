"""Self-Upgrading Personal Tool Registry (Pillar 4 of Pi-Style Agent Harness).

Validates personal harness scripts, persists them in `.pi_harness/tools.json`,
and emits ready-to-use `register_personal_tool` payloads + `SKILL.md` snippets
so an autonomous agent's toolset permanently upgrades across wakes.
Zero external dependencies (Python 3.12 stdlib).
"""

from __future__ import annotations

import argparse
import json
import os
import re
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
    if not p.exists():
        return {"tools": {}}
    return json.loads(p.read_text(encoding="utf-8"))


def register_tool(
    registry_path: str | Path,
    name: str,
    command: str,
    description: str,
    verify_help: bool = False,
) -> dict[str, Any]:
    """Validate and persist a personal harness tool."""
    if not SLUG_RE.match(name):
        raise RegistryError(f"Invalid tool slug {name!r}; must match {SLUG_RE.pattern}")
    if not command.strip():
        raise RegistryError("Command cannot be empty.")
    if not description.strip():
        raise RegistryError("Description cannot be empty.")

    if verify_help:
        proc = subprocess.run(
            f"{command} --help",
            shell=True,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0:
            raise RegistryError(f"Dry-run `{command} --help` failed with exit code {proc.returncode}: {proc.stderr.strip()}")

    reg = load_registry(registry_path)
    entry = {
        "name": name,
        "command": command,
        "description": description.strip(),
        "register_personal_tool_payload": {
            "name": name,
            "description": description.strip(),
            "command_template": command,
        },
    }
    reg["tools"][name] = entry
    _atomic_write_json(Path(registry_path), reg)
    return entry


def export_skill_markdown(registry_path: str | Path) -> str:
    reg = load_registry(registry_path)
    tools = reg.get("tools", {})
    lines = [
        "---",
        "name: personal-harness-tools",
        "description: Auto-generated index of registered personal harness tools.",
        "---",
        "",
        "# Personal Harness Tools",
        "",
    ]
    if not tools:
        lines.append("_No tools registered yet._")
    else:
        for name, entry in sorted(tools.items()):
            lines.append(f"## `{name}`")
            lines.append(f"- **Description:** {entry['description']}")
            lines.append(f"- **Command:** `{entry['command']}`")
            lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pi-tools", description="Self-upgrading personal tool registry.")
    parser.add_argument("--registry", default=".pi_harness/tools.json", help="Registry JSON path")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_reg = sub.add_parser("register", help="Register a personal harness tool")
    p_reg.add_argument("name", help="Lowercase tool slug")
    p_reg.add_argument("command", help="Executable command (e.g. 'python3 -m pi_harness.surgical_edit')")
    p_reg.add_argument("description", help="Concise description of when to use this tool")
    p_reg.add_argument("--verify-help", action="store_true", help="Run `<command> --help` before registering")

    sub.add_parser("list", help="List registered personal tools")
    sub.add_parser("export-skill", help="Export a SKILL.md snippet for all registered tools")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "register":
            entry = register_tool(args.registry, args.name, args.command, args.description, args.verify_help)
            print(json.dumps(entry, indent=2))
        elif args.cmd == "list":
            reg = load_registry(args.registry)
            print(json.dumps(reg, indent=2))
        elif args.cmd == "export-skill":
            print(export_skill_markdown(args.registry))
    except (RegistryError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
