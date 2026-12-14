# TODO

- IN FLIGHT (2026-12-07 19:52): `hyperporn-fullchain` schtask running
  pipeline/qc/chain_full_builds.bat (log pipeline/qc/full_chain.log,
  marker pipeline/qc/full_chain.done): stage 1 retiming prep for the
  49 tiered clips at 1x + 1.05x (stale/racy outputs from the 12-06
  crash run re-cut via the new freshness-aware skip) -> stage 2
  poolB_src tier cut (x4 segs 0-163 kept; x2 from seg 165 per USER
  DECISION 2026-12-09, ~2 min/seg - the x2 model weights were missing
  from the install and had to be restored from the official ncnn zip,
  see CHANGELOG 2026-12-09; 3-attempt per-segment retry) -> stage 3 retiming final (stragglers +
  poolB_src) -> stage 4 render_variants: 6 builds (1x + 1.05x x
  w50/w100/w100e2) + 140 BPM bed mux. USER DECISION 2026-12-07: build
  the 50-clip material (poolB_src in; drip1/ext05/ext06 remain
  un-tiered and out of scope). DO NOT move _sm/_ai or _up1080 sources
  mid-run. After the new 1x/1.05x beatgrids land,
  tests/test_pipeline.py::test_weave_plan_totals needs its expected
  totals updated (it locks the OLD 18-clip numbers) - intentional
  drift, update before calling tests green.
- IN FLIGHT (2026-12-10 14:30): stage 4 live - 1x_bpm140_w100 atoms
  ~87% (54k/62400, 50-clip full material 31a+19b). After this variant
  the driver still owes 1x w100e2 + w50, then 1.05x w100/w100e2/w50,
  each with bed mux. full_chain.done is STALE (Wed 12/09 12:22 - an
  earlier run's marker); the bat overwrites it when the current
  render_variants tree exits. schtask IgnoreNew is working (Last
  Result 0x800710E0 = refused new instance while one runs).
- DONE (2026-12-10): test_weave_plan_totals re-locked to the 50-clip
  1x plan (62400 atoms, 31a+19b); 1.15x/1.25x stay on the old 18-clip
  numbers until rebuilt on purpose. run_all.state_file() now keys on
  out_key (speed+bpm+dip) so 1x_w100 and 1.15x_w100 no longer share
  one state file and pay a cross-variant verify-tax. Old state_w*.json
  names left in place (the in-flight run_all still writes them).
- UNCOMMITTED audiofix (2026-12-10, .bak-2026-12-10-audiofix siblings):
  s01_retime aac 192k -> flac; mux_bed aac 256k -> flac 48k stereo;
  dist_2gb AUDIO_KBPS 128 -> 320. The in-flight render_variants still
  has the OLD mux_bed (aac) loaded in memory - do NOT restart the
  chain for this (restart pays a 54k-atom verify-tax). After the 6
  builds land, re-mux every build_140bed.mp4 through the new mux_bed
  (or run render_variants.mux_bed per label/speed). Existing retimed
  1x/1.05x clips are already aac; they are intermediates (s05 weave
  drops source audio) so leaving them is fine unless the user wants
  flac intermediates too.
- BLOCKER TO WATCH (2026-12-08): commit-space exhaustion KILLED the
  chain tree again at 02:40 (mid ext15@1.05x encode - corrupt partial
  deleted; 'Last Result -1', everything gone at once, same disease as
  12-06/07). The box was running next-build/playwright/dev tests at
  the time. Mitigation now in place: schtask hyperporn-fullchain
  restarts the bat every 15 min (IgnoreNew) with verify-skip resume,
  so a dead tree self-heals within 15 min. User approved system-
  managed pagefile on C: (set in registry; set_pagefile.ps1 records
  it; takes effect after REBOOT) - until the reboot, expect
  occasional kills and don't trust a quiet log. 2026-12-09: 3
  unidentified external kills (2 silent python terminations + 1
  console Ctrl+C; Task Scheduler operational log disabled) - the
  leash absorbs them, root cause unfound. Check chain health:
  `schtasks /Query /TN hyperporn-fullchain` plus
  `tail pipeline/qc/full_chain.log` (frozen log + no python = dead,
  wait for the 15-min tick or /Run it).
- THEN (user): eyeball 6 builds (w50/w100/w100e2 x 1x/1.05x) + beds ->
  pick/blend -> update AB_TEST.md (veto rule: quads first).

- IN FLIGHT (2026-12-04 21:51): _max1080 queue running under the
  schtasks task `hyperporn-queue` (service parent = survives process
  cleanup; log upscale_max_sp_20261204.log) with v1.5.0's single-pass
  muxer cut. ext13 re-cuts all 30 segments in ONE pass (~2.5-3h vs the
  old per-segment path's ~52h - it re-decoded every segment's pre-roll);
  remaining 4K direct clips (ext10 410s, ext11, ext14, ext01) get the
  same fast path, 720p clips keep the ESRGAN branch. ~35 clips left of
  53 (long tail drip1/ext05/ext06/pool-B). Do NOT move _sm/_ai sources
  mid-run. M: writes are uncontested now (variant chain finished).
- DONE (2026-12-04 evening): dist_2gb ep3 settled - frame-count
  arbitration confirms the 1.71GB cut preserves ep3's REAL decodable
  count (header 470132 vs 470116 decodable). dist/ complete: build_2gb
  + ep1 + ep2 + ep3_2gb (19:17). All four variant renders done + QC'd
  (builds: 1.15x_bpm140_w50 keeper + w75 + w100 + w100e2;
  qc/BUILD_QC_w75.md, qc/BUILD_QC_w100.md). v1.5.0 landed with 11/11
  tests (single-pass regression test locks the fps_mode passthrough
  gotcha); post-sweep reconcile: intermediates/poolA_parts5 (was
  sissy_parts5) so rebuild_v8_smtrims.py's paths match disk.
- THEN (user): eyeball 5 renders (w50 keeper + 3 variants + dist cuts)
  and pick/blend -> update AB_TEST.md.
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
