"""tier_shadowpass.py - bake the shadow black-balance fix into already-cut
_max1080 tier files.

The queue bakes SHADOW_FC into FUTURE tier cuts (upscale_max.SHADOW_STEMS),
but tiers cut BEFORE a stem joined that set carry the dark chroma tint
into every build that reads them. This pass re-encodes the already-cut
tier files (derived outputs - re-cuttable by design) through the same
luma-keyed chroma suppression, so the w50/w100/w100e2 rebuilds and every
later build read neutral darks - "make them usable" (user 2026-12-05).

Scope: every _max1080 tier file whose stem is in SHADOW_STEMS (the 13
SM offenders + the whole AI/ext pool). Un-tiered stems need no pass:
their first queue cut applies the filter already. Audio is stream-copied;
frame counts are verified before the replace (compare decodable frames
via lib.probe_real_frames, not header claims).

Usage: python pipeline/qc/tier_shadowpass.py [--dry] [stem ...]
"""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qc"))
import lib                     # noqa: E402
import shadow_fix              # noqa: E402  (SHADOW_FC + SHADOW_STEMS)

WORK = Path(__file__).resolve().parents[2]
FF = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffmpeg.exe"
TIERS = WORK / "_max1080"
STEMS = set(shadow_fix.SHADOW_FIX) | set(shadow_fix.SHADOW_FIX_AI)


def tier_files():
    out = []
    for pool in ("_sm", "_ai"):
        for p in sorted((TIERS / pool).glob("*_max1080p60.mp4")):
            stem = p.name.replace("_max1080p60.mp4", "")
            if stem in STEMS:
                out.append(p)
    return out


def pass_one(src, dry):
    tmp = src.with_name(src.stem + "_shadowfix_tmp.mp4")
    cmd = [str(FF), "-y", "-v", "error", "-i", str(src),
           "-vf", f"format=yuv420p,{shadow_fix.SHADOW_FC}",
           "-c:v", "libx264", "-crf", "16", "-preset", "medium",
           "-c:a", "copy", str(tmp)]
    if dry:
        print(f"DRY {src.name}: {' '.join(cmd)[:120]}...", flush=True)
        return True
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not tmp.exists():
        print(f"{src.name}: FAIL {(r.stderr or '')[-160:]}", flush=True)
        tmp.unlink(missing_ok=True)
        return False
    n0 = lib.probe_real_frames(src)
    n1 = lib.probe_real_frames(tmp)
    if n0 and n1 and abs(n0 - n1) > 2:
        print(f"{src.name}: FRAME COUNT MISMATCH {n0} != {n1} - keeping source",
              flush=True)
        tmp.unlink(missing_ok=True)
        return False
    os.replace(tmp, src)
    print(f"{src.name}: OK ({n1}f) size={src.stat().st_size/1e6:.0f}MB",
          flush=True)
    return True


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry" in sys.argv
    files = tier_files()
    if args:
        files = [p for p in files if p.stem in set(args)]
    print(f"tier_shadowpass: {len(files)} tier file(s) in scope", flush=True)
    results = [pass_one(p, dry) for p in files]
    print(f"tier_shadowpass: {sum(results)}/{len(results)} ok", flush=True)
    if all(results) and not dry:
        (WORK / "pipeline" / "qc" / "tier_shadowpass.done").write_text(
            time.strftime("%Y-%m-%d %H:%M:%S") + "\n", encoding="utf-8")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
