"""s04_atoms - cut beat-grid atoms from each retimed clip.

For every atom [start,end) in the beatgrid, write a frame-exact segment:

    pipeline/out/atoms/<speed>x_bpm<bpm>/<stem>/a<idx:05d>.mp4

Stream-copy cuts are not frame-exact, so atoms are re-encoded at CQ18
from the retimed source (fast: no AI stage here) and the one-period
triangular dip mask (config.dip, RGB multiply via geq) is baked in at
cut time - one dip per atom, position per config. Frame counts verified.

Resumable: verified atoms are skipped. The assembler only consumes
verified atoms, so an interrupted run never corrupts an output.

Run: python pipeline/steps/s04_atoms.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib


def get_mask(length, dip, mdir):
    """Cached tiny (2x2) dip mask for an atom length.

    The dip is spatially uniform, so the mask is generated at 2x2 and
    scaled by the blender - 22x faster than evaluating geq at full res
    (bench 2026-12-01: 0.6s vs 13.3s per atom). Values come from
    lib.dip_multiplier_value (single source of truth for dip shape).
    Cache key includes floor AND width so a config change never
    silently reuses a stale mask (the floor was missing once - a
    floor bump would have kept the old dip depth)."""
    w = float(dip.get("width", 1.0))
    fl = float(dip["floor"])
    p = mdir / f"m{length}_{dip['position']}_w{w:g}_f{fl:g}.mp4"
    if p.exists():
        return p
    values = [lib.dip_multiplier_value(j, length, dip["floor"],
                                       dip["position"], w)
              for j in range(length)]
    return p if lib.write_mask_video(p, values) else None


# The mask multiply MUST run in real RGB. blend's format negotiation
# picks yuv420p even when one arm is rgb24 (packed rgb24 is not a blend
# format), which multiplies the offset-encoded chroma planes by the
# mask's neutral 128 -> chroma halves around zero -> everything goes
# green (solid red measured (0,42,0)). PIPELINE.md documents this exact
# failure ("multiply in RGB (format=gbrp), never YUV"); the v8 builders
# obey it, this fast path regressed once and cost a full re-cut.
# Regression test: tests/test_pipeline.py::test_mask_multiply_color.
# shortest=0 (NOT shortest=1): the blend's shortest=1 drops 1 frame when
# the mask PTS and source-after-seek PTS don't align exactly — observed
# ~50% of atoms 1 frame short (2026-12-14). cut_atom appends
# trim=end_frame=N to bound the output; see test_cut_atom_frame_exact.
MASK_FC = ("[1:v]scale=1920:1080,format=gbrp[m];[0:v]format=gbrp[v];"
           "[v][m]blend=all_mode=multiply:shortest=0,format=yuv420p")


def cut_atom(src, dst, start, end, fps, enc, dip, mdir):
    want = end - start
    if lib.verify(dst, want, tol=0):
        return "skip"
    dst.parent.mkdir(parents=True, exist_ok=True)
    mask = get_mask(want, dip, mdir)
    if mask is None:
        return "FAIL no mask"
    fc = MASK_FC + f",trim=end_frame={want}"

    def attempt(seek_first):
        # Fast path: input seek (decode starts at the seek point).
        # Exact path: output seek after all inputs (decodes from t=0,
        # counts frames exactly). Input seek dropped frames on some raw
        # 4K sources (see upscale_max.py ext12 note); our retimed clips
        # are clean, but any mismatch falls back to the exact path.
        pre = ["-ss", f"{start / fps:.6f}"] if seek_first else []
        out_seek = [] if seek_first else ["-ss", f"{start / fps:.6f}"]
        cmd = [str(lib.FF), "-y", "-hide_banner", "-loglevel", "error"]
        cmd += pre + ["-i", str(src), "-i", str(mask)] + out_seek + [
                "-filter_complex", fc,
                "-c:v", enc["codec"], "-preset", enc["preset"],
                "-cq", str(enc["cq"]), "-b:v", "0", "-an",
                "-frames:v", str(want), str(dst)]
        return lib.run(cmd)

    r = attempt(seek_first=True)
    if r.returncode != 0 or not lib.verify(dst, want, tol=0):
        r = attempt(seek_first=False)
    if r.returncode != 0 or not lib.verify(dst, want, tol=0):
        return f"FAIL {(r.stderr or '')[-160:]}"
    return "ok"


def main():
    cfg = lib.load_config()
    enc = cfg["encoder"]
    ret_root = lib.WORK / cfg["paths"]["retimed"]
    grid_root = lib.WORK / cfg["paths"]["beatgrid"]
    atm_root = lib.WORK / cfg["paths"]["atoms"]
    mdir = lib.WORK / cfg["paths"]["atoms"] / "_masks"
    mdir.mkdir(parents=True, exist_ok=True)
    bpm = cfg["bpm"]
    for speed in cfg["speeds"]:
        tag = f"{speed:g}x"
        grid_f = grid_root / f"{lib.grid_tag(cfg, tag)}.json"
        if not grid_f.exists():
            lib.log(f"no beatgrid for {tag} (run s03 first)")
            continue
        grid = json.loads(grid_f.read_text(encoding="utf-8"))["clips"]
        # Rate variants (dip.every > 1): WHICH atoms dip is decided in
        # WEAVE order - the A/B interleave means per-clip indices land
        # on the wrong beats. Falls back to clip order without manifest.
        every = max(1, int(cfg["dip"].get("every", 1)))
        wpos = {}
        man_f = lib.WORK / cfg["paths"]["manifest"] / f"{tag}.json"
        if every > 1 and man_f.exists():
            man = json.loads(man_f.read_text(encoding="utf-8"))
            sa = sorted(s for s, r in man.items() if r["pool"] == "a")
            sb = sorted(s for s, r in man.items() if r["pool"] == "b")
            wpos = {(s, i): n for n, (s, i, _, _)
                    in enumerate(lib.weave(grid, sa, sb))}
        out_dir = atm_root / lib.out_key(cfg, tag)
        # Post-build guard: s05 purges atoms after a verified build
        # (purge_atoms_after_build), so a later re-run of this stage must
        # NOT re-cut atoms the build already embeds - check the build
        # against the current plan first. Comparison is order-independent:
        # build.atoms.json is in weave order (A/B interleave), the grid
        # plan here is stem order; what matters is the same segment set.
        # The RECIPE must match too: the plan is invisible to dip-shape
        # and encoder changes, so without it a config change would
        # silently reuse a build baked with old settings.
        plan = [tuple([s, i, a[0], a[1]]) for s, atoms in sorted(grid.items())
                for i, a in enumerate(atoms)]
        total = sum(e - st for _, _, st, e in plan)
        bld_dir = lib.WORK / cfg["paths"]["builds"] / lib.out_key(cfg, tag)
        bld, plan_f = bld_dir / "build.mp4", bld_dir / "build.atoms.json"
        rec_f = bld_dir / "build.recipe.json"
        if plan_f.exists() and bld.exists() and rec_f.exists():
            saved = [tuple(x) for x in
                     json.loads(plan_f.read_text(encoding="utf-8"))]
            saved_rec = json.loads(rec_f.read_text(encoding="utf-8"))
            if sorted(saved) == sorted(plan) and \
                    lib.recipe_match(saved_rec, cfg) \
                    and lib.verify(bld, total):
                lib.log(f"{tag}: build already verified ({total}f) - atoms consumed, skip cutting")
                continue
        # Build the work list up front (stem-order), then cut with a
        # small worker pool. Each atom is an independent encode into its
        # own file; the NVENC concurrency budget was tested empirically
        # (3 sessions OK on this GTX 1060 - see CHANGELOG v1.3.8) and
        # workers=2 keeps us inside it even with the _max1080 queue
        # holding one. Threads, not processes: the work is subprocess-
        # bound (GIL released during each ffmpeg call).
        jobs = []
        for stem, atoms in grid.items():
            src = ret_root / tag / f"{stem}.mp4"
            if not src.exists():
                lib.log(f"missing {tag}/{stem}.mp4 (run s01 first)")
                continue
            openings = (lib.opening_atoms(cfg, tag, stem, src, atoms)
                        if cfg["dip"].get("skip_openings") else set())
            for idx, (start, end) in enumerate(atoms):
                # Rate variants (every > 1): only every Nth beat dips,
                # counted in WEAVE order. Off-beats get a flat mask
                # (floor=1.0 -> multiply-by-1) rather than skipping the
                # blend: one encode path for every atom, so dipped and
                # undipped atoms can never differ in color handling.
                d = cfg["dip"]
                if every > 1 and wpos.get((stem, idx), idx) % every != 0:
                    d = {**cfg["dip"], "floor": 1.0}
                # Remedy (2026-12-15): opening atoms never dip, in any
                # variant - see lib.opening_atoms. Same flat-mask path
                # as off-beats, so color handling stays identical.
                if idx in openings:
                    d = {**d, "floor": 1.0}
                jobs.append((stem, idx, src, out_dir / stem / f"a{idx:05d}.mp4",
                             start, end, d))
        # Pre-generate every mask SERIALLY before the pool starts:
        # get_mask's cache has a read-then-write that two workers could
        # race on the same key. After this loop workers only ever hit
        # the exists() fast path.
        for _, _, _, _, start, end, d in jobs:
            if get_mask(end - start, d, mdir) is None:
                lib.log(f"mask generation FAILED for {d}")
                return 1

        from concurrent.futures import ThreadPoolExecutor
        def _cut(job):
            stem, idx, src, dst, start, end, d = job
            return stem, idx, cut_atom(src, dst, start, end,
                                       cfg["fps"], enc, d, mdir)
        per_stem = {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            for stem, idx, res in pool.map(_cut, jobs):
                ok_s, skip_s = per_stem.get(stem, (0, 0))
                if res == "skip":
                    skip_s += 1
                elif res == "ok":
                    ok_s += 1
                else:
                    lib.log(f"{tag} {stem} atom{idx}: {res}")
                per_stem[stem] = (ok_s, skip_s)
        for stem, (n_ok, n_skip) in per_stem.items():
            lib.log(f"{tag} {stem}: ok={n_ok} skip={n_skip} "
                    f"of {len(grid[stem])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
