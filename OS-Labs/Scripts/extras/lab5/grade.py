"""Run one Lab5 image and count each checkpoint at most once."""
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time

checks = json.loads((Path(os.environ["LABDIR"]) / "scores.json").read_text())
deadline = time.monotonic() + int(os.environ["TIMEOUT"])
running_tests = False
output = bytearray()
with subprocess.Popen(sys.argv[1:], stdout=subprocess.PIPE,
                      stderr=subprocess.STDOUT, start_new_session=True) as proc:
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)
            while selector.select(max(0, deadline - time.monotonic())):
                chunk = os.read(proc.stdout.fileno(), 4096)
                if not chunk:
                    sys.exit(output.decode(errors="replace") or "QEMU stopped early")
                output.extend(chunk)
                # Keep the original Part 1 allowance on slower emulated hosts.
                if not running_tests and b"Running FS Test on ChCore" in output:
                    running_tests = True
                    deadline = time.monotonic() + 120
                if b"All fs tests passed" in output or time.monotonic() >= deadline:
                    break
    finally:
        # The guest normally stays in the shell after running the tests.
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)

score = 0
for check in checks:
    points = check["proposed"]
    earned = points if check["capture"].encode() in output else 0
    score += earned
    print(f'{check["msg"]}: {earned}/{points}')
print(f"Score: {score}/100")
