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


if __name__ == "__main__":
    unittest.main()
