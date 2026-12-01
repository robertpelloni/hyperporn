"""run_chain - drive s02..s05 automatically, optionally after a PID exits.

Waits (if given a PID) for the s01 retime bake to finish, then runs
each step in order. Every step is resumable and fail-soft per item, so
re-running this driver continues where it left off. Disk headroom is
checked before every step (config.min_free_gb).

    python pipeline/run_chain.py            # run s02..s05 now
    python pipeline/run_chain.py <pid>      # wait for pid first (e.g. s01)

Logs to stdout (redirect to pipeline/chain_run.log when backgrounded).
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

STEPS = ["s02_manifest.py", "s03_beatgrid.py", "s04_atoms.py", "s05_assemble.py"]


def pid_alive(pid):
    r = subprocess.run(
        ["powershell", "-Command",
         f"(Get-Process -Id {pid} -ErrorAction SilentlyContinue).Id"],
        capture_output=True, text=True)
    return bool(r.stdout.strip())


def main():
    wait_pid = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    while wait_pid and pid_alive(wait_pid):
        lib.log(f"waiting for s01 bake (PID {wait_pid}) ...")
        time.sleep(60)
    if wait_pid:
        lib.log(f"PID {wait_pid} exited - starting chain")
    cfg = lib.load_config()
    for step in STEPS:
        free = lib.free_gb(lib.WORK / cfg["paths"]["retimed"])
        if free < cfg.get("min_free_gb", 25):
            lib.log(f"ABORT: only {free:.0f} GB free (< {cfg['min_free_gb']})")
            return 1
        lib.log(f"=== {step} (free {free:.0f} GB)")
        r = subprocess.run(
            [sys.executable, str(Path(__file__).parent / "steps" / step)],
            capture_output=True, text=True)
        tail = (r.stdout or "").strip().splitlines()[-3:]
        for line in tail:
            lib.log(f"  {line}")
        if r.returncode != 0:
            lib.log(f"=== {step} FAILED rc={r.returncode}")
            lib.log((r.stderr or "")[-300:])
            return r.returncode
    lib.log("CHAIN DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
