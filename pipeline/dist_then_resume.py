"""dist_then_resume - post-render sequence, one process, in order.

Runs dist_2gb after the render chain, then ALWAYS resumes the
_max1080 queue (even if dist fails - an Idle background grind that
was suspended must never be left suspended because a later stage
errored; suspend is the exception, running is the norm).

Single-process sequencing by design: the previous two-watcher chain
(after_pid for dist, after_pid watching THAT watcher for resume) had
a cascade bug - the dist watcher crashed on a probe timeout, the
resume watcher saw its PID vanish and resumed the queue while the
renders were still running. One process, two steps, no watcher
watching a watcher.

Run: python pipeline/dist_then_resume.py
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

QUEUE_PIDS = [38312, 91856]


def w(msg):
    line = f"{time.strftime('%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with (lib.PIPE / "after_pid.log").open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def main():
    w("post-render sequence: dist_2gb -> resume _max1080 queue")
    r = subprocess.run([sys.executable, str(lib.PIPE / "dist_2gb.py")],
                       capture_output=True, text=True)
    for line in (r.stdout or "").strip().splitlines()[-4:]:
        w(f"  {line}")
    if r.returncode != 0:
        for line in (r.stderr or "").strip().splitlines()[-4:]:
            w(f"  ! {line}")
    w(f"dist_2gb done rc={r.returncode}")

    rr = subprocess.run([sys.executable, str(lib.PIPE / "ps_hold.py"),
                         "resume"] + [str(p) for p in QUEUE_PIDS],
                        capture_output=True, text=True)
    for line in (rr.stdout or "").strip().splitlines()[-4:]:
        w(f"  {line}")
    if rr.returncode != 0:
        for line in (rr.stderr or "").strip().splitlines()[-4:]:
            w(f"  ! {line}")
    w(f"queue resume done rc={rr.returncode}")
    return r.returncode or rr.returncode


if __name__ == "__main__":
    sys.exit(main())
