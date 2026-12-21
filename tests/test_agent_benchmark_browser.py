"""Runs only when Playwright and its existing Chromium are already installed."""
import unittest
from pathlib import Path

from agentpilot.agent_benchmark import run_agent_task

try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        CHROMIUM_AVAILABLE = Path(p.chromium.executable_path).is_file()
except Exception:
    CHROMIUM_AVAILABLE = False


@unittest.skipUnless(CHROMIUM_AVAILABLE, 'Installed Playwright Chromium is required')
class BrowserFixtureTests(unittest.TestCase):
    def proposer(self, choice):
        def propose(base, model, task, screenshot, history, controls):
            labels = ['Review invoice', f'Choose {choice}', 'Confirm invoice']
            if len(history) >= len(labels): return {'action': 'finish'}
            return {'action': 'click', 'target': next(c['id'] for c in controls if c['label'] == labels[len(history)])}
        return propose

    def test_correct_and_incorrect_invoice(self):
        good = run_agent_task('fixture', proposer=self.proposer('4821'), task_id='invoice')
        bad = run_agent_task('fixture', proposer=self.proposer('8392'), task_id='invoice')
        self.assertTrue(good['passed']); self.assertEqual(good['final'], 'Confirmed 4821')
        self.assertFalse(bad['passed']); self.assertEqual(bad['final'], 'Confirmed 8392')
        self.assertEqual(good['trace'], ['Review invoice', 'Choose 4821', 'Confirm invoice'])

    def test_navigation_is_rejected(self):
        result = run_agent_task('fixture', proposer=lambda *args, **kwargs: {'action': 'navigate', 'url': 'https://example.com'})
        self.assertFalse(result['passed']); self.assertEqual(result['steps'], 0)
        self.assertIn('allowlist', result['error'])
