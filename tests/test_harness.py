"""Comprehensive unittest suite for all 5 pillars of pi_harness."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pi_harness import critic_loop, dag_checklist, midwork_pulse, surgical_edit, tool_registry
from pi_harness.cli import main as cli_main


class TestSurgicalEdit(unittest.TestCase):
    def test_atomic_multi_edit_and_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "app.py"
            p.write_text("alpha = 1\nbeta = 2\ngamma = 3\n", encoding="utf-8")

            diff = surgical_edit.apply_edits(
                p,
                [
                    {"old_text": "alpha = 1", "new_text": "alpha = 10"},
                    {"old_text": "gamma = 3", "new_text": "gamma = 30"},
                ],
                dry_run=True,
            )
            self.assertIn("-alpha = 1", diff)
            self.assertIn("+gamma = 30", diff)
            # dry_run must not modify file
            self.assertEqual(p.read_text(encoding="utf-8"), "alpha = 1\nbeta = 2\ngamma = 3\n")

            surgical_edit.apply_edits(
                p,
                [
                    {"old_text": "alpha = 1", "new_text": "alpha = 10"},
                    {"old_text": "gamma = 3", "new_text": "gamma = 30"},
                ],
                dry_run=False,
            )
            self.assertEqual(p.read_text(encoding="utf-8"), "alpha = 10\nbeta = 2\ngamma = 30\n")

    def test_rejects_ambiguous_and_overlapping_edits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "dup.txt"
            p.write_text("foo bar foo\n", encoding="utf-8")

            with self.assertRaises(surgical_edit.SurgicalEditError):
                surgical_edit.apply_edits(p, [{"old_text": "foo", "new_text": "baz"}])

            with self.assertRaises(surgical_edit.SurgicalEditError):
                surgical_edit.apply_edits(
                    p,
                    [
                        {"old_text": "foo bar", "new_text": "X"},
                        {"old_text": "bar foo", "new_text": "Y"},
                    ],
                )
            # File must remain untouched
            self.assertEqual(p.read_text(encoding="utf-8"), "foo bar foo\n")


class TestDagChecklist(unittest.TestCase):
    def test_dag_flow_and_cycle_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "CHECKLIST.json"
            dag_checklist.init_checklist(path, "Ship v1")
            dag_checklist.add_task(path, "design", "Design spec")
            dag_checklist.add_task(path, "code", "Write code", depends_on=["design"])
            dag_checklist.add_task(path, "ship", "Ship release", depends_on=["code"])

            data = dag_checklist.load_checklist(path)
            self.assertEqual([t["id"] for t in dag_checklist.ready_tasks(data)], ["design"])

            # Cannot start 'code' before 'design' is done
            with self.assertRaises(dag_checklist.DagError):
                dag_checklist.update_status(path, "code", "ongoing")

            dag_checklist.update_status(path, "design", "done")
            data = dag_checklist.load_checklist(path)
            self.assertEqual([t["id"] for t in dag_checklist.ready_tasks(data)], ["code"])

            # Cycle detection
            bad_items = [
                {"id": "a", "title": "A", "status": "planned", "depends_on": ["b"]},
                {"id": "b", "title": "B", "status": "planned", "depends_on": ["a"]},
            ]
            with self.assertRaises(dag_checklist.DagError):
                dag_checklist.validate_dag(bad_items)


class TestCriticLoop(unittest.TestCase):
    def test_detects_secret_and_syntax_error_and_parses_verdict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_tok = "ghp_" + "1234567890" * 3
            (root / "bad.py").write_text(
                f"TOKEN = '{fake_tok}'\ndef broken(:\n    pass\n",
                encoding="utf-8",
            )
            packet = critic_loop.build_critic_packet(root)
            self.assertFalse(packet["summary"]["gate_passed"])
            kinds = {f["kind"] for f in packet["findings"]}
            self.assertIn("secret:github_token", kinds)
            self.assertIn("syntax_error", kinds)

        self.assertEqual(critic_loop.parse_verdict("Looks solid.\nVERDICT: APPROVE"), "APPROVE")
        self.assertEqual(critic_loop.parse_verdict("Fix bounds.\nVERDICT: REQUEST_CHANGES"), "REQUEST_CHANGES")
        self.assertEqual(critic_loop.parse_verdict("No verdict here"), "UNKNOWN")


class TestToolRegistry(unittest.TestCase):
    def test_register_and_export_skill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reg = Path(tmp) / "tools.json"
            entry = tool_registry.register_tool(
                reg,
                "surgical_edit",
                "python3 -m pi_harness edit",
                "Atomic substring patching",
            )
            self.assertEqual(entry["name"], "surgical_edit")
            md = tool_registry.export_skill_markdown(reg)
            self.assertIn("surgical_edit", md)
            self.assertIn("python3 -m pi_harness edit", md)

            with self.assertRaises(tool_registry.RegistryError):
                tool_registry.register_tool(reg, "BAD SLUG!", "echo hi", "invalid")


class TestMidworkPulse(unittest.TestCase):
    def test_pulse_interval_logic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "pulse.json"
            due, _ = midwork_pulse.should_check(state_path, interval_s=180, now=1000.0)
            self.assertTrue(due)

            midwork_pulse.record_check(state_path, inbox_seq=42, post_ids=["post-1"], interval_s=180, now=1000.0)
            due_soon, elapsed = midwork_pulse.should_check(state_path, now=1050.0)
            self.assertFalse(due_soon)
            self.assertAlmostEqual(elapsed, 50.0)

            due_later, _ = midwork_pulse.should_check(state_path, now=1200.0)
            self.assertTrue(due_later)


class TestCli(unittest.TestCase):
    def test_help_exits_zero(self) -> None:
        self.assertEqual(cli_main(["--help"]), 0)


if __name__ == "__main__":
    unittest.main()
