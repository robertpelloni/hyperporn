# TODO

- IN FLIGHT (2026-12-04 15:18 restart after the machine rebooted at
  12:42 and killed every detached process):
  1. render_variants.py (PID 668, detached): resumed w100e2 (4,612/6,140
     atoms kept by verify-skip) -> then w75. Watcher attached.
  2. dist_2gb.py ep3 only (PID 19552, BelowNormal): frame-count
     arbitration decides whether the existing 1.71GB cut is correct
     (ep3's container header overstates its decodable frames) or
     needs a re-encode. build_2gb + ep1 + ep2 already OK in G:\hyperporn\dist.
  3. THEN restart the _max1080 queue (it is NOT running): from
     G:\hyperporn, C:\Python315\python.exe upscale_max.py (resumable,
     verify-skips done clips). Queue writes M: so it waits for the
     variant chain - simultaneous runs collapsed throughput on M:
     contention once already (2026-12-03).
  Then: user eyeballs 5 renders (w50 keeper + 3 variants + dist cuts)
  and picks/blends -> update AB_TEST.md.
- DONE (2026-12-04): storage split after M: filled mid-render - atoms
  cache now junctions to C:\hyperporn_variant_work\atoms, builds to
  G:\hyperporn_variant_work\builds (32.3 GB returned to M:, nothing
  deleted; see STORAGE.md). dist_2gb frame-count arbitration landed
  (v1.4.0, 10/10 tests). w100 variant render done + QC'd
  (qc/BUILD_QC_w100.md).
- DONE (2026-12-03): KEEPER BUILD DELIVERED - builds/1.15x_bpm140_w50/build.mp4
  (half-width dip @ 1.15x, BPM 140; 157,700f frame-exact, 10.47GB,
  recipe-stamped, chroma-clean 0.53-0.89, dip signature verified,
  contact sheet eyeballed). Full-width builds backed up at
  M:\hyperporn_fullwidth_builds_20261203\. Awaiting user confirmation,
  then: delete M:\hyperporn_green_builds_backup_20261202 (green-bug
  evidence, superseded) + consider the ROADMAP 'Definition of DONE'
  leftovers (episode acceptance/rebuild choice; _max1080 finish-or-freeze).
- _max1080 queue (NOT running since the 12:42 reboot - restart per
  IN FLIGHT (3) above): resumable, ~35 clips left of 53 (long tail
  drip1/ext05/ext06/pool-B). Do NOT move _sm/_ai sources mid-run.
- Awaiting user: logo/intro timestamps spotted in episodes (targeted trim + episode rebuild);
  decision on rented-GPU day vs finishing the max queue locally; roast continuation if wanted.
- When .git/index.lock clears (external holder): DONE 2026-12-03 -
  lock gone, `git reset --mixed HEAD` verified no-op, index healthy.
- Optional: rebuild episodes from _max1080 once complete; add -mask-depth variants (strobe-free export).
- Optional: finish _up1080 x2 for drip1/ext05/ext06/pool-B only if max tier is frozen (else duplicate effort).
- Re-run after any rebuild/move: python -m pytest tests/ -q ; python qc_check.py
- Prune stale *.log/*.err and the drifting ep3 backup (M:\hyperporn_ultra_work\ultramix_ep3_drifting_mask.mp4.bak) when user confirms.

- DEFERRED (queue-critical, do after _max1080 queue drains): rename
  _sm/*.mp4 and _ai/*.mp4 source filenames to neutral codes (queue holds
  them in memory mid-run; rerun tests after). _sm/ytdl-archive.txt and
  G:\hyperporn\catalog.db keep origin IDs by design (dedupe/audit).

- Speed/BPM pipeline (pipeline/): DONE pending build inspection - run_all.py
  chain driving s01-s05 for 1x/1.15x/1.25x at BPM 140 (v1.3.2 perf fix:
  input-seek + tiny-mask blend). BPM + speeds + dip are config knobs
  (config.json); compare builds/1x_bpm140 vs 1.15x_bpm140 vs 1.25x_bpm140 and pick.
  Future knobs: scene-snap A/B (s05_snap_ab.py, only after user reviews builds).
