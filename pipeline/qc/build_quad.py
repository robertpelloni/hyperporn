"""build_quad - 2x2 comparison of the four REAL dip-variant builds.

The earlier pipeline/qc/dip_variants.py quad used synthetic tiles to
pick dip axes; this renders the same comparison from the actual
full-length builds so the keeper pick (AB_TEST.md) is confirmed - or
revised - on real content (quads-first veto rule).

All four builds share the weave plan (157,700f), so the same
timestamp is the same source content in every tile and the dip is
the only variable:

  top-left     w50    keeper pick: width 0.5, every beat (brief blink)
  top-right    w75    width 0.75, every beat
  bottom-left  w100   width 1.0, every beat (full-width trough)
  bottom-right w100e2 width 1.0, every 2nd beat (half as often)

Two outputs:
  builds_quad_1080p.mp4   30s window at full speed (the wave overall)
  builds_quad_slowmo.mp4  4s window at 0.25x - the WIDTH axis is a
                          blink at full speed (13f vs 6f of dark), a
                          slow wave here

Self-check (printed): per-tile pulse count must halve on w100e2
(rate axis) and dark duty-cycle must grow w50 < w75 < w100 (width
axis) - if those hold, tiles are labeled correctly and carry the
right builds.

Run: python pipeline/qc/build_quad.py
Out: pipeline/qc/variants/builds_quad_1080p.mp4,
     pipeline/qc/variants/builds_quad_slowmo.mp4
"""
import subprocess
import sys
from pathlib import Path

import numpy as np

GWORK = Path(r"G:\hyperporn")
BUILDS = GWORK / "pipeline" / "out" / "builds"
OUT = GWORK / "pipeline" / "qc" / "variants"
FF = GWORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffmpeg.exe"
FP = GWORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffprobe.exe"

FPS = 60
TILES = [  # (label, build dir, xstack quadrant)
    ("w50  KEEPER - half width", "1.15x_bpm140_w50"),
    ("w75  - three-quarter width", "1.15x_bpm140_w75"),
    ("w100 - full width", "1.15x_bpm140_w100"),
    ("w100e2 - full width every 2nd beat", "1.15x_bpm140_w100e2"),
]
ENC = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "18", "-b:v", "0",
       "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart"]


def run(cmd, **kw):
    r = subprocess.run([str(FF), "-y", "-hide_banner", "-loglevel", "error"] + cmd,
                       capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise SystemExit(f"ffmpeg failed:\n{(r.stderr or '')[-500:]}")
    return r


def quad(dst, ss, secs, speedup):
    """2x2 stack of the builds' [ss, ss+secs) window; speedup>1 = slow-mo."""
    ins, chains, labels = [], [], []
    for i, (label, bdir) in enumerate(TILES):
        src = BUILDS / bdir / "build.mp4"
        if not src.exists():
            raise SystemExit(f"missing build: {src}")
        ins += ["-ss", str(ss), "-t", str(secs), "-i", str(src)]
        flow = f"[{i}:v]scale=960:540"
        if speedup != 1:
            flow += f",setpts={speedup}*PTS"
        # no commas/colons inside label text (filtergraph delimiters);
        # cwd=OUT keeps the fontfile path colon-free.
        flow += (",drawtext=fontfile=_arial.ttf:text='" + label + "'"
                 ":fontsize=34:fontcolor=white:box=1:boxcolor=black@0.55"
                 ":boxborderw=10:x=20:y=20")
        chains.append(flow + f"[v{i}]")
        labels.append(f"[v{i}]")
    fc = ";".join(chains) + ";" + "".join(labels) + \
        "xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0[v]"
    run(ins + ["-filter_complex", fc, "-map", "[v]", "-r", str(FPS)] + ENC +
        [str(dst)], cwd=str(OUT))
    print(f"wrote {dst.name}")


def probe_frames(p):
    r = subprocess.run([str(FP), "-v", "error", "-select_streams", "v:0",
                        "-count_packets", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return int((r.stdout or "0").strip().splitlines()[0])


def tile_stats(p):
    """Per-tile pulse count + dark duty-cycle from 60fps gray samples.

    Sampling must beat the pulse train's 2.31 Hz (26-frame beats):
    anything under ~5 fps aliases the beat and makes pulse counts
    noise (learned the hard way - the first version sampled at 2fps).
    Each frame is downscaled to 96x54 gray; the dip is spatially
    uniform so per-quadrant means are faithful. Normalization uses
    each tile's 90th percentile (the undipped luminance) - normalizing
    by the series median is self-referential when half the samples
    ARE the pulses (w100e2).
    """
    r = subprocess.run([str(FF), "-v", "error", "-i", str(p),
                        "-vf", "scale=96:54,format=gray", "-f", "rawvideo", "-"],
                       capture_output=True)
    buf = np.frombuffer(r.stdout, dtype=np.uint8)
    n = buf.size // (96 * 54)
    frames = buf[: n * 96 * 54].reshape(n, 54, 96).astype(np.float32)
    names = ["w50", "w75", "w100", "w100e2"]
    print(f"{'tile':8} {'pulses':>7} {'dark-duty':>9} {'min/R':>7}")
    out = {}
    for k, name in enumerate(names):
        quad_y = (0, 27) if k < 2 else (27, 54)
        quad_x = (0, 48) if k % 2 == 0 else (48, 96)
        s = frames[:, quad_y[0]:quad_y[1], quad_x[0]:quad_x[1]].mean(axis=(1, 2))
        ref = np.percentile(s, 90)                 # undipped luminance
        troughs = int(np.sum((s[1:-1] < s[:-2]) & (s[1:-1] < s[2:]) &
                             (s[1:-1] < 0.6 * ref)))
        duty = float(np.mean(s < 0.55 * ref))
        out[name] = (troughs, duty, float(s.min() / ref))
        print(f"{name:8} {troughs:7} {duty:9.3f} {s.min()/ref:7.2f}")
    # label-correctness: rate axis halves pulse count (w100e2 dips
    # every 2nd beat), width axis grows dark duty w50 < w75 < w100
    # (trough spans 0.5/0.75/1.0 of the beat).
    ok_rate = out["w100e2"][0] <= out["w100"][0] * 0.65
    ok_same = (abs(out["w50"][0] - out["w100"][0]) <= out["w100"][0] * 0.3
               and abs(out["w75"][0] - out["w100"][0]) <= out["w100"][0] * 0.3)
    ok_width = out["w50"][1] < out["w75"][1] < out["w100"][1]
    print(f"rate axis (w100e2 pulses <= 65% of w100): {'OK' if ok_rate else 'FAIL'}")
    print(f"width axis (duty w50 < w75 < w100): {'OK' if ok_width else 'FAIL'}")
    print(f"beat parity (w50/w75/w100 pulse counts agree): "
          f"{'OK' if ok_same else 'FAIL'}")
    return ok_rate and ok_width and ok_same


def main():
    if not BUILDS.exists() or not FF.exists():
        raise SystemExit(f"need G: paths: {BUILDS.exists()=} {FF.exists()=}")
    OUT.mkdir(parents=True, exist_ok=True)
    quad(OUT / "builds_quad_1080p.mp4", 60.0, 30, 1)
    quad(OUT / "builds_quad_slowmo.mp4", 96.0, 4, 4)
    for f in ("builds_quad_1080p.mp4", "builds_quad_slowmo.mp4"):
        print(f, probe_frames(OUT / f), "frames")
    good = tile_stats(OUT / "builds_quad_1080p.mp4")
    print("QUAD CHECK:", "PASS" if good else "FAIL")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
