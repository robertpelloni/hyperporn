#!/usr/bin/env python3
"""Black-balance / dark-tint checker.

Reports whether a clip's dark regions are neutral or tinted (the
"blacks look reddish" report 2026-12-04). Per clip, sampling ~1 fps of
video scaled to 160x90 raw RGB:

- global RGB means (overall cast)
- dark-pixel RGB means (luma < 40): what the shadows/blacks are doing
- near-black luma floor (p1, min): lifted blacks vs true black
- verdict: RED_TINT / LIFTED / NEUTRAL

Scale-to-RGB uses ffmpeg's default conversion for the clip's tagging,
i.e. what a player shows. Run:
  python pipeline/qc/black_check.py _sm/*.mp4
"""
import subprocess
import sys
from pathlib import Path

FFD = Path(__file__).resolve().parents[2] / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin"
FF = FFD / "ffmpeg.exe"
W, H = 160, 90
FRAME = W * H * 3
DARK_LUMA = 40          # "shadow" pixels
LIFT_FLOOR = 24         # p1 luma above this = lifted blacks
TINT_TOL = 5            # mean dark R/B channel spread > this = tinted


def sample_frames(p):
    """Yield raw rgb24 frames at ~1 fps."""
    cmd = [str(FF), "-v", "error", "-i", str(p),
           "-vf", f"scale={W}:{H},fps=1", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-"]
    r = subprocess.run(cmd, capture_output=True)
    d = r.stdout
    for off in range(0, len(d) - FRAME + 1, FRAME):
        yield d[off:off + FRAME]


def clip_stats(p):
    n_px = 0
    sR = sG = sB = 0.0
    dR = dG = dB = 0.0
    d_n = 0
    lumas = []
    for fr in sample_frames(p):
        for i in range(0, FRAME, 3):
            R, G, B = fr[i], fr[i + 1], fr[i + 2]
            Y = 0.2126 * R + 0.7152 * G + 0.0722 * B
            sR += R
            sG += G
            sB += B
            n_px += 1
            if Y < DARK_LUMA:
                dR += R
                dG += G
                dB += B
                d_n += 1
            lumas.append(Y)
    if not n_px:
        return None
    lumas.sort()
    return {
        "px": n_px,
        "g": (sR / n_px, sG / n_px, sB / n_px),
        "d": (dR / d_n, dG / d_n, dB / d_n) if d_n else None,
        "d_frac": d_n / n_px,
        "p1": lumas[len(lumas) // 100],
        "min": lumas[0],
    }


def verdict(s):
    if s["d"] is None:
        return "NO_DARK_PIXELS"
    R, G, B = s["d"]
    spread = max(R, G, B) - min(R, G, B)
    tinted = spread > TINT_TOL
    lifted = s["p1"] > LIFT_FLOOR
    if tinted and R > G and R > B:
        return "RED_TINT"
    if tinted and R > B and G < R:
        return "WARM_TINT"
    if tinted:
        return f"TINTED(spread={spread:.0f})"
    return "LIFTED" if lifted else "NEUTRAL"


def main():
    paths = [Path(a) for a in sys.argv[1:]] or sorted(
        (Path(__file__).resolve().parents[2] / "_sm").glob("*.mp4"))
    print(f"{'clip':44s} {'dark RGB (R,G,B)':22s} {'p1':>5s} {'min':>5s} "
          f"{'dk%':>4s} verdict")
    for p in paths:
        s = clip_stats(p)
        if not s:
            print(f"{p.name:44s} (no frames)")
            continue
        d = s["d"]
        ds = f"({d[0]:5.1f},{d[1]:5.1f},{d[2]:5.1f})" if d else " " * 21
        print(f"{p.name:44s} {ds} {s['p1']:5.1f} {s['min']:5.1f} "
              f"{s['d_frac']*100:4.1f} {verdict(s)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
