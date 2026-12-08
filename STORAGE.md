# STORAGE map (2026-12-07)

| Path (as scripts see it) | Physical location | Contents |
|---|---|---|
| `G:\hyperporn\_sm`, `_ai` | G: | Source pools (32 + 21 files) |
| `G:\hyperporn\ultramix_ep*.mp4` | G: | Episode finals (ep3 = fixed build) |
| `G:\hyperporn\hyperporn_v8_*.mp4`, `v9_extended.mp4` | C: checkout | v8/v9 masters (moved 2026-11-24) |
| `G:\hyperporn\_up1080` | junction -> `M:\hyperporn_media\_up1080` | x2 library (49 outputs) + work segments |
| `G:\hyperporn\_max1080` | junction -> `M:\hyperporn_media\_max1080` | Maximal library + work segments |
| `C:\hyperporn_ultra_work` | junction -> `M:\hyperporn_ultra_work` | Episode intermediates/chunks (regenerable) |
| `G:\hyperporn\pipeline\out` | junction -> `M:\hyperporn_media\pipeline_out` | pipeline state, manifest, beatgrid, QC scratch |
| `G:\hyperporn\pipeline\out\retimed` | junction -> `D:\hyperporn_variant_work\retimed` | Retimed clip sets per speed (moved 2026-12-05) |
| `G:\hyperporn\pipeline\out\atoms` | junction -> `C:\hyperporn_variant_work\atoms` | Atom cache + mask cache (moved to C: 2026-12-07) |
| `G:\hyperporn\pipeline\out\builds` | junction -> `C:\hyperporn_variant_work\builds` | build.mp4 trees: keeper + variants (moved to C: 2026-12-07) |
| `G:\hyperporn\intermediates` | G: | GOP26 intermediates (v8 lineage) |
| `C:\Users\hyper\workspace\hyperporn` | C: | Second checkout, ComfyUI/gen_v9, submodules |

Rules: media is always git-ignored; junctions are transparent
to scripts (use the G:/C: paths in code, never the M: targets);
never move source files while an upscale/build queue is
running (its clip list was enumerated at startup - moving a
source mid-run killed the 2026-11-24 AI tier).

Free-space guards (both read the volume the path actually
resolves to, through junctions):
- run_chain (variant chains) aborts before EVERY step unless
  `pipeline/out/retimed`'s volume has >=25 GB decimal.
- upscale_max.py aborts a clip below 5 GB on its output volume;
  its segments are written under `_max1080/work/<stem>/`.
Physical disks in play (2026-12-07): C: = 4TB NVMe (1.1 TB
free - the build/atom home now), D: = retimed (85 GB free),
G: = SATA 250GB (repo + QC logs + dist cuts), I: = old atom
cache (empty, kept for rollback), L: = personal drive (do not
use for pipeline output).

2026-12-07 re-plan (full-material builds): a 50-clip build is
~61k atoms and ~7.3 h of 1080p60 master per variant - roughly
50-70 GB of atom cache at the peak (two variants alive while
w100e2 seeds from w100) and ~29 GB per build.mp4 plus the same
again for build_140bed.mp4. x6 variants = ~350 GB of builds.
The 2026-12-05 junctions (atoms->I: 87 GB free, builds->L:
52 GB free) could not hold that; both now point at C: which
has the only terabyte-scale free space on the box.

2026-12-04 incident (why the split exists): M: hit 0 bytes free
mid-variant-render. Symptoms looked like a hang - shutil copy
raised WinError 112 and the queue's ffmpeg spun 2.3h on a
0-byte segment - but the real fault was one full volume. The
atom cache (12.8 GB) went to C:, builds (19.5 GB) to G: by
copy-verify-junction; 32.3 GB returned to M:. If a run dies
with copy/IO errors, check free space on the RESOLVED volumes
before debugging code.
