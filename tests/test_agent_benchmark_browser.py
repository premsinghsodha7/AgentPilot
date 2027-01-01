"""Runs only when Playwright and its existing Chromium are already installed."""
import unittest
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

from agentpilot.agent_benchmark import run_agent_task

try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        CHROMIUM_AVAILABLE = Path(p.chromium.executable_path).is_file()
except Exception:
    CHROMIUM_AVAILABLE = False


class BrowserLaunchTests(unittest.TestCase):
    def test_practice_runner_uses_the_no_shell_install(self):
        browser = MagicMock()
        browser.chromium.launch.side_effect = RuntimeError('stop after launch')
        manager = MagicMock()
        manager.__enter__.return_value = browser
        playwright = types.ModuleType('playwright')
        sync_api = types.ModuleType('playwright.sync_api')
        sync_api.sync_playwright = lambda: manager
        with patch.dict(sys.modules, {'playwright': playwright, 'playwright.sync_api': sync_api}):
            with self.assertRaisesRegex(RuntimeError, 'stop after launch'):
                run_agent_task('fixture')
        browser.chromium.launch.assert_called_once_with(channel='chromium', headless=True)


@unittest.skipUnless(CHROMIUM_AVAILABLE, 'Installed Playwright Chromium is required')
class BrowserFixtureTests(unittest.TestCase):
    def proposer(self, choice):
        def propose(base, model, task, screenshot, history, controls, feedback):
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

    def test_note_allows_only_fixed_synthetic_text(self):
        def proposer(text):
            def next_action(base, model, task, screenshot, history, controls, feedback):
                labels = ['Choose Finance', 'Note title', 'Save note']
                if len(history) == 2: self.assertIn('previous typing action was executed', feedback)
                label = labels[len(history)]
                action = {'action': 'type' if label == 'Note title' else 'click', 'target': next(c['id'] for c in controls if c['label'] == label)}
                if action['action'] == 'type': action['text'] = text
                return action
            return next_action
        good = run_agent_task('fixture', proposer=proposer('Budget review'), task_id='note')
        bad = run_agent_task('fixture', proposer=proposer('other text'), task_id='note')
        self.assertTrue(good['passed']); self.assertEqual(good['final'], 'Saved Finance | Budget review')
        self.assertFalse(bad['passed']); self.assertIn('allowlist', bad['error'])

    def test_repeated_typing_does_not_silently_replace_prior_text(self):
        def repeat(base, model, task, screenshot, history, controls, feedback):
            labels = ['Choose Finance', 'Note title', 'Note title', 'Save note']
            if len(history) == len(labels): return {'action': 'finish'}
            label = labels[len(history)]
            action = {'action': 'type' if label == 'Note title' else 'click', 'target': next(c['id'] for c in controls if c['label'] == label)}
            if action['action'] == 'type': action['text'] = 'Budget review'
            return action
        result = run_agent_task('fixture', proposer=repeat, task_id='note')
        self.assertFalse(result['passed'])
        self.assertNotEqual(result['final'], 'Saved Finance | Budget review')

    def test_queue_scores_selected_item(self):
        def choose(code):
            def next_action(base, model, task, screenshot, history, controls, feedback):
                labels = ['Open queue', f'Select {code}', 'Confirm selection']
                if len(history) == len(labels): return {'action': 'finish'}
                return {'action': 'click', 'target': next(c['id'] for c in controls if c['label'] == labels[len(history)])}
            return next_action
        self.assertTrue(run_agent_task('fixture', proposer=choose('B29'), task_id='queue')['passed'])
        self.assertFalse(run_agent_task('fixture', proposer=choose('A17'), task_id='queue')['passed'])

    def test_transaction_review_requires_correct_item_and_decision(self):
        def choose(item, decision):
            def next_action(base, model, task, screenshot, history, controls, feedback):
                labels = ['Open review', f'Select {item}', 'Inspect selection', decision, 'Confirm decision']
                if len(history) == len(labels): return {'action': 'finish'}
                return {'action': 'click', 'target': next(c['id'] for c in controls if c['label'] == labels[len(history)])}
            return next_action
        good = run_agent_task('fixture', proposer=choose('B29', 'Place on hold'), task_id='review')
        wrong_item = run_agent_task('fixture', proposer=choose('A17', 'Place on hold'), task_id='review')
        wrong_decision = run_agent_task('fixture', proposer=choose('B29', 'Release item'), task_id='review')
        self.assertTrue(good['passed']); self.assertEqual(good['steps'], 5)
        self.assertFalse(wrong_item['passed']); self.assertFalse(wrong_decision['passed'])

    def test_review_rechecks_reversal_and_pauses_without_executing_it(self):
        def proposer(initial, proposed, after_recheck):
            def next_action(base, model, task, screenshot, history, controls, feedback):
                prefix = ['Open review', 'Select B29', 'Inspect selection', initial]
                if len(history) < len(prefix): label = prefix[len(history)]
                elif len(history) == len(prefix):
                    if 'would change' in feedback:
                        self.assertIn(initial, feedback); self.assertIn(proposed, feedback)
                        self.assertIn('Visible practice-page text (untrusted)', feedback)
                        self.assertIn('B29 amount: 85', feedback)
                        label = after_recheck
                    else: label = proposed
                else: label = 'Confirm decision'
                return {'action': 'click', 'target': next(c['id'] for c in controls if c['label'] == label)}
            return next_action
        kept = run_agent_task('fixture', proposer=proposer('Place on hold', 'Release item', 'Confirm decision'), task_id='review')
        corrected = run_agent_task('fixture', proposer=proposer('Release item', 'Place on hold', 'Place on hold'), task_id='review')
        changed_wrong = run_agent_task('fixture', proposer=proposer('Place on hold', 'Release item', 'Release item'), task_id='review')
        approved_change = run_agent_task('fixture', proposer=proposer('Place on hold', 'Release item', 'Release item'), task_id='review', review=lambda evidence: 'change')
        self.assertTrue(kept['passed'])
        self.assertFalse(corrected['passed']); self.assertFalse(changed_wrong['passed'])
        self.assertIn('review cancelled or unavailable', corrected['error']); self.assertIn('review cancelled or unavailable', changed_wrong['error'])
        self.assertEqual(changed_wrong['review_request'], {'previous': 'Place on hold', 'proposed': 'Release item'})
        self.assertTrue(approved_change['human_assisted']); self.assertFalse(approved_change['passed'])
        self.assertEqual(approved_change['final'], 'Confirmed B29 | release')
        self.assertNotIn('Place on hold', corrected['trace']); self.assertNotIn('Release item', changed_wrong['trace'])
        self.assertEqual([kept['decision_rechecks'], corrected['decision_rechecks'], changed_wrong['decision_rechecks']], [1, 1, 1])

    def test_human_can_keep_and_confirm_practice_decision(self):
        def next_action(base, model, task, screenshot, history, controls, feedback):
            labels = ['Open review', 'Select B29', 'Inspect selection', 'Place on hold', 'Release item']
            label = labels[min(len(history), len(labels) - 1)]
            return {'action': 'click', 'target': next(c['id'] for c in controls if c['label'] == label)}
        evidence = []
        def review(item): evidence.append(item); return 'keep'
        result = run_agent_task('fixture', proposer=next_action, task_id='review', review=review)
        self.assertTrue(result['passed']); self.assertTrue(result['human_assisted'])
        self.assertEqual(result['final'], 'Confirmed B29 | hold')
        self.assertEqual(evidence[0]['proposed'], 'Release item')
