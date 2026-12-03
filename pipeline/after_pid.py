"""after_pid - run a command once another process exits.

GPU-sequencing glue: the GTX 1060's NVENC session budget must not be
oversubscribed, so heavyweight encoders queue behind each other
instead of racing. This watches a PID and launches a command when it
releases the GPU.

Run: python pipeline/after_pid.py <pid> <command> [args...]
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

POLL_S = 60


def w(msg):
    line = f"{time.strftime('%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with (lib.PIPE / "after_pid.log").open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def alive(pid):
    r = subprocess.run(["powershell", "-Command",
                        f"(Get-Process -Id {pid} -ErrorAction SilentlyContinue).Id"],
                       capture_output=True, text=True, timeout=60)
    return bool(r.stdout.strip())


def main():
    pid = int(sys.argv[1])
    cmd = sys.argv[2:]
    w(f"waiting for PID {pid} to finish before: {' '.join(cmd)}")
    while alive(pid):
        time.sleep(POLL_S)
    w(f"PID {pid} exited - launching")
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
