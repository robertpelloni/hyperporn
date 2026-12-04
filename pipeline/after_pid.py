"""after_pid - run a command once another process exits.

GPU-sequencing glue: the GTX 1060's NVENC session budget must not be
oversubscribed, so heavyweight encoders queue behind each other
instead of racing. This watches a PID and launches a command when it
releases the GPU.

Run: python pipeline/after_pid.py <pid> <command> [args...]

FAIL-SAFE SEMANTICS (learned 2026-12-03): this process may ONLY launch
when it has CONFIRMED the watched PID is gone. Every uncertainty -
probe timeout, probe crash, single ambiguous reading - means "keep
waiting". The inverse bug happened: a crashed probe killed a watcher,
the next watcher saw its PID vanish, and a resume chain fired while
the real work was still running. Also: watching a WATCHER's PID is
wrong (its death says nothing about the work); watch the worker.

Launch requires GONE_READS consecutive "gone" readings 60s apart, so
one flaky probe can never fire the command.
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

POLL_S = 60
GONE_READS = 2


def w(msg):
    line = f"{time.strftime('%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with (lib.PIPE / "after_pid.log").open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def alive(pid):
    """True/False if determinable; None if the probe failed.

    A failed probe is NEVER 'gone'. tasklist is used instead of
    PowerShell because PS startup under load caused a 60s
    TimeoutExpired that killed the watcher outright.
    """
    try:
        r = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True, text=True, timeout=120)
    except Exception as e:                      # timeout, spawn failure
        w(f"  probe error ({e.__class__.__name__}) - treating as alive")
        return None
    out = (r.stdout or "").strip()
    if not out or "No tasks" in out or "INFO" in out:
        return False
    return str(pid) in out


def main():
    pid = int(sys.argv[1])
    cmd = sys.argv[2:]
    w(f"waiting for PID {pid} to finish before: {' '.join(cmd)}")
    gone = 0
    while True:
        a = alive(pid)
        if a is True:
            gone = 0
        elif a is False:
            gone += 1
            if gone >= GONE_READS:
                break
            w(f"  PID {pid} looks gone ({gone}/{GONE_READS}) - confirming")
        # None: probe failed, no state change
        time.sleep(POLL_S)
    w(f"PID {pid} confirmed gone - launching")
    r = subprocess.run(cmd, capture_output=True, text=True)
    for line in (r.stdout or "").strip().splitlines()[-6:]:
        w(f"  {line}")
    if r.returncode != 0:
        for line in (r.stderr or "").strip().splitlines()[-6:]:
            w(f"  ! {line}")
    w(f"done rc={r.returncode}")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
