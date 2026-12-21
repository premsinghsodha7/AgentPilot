"""Opt-in experimental sampled memory probe; not a model RAM requirement."""
import json
import sys
import time
import urllib.request

from .isolated_ollama import IsolatedOllama
from .macos_footprint import FootprintObserver


def run_probe(model, consent):
    """Run one synthetic local prompt in a disposable single-model Ollama instance.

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
                       'options': {'num_predict': 16, 'temperature': 0},
                       'messages': [{'role': 'user', 'content': 'Reply with the single word READY.'}]}
            request = urllib.request.Request(isolated.url + '/api/chat', data=json.dumps(payload).encode(),
                                             headers={'Content-Type': 'application/json'})
            started = time.monotonic()
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(request, timeout=120) as response:
                raw = response.read(1_000_001)
            finished = time.monotonic()
            if len(raw) > 1_000_000: raise ValueError('Model response exceeds the local probe limit.')
            data = json.loads(raw)
            if not isinstance(data, dict) or data.get('done') is not True or data.get('model') != model:
                raise ValueError('The isolated model did not return a complete matching response.')
            content = data.get('message', {}).get('content')
            if not isinstance(content, str) or not content.strip():
                raise ValueError('The isolated model returned no text.')
            elapsed = finished - started
        finally:
            observed = observer.stop()
        window = observer.summarize_window(started, finished)
        observed['inference_samples'] = None if window is None else window['samples']
        observed['inference_sampled_tree_footprint_bytes'] = None if window is None or observed['error'] else window['sampled_tree_footprint_bytes']
        if window is not None and window['samples'] == 0 and observed['error'] is None:
            observed['error'] = 'No complete process-tree sample was captured during inference.'
            observed['sampled_tree_footprint_bytes'] = None
            observed['largest_single_process_peak_bytes'] = None
    return {'model': model, 'reply': content[:120], 'matched_expected': content.strip() == 'READY', 'elapsed_seconds': round(elapsed, 3),
            'peak_ram_bytes': None, 'observation': observed,
            'method': 'experimental sequential process-tree footprint samples; not a guaranteed per-model or GPU peak'}
