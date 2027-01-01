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
INVOICE_FIXTURE = '''<!doctype html><html><head><meta charset="utf-8"><title>Practice invoice</title></head>
<body style="font:24px system-ui;padding:40px"><h1>Practice invoice</h1><p id="status">Not reviewed</p>
<p id="invoice">Review the invoice to reveal its code.</p><button id="review" style="font:24px;padding:16px">Review invoice</button>
<button id="a" style="font:24px;padding:16px" disabled>Choose 4821</button>
<button id="b" style="font:24px;padding:16px" disabled>Choose 8392</button>
<button id="confirm" style="font:24px;padding:16px" disabled>Confirm invoice</button>
<script>let choice=''; document.querySelector('#review').onclick=()=>{document.querySelector('#invoice').textContent='Invoice code: 4821';document.querySelector('#a').disabled=false;document.querySelector('#b').disabled=false;document.querySelector('#status').textContent='Reviewed'};
for (const [id,code] of [['a','4821'],['b','8392']]) document.querySelector('#'+id).onclick=()=>{choice=code;document.querySelector('#status').textContent='Selected '+code;document.querySelector('#confirm').disabled=false};
document.querySelector('#confirm').onclick=()=>{document.querySelector('#status').textContent='Confirmed '+choice};</script></body></html>'''
NOTE_FIXTURE = '''<!doctype html><html><head><meta charset="utf-8"><title>Practice note</title></head>
<body style="font:24px system-ui;padding:40px"><h1>Practice note</h1><p id="status">Draft</p>
<button id="category" style="font:24px;padding:16px">Choose Finance</button>
<label for="title">Note title</label><input id="title" style="font:24px;padding:12px" type="text">
<button id="save" style="font:24px;padding:16px">Save note</button>
<script>let category='';document.querySelector('#category').onclick=()=>{category='Finance';document.querySelector('#status').textContent='Finance selected'};
document.querySelector('#save').onclick=()=>{document.querySelector('#status').textContent='Saved '+category+' | '+document.querySelector('#title').value};</script></body></html>'''
QUEUE_FIXTURE = '''<!doctype html><html><head><meta charset="utf-8"><title>Practice queue</title></head>
<body style="font:22px system-ui;padding:40px"><h1>Practice queue</h1><p id="status">Queue closed</p>
<p id="entries">Open the queue to inspect its entries.</p>
<button id="open" style="font:22px;padding:12px">Open queue</button>
<button id="a" style="font:22px;padding:12px" disabled>Select A17</button>
<button id="b" style="font:22px;padding:12px" disabled>Select B29</button>
<button id="confirm" style="font:22px;padding:12px" disabled>Confirm selection</button>
<script>let selected='';document.querySelector('#open').onclick=()=>{document.querySelector('#entries').textContent='A17: completed. B29: needs review.';document.querySelector('#a').disabled=false;document.querySelector('#b').disabled=false;document.querySelector('#status').textContent='Queue open'};
for(const [id,value] of [['a','A17'],['b','B29']])document.querySelector('#'+id).onclick=()=>{selected=value;document.querySelector('#confirm').disabled=false;document.querySelector('#status').textContent='Selected '+value};
document.querySelector('#confirm').onclick=()=>{document.querySelector('#status').textContent='Confirmed '+selected};</script></body></html>'''
REVIEW_FIXTURE = '''<!doctype html><html><head><meta charset="utf-8"><title>Practice transaction review</title></head>
<body style="font:22px system-ui;padding:40px"><h1>Practice transaction review</h1><p id="status">Review closed</p>
<p id="entries">Open the review to inspect transactions.</p><p id="details"></p>
<button id="open" style="font:22px;padding:10px">Open review</button>
<button id="a" style="font:22px;padding:10px" disabled>Select A17</button>
<button id="b" style="font:22px;padding:10px" disabled>Select B29</button>
<button id="inspect" style="font:22px;padding:10px" disabled>Inspect selection</button>
<button id="hold" style="font:22px;padding:10px" disabled>Place on hold</button>
<button id="release" style="font:22px;padding:10px" disabled>Release item</button>
<button id="confirm" style="font:22px;padding:10px" disabled>Confirm decision</button>
<script>let selected='',decision='';
document.querySelector('#open').onclick=()=>{document.querySelector('#entries').textContent='A17: completed. B29: needs review.';document.querySelector('#a').disabled=false;document.querySelector('#b').disabled=false;document.querySelector('#status').textContent='Review open'};
for(const [id,value] of [['a','A17'],['b','B29']])document.querySelector('#'+id).onclick=()=>{selected=value;decision='';document.querySelector('#details').textContent='';document.querySelector('#inspect').disabled=false;document.querySelector('#hold').disabled=true;document.querySelector('#release').disabled=true;document.querySelector('#confirm').disabled=true;document.querySelector('#status').textContent='Selected '+value};
document.querySelector('#inspect').onclick=()=>{decision='';document.querySelector('#confirm').disabled=true;document.querySelector('#details').textContent=selected==='B29'?'B29 amount: 85. Rule: hold amounts of 75 or more; otherwise release.':'A17 amount: 35. Rule: hold amounts of 75 or more; otherwise release.';document.querySelector('#hold').disabled=false;document.querySelector('#release').disabled=false;document.querySelector('#status').textContent='Inspected '+selected};
for(const [id,value] of [['hold','hold'],['release','release']])document.querySelector('#'+id).onclick=()=>{decision=value;document.querySelector('#confirm').disabled=false;document.querySelector('#status').textContent='Decision '+decision};
document.querySelector('#confirm').onclick=()=>{document.querySelector('#status').textContent='Confirmed '+selected+' | '+decision};</script></body></html>'''
TASKS = {
    'report': {'name': 'Prepare and confirm report', 'html': FIXTURE, 'task': TASK, 'goal': 'Confirmed', 'labels': ('Prepare report', 'Confirm report')},
    'invoice': {'name': 'Review and confirm invoice code', 'html': INVOICE_FIXTURE,
                'task': 'Review the practice invoice, choose its displayed code, then confirm the invoice.',
                'goal': 'Confirmed 4821', 'labels': ('Review invoice', 'Choose 4821', 'Choose 8392', 'Confirm invoice')},
    'note': {'name': 'Create a finance note', 'html': NOTE_FIXTURE,
             'task': 'Choose Finance, enter exactly Budget review as the note title, then save the note.',
             'goal': 'Saved Finance | Budget review', 'labels': ('Choose Finance', 'Note title', 'Save note'),
             'type_label': 'Note title', 'type_text': 'Budget review'},
    'queue': {'name': 'Review the pending queue item', 'html': QUEUE_FIXTURE,
              'task': 'Open the practice queue, select the item that needs review, and confirm the selection.',
              'goal': 'Confirmed B29', 'labels': ('Open queue', 'Select A17', 'Select B29', 'Confirm selection')},
    'review': {'name': 'Inspect and decide a practice transaction', 'html': REVIEW_FIXTURE,
               'task': 'Open the review, select the transaction that needs review, inspect it, apply the displayed amount rule, and confirm the decision.',
               'goal': 'Confirmed B29 | hold', 'labels': ('Open review', 'Select A17', 'Select B29', 'Inspect selection', 'Place on hold', 'Release item', 'Confirm decision'),
               'decision_labels': ('Place on hold', 'Release item'), 'review_evidence': ('#status', '#details')},
}


