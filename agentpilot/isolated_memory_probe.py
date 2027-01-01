"""Opt-in experimental sampled memory probe; not a model RAM requirement."""
import json
import sys
import threading
import time
import urllib.request

from .isolated_ollama import IsolatedOllama
from .macos_footprint import FootprintObserver


def run_probe(model, consent):
    """Run three synthetic local prompts in a disposable single-model Ollama instance.

    Sampled footprints include runtime overhead and can miss short-lived processes,
    shared pages and GPU memory. No data from the user's sessions is used.
    """
    if consent is not True:
        raise ValueError('Explicit consent is required to run the isolated model probe.')
    if sys.platform != 'darwin':
        raise ValueError('This experimental footprint probe currently requires macOS.')
    with IsolatedOllama(model) as isolated:
        observer = FootprintObserver(isolated.process.pid)
        observer.start()
        try:
            if not observer.wait_for_sample():
                raise RuntimeError('Could not establish a process-tree sample before inference.')
            payload = {'model': model, 'stream': False, 'think': False,
                       'options': {'num_predict': 96, 'temperature': 0},
                       'messages': [{'role': 'user', 'content': 'Reply with the word READY repeated 32 times, separated by spaces. Nothing else.'}]}
            request = urllib.request.Request(isolated.url + '/api/chat', data=json.dumps(payload).encode(),
                                             headers={'Content-Type': 'application/json'})
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            windows, replies = [], []
            for _ in range(3):
                started = time.monotonic()
                with opener.open(request, timeout=120) as response:
                    raw = response.read(1_000_001)
                finished = time.monotonic()
                windows.append((started, finished))
                if len(raw) > 1_000_000: raise ValueError('Model response exceeds the local probe limit.')
                data = json.loads(raw)
                if not isinstance(data, dict) or data.get('done') is not True or data.get('model') != model:
                    raise ValueError('The isolated model did not return a complete matching response.')
                content = data.get('message', {}).get('content')
                if not isinstance(content, str) or not content.strip():
                    raise ValueError('The isolated model returned no text.')
                replies.append(content)
            elapsed = sum(end - start for start, end in windows)
        finally:
            observed = observer.stop()
        summaries = [observer.summarize_window(start, end) for start, end in windows]
        complete = all(summary is not None for summary in summaries)
        observed['inference_samples'] = sum(s['samples'] for s in summaries) if complete else None
        observed['inference_runs_without_samples'] = sum(s['samples'] == 0 for s in summaries) if complete else None
        maxima = [s['sampled_tree_footprint_bytes'] for s in summaries if s is not None and s['sampled_tree_footprint_bytes'] is not None]
        observed['inference_sampled_tree_footprint_bytes'] = max(maxima, default=None) if complete and not observed['error'] else None
        if complete and observed['inference_runs_without_samples'] and observed['error'] is None:
            observed['error'] = 'At least one inference had no complete process-tree sample; measurement is incomplete.'
            observed['inference_sampled_tree_footprint_bytes'] = None
            observed['sampled_tree_footprint_bytes'] = None
            observed['largest_single_process_peak_bytes'] = None
    return {'model': model, 'reply': replies[-1][:120], 'matched_expected': all(reply.split() == ['READY'] * 32 for reply in replies), 'inference_runs': len(replies), 'elapsed_seconds': round(elapsed, 3),
            'peak_ram_bytes': None, 'observation': observed,
            'method': 'experimental sequential process-tree footprint samples; not a guaranteed per-model or GPU peak'}


class MemoryProbe:
    """One explicitly approved probe at a time; clearing discards its result."""
    def __init__(self):
        self.lock = threading.Lock()
        self.generation = 0
        self.active = False
        self.status = 'idle'
        self.message = 'Choose an installed model and review the limitations.'
        self.result = None

    def snapshot(self):
        with self.lock:
            return {'status': self.status, 'message': self.message, 'result': self.result}

    def start(self, model, consent):
        if consent is not True: raise ValueError('Confirm the isolated memory probe first.')
        if sys.platform != 'darwin': raise ValueError('The isolated memory probe currently requires macOS.')
        if not isinstance(model, str) or not 1 <= len(model) <= 100: raise ValueError('Choose an installed model name of up to 100 characters.')
        IsolatedOllama(model)  # Validate the name without accessing the filesystem or starting a process.
        with self.lock:
            if self.active: raise ValueError('An isolated memory probe is already running.')
            self.generation += 1; generation = self.generation; self.active = True
            self.status = 'running'; self.result = None
            self.message = 'Running a synthetic prompt in a separate local Ollama process.'
        try:
            threading.Thread(target=self._run, args=(generation, model), daemon=True).start()
        except Exception:
            with self.lock:
                self.active = False; self.status = 'error'; self.message = 'Could not start the local memory probe.'
            raise

    def _run(self, generation, model):
        try:
            result = run_probe(model, True)
        except Exception:
            result = None
        with self.lock:
            self.active = False
            if self.generation != generation:
                self.status = 'idle'; self.message = 'Discarded. Choose a model to run another probe.'; return
            self.result = result
            if result is None:
                self.status = 'error'; self.message = 'Probe failed. Check that the model is installed and local Ollama can start; no download was requested.'
            elif result['observation']['error']:
                self.status = 'incomplete'; self.message = 'Probe completed, but the measurement was incomplete.'
            else:
                self.status = 'finished'; self.message = 'Synthetic probe complete. Review the sampling limits below.'

    def clear(self):
        with self.lock:
            self.generation += 1; self.result = None
            if self.active:
                self.status = 'discarding'; self.message = 'Result discarded. The current local inference may continue until it finishes.'
            else:
                self.status = 'idle'; self.message = 'Cleared. Choose a model to run another probe.'
