#!/usr/bin/env python3
"""Black-balance (shadow chroma) correction for worst-offender clips.

The shadow-tint report (2026-12-05, qc/black_check_all.txt): several
_sm sources carry red chroma in dark regions up to 7x mean(G,B)
(csd1 darks (44.9, 6.6, 6.2)) while the true black floor stays
neutral (0,0,0). Cause: warm scene light + 4:2:0 chroma bleed on the
low-bitrate SD encodes. The pipeline reproduces it faithfully (tier
outputs measure identical to source), so the fix is a luma-keyed
chroma suppression: darks below stored luma 31 (= full-range Y'18)
lose chroma toward neutral, everything above ~78 keeps it.

SHADOW_FC must match upscale_max.SHADOW_FC; test_shadow_fix_neutralizes_darks
asserts the strings are identical so the QC generator and the tier
chain can never drift apart.

Writes first-gen copies at source resolution/fps (audio copied) to
_shadowfix/<stem>.mp4 - sources and tiers are untouched. Tier re-cuts
with the same filter land through upscale_max.py's SHADOW_FIX stems
after the _max1080 queue drains.

Usage: python pipeline/qc/shadow_fix.py [stem ...]   (default: all)
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib                     # noqa: E402  (probe_real_frames for verify-skip)

WORK = Path(__file__).resolve().parents[2]
FF = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffmpeg.exe"
OUT = WORK / "_shadowfix"

# Worst offenders by dark-region tint severity: the 10 stems with red
# dominance R >= 2.5x mean(G,B), plus the blue/purple trio (sm9, bost,
# scds - same defect, non-red hue) added on user request 2026-12-05.
# The mild ~1.6x ext* pool originally stayed untouched; the user asked
# for the same fix there too (2026-12-05: the AI/ext "glow blacks look
# like they are lighter then they should be and different" -> apply the
# same shadow black-balance fix used on the SM side). SHADOW_FIX_AI is
# auto-discovered so poolB_src and future drops need no list edit; it is
# locked in sync with upscale_max.SHADOW_FIX_AI by
# test_shadow_fix_neutralizes_darks.
SHADOW_FIX = ["csd1", "sm4", "bcst", "smb1", "smb3", "uys", "sm8",
              "cw", "wct", "bost2", "sm9", "bost", "scds"]
SHADOW_FIX_AI = sorted(p.stem for p in (WORK / "_ai").glob("*.mp4"))

SHADOW_FC = ("geq=lum_expr='lum(X,Y)':"
             "cb_expr='128+(cb(X,Y)-128)*clip((lum(X*2,Y*2)-31)/47,0,1)':"
             "cr_expr='128+(cr(X,Y)-128)*clip((lum(X*2,Y*2)-31)/47,0,1)'")


def find_src(stem):
    for pool in ("_sm", "_ai"):
        p = WORK / pool / f"{stem}.mp4"
        if p.exists():
            return p
    return None


def fix_clip(stem):
    src = find_src(stem)
    if src is None:
        print(f"{stem}: source not found", flush=True)
        return False
    OUT.mkdir(exist_ok=True)
    dst = OUT / f"{stem}.mp4"
    if dst.exists():
        # Skip only on a VERIFIED copy: a mtime check alone trusts
        # partials (a killed encode leaves a fresh-looking truncated
        # file - that bit us 2026-12-05). Frames must agree within 2.
        n0, n1 = lib.probe_real_frames(src), lib.probe_real_frames(dst)
        if n0 and n1 and abs(n0 - n1) <= 2 and \
                dst.stat().st_mtime >= src.stat().st_mtime:
            print(f"{stem}: exists ({n1}f) -> {dst.name}", flush=True)
            return True
        print(f"{stem}: stale/incomplete ({n1}/{n0}f) - recutting", flush=True)
    cmd = [str(FF), "-y", "-v", "error", "-i", str(src),
           "-vf", f"format=yuv420p,{SHADOW_FC}",
           "-c:v", "libx264", "-crf", "16", "-preset", "medium",
           "-c:a", "copy", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not dst.exists():
        print(f"{stem}: FAIL {(r.stderr or '')[-160:]}", flush=True)
        return False
    print(f"{stem}: OK -> {dst.name} ({dst.stat().st_size/1e6:.0f}MB)",
          flush=True)
    return True


def main():
    stems = sys.argv[1:] or (SHADOW_FIX + SHADOW_FIX_AI)
    results = [fix_clip(s) for s in stems]   # never short-circuit
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
