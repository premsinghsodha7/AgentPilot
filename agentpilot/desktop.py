"""Opt-in, per-action supervised desktop mode; macOS only."""
import base64
import ctypes
import io
import sys
import threading

from .model import propose_desktop
from .policy import validate_action

WIDTH, HEIGHT = 1280, 800
HOTKEYS = {'command+space', 'command+tab', 'command+l', 'command+f', 'command+a'}
ACTIVE = {'starting', 'thinking', 'approval', 'executing', 'paused', 'stopping'}


def permissions():
    if sys.platform != 'darwin':
        return {'supported': False, 'screen': False, 'accessibility': False, 'dependency': False}
    try:
        import importlib.util
        cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
        ax = ctypes.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
        cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
        ax.AXIsProcessTrusted.restype = ctypes.c_bool
        return {'supported': True, 'screen': bool(cg.CGPreflightScreenCaptureAccess()), 'accessibility': bool(ax.AXIsProcessTrusted()), 'dependency': importlib.util.find_spec('pyautogui') is not None and importlib.util.find_spec('PIL') is not None}
    except (OSError, AttributeError):
        return {'supported': False, 'screen': False, 'accessibility': False, 'dependency': False}


def validate_desktop_action(raw):
    if not isinstance(raw, dict):
        raise ValueError('Invalid desktop action.')
    kind = raw.get('action')
    if kind == 'finish':
        return validate_action(raw, set(), WIDTH, HEIGHT)
    if kind not in {'click', 'type', 'press', 'scroll', 'hotkey'}:
        raise ValueError('Unsupported desktop action.')
    if 'x' not in raw or 'y' not in raw:
        raise ValueError('Desktop actions require an explicit screen point.')
    if kind == 'hotkey':
        if raw.get('keys') not in HOTKEYS:
            raise ValueError('Desktop shortcut is not allowed.')
        point = validate_action({'action': 'click', 'x': raw.get('x'), 'y': raw.get('y'), 'reason': raw.get('reason', '')}, set(), WIDTH, HEIGHT)
        return {**point, 'action': 'hotkey', 'keys': raw['keys']}
    action = validate_action(raw, set(), WIDTH, HEIGHT)
    if kind == 'type' and any(ord(c) < 32 or ord(c) > 126 for c in action['text']):
        raise ValueError('Desktop typing supports printable ASCII only.')
    return action


class NativeDesktop:
    def __init__(self):
        import pyautogui
        self.gui = pyautogui
        self.gui.FAILSAFE = True

    def capture(self):
        screen = self.gui.screenshot().convert('RGB').resize((WIDTH, HEIGHT))
        size = self.gui.size()
        data = io.BytesIO(); screen.save(data, format='PNG')
        return data.getvalue(), (size.width, size.height)

    def execute(self, action, size):
        x = min(size[0] - 1, round(action['x'] / WIDTH * size[0]))
        y = min(size[1] - 1, round(action['y'] / HEIGHT * size[1]))
        kind = action['action']
        if kind in {'click', 'type', 'press', 'hotkey'}:
            self.gui.click(x, y)
        if kind == 'type': self.gui.write(action['text'], interval=.01)
        elif kind == 'press': self.gui.press({'ArrowUp': 'up', 'ArrowDown': 'down'}.get(action['key'], action['key'].lower()))
        elif kind == 'hotkey': self.gui.hotkey(*action['keys'].split('+'))
        elif kind == 'scroll':
            self.gui.moveTo(x, y)
            self.gui.scroll(-1 if action['delta'] > 0 else 1)


def target_unchanged(before, after, action):
    from PIL import Image, ImageChops
    x, y = action['x'], action['y']
    box = (max(0, x - 32), max(0, y - 32), min(WIDTH, x + 33), min(HEIGHT, y + 33))
    with Image.open(io.BytesIO(before)) as a, Image.open(io.BytesIO(after)) as b:
        return ImageChops.difference(a.convert('RGB').crop(box), b.convert('RGB').crop(box)).getbbox() is None


