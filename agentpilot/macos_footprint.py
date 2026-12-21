"""Experimental per-process macOS physical-footprint high-water reading.

This is not a per-model, process-tree, system RAM, or GPU peak measurement.
"""
import ctypes
import subprocess
import sys
import threading
import time

_NAMES = ('user_time system_time pkg_idle_wkups interrupt_wkups pageins wired_size '
          'resident_size phys_footprint proc_start_abstime proc_exit_abstime child_user_time '
          'child_system_time child_pkg_idle_wkups child_interrupt_wkups child_pageins '
          'child_elapsed_abstime diskio_bytesread diskio_byteswritten cpu_time_qos_default '
          'cpu_time_qos_maintenance cpu_time_qos_background cpu_time_qos_utility '
          'cpu_time_qos_legacy cpu_time_qos_user_initiated cpu_time_qos_user_interactive '
          'billed_system_time serviced_system_time logical_writes lifetime_max_phys_footprint '
          'instructions cycles billed_energy serviced_energy interval_max_phys_footprint runnable_time').split()


class _RusageInfoV4(ctypes.Structure):
    _fields_ = [('uuid', ctypes.c_uint8 * 16)] + [(name, ctypes.c_uint64) for name in _NAMES]


def process_footprint(pid):
    """Return process identity, current footprint and lifetime maximum, or None."""
    if sys.platform != 'darwin' or type(pid) is not int or pid <= 0: return None
    try:
        lib = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True)
        call = lib.proc_pid_rusage
        call.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
        call.restype = ctypes.c_int
        result = _RusageInfoV4()
        if call(pid, 4, ctypes.byref(result)) != 0: return None
        return {'start': result.proc_start_abstime, 'current_bytes': result.phys_footprint, 'peak_bytes': result.lifetime_max_phys_footprint}
    except (OSError, AttributeError): return None


def process_peak_footprint(pid):
    sample = process_footprint(pid)
    return None if sample is None else sample['peak_bytes']


class FootprintObserver:
    """Observe individual process high-water values in an owned process tree.

    Samples current footprints sequentially; samples can miss short-lived children
    and shared pages or GPU allocations may make sums misleading. Never treat the
    sampled total as an exact system, GPU, or per-model peak.
    """
    def __init__(self, root_pid, interval=0.1):
        if type(root_pid) is not int or root_pid <= 0: raise ValueError('A positive root PID is required.')
        self.root_pid = root_pid; self.interval = interval; self.stop_event = threading.Event()
        self.records = {}; self.pid_starts = {}; self.samples = 0; self.sampled_tree_footprint_bytes = None; self.root_start = None; self.error = None
        self.sample_intervals = []
        self.ready_event = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        initial = process_footprint(self.root_pid)
        if initial is None: self.error = 'Root process footprint unavailable.'; self.ready_event.set(); return
        self.root_start = initial['start']
        while not self.stop_event.is_set():
            current = process_footprint(self.root_pid)
            if current is None or current['start'] != self.root_start:
                self.error = 'Root process exited or changed; observation is incomplete.'
                break
            try:
                sample_start = time.monotonic()
                output = subprocess.run(['ps', '-axo', 'pid=,ppid='], capture_output=True, text=True, timeout=3, check=True).stdout
                rows = []
                for line in output.splitlines():
                    parts = line.split()
                    if len(parts) == 2 and all(part.isascii() and part.isdigit() for part in parts): rows.append(tuple(map(int, parts)))
                if not any(pid == self.root_pid for pid, _ in rows):
                    self.error = 'Root process missing from process-tree listing; observation is incomplete.'
                    break
                pids = {self.root_pid}
                while True:
                    expanded = pids | {pid for pid, parent in rows if parent in pids}
                    if expanded == pids: break
                    pids = expanded
                total = 0
                for pid in pids:
                    item = process_footprint(pid)
                    if item is None:
                        self.error = 'A discovered process footprint was unavailable; observation is incomplete.'
                        break
                    if pid == self.root_pid and item and item['start'] != self.root_start:
                        self.error = 'Root process identity changed.'; self.stop_event.set(); break
                    previous_start = self.pid_starts.get(pid)
                    if previous_start is not None and previous_start != item['start']:
                        self.error = 'A process ID was reused; observation is incomplete.'; break
                    self.pid_starts[pid] = item['start']
                    if type(item.get('current_bytes')) is not int or item['current_bytes'] < 0:
                        self.error = 'A current process footprint was unavailable; observation is incomplete.'; break
                    total += item['current_bytes']
                    if item:
                        key = (pid, item['start'])
                        self.records[key] = max(self.records.get(key, 0), item['peak_bytes'])
                if self.error: break
                if len(self.sample_intervals) >= 10000:
                    self.error = 'Sample history limit reached; observation is incomplete.'; break
                self.sample_intervals.append((sample_start, time.monotonic(), total))
                self.samples += 1
                self.sampled_tree_footprint_bytes = max(self.sampled_tree_footprint_bytes or 0, total)
                self.ready_event.set()
            except (OSError, subprocess.SubprocessError): self.error = 'Process-tree listing unavailable.'; break
            self.stop_event.wait(self.interval)
        self.ready_event.set()

    def start(self): self.thread.start()
    def wait_for_sample(self, timeout=5):
        """Wait until one complete sample or a failure; never starts inference."""
        return self.ready_event.wait(timeout) and self.samples > 0 and self.error is None and self.thread.is_alive()
    def summarize_window(self, started, finished):
        """Summarize fully enclosed samples after the observer has stopped."""
        if self.thread.is_alive(): return None
        totals = [total for start, end, total in self.sample_intervals if start >= started and end <= finished]
        return {'samples': len(totals), 'sampled_tree_footprint_bytes': max(totals, default=None)}
    def stop(self):
        self.stop_event.set(); self.thread.join(timeout=4)
        if self.thread.is_alive():
            return {'samples': self.samples, 'observed_processes': len(self.records),
                    'largest_single_process_peak_bytes': None, 'sampled_tree_footprint_bytes': None, 'error': 'Observer did not stop; observation is incomplete.'}
        if not self.samples and not self.error:
            self.error = 'No process-tree samples were collected; observation is incomplete.'
        return {'samples': self.samples, 'observed_processes': len(self.records),
                'largest_single_process_peak_bytes': None if self.error else max(self.records.values(), default=None),
                'sampled_tree_footprint_bytes': None if self.error else self.sampled_tree_footprint_bytes, 'error': self.error}
