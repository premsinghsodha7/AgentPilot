"""Experimental per-process macOS physical-footprint high-water reading.

This is not a per-model, process-tree, system RAM, or GPU peak measurement.
"""
import ctypes
import sys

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
    """Return process start time and lifetime maximum footprint, or None."""
    if sys.platform != 'darwin' or type(pid) is not int or pid <= 0: return None
    try:
        lib = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True)
        call = lib.proc_pid_rusage
        call.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
        call.restype = ctypes.c_int
        result = _RusageInfoV4()
        if call(pid, 4, ctypes.byref(result)) != 0: return None
        return {'start': result.proc_start_abstime, 'peak_bytes': result.lifetime_max_phys_footprint}
    except (OSError, AttributeError): return None


def process_peak_footprint(pid):
    sample = process_footprint(pid)
    return None if sample is None else sample['peak_bytes']
