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
Writes: pipeline/qc/BUILD_QC.md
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


def dip_ratio(p, seq, rng):
    """mean(center dip frames) / mean(edge frames), averaged over atoms."""
    ratios = []
    cand = [a for a in seq if (a[3] - a[2]) >= 25]  # [stem, idx, start, end]
    for _, _, start, end in rng.sample(cand, min(SAMPLE_ATOMS, len(cand))):
        n = end - start
        fr = atom_frames(p, start, n)
        if len(fr) < n:
            continue
        mid = n // 2
        center = fr[mid - 1:mid + 2]
        edges = fr[:2] + fr[-2:]
        if min(edges) <= 0:
            continue
        ratios.append((sum(center) / len(center)) / (sum(edges) / len(edges)))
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
        name = lib.grid_tag(cfg, tag)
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
        ratio = dip_ratio(dst, seq, rng)
        # ratio ~0.19-0.35 = dip locked; ~1.0 = missing/drifted mask
        dip_ok = 0.10 <= ratio <= 0.55
        verdict = "OK" if (frames_ok and spec_ok and dip_ok) else "CHECK"
        ok_all = ok_all and verdict == "OK"
        lines.append(
            f"| {name} | {v['width']}x{v['height']} @{v['avg_frame_rate']} "
            f"| {v['nb_frames']}f ({total}f) | {dur:.0f}s | {size / 1e9:.2f}GB "
            f"| {ratio:.2f} | {verdict} |")
        rows.append((name, ratio, size))
        print(lines[-1])
    lines += ["", "Dip ratio = center/edge luminance per atom, sampled "
                   f"{SAMPLE_ATOMS}x/build; healthy ~0.19-0.35 (mask floor 0.188",
              "plus content bleed), ~1.0 = mask missing. Frame counts must match",
              "the weave plan exactly. Keeper choice is aesthetic: compare speeds",
              "visually (shots.py contact extraction) once all rows are OK."]
    out = lib.WORK / "pipeline" / "qc" / "BUILD_QC.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("WROTE", out)
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