class DesktopSession:
    def __init__(self, enabled=False):
        self.enabled = enabled
        self.lock = threading.Condition()
        self.run_id = 0
        self.cancelled = False
        self.answer = None
        self.resume_guidance = None
        self.state = {'status': 'idle', 'message': 'Desktop control is not running.', 'step': 0, 'action': None, 'screenshot': None, 'events': [], 'evidence': None}

    def snapshot(self):
        with self.lock:
            return {**self.state, 'run_id': self.run_id, 'enabled': self.enabled, 'permissions': permissions()}

    def start(self, body):
        if not self.enabled:
            raise ValueError('Start the companion with --desktop to enable this mode.')
        if body.get('consent') is not True:
            raise ValueError('Confirm that desktop screenshots may be sent to the model.')
        task, model, limit = body.get('task'), body.get('model'), body.get('max_steps', 12)
        if not isinstance(task, str) or not 1 <= len(task.strip()) <= 4000 or not isinstance(model, str) or not 1 <= len(model.strip()) <= 100:
            raise ValueError('Provide a desktop task and model.')
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError('Desktop proposal limit must be from 1 to 20.')
        access = permissions()
        if not all(access.values()):
            raise ValueError('Desktop control needs macOS Screen Recording, Accessibility, and the optional desktop dependency.')
        with self.lock:
            if self.state['status'] in ACTIVE:
                raise ValueError('A desktop session is already active.')
            self.run_id += 1; self.cancelled = False; self.answer = None; self.resume_guidance = None
            self.state = {'status': 'starting', 'message': 'Preparing desktop view.', 'step': 0, 'action': None, 'screenshot': None, 'events': [], 'evidence': None}
        threading.Thread(target=self.run, args=(task.strip(), model.strip(), limit), daemon=True).start()

    def stop(self):
        with self.lock:
            self.cancelled = True
            if self.state['status'] in ACTIVE:
                self.state.update(status='stopping', message='Stopping after the current operation.')
            self.lock.notify_all()

    def clear_evidence(self):
        with self.lock:
            self.state['evidence'] = None

    def decide(self, approved, run_id, step):
        with self.lock:
            if self.state['status'] != 'approval' or self.run_id != run_id or self.state['step'] != step or self.answer is not None:
                raise ValueError('This desktop proposal is no longer pending.')
            self.answer = approved
            self.lock.notify_all()

    def resume(self, run_id, step, guidance):
        if not isinstance(guidance, str) or len(guidance) > 500:
            raise ValueError('Guidance must be at most 500 characters.')
        with self.lock:
            if self.state['status'] != 'paused' or self.run_id != run_id or self.state['step'] != step or self.resume_guidance is not None:
                raise ValueError('This desktop pause is no longer active.')
            self.resume_guidance = guidance.strip()
            self.state.update(status='thinking', message='Reassessing the desktop with your guidance.')
            self.lock.notify_all()

    def run(self, task, model, limit):
        history = []
        next_guidance = ''
        try:
            desktop = NativeDesktop()
            for step in range(1, limit + 1):
                with self.lock:
                    if self.cancelled: break
                    self.state.update(status='thinking', message='The local model is inspecting the desktop.', step=step, action=None)
                if not all(permissions().values()):
                    raise RuntimeError('Desktop permissions were removed.')
                image, size = desktop.capture()
                prompt = task + (f'\nUser correction after a cancelled action: {next_guidance}' if next_guidance else '')
                next_guidance = ''
                action = validate_desktop_action(propose_desktop(model, prompt, image, history))
                with self.lock:
                    if self.cancelled: break
                    self.answer = None
                    self.state.update(status='approval', message='Review the screen and exact action. Key actions click the target first.', action=action, screenshot=base64.b64encode(image).decode())
                    while self.answer is None and not self.cancelled: self.lock.wait()
                    if self.cancelled: break
                    if not self.answer:
                        history.append({'action': action, 'outcome': 'not executed; declined by user'})
                        self.state['events'].append(f'Step {step}: action declined.')
                        continue
                    self.state.update(status='executing', message='Checking the target before the approved action.', action=None)
                if action['action'] == 'finish':
                    with self.lock: self.state.update(status='finished', message=action['summary'], screenshot=None)
                    return
                if not all(permissions().values()):
                    raise RuntimeError('Desktop permissions were removed.')
                current, current_size = desktop.capture()
                if current_size != size or not target_unchanged(image, current, action):
                    history.append({'action': action, 'outcome': 'not executed; target area changed'})
                    with self.lock:
                        self.state['events'].append(f'Step {step}: target changed; action cancelled.')
                        self.resume_guidance = None
                        self.state.update(status='paused', action=None, screenshot=base64.b64encode(current).decode(), message='Target changed; the action was not executed. Inspect the screen, then add guidance and resume or stop.')
                        while self.resume_guidance is None and not self.cancelled: self.lock.wait()
                        if self.cancelled: break
                        next_guidance, self.resume_guidance = self.resume_guidance, None
                    continue
                with self.lock:
                    if self.cancelled: break
                desktop.execute(action, size)
                try:
                    with self.lock:
                        if self.cancelled: break
                    after, after_size = desktop.capture()
                    if after_size != size: raise RuntimeError('Screen size changed after the action.')
                    evidence = {'step': step, 'action': action['action'], 'before': base64.b64encode(current).decode(), 'after': base64.b64encode(after).decode()}
                    with self.lock:
                        if not self.cancelled: self.state['evidence'] = evidence
                except Exception as exc:
                    with self.lock: self.state['events'].append(f'Step {step}: action executed; after-image unavailable. Verify the outcome manually.')
                    raise RuntimeError('The action was executed, but its after-image could not be captured. Verify its outcome before continuing.') from exc
                history.append({'action': action, 'outcome': 'executed'})
                with self.lock: self.state['events'].append(f'Step {step}: approved {action["action"]} executed.')
            with self.lock:
                self.state.update(status='stopped' if self.cancelled else 'limit_reached', message='Desktop session stopped.' if self.cancelled else 'Proposal limit reached; verify the task.', screenshot=None, action=None)
        except Exception as exc:
            with self.lock:
                self.state.update(status='error', message=f'Desktop session stopped: {str(exc)[:250]}', screenshot=None, action=None)
