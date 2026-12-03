"""watch_builds - wait for the run_all chain to exit, then auto-run build_qc.

When a chain instance predates the build_qc stage (or a stage was
running when code changed), a plain rerun of run_all.py after exit is
the completion pass: fingerprints skip every done stage and only the
missing ones execute. This watcher makes that automatic (BelowNormal),
so the whole build is unattended.

Run: python pipeline/watch_builds.py [chain_pid]
Logs to: pipeline/watch_builds.log
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

LOG = lib.PIPE / "watch_builds.log"
POLL_S = 60


def w(s):
    line = f"{time.strftime('%H:%M:%S')} {s}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def alive(pid):
    r = subprocess.run(["powershell", "-Command",
                        f"(Get-Process -Id {pid} -ErrorAction SilentlyContinue).Id"],
                       capture_output=True, text=True, timeout=60)
    return bool(r.stdout.strip())


def main():
    pid = int(sys.argv[1]) if len(sys.argv) > 1 else 15760
    w(f"watching chain PID {pid} (poll {POLL_S}s)")
    while alive(pid):
        time.sleep(POLL_S)
    w("chain exited - running completion pass (build_qc via fingerprints)")
    r = subprocess.run([sys.executable, str(lib.PIPE / "run_all.py")],
                       capture_output=True, text=True)
    for line in (r.stdout or "").strip().splitlines():
        w(f"  {line}")
    w(f"completion pass rc={r.returncode}")
    qc_dir = lib.PIPE / "qc"
    for qc in sorted(qc_dir.glob("BUILD_QC*.md")):
        w(f"--- {qc.name} ---")
        for line in qc.read_text(encoding="utf-8").splitlines():
            w(f"  {line}")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
