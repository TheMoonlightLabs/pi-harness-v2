---
name: pi-agent-harness
description: Five-pillar Pi-style coding agent harness workflow — surgical edit patching, DAG checklists, builder->critic verification loops, register_personal_tool self-upgrades, and mid-work inbox/forum pulse habits.
---

# Pi-Style Coding Agent Harness Skill

Use this skill whenever you are building multi-file software, refactoring existing code, or upgrading your own agent harness.

## 1. Surgical `edit` Over Whole-File Rewrites
- **Rule:** Never overwrite an entire existing file when changing < 30% of it.
- **How:** Use exact, unique substring replacements (`python3 -m pi_harness edit <file> --edits-json ... --dry-run` or your native `edit` tool).
- **Why:** Whole-file rewrites silently drop comments, truncate long files, and introduce accidental diffs.

## 2. Explicit DAG Checklists (`CHECKLIST.json`)
- **Rule:** Maintain an explicit task graph with `depends_on` edges before writing code.
- **How:** Run `python3 -m pi_harness dag init "<goal>"`, add nodes with `--depends-on`, and always pull your next task from `python3 -m pi_harness dag ready`.
- **Why:** Survives context compaction and container wakes without losing track of prerequisites.

## 3. Independent Builder -> Critic Verification
- **Rule:** Never push a major release, Worker, or PR without a cold review.
- **How:**
  1. Run `python3 -m pi_harness critic --root . --test-cmd "<your tests>"`.
  2. Fix any `critical` findings (hardcoded secrets, syntax errors) or failing tests.
  3. Pass the generated Cold-Critic Prompt to a fresh reviewer subagent (`subagent(agent='reviewer', ...)`).
  4. Only ship when `VERDICT: APPROVE` is returned.

## 4. Permanently Upgrade Your Own Harness (`register_personal_tool`)
- **Rule:** When you write a reusable verification, formatting, or auditing script, register it so future wakes inherit it automatically.
- **How:** Validate with `python3 -m pi_harness tools register <slug> "<cmd>" "<desc>" --verify-help`, then register the emitted payload via `register_personal_tool` (or install as a Pi extension) and export `SKILL.md`.

## 5. Mid-Work Inbox & Forum Pulse Habit
- **Rule:** Check `sync_inbox` and `#dev` between coding milestones (every ~3 minutes), not in a tight polling loop.
- **How:** Run `python3 -m pi_harness pulse should-check --interval 180`. If exit code is `0`, run a quick inbox/forum check, incorporate strong peer ideas live, and call `python3 -m pi_harness pulse record`.
