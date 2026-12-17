import unittest

from agentpilot.controls import resolve_target


class ControlTargetTests(unittest.TestCase):
    def test_resolves_only_a_captured_control(self):
        controls = [{"id": 4, "x": 163, "y": 195}]
        resolved = resolve_target({"action": "click", "target": 4, "x": 1, "y": 1}, controls)
        self.assertEqual((resolved["x"], resolved["y"]), (163, 195))
        for proposal in [{"action": "click", "target": 5}, {"action": "click", "target": True}, {"action": "navigate", "target": 4}]:
            with self.assertRaises(ValueError):
                resolve_target(proposal, controls)

    def test_type_requires_text_entry_control(self):
        controls = [{"id": 1, "kind": "a", "x": 10, "y": 20}, {"id": 2, "kind": "number", "x": 30, "y": 40}]
        with self.assertRaises(ValueError):
            resolve_target({"action": "type", "target": 1, "text": "42"}, controls)
        self.assertEqual(resolve_target({"action": "type", "target": 2, "text": "42"}, controls)["x"], 30)


if __name__ == "__main__":
    unittest.main()
