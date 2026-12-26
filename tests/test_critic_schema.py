import json
import unittest
from pathlib import Path

from pi_harness.critic_loop import build_critic_packet


class TestCriticPacketSchema(unittest.TestCase):
    def test_packet_matches_schema_contract(self):
        schema_path = Path(__file__).resolve().parent.parent / "schemas" / "critic_packet.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        packet = build_critic_packet(Path(__file__).resolve().parent.parent)

        self.assertEqual(set(packet.keys()), set(schema["required"]))
        self.assertIsInstance(packet["root"], str)
        self.assertIsInstance(packet["critic_prompt"], str)

        summary = packet["summary"]
        self.assertEqual(set(summary.keys()), set(schema["properties"]["summary"]["required"]))
        self.assertIsInstance(summary["critical"], int)
        self.assertIsInstance(summary["warning"], int)
        self.assertIsInstance(summary["gate_passed"], bool)

        for finding in packet["findings"]:
            self.assertIn(finding["severity"], ("critical", "warning"))
            self.assertGreaterEqual(finding["line"], 1)


if __name__ == "__main__":
    unittest.main()
