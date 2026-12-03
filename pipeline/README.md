# pipeline/ — speed variants + BPM-recalculated strobe builds

**Premise (user discovery, 2026-11-30):** the 1080p60 upscales look
noticeably more *realistic* when played at ~1.25x speed. This pipeline
bakes each upscaled clip at 1.0x / 1.15x / 1.25x, then rebuilds ALL
strobe timing from the **actual retimed clip lengths** with a
**customizable BPM target** — no hardcoded frame counts anywhere.

This replaces the legacy fixed 26-frame cut grid (= 138.46 BPM, which
was never kick-locked; see `ROAST_FIXES.md` "140 BPM phase drift").

## Layout

```
pipeline/
  config.json        the ONLY place timing/speed/dip/paths are configured
                     (dip family: floor=depth, width=trough fraction,
                     every=beat rate; HPN_CONFIG=<alt.json> runs the
                     chain against an alternate config)
  lib.py             pure helpers: probe, verify, beat math, dip math,
                     weave order (single source of truth), recipe stamps
  run_all.py         chain driver: fingerprint-skip + per-variant state
                     (state<dip_tag>.json), terminal build_qc stage
  render_variants.py full-length dip-variant renders (GPU-sequenced)
  dist_2gb.py        2GB distribution cuts (size-targeted + verified)
  after_pid.py       queue heavyweight GPU jobs behind each other
  steps/
    s01_retime.py    bake 1.0x/1.15x/1.25x of every source clip
    s02_manifest.py  freeze measured facts (frames/dur/fps) to JSON
    s03_beatgrid.py  recalculate atom boundaries per speed from BPM
    s04_atoms.py     cut frame-exact atoms, bake the dip in
    s05_assemble.py  weave A/B alternating atoms into build.mp4
  qc/
    build_qc.py      numeric verdict per build (frames vs plan, dip)
    contact_sheets.py  eyeball grids (chroma lives here - see MEMORY)
    dip_variants.py / timescale_quad.py  2x2 comparison quads
  out/               all outputs (git-ignored; regenerable)
                     NOTE: `out` is a junction to
                     `M:\hyperporn_media\pipeline_out` - the retimed
                     library at 3 speeds is large (sources x ~2.5), and
                     M: has the headroom. Everything here is rebuildable
                     from config + sources, so atoms/ may be purged
                     after a successful build to reclaim space.
    retimed/<speed>x/<stem>.mp4
    manifest/<speed>x.json
    beatgrid/<speed>x_bpm<bpm>.json          (dip-independent)
    atoms/<speed>x_bpm<bpm><dip_tag>/<stem>/a00000.mp4 ...
    builds/<speed>x_bpm<bpm><dip_tag>/build.mp4
        + build.atoms.json (weave-plan audit)
        + build.recipe.json (dip+bpm+fps+encoder stamp; guards
          refuse to reuse a build whose recipe drifted)
```

`<dip_tag>` encodes the dip recipe (`_w50`, `_w100e2`, ...) so every
recipe renders into its own directories - variants can never overwrite
each other or the keeper.

## Pipeline flow

```mermaid
flowchart LR
    SRC["_max1080/_sm + _ai<br/>upscaled sources"] --> S1["s01_retime<br/>1.0x / 1.15x / 1.25x"]
    S1 --> S2["s02_manifest<br/>frames / duration / fps"]
    S2 --> S3["s03_beatgrid<br/>BPM -> atom boundaries"]
    S3 --> S4["s04_atoms<br/>cut + dip mask bake-in"]
    S4 --> S5["s05_assemble<br/>A/B weave -> build.mp4"]
```

## The timing model

- **Beat grid:** beat `k` sits at frame `round(k * fps * 60 / bpm)`.
  Every boundary is rounded *independently* against the true grid, so
  drift never accumulates (verified: <0.5 frame error over any length).
- **Atoms:** one atom = `config.atom_beats[pool]` beats. Set `a` and `b`
  differently (e.g. `{"a": 2, "b": 1}`) for an alternating cadence;
  equally for a uniform grid. Atom lengths thus alternate by
  construction and are recalculated whenever `bpm` or `speeds` change.
- **Retiming:** video `setpts=PTS/speed` + `fps=60`, audio `atempo=speed`
  (pitch preserved). At 1.25x a 60fps clip keeps `round(frames/1.25)`
  real frames at true 60fps — this is what reads as "more realistic",
  since motion vectors match playback speed.
- **Dip mask:** one triangular dip per atom, multiplied over RGB
  (floor `config.dip.floor` = 48/255, same as the legacy mask).
  `position: "center"` = dip at mid-atom (no boundary flash, matches
  the legacy look); `"start"` = dip at the atom head.

## Per-step contract

| step | inputs | outputs | resumable |
|---|---|---|---|
| s01 | `_max1080` pools, config.speeds | `out/retimed/<speed>x/` | frame-verified skip |
| s02 | retimed | `out/manifest/<speed>x.json` | pure rewrite |
| s03 | manifest | `out/beatgrid/*_bpm*.json` | pure rewrite |
| s04 | retimed + beatgrid | `out/atoms/` | frame-verified skip per atom |
| s05 | atoms + beatgrid | `out/builds/` | verified build skipped |

Every step fails soft per item (logs, continues) and every consumer
verifies its inputs before use, so a partial run never produces a
corrupt build.

## Robustness rules (massive-data ready)

1. One clip at a time; nothing is held in memory across clips.
2. All outputs are frame-count verified (`lib.verify`, tol 3 frames).
3. Config is data — no step hardcodes BPM, speed, floor, or paths.
4. Manifest freezes measurements so timeline math is reproducible.
5. `build.atoms.json` records the exact atom order for audit/replay.

## Usage

```bash
python pipeline/run_chain.py <s01-pid>  # wait for bake, then s02..s05
python pipeline/steps/s01_retime.py     # bake speed variants (long)
python pipeline/steps/s02_manifest.py   # measure
python pipeline/steps/s03_beatgrid.py   # timing math
python pipeline/steps/s04_atoms.py      # cut atoms
python pipeline/steps/s05_assemble.py   # final weave
```

`run_chain.py` drives s02..s05 in order after an optional PID exits
(e.g. the s01 bake), checking disk headroom (`min_free_gb`) before each
step. Every step is resumable, so re-running the chain continues where
it stopped.

**Disk policy:** with `purge_atoms_after_build: true` (default) s05
deletes atoms after a build passes frame verification - atoms are
garbage-collectable intermediates, rebuildable from s04. Retimed clips
and builds are the keepers. Set it false to keep atoms for debugging.

Change `config.json` (`bpm`, `speeds`, `atom_beats`, `dip`) and re-run
from s02 (or s01 if speeds changed). Compare builds by listening to
`builds/1x_bpm140/build.mp4` vs `1.25x_bpm140/build.mp4` — or set any
BPM you like (e.g. the measured bed tempos of 138-147 from
ROAST_FIXES.md) and regenerate.