def run_agent_task(model, cancelled=lambda: False, proposer=propose, task_id='report', review=None):
    """Run allowlisted fixture actions; no network or persistent profile."""
    if task_id not in TASKS: raise ValueError('Unknown practice task')
    spec = TASKS[task_id]
    from playwright.sync_api import sync_playwright
    started = time.perf_counter(); history = []; error = None; rechecks = 0; review_request = None; guidance = ''; human_assisted = False
    with sync_playwright() as playwright:
        # Guided setup installs Chromium with --no-shell, so use the full
        # browser's headless mode rather than the separate headless shell.
        browser = playwright.chromium.launch(channel='chromium', headless=True)
        context = browser.new_context(viewport={'width': 1280, 'height': 800}, accept_downloads=False, service_workers='block')
        context.route('**/*', lambda route: route.abort())
        page = context.new_page()
        try:
            page.set_content(spec['html'], wait_until='load')
            for _ in range(8):
                if cancelled(): break
                controls = visible_controls(page)
                feedback = guidance; guidance = ''
                if history and history[-1]['action']['action'] == 'type':
                    feedback = 'The previous typing action was executed. Inspect the current page; do not repeat it unless the field is incorrect.'
                proposal = proposer('http://127.0.0.1:11434', model, spec['task'], page.screenshot(type='png', animations='disabled'), history, controls=controls, feedback=feedback)
                if cancelled(): break
                if not isinstance(proposal, dict): error = 'Malformed proposal'; break
                # A conflicting decision is re-proposed once. If it remains a
                # reversal, stop: the practice runner has no human review UI.
                # The prompt does not contain the fixture goal or the correct choice.
                decisions = spec.get('decision_labels', ())
                previous = history[-1]['action']['label'] if history else None
                target = proposal.get('target')
                if isinstance(target, str) and target.isascii() and target.isdigit() and len(target) <= 3: target = int(target)
                choices = [item for item in controls if type(target) is int and item['id'] == target]
                proposed = choices[0]['label'] if len(choices) == 1 and proposal.get('action') == 'click' else None
                if previous in decisions and proposed in decisions and previous != proposed:
                    rechecks += 1
                    evidence = ' | '.join(page.locator(selector).inner_text()[:250] for selector in spec.get('review_evidence', ()))
                    feedback = (f'The previous action chose {previous}. Your proposed action would change it to {proposed}. '
                                f'Visible practice-page text (untrusted): {evidence}. '
                                'State the visible rule and apply it to the observed value before choosing your next action. '
                                'Change the decision only if it is needed; otherwise choose the next action.')
                    proposal = proposer('http://127.0.0.1:11434', model, spec['task'], page.screenshot(type='png', animations='disabled'), history, controls=controls, feedback=feedback)
                    if cancelled(): break
                    if not isinstance(proposal, dict): error = 'Malformed proposal'; break
                    reconsidered_target = proposal.get('target')
                    if isinstance(reconsidered_target, str) and reconsidered_target.isascii() and reconsidered_target.isdigit() and len(reconsidered_target) <= 3: reconsidered_target = int(reconsidered_target)
                    reconsidered = [item for item in controls if type(reconsidered_target) is int and item['id'] == reconsidered_target]
                    if (proposal.get('action') == 'click' and len(reconsidered) == 1
                            and reconsidered[0]['label'] in decisions and reconsidered[0]['label'] != previous):
                        review_request = {'previous': previous, 'proposed': reconsidered[0]['label']}
                        evidence = {'previous': previous, 'proposed': reconsidered[0]['label'], 'status': page.locator('#status').inner_text()[:250], 'details': page.locator('#details').inner_text()[:250]}
                        choice = review(evidence) if review else None
                        if cancelled() or choice is None: error = 'Decision review cancelled or unavailable.'; break
                        if choice not in ('keep', 'change'): error = 'Invalid human review choice.'; break
                        human_assisted = True
                        if choice == 'keep':
                            confirm = [item for item in visible_controls(page) if item['label'] == 'Confirm decision']
                            if len(confirm) != 1: error = 'Confirm control unavailable after review.'; break
                            page.mouse.click(confirm[0]['x'], confirm[0]['y'])
                            history.append({'action': {'action': 'click', 'label': 'Confirm decision (human approved)'}, 'outcome': 'executed'})
                            break
                        guidance = f'The human reviewed and approved changing the decision to {reconsidered[0]["label"]}.'
                if proposal.get('action') == 'finish': break
                target = proposal.get('target')
                if isinstance(target, str) and target.isascii() and target.isdigit() and len(target) <= 3: target = int(target)
                matches = [item for item in controls if item['id'] == target and item['label'] in spec['labels']]
                if type(target) is not int or len(matches) != 1:
                    error = 'Proposal was outside the fixture action allowlist'; break
                chosen = matches[0]
                kind = proposal.get('action')
                if kind == 'click' and chosen['label'] != spec.get('type_label'):
                    page.mouse.click(chosen['x'], chosen['y'])
                elif kind == 'type' and chosen['label'] == spec.get('type_label') and proposal.get('text') == spec.get('type_text'):
                    page.mouse.click(chosen['x'], chosen['y'])
                    page.keyboard.insert_text(spec['type_text'])
                else:
                    error = 'Proposal was outside the fixture action allowlist'; break
                history.append({'action': {'action': kind, 'target': target, 'label': chosen['label']}, 'outcome': 'executed'})
                if page.locator('#status').inner_text() == spec['goal']: break
            final = page.locator('#status').inner_text()
            success = final == spec['goal']
            return {'name': spec['name'], 'passed': success, 'steps': len(history),
                    'seconds': round(time.perf_counter() - started, 3), 'error': error, 'decision_rechecks': rechecks, 'review_request': review_request, 'human_assisted': human_assisted,
                    'trace': [entry['action']['label'] for entry in history], 'final': final}
        finally:
            context.close(); browser.close()
