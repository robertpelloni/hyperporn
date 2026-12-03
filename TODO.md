# TODO

- DONE (2026-12-03): KEEPER BUILD DELIVERED - builds/1.15x_bpm140/build.mp4
  (half-width dip @ 1.15x, BPM 140; 157,700f frame-exact, 10.47GB,
  recipe-stamped, chroma-clean 0.53-0.89, dip signature verified,
  contact sheet eyeballed). Full-width builds backed up at
  M:\hyperporn_fullwidth_builds_20261203\. Awaiting user confirmation,
  then: delete M:\hyperporn_green_builds_backup_20261202 (green-bug
  evidence, superseded) + consider the ROADMAP 'Definition of DONE'
  leftovers (episode acceptance/rebuild choice; _max1080 finish-or-freeze).
- RUNNING (BelowNormal): _max1080 queue - continue: python upscale_max.py (resumable).
  Remaining after wct: ~42 clips; long tail drip1/ext05/ext06/pool-B. Do NOT move _sm/_ai sources mid-run.
- Awaiting user: logo/intro timestamps spotted in episodes (targeted trim + episode rebuild);
  decision on rented-GPU day vs finishing the max queue locally; roast continuation if wanted.
- When .git/index.lock clears (external holder): git reset --mixed HEAD in G:\hyperporn to resync the main index, then retire temp-index commits.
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
