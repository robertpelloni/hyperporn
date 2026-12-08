"""tier_blacktrim.py - apply blacktrim.json to the already-cut _up1080 tiers.

User 2026-12-05: "cutting off all black intros and outros on all source
material" (36 of 53 clips carry black bookends - some 4+ seconds of dead
black landing on beats in the weave). The detector (blacktrim_detect.py)
records per-clip lead/tail seconds in pipeline/out/blacktrim.json; this
pass re-trims the tier files in place so the builds and episode bakes
read clean material. Raw sources stay untouched as the archive; every
consumer trims.

Runs AFTER tier_shadowpass (both edit the same tier files - sequential),
then writes tier_blacktrim.done so builds_after_tier.bat can start. A
file is skipped only when its duration already matches the trimmed
target from the map (idempotent; safe to re-run after new tier cuts -
poolB_src lands in ~37h and needs the same treatment).

Usage: python pipeline/qc/tier_blacktrim.py [--dry] [stem ...]
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib                     # noqa: E402  (clip_stem: tier-name agnostic)

WORK = Path(__file__).resolve().parents[2]
FF = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffmpeg.exe"
FP = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffprobe.exe"
TIERS = WORK / "_up1080"
MAP = WORK / "pipeline" / "out" / "blacktrim.json"
DONE = WORK / "pipeline" / "qc" / "tier_blacktrim.done"
WAIT_FOR = WORK / "pipeline" / "qc" / "tier_shadowpass.done"


def probe_dur(p):
    r = subprocess.run([str(FP), "-v", "error", "-show_entries",
                        "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def trim_file(src, rec, dry=False):
    """Re-encode one tier file without its black bookends (record `rec`
    is blacktrim.json's entry: dur/lead/tail of the ORIGINAL)."""
    lead, tail = float(rec["lead"]), float(rec["tail"])
    want = float(rec["dur"]) - lead - tail
    if lead <= 0.05 and tail <= 0.05:
        return True
    if want <= 1.0:
        print(f"{src.name}: bad trim want={want:.2f}s - skipped", flush=True)
        return False
    have = probe_dur(src)
    if abs(have - want) <= 0.2:            # already trimmed (idempotent)
        return True
    if dry:
        print(f"DRY {src.name}: {have:.2f}s -> {want:.2f}s "
              f"(lead={lead:.2f} tail={tail:.2f})", flush=True)
        return True
    tmp = src.with_name(src.stem + "_trim_tmp.mp4")
    cmd = [str(FF), "-y", "-v", "error", "-ss", f"{lead:.3f}",
           "-t", f"{want:.3f}", "-i", str(src),
           "-vf", "format=yuv420p",
           "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "22", "-b:v", "0",
           "-c:a", "aac", "-b:a", "192k", str(tmp)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not tmp.exists():
        print(f"{src.name}: FAIL {(r.stderr or '')[-160:]}", flush=True)
        tmp.unlink(missing_ok=True)
        return False
    got = probe_dur(tmp)
    if abs(got - want) > 0.2:
        print(f"{src.name}: DURATION MISMATCH {got:.2f} != {want:.2f} - kept",
              flush=True)
        tmp.unlink(missing_ok=True)
        return False
    os.replace(tmp, src)
    print(f"{src.name}: OK {have:.2f}s -> {got:.2f}s "
          f"(cut {lead + tail:.2f}s of black)", flush=True)
    return True


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry" in sys.argv
    if not dry:
        while not WAIT_FOR.exists():
            print("tier_blacktrim: waiting for tier_shadowpass.done ...",
                  flush=True)
            time.sleep(60)
    m = json.loads(MAP.read_text(encoding="utf-8"))
    jobs = []
    for pool in ("_sm", "_ai"):
        for p in sorted((TIERS / pool).glob("*.mp4")):
            key = f"{pool}/{lib.clip_stem(p)}"
            rec = m.get(key)
            if not rec:
                continue
            if args and lib.clip_stem(p) not in set(args):
                continue
            if rec["lead"] > 0.05 or rec["tail"] > 0.05:
                jobs.append((p, rec))
    print(f"tier_blacktrim: {len(jobs)} tier file(s) carry black bookends",
          flush=True)
    results = [trim_file(p, rec, dry) for p, rec in jobs]
    print(f"tier_blacktrim: {sum(results)}/{len(results)} ok", flush=True)
    if all(results) and not dry:
        DONE.write_text(time.strftime("%Y-%m-%d %H:%M:%S") + "\n",
                        encoding="utf-8")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
