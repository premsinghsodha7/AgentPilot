"""Best-effort sampled Ollama process RSS, not a per-model peak."""
import os
import subprocess
import sys
import threading


def ollama_rss_bytes(root_pid=None):
    if sys.platform != 'darwin' and not sys.platform.startswith('linux'):
        return None
    try:
        out = subprocess.run(['ps', '-axo', 'pid=,ppid=,rss=,comm='], capture_output=True, text=True, timeout=3, check=True).stdout
        rows = []
        for line in out.splitlines():
            parts = line.strip().split(None, 3)
            if len(parts) != 4: continue
            try: pid, parent, rss = map(int, parts[:3])
            except ValueError: continue
            if pid > 0 and parent >= 0 and rss >= 0: rows.append((pid, parent, rss, parts[3]))
        if root_pid is not None and (type(root_pid) is not int or root_pid <= 0): return None
        roots = ({pid for pid, _, _, _ in rows if pid == root_pid} if root_pid is not None else
                 {pid for pid, _, _, command in rows if os.path.basename(command).lower() == 'ollama'})
        if not roots: return None
        included = set(roots)
        while True:
            expanded = included | {pid for pid, parent, _, _ in rows if parent in included}
            if expanded == included: break
            included = expanded
        return sum(rss for pid, _, rss, _ in rows if pid in included) * 1024
    except (OSError, subprocess.SubprocessError): return None


class RssSampler:
    def __init__(self, interval=0.25, root_pid=None):
        self.interval = interval; self.stop_event = threading.Event(); self.peak = None; self.samples = 0
        self.root_pid = root_pid
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self.stop_event.is_set():
            value = ollama_rss_bytes(self.root_pid)
            if value is not None:
                self.samples += 1; self.peak = value if self.peak is None else max(value, self.peak)
            self.stop_event.wait(self.interval)

    def start(self): self.thread.start()
    def stop(self):
        self.stop_event.set(); self.thread.join(timeout=4)
