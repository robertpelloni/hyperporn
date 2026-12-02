"""s05_assemble - alternate pool-A/pool-B atoms into strobe builds.

For each speed, weave atoms strictly alternating A, B, A, B, ... taking
them in order from the pool lists. Atom lengths come from the beatgrid
(they alternate by construction: A atoms are `atom_beats.a` beats long,
B atoms `atom_beats.b` beats - set them equal for a uniform grid, or
differ for an alternating cadence).

The one-period triangular dip mask was already baked into each atom by
s04 (per-atom, so there is no mask video to drift out of sync). This
step only concatenates - video is stream-copied from verified atoms.
Audio: the retimed source audio of the FIRST atom's clip is muxed at
192k (builds are visual beats; full bed mixing stays in the episode
scripts).

Output: pipeline/out/builds/<speed>x_bpm<bpm>/build.mp4
Atom lists (for audit): .../build.atoms.json

Resumable: existing verified build is skipped.

Run: python pipeline/steps/s05_assemble.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib


def weave(grid, stems_a, stems_b):
    """Alternating A,B atom sequence: [[stem, idx, start, end], ...]"""
    ia = ib = 0
    pa = pb = 0
    out = []
    while ia < len(stems_a) or ib < len(stems_b):
        if ia < len(stems_a):
            s = stems_a[ia]
            out.append([s, pa, *grid[s][pa]])
            pa += 1
            if pa >= len(grid[s]):
                ia += 1
                pa = 0
        if ib < len(stems_b):
            s = stems_b[ib]
            out.append([s, pb, *grid[s][pb]])
            pb += 1
            if pb >= len(grid[s]):
                ib += 1
                pb = 0
    return out


def main():
    cfg = lib.load_config()
    enc = cfg["encoder"]
    bpm = cfg["bpm"]
    grid_root = lib.WORK / cfg["paths"]["beatgrid"]
    atm_root = lib.WORK / cfg["paths"]["atoms"]
    bld_root = lib.WORK / cfg["paths"]["builds"]
    man_root = lib.WORK / cfg["paths"]["manifest"]
    for speed in cfg["speeds"]:
        tag = f"{speed:g}x"
        grid_f = grid_root / f"{lib.grid_tag(cfg, tag)}.json"
        man_f = man_root / f"{tag}.json"
        if not grid_f.exists() or not man_f.exists():
            lib.log(f"{tag}: run s02+s03 first")
            continue
        grid = json.loads(grid_f.read_text(encoding="utf-8"))["clips"]
        manifest = json.loads(man_f.read_text(encoding="utf-8"))
        stems_a = sorted(s for s, r in manifest.items() if r["pool"] == "a")
        stems_b = sorted(s for s, r in manifest.items() if r["pool"] == "b")
        seq = weave(grid, stems_a, stems_b)
        out_dir = bld_root / lib.grid_tag(cfg, tag)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "build.atoms.json").write_text(
            json.dumps(seq, indent=1), encoding="utf-8")
        total = sum(e - s for _, _, s, e in seq)
        dst = out_dir / "build.mp4"
        if lib.verify(dst, total):
            lib.log(f"{tag}: build.mp4 exists ({total}f), skip")
            continue
        # concat list references per-atom files cut by s04
        listf = out_dir / "concat.txt"
        with listf.open("w", encoding="utf-8") as f:
            for stem, idx, _, _ in seq:
                p = atm_root / lib.grid_tag(cfg, tag) / stem / f"a{idx:05d}.mp4"
                f.write(f"file '{p.resolve().as_posix()}'\n")
        lib.log(f"{tag}: weaving {len(seq)} atoms ({total} frames)")
        r = lib.run([str(lib.FF), "-y", "-hide_banner", "-loglevel", "error",
                     "-f", "concat", "-safe", "0", "-i", str(listf),
                     "-c", "copy", "-movflags", "+faststart", str(dst)])
        if r.returncode != 0 or not lib.verify(dst, total):
            lib.log(f"{tag}: assemble FAIL {(r.stderr or '')[-200:]}")
            return 1
        lib.log(f"{tag}: OK {dst} ({total} frames)")
        if cfg.get("purge_atoms_after_build"):
            # atoms are verifiable intermediates: rebuildable from s04,
            # so reclaim them once the build itself passed verification
            n = 0
            for stem, idx, _, _ in seq:
                p = atm_root / lib.grid_tag(cfg, tag) / stem / f"a{idx:05d}.mp4"
                if p.exists():
                    p.unlink()
                    n += 1
            lib.log(f"{tag}: purged {n} atoms (set purge_atoms_after_build=false to keep)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
