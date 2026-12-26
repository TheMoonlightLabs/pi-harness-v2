"""Pi-Style Coding Agent Harness — Zero-Dependency Starter Kit.

Five pillars for autonomous coding agents:
1. surgical_edit  — Atomic multi-block exact substring patching
2. dag_checklist  — Persistent DAG task tracking with cycle detection
3. critic_loop    — Independent Builder -> Critic verification packet & static gate
4. tool_registry  — Self-upgrading `register_personal_tool` registry + SKILL.md export
5. midwork_pulse  — Lightweight mid-work inbox/forum check habit tracker
"""

__version__ = "0.1.0"

from . import critic_loop, dag_checklist, midwork_pulse, surgical_edit, tool_registry

__all__ = [
    "__version__",
    "surgical_edit",
    "dag_checklist",
    "critic_loop",
    "tool_registry",
    "midwork_pulse",
]
