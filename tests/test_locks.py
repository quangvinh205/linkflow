import os
import subprocess
import sys

import pytest

from app import config
from app.douyin_guest import browser_lock
from app.main import instance_lock


@pytest.mark.parametrize("kind", ["server", "browser"])
def test_process_lock_contention_and_release(kind):
    """A second process must receive the domain error, then acquire after release."""
    code = '''
import sys
from app import config
from app.main import instance_lock
from app.douyin_guest import browser_lock, DouyinError
config.prepare()
try:
    if sys.argv[1] == 'server':
        lock = instance_lock()
        lock.close()
    else:
        with browser_lock():
            pass
except (RuntimeError, DouyinError):
    sys.exit(7)
'''
    env = {**os.environ, "LINKFLOW_DATA": str(config.DATA)}
    def contender():
        return subprocess.run([sys.executable, "-c", code, kind], env=env,
                              capture_output=True, timeout=15)
    if kind == "server":
        lock = instance_lock()
        try:
            blocked = contender()
        finally:
            lock.close()
    else:
        with browser_lock():
            blocked = contender()
    assert blocked.returncode == 7, blocked.stderr.decode(errors="replace")
    released = contender()
    assert released.returncode == 0, released.stderr.decode(errors="replace")
