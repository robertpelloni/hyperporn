"""ps_hold - verified process suspend/resume (GPU-queue arbitration).

The workstation runs several heavyweight jobs that share two scarce
resources: the GTX 1060's NVENC sessions and the M: media volume.
CPU priority alone does NOT arbitrate M: write contention (Windows
I/O priority is derived separately), and PowerShell here lacks
Suspend-Process, so this does it via ntdll and - critically -
VERIFIES the result by watching CPU deltas flatline. A suspend call
that didn't suspend must never look like success.

Suspend is not termination: the queue (upscale_max.py) is resumable
by design, and resume restores it bit-for-bit where it left off.

Run: python pipeline/ps_hold.py suspend <pid> [pid...]
     python pipeline/ps_hold.py resume  <pid> [pid...]
"""
import ctypes
import subprocess
import sys
import time

PROCESS_SUSPEND_RESUME = 0x0800
ntdll = ctypes.windll.ntdll
kernel32 = ctypes.windll.kernel32


def _handle(pid):
    h = kernel32.OpenProcess(PROCESS_SUSPEND_RESUME, False, pid)
    return h


def _cpu(pid):
    r = subprocess.run(["powershell", "-Command",
                        f"(Get-Process -Id {pid} -ErrorAction SilentlyContinue).CPU"],
                       capture_output=True, text=True, timeout=60)
    t = (r.stdout or "").strip()
    return float(t) if t else None


def hold(pids, suspend=True):
    ok = True
    for pid in pids:
        h = _handle(pid)
        if not h:
            print(f"{pid}: OpenProcess failed (gone?)")
            ok = False
            continue
        rc = ntdll.NtSuspendProcess(h) if suspend else ntdll.NtResumeProcess(h)
        kernel32.CloseHandle(h)
        verb = "suspend" if suspend else "resume"
        if rc != 0:
            print(f"{pid}: Nt{verb} rc={rc} FAILED")
            ok = False
            continue
        # verification: suspended processes stop accumulating CPU
        c1 = _cpu(pid)
        time.sleep(6)
        c2 = _cpu(pid)
        if suspend:
            delta = (c2 - c1) if (c1 is not None and c2 is not None) else None
            verified = delta is not None and delta < 1.5   # ~idle noise
            print(f"{pid}: suspended, CPU delta {delta}s over 6s -> "
                  f"{'VERIFIED' if verified else 'STILL RUNNING - NOT SUSPENDED'}")
            ok = ok and verified
        else:
            alive = c2 is not None
            print(f"{pid}: resumed -> {'VERIFIED alive' if alive else 'DEAD'}")
            ok = ok and alive
    return 0 if ok else 1


if __name__ == "__main__":
    mode = sys.argv[1]
    pids = [int(a) for a in sys.argv[2:]]
    sys.exit(hold(pids, suspend=(mode == "suspend")))
