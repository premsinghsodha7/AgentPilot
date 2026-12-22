"""Small synthetic, user-initiated local-model comparison."""
import json
import secrets
import threading
import time
import urllib.request

from .model import require_downloaded_model
from .memory_sample import RssSampler
from .agent_benchmark import TASKS, run_agent_task

CASES = [('Arithmetic', 'Reply with only the number: 2 + 3 = ?', '5'),
         ('Exact text', 'Reply with only this word in uppercase: ready', 'READY'),
         ('Sequence', 'A task must open a page, read its title, and then stop. Reply with only these three uppercase words in order, separated by commas and no spaces: OPEN,READ,STOP', 'OPEN,READ,STOP')]


def _request(path, payload=None, timeout=180):
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request('http://127.0.0.1:11434' + path, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(1_000_001)
    if len(raw) > 1_000_000: raise ValueError('Ollama response too large.')
    return json.loads(raw)


def _canonical(name):
    return name if ':' in name.rsplit('/', 1)[-1] else name + ':latest'


class ModelComparison:
    def __init__(self):
        self.lock = threading.Lock(); self.generation = 0; self.cancelled = False
        self.review_event = threading.Event(); self.review_request = None; self.review_choice = None
        self.status, self.message, self.results = 'idle', 'Choose two installed models.', []
        self.completed = 0
        self.total = 2 * len(CASES); self.mode = 'text'

    def snapshot(self):
        with self.lock: return {'status': self.status, 'message': self.message, 'results': list(self.results), 'completed': self.completed, 'total': self.total, 'mode': self.mode, 'review': self.review_request}

    def _review(self, generation, evidence):
        with self.lock:
            if self.cancelled or self.generation != generation: return None
            self.review_event.clear(); self.review_choice = None
            self.review_request = {'id': secrets.token_urlsafe(18), **evidence}
            self.status = 'review'; self.message = 'Review the conflicting practice decision.'
        self.review_event.wait(timeout=300)
        with self.lock:
            choice = self.review_choice if not self.cancelled and self.generation == generation else None
            self.review_request = None; self.review_choice = None
            if choice is not None: self.status = 'running'; self.message = 'Resuming the practice task.'
            return choice

    def resolve_review(self, review_id, choice):
        with self.lock:
            if self.status != 'review' or not self.review_request or review_id != self.review_request['id'] or choice not in ('keep', 'change'):
                raise ValueError('Review expired or choice is invalid.')
            self.review_choice = choice; self.status = 'running'; self.review_event.set()

    def start(self, models, consent, mode='text'):
        if consent is not True: raise ValueError('Confirm the local comparison first.')
        if mode not in ('text', 'agent'): raise ValueError('Choose a supported comparison mode.')
        if not isinstance(models, list) or len(models) != 2 or any(not isinstance(x, str) or not 1 <= len(x.strip()) <= 100 for x in models):
            raise ValueError('Choose two installed models.')
        models = [x.strip() for x in models]
        if _canonical(models[0]) == _canonical(models[1]): raise ValueError('Choose two different models.')
        with self.lock:
            if self.status in ('running', 'review', 'cancelling'): raise ValueError('A comparison is already running.')
            self.generation += 1; generation = self.generation; self.cancelled = False
            self.completed = 0
            self.mode = mode; self.total = 2 * (len(TASKS) if mode == 'agent' else len(CASES))
            self.status, self.message, self.results = 'running', 'Running synthetic prompts locally.', []
        threading.Thread(target=self._run, args=(generation, models), daemon=True).start()

    def _run(self, generation, models):
        sampler = None
        try:
            for model in models:
                require_downloaded_model(model)
                sampler = RssSampler(); sampler.start()
                cases = []
                for name, prompt, expected in ([] if self.mode == 'agent' else CASES):
                    with self.lock:
                        if self.cancelled or self.generation != generation: break
                        self.message = f'Running {name} on {model} ({self.completed + 1} of {2 * len(CASES)}).'
                    start = time.perf_counter()
                    data = _request('/api/chat', {'model': model, 'stream': False, 'think': False, 'options': {'temperature': 0, 'num_predict': 32}, 'messages': [{'role': 'user', 'content': prompt}]})
                    elapsed = time.perf_counter() - start
                    answer = data.get('message', {}).get('content', '')
                    if not isinstance(answer, str): raise ValueError('Invalid model answer.')
                    cases.append({'name': name, 'answer': answer[:120], 'passed': answer.strip() == expected, 'seconds': round(elapsed, 3)})
                    with self.lock:
                        if self.cancelled or self.generation != generation: break
                        self.completed += 1
                if self.mode == 'agent':
                    for task_id, spec in TASKS.items():
                        with self.lock:
                            if self.cancelled or self.generation != generation: break
                            self.message = f"Running {spec['name']} with {model} ({self.completed + 1} of {self.total})."
                        try:
                            task = run_agent_task(model, cancelled=lambda: self.cancelled or self.generation != generation, task_id=task_id, review=lambda evidence: self._review(generation, evidence))
                        except Exception:
                            task = {'name': spec['name'], 'passed': None, 'steps': 0, 'seconds': None, 'error': 'Unavailable: model or isolated browser failed; check vision support and Chromium.'}
                        explanation = task['error'] or f"{task['steps']} executed steps"
                        if task.get('decision_rechecks'): explanation += f" · {task['decision_rechecks']} decision recheck(s)"
                        if task.get('review_request'):
                            explanation += f" · Review reversal: {task['review_request']['previous']} → {task['review_request']['proposed']}"
                        if task.get('trace'): explanation += ' · ' + ' → '.join(task['trace'])
                        if task.get('final'): explanation += ' · Final state: ' + task['final']
                        cases.append({'name': task['name'], 'answer': explanation, 'passed': task['passed'], 'seconds': task['seconds'], 'human_assisted': bool(task.get('human_assisted')), 'review_requested': bool(task.get('review_request'))})
                        with self.lock:
                            if not self.cancelled and self.generation == generation: self.completed += 1
                sampler.stop(); peak, samples = sampler.peak, sampler.samples; sampler = None
                with self.lock:
                    if self.cancelled or self.generation != generation: break
                try:
                    loaded = _request('/api/ps', timeout=3).get('models', [])
                    info = next((item for item in loaded if _canonical(item.get('name', '')) == _canonical(model)), {})
                    allocation = info.get('size') if type(info.get('size')) is int else None
                except Exception: allocation = None
                with self.lock:
                    if self.cancelled or self.generation != generation: break
                    self.results.append({'model': model, 'cases': cases, 'ollama_loaded_bytes': allocation, 'peak_ram_bytes': None,
                                         'sampled_ollama_rss_bytes': peak, 'rss_samples': samples})
            with self.lock:
                if self.generation == generation:
                    self.status = 'idle' if self.cancelled else 'finished'
                    self.message = 'Comparison stopped; a request already in progress may have finished.' if self.cancelled else 'Synthetic comparison finished. These results do not establish general task reliability.'
        except Exception:
            with self.lock:
                if self.generation == generation:
                    self.status = 'idle' if self.cancelled else 'error'
                    self.message = 'Comparison stopped.' if self.cancelled else 'Comparison failed. Check Ollama and the selected downloaded models.'
        finally:
            if sampler is not None: sampler.stop()

    def cancel(self):
        with self.lock:
            if self.status in ('running', 'review'):
                self.cancelled = True; self.status = 'cancelling'; self.message = 'Waiting for the current local model request to finish.'
                self.review_event.set()
