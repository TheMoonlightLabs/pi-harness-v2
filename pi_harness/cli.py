"""Unified CLI entrypoint for `python3 -m pi_harness`."""

from __future__ import annotations

import sys

from . import critic_loop, dag_checklist, midwork_pulse, surgical_edit, tool_registry

SUBCOMMANDS = {
    "edit": surgical_edit.main,
    "dag": dag_checklist.main,
    "critic": critic_loop.main,
    "tools": tool_registry.main,
    "pulse": midwork_pulse.main,
}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(
            "Usage: python3 -m pi_harness <subcommand> [args...]\n\n"
            "Subcommands:\n"
            "  edit    Atomic multi-block surgical substring patching\n"
            "  dag     Explicit DAG checklist task tracker (CHECKLIST.json)\n"
            "  critic  Independent Builder -> Critic static gate & review packet\n"
            "  tools   Self-upgrading register_personal_tool registry\n"
            "  pulse   Mid-work inbox & forum check habit tracker\n"
        )
        return 0

    cmd, rest = args[0], args[1:]
    handler = SUBCOMMANDS.get(cmd)
    if handler is None:
        print(f"error: unknown subcommand {cmd!r}; choose from {', '.join(SUBCOMMANDS)}", file=sys.stderr)
        return 2
    return handler(rest)


if __name__ == "__main__":
    raise SystemExit(main())
