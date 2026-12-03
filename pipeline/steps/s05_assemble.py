"""s05_assemble - alternate pool-A/pool-B atoms into strobe builds.

For each speed, weave atoms strictly alternating A, B, A, B, ... taking
them in order from the pool lists. Atom lengths come from the beatgrid
(they alternate by construction: A atoms are `atom_beats.a` beats long,
B atoms `atom_beats.b` beats - set them equal for a uniform grid, or
differ for an alternating cadence).

The one-period triangular dip mask was already baked into each atom by
s04 (per-atom, so there is no mask video to drift out of sync). This
step only concatenates - video is stream-copied from verified atoms.

Output: pipeline/out/builds/<speed>x_bpm<bpm>/build.mp4
Atom lists (for audit): .../build.atoms.json

Audio: NONE - builds are deliberately video-only. They exist to compare
tempo feel across speeds (visual strobe + motion); a music bed must be
mixed against the finished cut in the episode scripts, and the autodj
bed itself still needs the remix recorded in pipeline/qc/BED_ANALYSIS.md
(12 tempo sections, 137-143.5 BPM). Muxing source-clip audio here would
mislead: the weave jumps clips every ~26 frames, so no source audio
matches the visual. Do not "fix" this by muxing clip audio.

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
        total = sum(e - s for _, _, s, e in seq)
        dst = out_dir / "build.mp4"
        plan_f = out_dir / "build.atoms.json"
        # Strict skip: compare the saved plan BEFORE overwriting it (the
        # old order wrote first and could bless a stale build whose frame
        # count happened to match a regridded plan). Skip only if the
        # weave is byte-identical AND the recipe (dip/bpm/fps/encoder)
        # matches AND the build verifies - the recipe check is what makes
        # a dip-shape change force a rebuild.
        saved = (json.loads(plan_f.read_text(encoding="utf-8"))
                 if plan_f.exists() else None)
        rec_f = out_dir / "build.recipe.json"
        saved_rec = (json.loads(rec_f.read_text(encoding="utf-8"))
                     if rec_f.exists() else None)
        if saved == seq and saved_rec == lib.recipe(cfg) \
                and lib.verify(dst, total):
            lib.log(f"{tag}: build.mp4 exists ({total}f), skip")
            if cfg.get("purge_atoms_after_build"):
                # symmetric with the post-assembly purge: a verified build
                # makes atoms disposable intermediates - this also reclaims
                # atoms re-cut by a stage rerun after the build existed
                n = 0
                for stem, idx, _, _ in seq:
                    p = atm_root / lib.grid_tag(cfg, tag) / stem / f"a{idx:05d}.mp4"
                    if p.exists():
                        p.unlink()
                        n += 1
                if n:
                    lib.log(f"{tag}: purged {n} stale atoms (build verified)")
            continue
        plan_f.write_text(json.dumps(seq, indent=1), encoding="utf-8")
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
        # recipe stamps exactly what the atoms were baked with - the
        # skip-guards refuse to reuse a build whose recipe drifted
        rec_f.write_text(json.dumps(lib.recipe(cfg), indent=1),
                         encoding="utf-8")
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
