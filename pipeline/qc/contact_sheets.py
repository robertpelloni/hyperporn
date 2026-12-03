"""contact_sheets - visual keeper-pick aid for the speed builds.

Extracts one frame every N seconds from each build into a grid PNG so
the three speeds can be compared at a glance (motion feel + strobe).
Frames land in pipeline/qc/sheets/<tag>_NN.jpg plus a per-build
montage. No upscaling, no analysis - purely for eyeballing.

Run: python pipeline/qc/contact_sheets.py [step_s]
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib

STEP_S = 120  # one shot every 2 minutes default
COLS = 6


def main():
    step = int(sys.argv[1]) if len(sys.argv) > 1 else STEP_S
    cfg = lib.load_config()
    bld_root = lib.WORK / cfg["paths"]["builds"]
    out_root = lib.WORK / "pipeline" / "qc" / "sheets"
    out_root.mkdir(parents=True, exist_ok=True)
    dtag = lib.dip_tag(cfg)   # per-variant naming: variants must not clobber
    for speed in cfg["speeds"]:
        tag = f"{speed:g}x"
        b = bld_root / lib.out_key(cfg, tag) / "build.mp4"
        if not b.exists():
            lib.log(f"{tag}: no build")
            continue
        dur = lib.probe_duration(b) if hasattr(lib, "probe_duration") else None
        if dur is None:
            import json
            r = lib.run([str(lib.FP), "-v", "error", "-show_entries",
                         "format=duration", "-of", "csv=p=0", str(b)])
            dur = float((r.stdout or "0").strip() or 0)
        shots = []
        t = 60.0  # skip the first minute (intro content is uniform)
        while t < dur - 30:
            p = out_root / f"{tag}{dtag}_{len(shots):02d}.jpg"
            r = lib.run([str(lib.FF), "-y", "-v", "error", "-ss", f"{t:.3f}",
                         "-i", str(b), "-frames:v", "1", "-vf",
                         "scale=480:270", "-q:v", "3", str(p)])
            if r.returncode == 0:
                shots.append(p)
            t += step
        if not shots:
            continue
        # montage: 6 columns, rows as needed
        rows = (len(shots) + COLS - 1) // COLS
        montage = out_root / f"{tag}{dtag}_montage.jpg"
        inputs = []
        for p in shots:
            inputs += ["-i", str(p)]
        # one-frame-per-input concatenated left-to-right, then tiled
        fc = (f"{''.join(f'[{i}:v]' for i in range(len(shots)))}"
              f"concat=n={len(shots)}:v=1:a=0[c];[c]tile={COLS}x{rows}")
        r = lib.run([str(lib.FF), "-y", "-v", "error", *inputs,
                     "-filter_complex", fc,
                     "-frames:v", "1", "-q:v", "3", str(montage)])
        lib.log(f"{tag}: {len(shots)} shots -> {montage.name} "
                f"(rc={r.returncode})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
