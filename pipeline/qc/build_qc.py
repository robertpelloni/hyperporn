"""build_qc - numeric QC + cross-build comparison for the BPM/speed builds.

Companion to qc_check.py (which serves the episode finals). This one
serves pipeline/out/builds/<speed>x_bpm<bpm>/build.mp4 and answers two
questions per build:

  1. Is the build sound? Frame-exact against the weave plan
     (build.atoms.json), correct spec, dip present at the atom level.
  2. Which speed should we keep? One comparison table across builds.

Dip check notes: the triangular dip is baked per atom (one period per
atom, floor 0.188, centered). Atom lengths vary 25/26/27 frames
(Bresenham at 140 BPM / 60 fps), so a fixed 26-frame fold analysis
would smear. Instead we sample atoms across the build using the
recorded frame ranges in build.atoms.json and compare the center dip
frames against the atom edge frames; averaged over many atoms the
content variation cancels and the ratio converges to the mask floor.

Run: python pipeline/qc/build_qc.py
Writes: pipeline/qc/BUILD_QC<dip_tag>.md (per dip variant - variants
run in parallel-ish and must not overwrite each other's reports)
"""
import json
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib

SAMPLE_ATOMS = 40  # per build; enough for the mean to converge


def probe(p):
    r = subprocess.run([str(lib.FP), "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,avg_frame_rate,nb_frames",
                        "-show_entries", "format=duration,size", "-of", "json",
                        str(p)], capture_output=True, text=True)
    d = json.loads(r.stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    return v, float(d["format"]["duration"]), int(d["format"]["size"])


def atom_frames(p, start, n):
    """Decode n frames from the build starting at frame `start` (gray 160x90)."""
    r = subprocess.run(
        [str(lib.FF), "-v", "error", "-ss", f"{start / 60:.6f}", "-i", str(p),
         "-t", f"{n / 60:.6f}", "-vf", "scale=160:90,format=gray",
         "-f", "rawvideo", "-"], capture_output=True)
    px = 160 * 90
    return [sum(r.stdout[i:i + px]) / px
            for i in range(0, len(r.stdout) - px + 1, px)][:n]


def dip_ratio(p, seq, every, rng):
    """Shift-robust dip depth: min/median luminance per atom window.

    Earlier revision measured center-vs-edge at assumed frame offsets;
    timestamp seeks at atom granularity land 1-2 frames off in concat'd
    builds (verified: direct atom reads gave 0.176-0.219 where build-level
    sampling claimed 0.44), so an offset silently measured the ramp
    instead of the trough. min/median is invariant to small shifts: the
    triangular floor (0.188) is always the window minimum regardless of
    where the window lands. Averaged over atoms, content cancels.

    Rate variants (every > 1) deliberately leave beats UNDIPPED (flat
    by design) - sampling those would drag the ratio toward 1.0 and
    fail a perfectly good build. seq is in WEAVE order, so its index IS
    the beat parity: only indices divisible by `every` dip, only those
    get sampled.
    """
    ratios = []
    cand = [a for i, a in enumerate(seq)
            if i % every == 0 and (a[3] - a[2]) >= 25]  # [stem, idx, s, e]
    for _, _, start, end in rng.sample(cand, min(SAMPLE_ATOMS, len(cand))):
        n = end - start
        # wide window (atom + 6 frames margin) so a seek offset cannot
        # push the trough out of view
        fr = atom_frames(p, max(0, start - 6), n + 12)
        if len(fr) < 10 or min(fr) <= 0:
            continue
        srt = sorted(fr)
        med = srt[len(srt) // 2]
        ratios.append(min(fr) / med)
    return sum(ratios) / len(ratios) if ratios else -1


def main():
    cfg = lib.load_config()
    bld_root = lib.WORK / cfg["paths"]["builds"]
    rows = []
    lines = ["# Build QC (pipeline/qc/build_qc.py)", "",
             "| Build | Spec | Frames (plan) | Duration | Size | Dip ratio | Verdict |",
             "|---|---|---:|---:|---:|---:|---|"]
    ok_all = True
    for speed in cfg["speeds"]:
        tag = f"{speed:g}x"
        name = lib.out_key(cfg, tag)
        d = bld_root / name
        dst, plan_f = d / "build.mp4", d / "build.atoms.json"
        if not dst.exists() or not plan_f.exists():
            lines.append(f"| {name} | MISSING | - | - | - | - | not built |")
            ok_all = False
            continue
        seq = json.loads(plan_f.read_text(encoding="utf-8"))
        total = sum(e - s for _, _, s, e in seq)
        v, dur, size = probe(dst)
        frames_ok = abs(int(v["nb_frames"]) - total) <= lib.FRAME_TOL
        spec_ok = (v["width"], v["height"]) == (1920, 1080)
        rng = random.Random(140)  # fixed seed: comparable across runs
        ratio = dip_ratio(dst, seq, int(cfg["dip"].get("every", 1)), rng)
        # ratio ~0.15-0.35 = dip locked (floor 0.188 + content bleed);
        # ~0.7-1.0 = missing/drifted mask
        dip_ok = 0.10 <= ratio <= 0.55
        verdict = "OK" if (frames_ok and spec_ok and dip_ok) else "CHECK"
        ok_all = ok_all and verdict == "OK"
        lines.append(
            f"| {name} | {v['width']}x{v['height']} @{v['avg_frame_rate']} "
            f"| {v['nb_frames']}f ({total}f) | {dur:.0f}s | {size / 1e9:.2f}GB "
            f"| {ratio:.2f} | {verdict} |")
        rows.append((name, ratio, size))
        print(lines[-1])
    lines += ["", "Dip ratio = min/median luminance over a per-atom window "
                   f"(sampled {SAMPLE_ATOMS}x/build, "
                   "shift-robust); healthy ~0.15-0.35 (mask floor 0.188",
              "plus content bleed), ~1.0 = mask missing. Frame counts must match",
              "the weave plan exactly. Keeper choice is aesthetic: compare speeds",
              "visually (contact sheets in pipeline/qc/) once all rows are OK."]
    out = lib.WORK / "pipeline" / "qc" / f"BUILD_QC{lib.dip_tag(cfg)}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("WROTE", out)
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
