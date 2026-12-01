"""s03_beatgrid - recalculate all strobe timing for each speed.

For every clip in the manifest, compute atom boundaries on the true
frame grid of that speed's retimed clip:

    beat k sits at frame round(k * fps * 60 / bpm)   (no drift, ever)

and every `atom_beats[pool]` beats make one atom. This replaces the old
fixed 26-frame (= 138.46 BPM, not 140) grid documented in ROAST_FIXES:
now the BPM is a config knob and the grid is recalculated per speed
from the actual retimed clip lengths.

Writes pipeline/out/beatgrid/<speed>x_bpm<bpm>.json with per-clip
[[start, end), ...] atom lists plus the totals. Nothing is rendered
here - pure math on the manifest.

Run: python pipeline/steps/s03_beatgrid.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib


def main():
    cfg = lib.load_config()
    man_root = lib.WORK / cfg["paths"]["manifest"]
    grid_root = lib.WORK / cfg["paths"]["beatgrid"]
    grid_root.mkdir(parents=True, exist_ok=True)
    bpm = cfg["bpm"]
    for speed in cfg["speeds"]:
        tag = f"{speed:g}x"
        man_f = man_root / f"{tag}.json"
        if not man_f.exists():
            lib.log(f"no manifest for {tag} (run s02 first)")
            continue
        manifest = json.loads(man_f.read_text(encoding="utf-8"))
        grid = {}
        for stem, row in manifest.items():
            beats = cfg["atom_beats"][row["pool"]]
            grid[stem] = lib.beat_cut_positions(row["frames"], row["fps"],
                                                bpm, beats)
        out = grid_root / f"{tag}_bpm{bpm:g}.json"
        out.write_text(json.dumps({"bpm": bpm, "speed": speed, "clips": grid},
                                  indent=1), encoding="utf-8")
        atoms = sum(len(v) for v in grid.values())
        lib.log(f"{tag} bpm={bpm:g}: {len(grid)} clips -> {atoms} atoms -> {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
