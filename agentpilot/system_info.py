"""Local capacity information, without estimating model fit or requirements."""
import os
import shutil
import subprocess
import sys
from pathlib import Path


def system_capacity():
    try:
        disk = shutil.disk_usage(Path.home())
        free = disk.free
    except OSError:
        free = None
    memory = None
    try:
        if sys.platform == 'darwin':
            value = subprocess.run(['/usr/sbin/sysctl', '-n', 'hw.memsize'], capture_output=True, text=True, check=True, timeout=2).stdout.strip()
            memory = int(value)
        elif hasattr(os, 'sysconf'):
            memory = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return {'home_volume_free_bytes': free, 'physical_memory_bytes': memory}
