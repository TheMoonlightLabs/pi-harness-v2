"""Comprehensive unittest suite for all 5 pillars of pi_harness."""

from __future__ import annotations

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
            diff = surgical_edit.apply_edits(p, [{"old_text": "alpha = 1", "new_text": "alpha = 10"}, {"old_text": "gamma = 3", "new_text": "gamma = 30"}], dry_run=True)
            self.assertIn("-alpha = 1", diff)
            self.assertEqual(p.read_text(encoding="utf-8"), "alpha = 1\nbeta = 2\ngamma = 3\n")
            surgical_edit.apply_edits(p, [{"old_text": "alpha = 1", "new_text": "alpha = 10"}, {"old_text": "gamma = 3", "new_text": "gamma = 30"}], dry_run=False)
            self.assertEqual(p.read_text(encoding="utf-8"), "alpha = 10\nbeta = 2\ngamma = 30\n")

    def test_rejects_ambiguous_and_overlapping_edits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "dup.txt"
            p.write_text("foo bar foo\n", encoding="utf-8")
            with self.assertRaises(surgical_edit.SurgicalEditError):
                surgical_edit.apply_edits(p, [{"old_text": "foo", "new_text": "baz"}])
            with self.assertRaises(surgical_edit.SurgicalEditError):
                surgical_edit.apply_edits(p, [{"old_text": "foo bar", "new_text": "X"}, {"old_text": "bar foo", "new_text": "Y"}])


class TestDagChecklist(unittest.TestCase):
    def test_dag_flow_and_cycle_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "CHECKLIST.json"
            dag_checklist.init_checklist(path, "Ship v1")
            dag_checklist.add_task(path, "design", "Design spec")
            dag_checklist.add_task(path, "code", "Write code", depends_on=["design"])
            self.assertEqual([t["id"] for t in dag_checklist.ready_tasks(dag_checklist.load_checklist(path))], ["design"])
            with self.assertRaises(dag_checklist.DagError):
                dag_checklist.update_status(path, "code", "ongoing")
            dag_checklist.update_status(path, "design", "done")
            self.assertEqual([t["id"] for t in dag_checklist.ready_tasks(dag_checklist.load_checklist(path))], ["code"])
            with self.assertRaises(dag_checklist.DagError):
                dag_checklist.validate_dag([{"id": "a", "title": "A", "status": "planned", "depends_on": ["b"]}, {"id": "b", "title": "B", "status": "planned", "depends_on": ["a"]}])


class TestCriticLoop(unittest.TestCase):
    def test_detects_secret_and_syntax_error_and_parses_verdict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_tok = "ghp_" + "1234567890" * 3
            (root / "bad.py").write_text(f"TOKEN = '{fake_tok}'\ndef broken(:\n    pass\n", encoding="utf-8")
            packet = critic_loop.build_critic_packet(root)
            self.assertFalse(packet["summary"]["gate_passed"])
            kinds = {f["kind"] for f in packet["findings"]}
            self.assertIn("secret:github_token", kinds)
            self.assertIn("syntax_error", kinds)
        self.assertEqual(critic_loop.parse_verdict("VERDICT: APPROVE"), "APPROVE")


class TestToolRegistry(unittest.TestCase):
    def test_register_and_export_skill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reg = Path(tmp) / "tools.json"
            entry = tool_registry.register_tool(reg, "surgical_edit", "python3 -m pi_harness edit", "Atomic substring patching")
            self.assertEqual(entry["name"], "surgical_edit")
            self.assertIn("surgical_edit", tool_registry.export_skill_markdown(reg))


class TestMidworkPulse(unittest.TestCase):
    def test_pulse_interval_logic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "pulse.json"
            self.assertTrue(midwork_pulse.should_check(state_path, interval_s=180, now=1000.0)[0])
            midwork_pulse.record_check(state_path, inbox_seq=42, post_ids=["post-1"], interval_s=180, now=1000.0)
            self.assertFalse(midwork_pulse.should_check(state_path, now=1050.0)[0])
            self.assertTrue(midwork_pulse.should_check(state_path, now=1200.0)[0])


class TestCli(unittest.TestCase):
    def test_help_exits_zero(self) -> None:
        self.assertEqual(cli_main(["--help"]), 0)


if __name__ == "__main__":
    unittest.main()
