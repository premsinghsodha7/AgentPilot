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

    def test_keypress_target_must_be_a_captured_text_control(self):
        controls = [{"id": 1, "kind": "number", "x": 30, "y": 40}, {"id": 2, "kind": "button", "x": 50, "y": 60}]
        self.assertEqual(resolve_target({"action": "press", "target": "1", "key": "ArrowUp"}, controls)["x"], 30)
        for target in [2, 9, True, "field"]:
            with self.assertRaises(ValueError):
                resolve_target({"action": "press", "target": target, "key": "ArrowUp"}, controls)


if __name__ == "__main__":
    unittest.main()
