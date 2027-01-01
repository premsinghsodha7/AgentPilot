import threading
import time
import unittest
from unittest.mock import patch

from agentpilot.benchmark import ModelComparison
from agentpilot.agent_benchmark import TASKS


class ComparisonTests(unittest.TestCase):
    def wait_for(self, condition):
        deadline = time.monotonic() + 3
        while not condition() and time.monotonic() < deadline: time.sleep(.01)
        self.assertTrue(condition())

    def test_review_requires_current_id_and_can_be_cancelled(self):
        comparison = ModelComparison(); outcome = []
        thread = threading.Thread(target=lambda: outcome.append(comparison._review(0, {'previous': 'hold', 'proposed': 'release'})))
        thread.start(); self.wait_for(lambda: comparison.snapshot()['status'] == 'review')
        review_id = comparison.snapshot()['review']['id']
        with self.assertRaises(ValueError): comparison.resolve_review('stale', 'keep')
        with self.assertRaises(ValueError): comparison.resolve_review(review_id, 'unknown')
        comparison.resolve_review(review_id, 'keep'); thread.join(2)
        self.assertEqual(outcome, ['keep'])
        with self.assertRaises(ValueError): comparison.resolve_review(review_id, 'keep')
        thread = threading.Thread(target=lambda: outcome.append(comparison._review(0, {'previous': 'hold', 'proposed': 'release'})))
        thread.start(); self.wait_for(lambda: comparison.snapshot()['status'] == 'review')
        comparison.cancel(); thread.join(2); self.assertEqual(outcome[-1], None)

    def test_consent_validation_and_synthetic_results(self):
        comparison = ModelComparison()
        for models, consent in [(['a', 'b'], False), (['a', 'a:latest'], True), (['a'], True), (['a', ''], True)]:
            with self.assertRaises(ValueError): comparison.start(models, consent)
        calls = []
        def request(path, payload=None, timeout=180):
            if path == '/api/ps': return {'models': [{'name': 'a:latest', 'size': 100}, {'name': 'b:latest', 'size': 200}]}
            calls.append(payload)
            prompt = payload['messages'][0]['content']
            return {'message': {'content': '5' if '2 + 3' in prompt else 'OPEN,READ,STOP' if 'A task must' in prompt else 'READY'}}
        with patch('agentpilot.benchmark.require_downloaded_model') as require, patch('agentpilot.benchmark._request', side_effect=request):
            comparison.start(['a', 'b'], True)
            self.wait_for(lambda: comparison.snapshot()['status'] == 'finished')
        result = comparison.snapshot()['results']
        self.assertEqual(len(calls), 6); self.assertEqual(require.call_count, 2)
        self.assertTrue(all(case['passed'] for model in result for case in model['cases']))
        self.assertEqual(result[0]['ollama_loaded_bytes'], 100)
        self.assertIsNone(result[0]['peak_ram_bytes'])
        self.assertEqual(comparison.snapshot()['completed'], 6)
        self.assertEqual(comparison.snapshot()['total'], 6)

    def test_progress_updates_between_requests(self):
        comparison = ModelComparison(); started, release = threading.Event(), threading.Event(); calls = []
        def request(path, payload=None, timeout=180):
            if path == '/api/ps': return {'models': []}
            calls.append(path)
            if len(calls) == 2: started.set(); release.wait(2)
            return {'message': {'content': '5'}}
        with patch('agentpilot.benchmark.require_downloaded_model'), patch('agentpilot.benchmark._request', side_effect=request):
            comparison.start(['a', 'b'], True); self.assertTrue(started.wait(1))
            state = comparison.snapshot()
            self.assertEqual(state['completed'], 1)
            self.assertIn('Exact text', state['message'])
            release.set(); self.wait_for(lambda: comparison.snapshot()['status'] == 'finished')

    def test_cancel_waits_for_inflight_and_stops_next_request(self):
        comparison = ModelComparison(); started, release = threading.Event(), threading.Event(); calls = []
        def request(path, payload=None, timeout=180):
            calls.append(path); started.set(); release.wait(2); return {'message': {'content': '5'}}
        with patch('agentpilot.benchmark.require_downloaded_model'), patch('agentpilot.benchmark._request', side_effect=request):
            comparison.start(['a', 'b'], True); self.assertTrue(started.wait(1)); comparison.cancel()
            self.assertEqual(comparison.snapshot()['status'], 'cancelling')
            with self.assertRaises(ValueError): comparison.start(['a', 'b'], True)
            release.set(); self.wait_for(lambda: comparison.snapshot()['status'] == 'idle')
        self.assertEqual(calls, ['/api/chat']); self.assertEqual(comparison.snapshot()['results'], [])

    def test_exact_match_rejects_changed_case_and_punctuation(self):
        comparison = ModelComparison()
        def request(path, payload=None, timeout=180):
            if path == '/api/ps': return {'models': []}
            prompt = payload['messages'][0]['content']
            return {'message': {'content': '5.' if '2 + 3' in prompt else 'ready'}}
        with patch('agentpilot.benchmark.require_downloaded_model'), patch('agentpilot.benchmark._request', side_effect=request):
            comparison.start(['a', 'b'], True)
            self.wait_for(lambda: comparison.snapshot()['status'] == 'finished')
        self.assertTrue(all(not case['passed'] for model in comparison.snapshot()['results'] for case in model['cases']))

    def test_agent_mode_compares_fixture_outcomes(self):
        comparison = ModelComparison()
        def task(model, cancelled, task_id, review):
            return {'name': 'Practice', 'passed': model == 'a', 'steps': 2, 'seconds': 1, 'error': None,
                    'decision_rechecks': 1 if task_id == 'review' else 0,
                    'review_request': {'previous': 'Place on hold', 'proposed': 'Release item'} if task_id == 'review' else None}
        with patch('agentpilot.benchmark.require_downloaded_model'), patch('agentpilot.benchmark.run_agent_task', side_effect=task), patch('agentpilot.benchmark._request', return_value={'models': []}):
            comparison.start(['a', 'b'], True, 'agent')
            self.wait_for(lambda: comparison.snapshot()['status'] == 'finished')
        state = comparison.snapshot()
        self.assertEqual((state['mode'], state['completed'], state['total']), ('agent', 2 * len(TASKS), 2 * len(TASKS)))
        self.assertEqual([row['cases'][0]['passed'] for row in state['results']], [True, False])
        self.assertIn('1 decision recheck(s)', state['results'][0]['cases'][-1]['answer'])
        self.assertIn('Review reversal: Place on hold → Release item', state['results'][0]['cases'][-1]['answer'])
        with self.assertRaises(ValueError): comparison.start(['a', 'b'], True, 'invalid')

    def test_agent_runtime_errors_are_unavailable_not_failures(self):
        comparison = ModelComparison()
        with patch('agentpilot.benchmark.require_downloaded_model'), patch('agentpilot.benchmark.run_agent_task', side_effect=RuntimeError()), patch('agentpilot.benchmark._request', return_value={'models': []}):
            comparison.start(['a', 'b'], True, 'agent')
            self.wait_for(lambda: comparison.snapshot()['status'] == 'finished')
        self.assertTrue(all(row['cases'][0]['passed'] is None for row in comparison.snapshot()['results']))
