"""Explicit public catalog search; never sends chat or local files."""
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = 'https://huggingface.co'
REPO = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*$')


def fetch_json(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'AgentPilot/0.1'})
    with urllib.request.urlopen(request, timeout=8) as response:
        raw = response.read(1_000_001)
    if len(raw) > 1_000_000:
        raise ValueError('Catalog response is too large')
    return json.loads(raw)


def search_catalog(query):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 80:
        raise ValueError('Enter a model search of up to 80 characters.')
    url = BASE + '/api/models?' + urllib.parse.urlencode({'search': query.strip(), 'limit': 6})
    try:
        rows = fetch_json(url)
        if not isinstance(rows, list):
            raise ValueError('Unexpected catalog response')
        results = []
        for row in rows[:6]:
            if not isinstance(row, dict):
                continue
            name = row.get('id', '')
            if not isinstance(name, str) or not REPO.fullmatch(name) or row.get('private') is True:
                continue
            tags = row.get('tags', []) if isinstance(row.get('tags'), list) else []
            license_tag = next((t[8:] for t in tags if isinstance(t, str) and t.startswith('license:')), None)
            results.append({'id': name, 'license': license_tag, 'pipeline': row.get('pipeline_tag'), 'storage_bytes': None})
        def details(item):
            try:
                data = fetch_json(BASE + '/api/models/' + urllib.parse.quote(item['id'], safe='/'))
                size = data.get('usedStorage') if isinstance(data, dict) else None
                item['storage_bytes'] = size if type(size) is int and size >= 0 else None
            except (OSError, ValueError, TypeError):
                pass
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(details, results))
        return results
    except (OSError, ValueError, TypeError) as exc:
        raise RuntimeError('Unable to reach the public model catalog.') from exc
