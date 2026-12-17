import unittest
from agentpilot.policy import allowed_url, validate_action


class PolicyTests(unittest.TestCase):
    def test_targeted_keypress_preserves_validated_coordinates(self):
        action = validate_action({"action": "press", "key": "ArrowUp", "x": 40, "y": 50}, set(), 1280, 800)
        self.assertEqual((action["x"], action["y"]), (40, 50))
        with self.assertRaises(ValueError):
            validate_action({"action": "press", "key": "ArrowUp", "x": 40}, set(), 1280, 800)

    def test_navigation_requires_exact_host_and_https(self):
        hosts = {"example.com"}
        for url in ["http://example.com", "https://example.com.evil.test", "https://example.com@evil.test", "https://127.0.0.1", "https://example.com:8443"]:
            self.assertFalse(allowed_url(url, hosts), url)
        self.assertTrue(allowed_url("https://example.com/path", hosts))

    def test_action_validation_rejects_unknown_and_invalid_coordinates(self):
        for action in [{"action": "shell"}, {"action": "click", "x": -1, "y": 4}, {"action": "click", "x": True, "y": 4}, {"action": "press", "key": "Meta+Enter"}]:
            with self.assertRaises(ValueError):
                validate_action(action, {"example.com"}, 1280, 800)

    def test_navigate_and_type_are_bounded(self):
        with self.assertRaises(ValueError):
            validate_action({"action": "navigate", "url": "https://bad.test"}, {"example.com"}, 1280, 800)
        with self.assertRaises(ValueError):
            validate_action({"action": "type", "x": 1, "y": 1, "text": "x" * 2001}, {"example.com"}, 1280, 800)
        with self.assertRaises(ValueError):
            validate_action({"action": "type", "x": 1, "y": 1, "text": ""}, {"example.com"}, 1280, 800)
        self.assertEqual(validate_action({"action": "click", "x": 1, "y": 2}, set(), 1280, 800)["x"], 1)

    def test_scroll_without_position_uses_viewport_center(self):
        action = validate_action({"action": "scroll", "delta": 400}, set(), 1280, 800)
        self.assertEqual((action["x"], action["y"]), (640, 400))


if __name__ == "__main__":
    unittest.main()
