"""Disposable, network-blocked browser task for supervised-agent comparison."""
import time

from .controls import visible_controls
from .model import propose

FIXTURE = '''<!doctype html><html><head><meta charset="utf-8"><title>Practice report</title></head>
<body style="font:24px system-ui;padding:40px"><h1>Practice report</h1>
<p id="status">Not prepared</p><button id="prepare" style="font:24px;padding:16px">Prepare report</button>
<button id="confirm" style="font:24px;padding:16px" disabled>Confirm report</button>
<script>document.querySelector('#prepare').onclick=()=>{document.querySelector('#status').textContent='Prepared';document.querySelector('#confirm').disabled=false};
document.querySelector('#confirm').onclick=()=>{document.querySelector('#status').textContent='Confirmed'};</script></body></html>'''
TASK = 'In this practice page, prepare the report and then confirm it. Stop when the status says Confirmed.'


def run_agent_task(model, cancelled=lambda: False, proposer=propose):
    """Run only clicks on two fixture buttons; no network or persistent profile."""
    from playwright.sync_api import sync_playwright
    started = time.perf_counter(); history = []; error = None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1280, 'height': 800}, accept_downloads=False, service_workers='block')
        context.route('**/*', lambda route: route.abort())
        page = context.new_page()
        try:
            page.set_content(FIXTURE, wait_until='load')
            for _ in range(5):
                if cancelled(): break
                controls = visible_controls(page)
                proposal = proposer('http://127.0.0.1:11434', model, TASK, page.screenshot(type='png', animations='disabled'), history, controls=controls)
                if cancelled(): break
                if not isinstance(proposal, dict): error = 'Malformed proposal'; break
                if proposal.get('action') == 'finish': break
                target = proposal.get('target')
                if isinstance(target, str) and target.isascii() and target.isdigit() and len(target) <= 3: target = int(target)
                matches = [item for item in controls if item['id'] == target and item['label'] in ('Prepare report', 'Confirm report')]
                if proposal.get('action') != 'click' or type(target) is not int or len(matches) != 1:
                    error = 'Proposal was outside the fixture click allowlist'; break
                chosen = matches[0]
                page.mouse.click(chosen['x'], chosen['y'])
                history.append({'action': {'action': 'click', 'target': target}, 'outcome': 'executed'})
                if page.locator('#status').inner_text() == 'Confirmed': break
            success = page.locator('#status').inner_text() == 'Confirmed'
            return {'name': 'Prepare and confirm report', 'passed': success, 'steps': len(history),
                    'seconds': round(time.perf_counter() - started, 3), 'error': error}
        finally:
            context.close(); browser.close()
