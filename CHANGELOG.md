# CHANGELOG

## 2026-12-09 - x2 for 540p, model-weights crash fix, hang-proofing (v1.5.2)

- USER DECISION: poolB_src (540p) rides x2 from segment 165 on - the x4
  4K->1080p supersample cost 7-25 min/segment vs ~2 min at x2. The 164
  segments cut at x4 are kept (already 1080p60; the seam sits ~27 min
  into the clip). <=480p keeps x4 (x2 cannot reach 1080p); 720p keeps
  x2 -> 1440p -> 1080p supersample.
- realesr-animevideov3-x2.bin was MISSING from the install (only the
  .param skeleton + x4 weights): the exe crashed on model load
  (rc=3221226505, 0/300 frames, WER Event 1000 x3) and three instant
  retries looked like a corrupt segment. x2 + x3 weights restored from
  the official realesrgan-ncnn-vulkan-20220424-windows.zip and smoke-
  tested. Lesson: a .param without its .bin is a crash, not a warning.
- Hang-proofing (150faff): lib.run/probe/probe_real_frames carry hard
  timeouts (4h / 15 min / 30 min); upscale1080 wraps _cut_seg in
  try/except inside the 3-attempt retry (timeouts/OS errors retry
  instead of killing the clip) and caps ESRGAN at 2h. An orphaned s01
  once sat 50 min blocked on a hung child - a grinder must fail a
  step, never hang it.
- chain_full_builds.bat: the schtask restarts every 15 min (IgnoreNew,
  no execution limit, RestartCount 3/1min) instead of hourly. An
  unidentified external killer hit the chain 3x on 12-09 (2 silent
  python terminations + 1 console Ctrl+C; Task Scheduler operational
  log disabled so the killer is unattributed). Verify-skip resume
  makes a restart cost ~5 min, so kills now cost <=15 min.
- 3 zombie ESRGAN processes from the 12:34 model-crash era put down by
  PID (they had been stealing GPU from the live chain for 2.7h).
- Git hygiene (6f9cfb1): 172 extracted content frames + 2 .pid files
  untracked per VISION (public repo = code and docs only). Frames
  remain in pushed history; history remediation is a user decision.

## 2026-12-07 - Crash-proof the chain, re-plan storage, restart the builds

- The 2026-12-06 build chain died twice in one evening and both
  crashes were invisible or misattributed. Root cause of the cascade:
  the box ran out of COMMIT SPACE (paging file exhausted - free
  virtual memory 1.64 GB of 112 GB) while three ffmpeg passes, an
  ESRGAN queue and the usual Ableton/node/Tabby load overlapped. It
  surfaced as an ffprobe spawn failure (uncaught ValueError/OSError in
  s01 -> stage rc=1 with NO traceback) and as ESRGAN seg10 dying
  rc=3221225477 (0xC0000005) 232/300 frames into the 35 h poolB cut.
- s01_retime: per-clip try/except (one bad clip logs FAIL and moves
  on; the stage exits non-zero at the end so a partial retime can
  never feed a silent partial manifest) and the verify-skip is now
  freshness-aware: the output must be newer than its source. Frame
  verify alone is CONTENT-BLIND - ext02/ext03 were retimed while
  their tier files were being re-baked by the shadow pass and would
  have been reused forever with pre-fix colors (and the old _max1080
  tier's ext07/ext12/magnific retimed outputs could pass frame verify
  against the _up1080 sources).
- run_all: log the stage's stderr tail on failure. capture_output was
  swallowing every traceback; that is why the 12-06 crash cost hours.
- render_variants: seed_dipped/weave_seq tolerate a beatgrid that
  doesn't exist yet (a fresh speed's chain hasn't reached beatgrid
  when seeding runs) - seeding is an optimization, s04 re-cuts. Also:
  the share-source purge no longer fires when seeding was skipped.
- upscale1080: per-segment 3-attempt retry + scratch cleanup in
  finally. A transient AV costs minutes; a dead queue costs the tail.
- Storage (STORAGE.md): atoms + builds junctions moved to C: (1.1 TB
  free). A full-material 50-clip variant is ~61k atoms and 6 builds +
  beds = ~350 GB; the 12-05 targets (I: 87 GB / L: 52 GB) could not
  hold it. retimed stays on D:.
- User 2026-12-07: build the 50-clip material (49 tiered + poolB_src,
  wait for it); drip1/ext05/ext06 stay out. chain_full_builds.bat
  (schtasks hyperporn-fullchain) runs the whole thing unattended:
  retiming prep -> poolB_src tier cut -> retiming final ->
  render_variants (6 builds: 1x + 1.05x x w50/w100/w100e2, each with
  its 140 BPM bed). Every stage verify-skip resumable.
- Paging file: the user approved switching C: to system-managed; the
  UAC prompt needs their click and the change lands on next boot.

## 2026-12-04 - Storage split + dist frame truth (v1.4.0)

- M: hit 0 bytes free mid-variant-render and the fallout looked like
  code breakage (shutil CopyFile2 WinError 112 during atom seeding;
  the _max1080 queue's ffmpeg spinning 2.3h on a 0-byte segment).
  Root cause was one full volume. Recovery without deleting anything:
  atom cache (12.8 GB) moved to `C:\hyperporn_variant_work\atoms`,
  builds (19.5 GB) to `G:\hyperporn_variant_work\builds`, each as a
  junction at the old path (copy -> byte-exact verify -> swap), 32.3
  GB back to M:. STORAGE.md rewritten with the corrected guard rules.
  Lesson filed in MEMORY.md: check free space on the RESOLVED volumes
  first when writes fail or stall.
- pipeline/dist_2gb.py frame-count arbitration: a container's
  nb_frames can overstate reality (ep3: header 470132 vs 470116
  decodable - encoder-tail metadata from chunk assembly), so the old
  header-only verify failed a CORRECT 2GB cut. frames_agree() now
  settles header/reality disagreements with a decode count
  (lib.probe_real_frames, lazy - only when counts disagree); a
  variant that really drops frames still fails (ep1/ep2 passed the
  header path untouched).
- tests: test_frames_agree_arbitrates_headers locks the arbitration
  (10/10 green).
- Re-entry proof: render_variants re-run after the crash resumed
  w100e2 with the 3,070 seeded atoms intact (verify-skip), cut only
  the missing atoms, and no-op'd w100 (fingerprints) - no rebuilds.

## 2026-12-03 - Guard share-atom purge on verified source build (v1.3.9)

- render_variants.py: the post-seed purge of the share source's atoms
  (w100 after seeding w100e2) now only fires when the source's build
  verified (share_ok threaded through run_variant/main). Purging after
  a failed build destroys the retry fallback and forces a full re-cut
  on the next run - an unattended-overnight risk. A failed source
  keeps its atoms until it succeeds.

## 2026-12-03 - Orchestration hardening (v1.3.8)

- Rate collapse root cause (240/h -> 1400-2500/h): CPU priority is NOT
  I/O arbitration + workstation contention (Ableton/node/Tabby held
  9+ cores). Active deliverable runs Normal; background grinders stay
  BelowNormal. Diagnosis recipe in MEMORY.md.
- pipeline/ps_hold.py: verified suspend/resume (NtSuspendProcess +
  CPU-delta proof). PowerShell's Suspend-Process is absent in this
  build and its silent failure previously printed "suspended" while
  the queue kept running.
- pipeline/after_pid.py: fail-safe watchdog rewrite. Launch requires
  2 consecutive "gone" readings; a probe timeout/crash now means
  "keep waiting", never "launch". Previously a crashed probe killed a
  watcher, the next watcher saw its PID vanish and fired a queue
  resume while renders were still running.
- pipeline/dist_then_resume.py: post-render sequence in ONE process
  (dist_2gb -> queue resume, resume unconditional). No watcher
  watching a watcher - the two-watcher cascade was the bug above.
- pipeline/steps/s04_atoms.py: parallel atom cutting (2 workers,
  ThreadPoolExecutor). Masks pre-generated serially to remove the
  cache write race. NVENC 3-session budget tested empirically first
  (3 parallel encodes OK on GTX 1060). Note: a chain restart pays a
  verify-tax (~0.4s/atom re-verify of existing atoms before cutting).

## 2026-12-03 - Dip-variant full renders (v1.3.7)

- pipeline/render_variants.py: full-length comparison renders of the
  keeper's neighbors - w100 (full-width V, quad ORIGINAL), w100e2
  (full-width V every 2nd beat, quad HALF RATE), w75 (75% width).
  Sequential chains via HPN_CONFIG (config.json never mutated); each
  lands in its own out_key dir (1.15x_bpm140_w100/_w100e2/_w75) so
  nothing can clobber the keeper (1.15x_bpm140_w50) or each other.
- Rate semantics (dip.every): beats counted in WEAVE order (A/B
  interleave makes per-clip indices wrong - lib.weave is now the
  single source of truth for build order, shared by s04+s05). Undipped
  beats get a flat mask (floor=1.0) through the SAME encode path so
  variants can't confound on color handling.
- Atom sharing: w100e2's dipped atoms are byte-identical to w100's
  (`every` only selects WHICH atoms dip) - seeded by copy, s04's
  verify-skip cuts only the flat half. Share-source variants run with
  purge off; the driver reclaims atoms post-seeding.
- Out naming: out_key(grid_tag + dip_tag) now names atoms/builds/QC
  reports; beatgrid/manifest stay grid_tag (dip-independent). Keeper
  renamed 1.15x_bpm140 -> 1.15x_bpm140_w50 to match (recipe stamps
  make guards pick it up without re-cutting).
- recipe_match(): normalized comparison (missing width/every =
  defaults) so stamps written before this format bump still match -
  a format change must never invalidate finished builds.
- build_qc: dip sampler skips deliberately-flat beats on rate variants
  (weave-index parity) - otherwise a correct every-2nd-beat build
  would fail QC for having flat atoms. Reports/sheets now carry the
  dip tag (BUILD_QC_w50.md etc.) so variants don't overwrite.
- run_all: per-variant state files (state<dip_tag>.json) - a shared
  state made every variant look stale after another ran.
- get_mask cache key now includes floor (was width-only; a floor bump
  would have silently reused stale-depth masks).

## 2026-12-03 - Keeper locked: half-width dip @ 1.15x (v1.3.6)

- User picked from the two quads: HALF WIDTH strobe + 1.15x timescale.
  config.json now carries dip.width=0.5 and speeds=[1.15] (winner-only
  build).
- lib.dip_multiplier_expr (geq string) replaced by
  dip_multiplier_value (pure per-frame values) + write_mask_video
  (exact 2x2 rawwriter) - single source of truth for dip shape, no
  expression-syntax risk; get_mask cache keys now include width so a
  half-width run can never reuse a full-width mask.
- NEW recipe stamp (lib.recipe: dip+bpm+fps+encoder) written as
  build.recipe.json by s05; both the s04 cutting guard and the s05
  skip-check now require recipe match, not just plan match. Without
  this, a dip-shape change was invisible to the guards (the frame
  plan doesn't encode the dip) and the chain would have silently
  reused the old full-width build.
- Full-width builds (previous config) preserved at
  M:\hyperporn_fullwidth_builds_20261203\ before the rebuild.
- test_dip_multiplier_width locks depth/width independence (odd-length
  exact-trough case; even lengths have no frame at the exact center -
  the first test run caught that nuance and was corrected).

## 2026-12-03 - Timescale quad tool (v1.3.5)

- pipeline/qc/timescale_quad.py: 2x2 compare of the speed axis with the
  half-width dip locked in: 1.0x / 1.15x / 1.25x (build candidates) +
  1.5x probe (labeled as such; uses s01's exact setpts=PTS/speed,fps=60
  so it previews a real 1.5x build). Tiles content-aligned at original
  t=60s; faster tiles consume proportionally more content in their 30s
  window - that IS the timescale difference. Dip depth verified
  identical across tiles (min luma 11.2-13.3, same half-width mask -
  the dip lives in the output timeline, same 140 BPM grid at all speeds).
  Outputs: variants/ts_quad_1080p.mp4 + ts_quad_preview.gif + tiles.

## 2026-12-03 - Dip intensity variants quad tool (v1.3.4)

- Rebuilt builds verified chroma-clean (min/max channel 0.34-0.88 vs
  green bug's 0.03) - v1.3.3 recovery complete.
- pipeline/qc/dip_variants.py: renders the same 30s segment four ways
  into a labeled 2x2 quad (+ per-tile mp4s + preview gif): ORIGINAL,
  HALF DEPTH (floor 0.594), HALF WIDTH (narrower trough), HALF RATE
  (every 2nd beat) - the three independent intensity axes of the dip.
  Masks are numpy rawvideo (exact multipliers) multiplied through the
  tested s04 MASK_FC. Luma fingerprints: orig min 11.3 / depth 32.9 /
  width 13.3 / rate 11.3 - exactly the designed pattern.
- drawtext gotcha: this ffmpeg build splits on the drive-letter colon
  in fontfile paths even inside quotes/backslash-escapes. Colon-free
  workaround: copy the font beside the outputs, run with cwd, reference
  by bare filename.

## 2026-12-02 - CRITICAL: green-build color bug (v1.3.3)

- Root cause: s04's fast-path mask multiply blended in yuv420p (blend's
  format negotiation silently ignores rgb24 arms - packed rgb24 is not
  a blend format), multiplying the offset-encoded chroma planes by the
  mask's neutral 128 -> chroma halved around zero -> solid red measured
  (0,42,0), white (0,122,0). Exactly the failure PIPELINE.md warns
  about ("multiply in RGB (format=gbrp), never YUV"); the v8 builders
  obey it, the new fast path regressed.
- Caught by contact-sheet visual review (user); luminance-only dip QC
  could never see it - dip ratio was healthy at 0.20-0.27 on green
  builds. Lesson: brightness metrics are chroma-blind; always eyeball
  extraction frames, and lock filtergraph color with solid-color tests.
- Fix: MASK_FC now forces format=gbrp on both blend arms (matrix-tested:
  red->(50,0,0), white->(51,51,51) = mathematically exact multiply).
  tests/test_pipeline.py::test_mask_multiply_color runs solid red/white
  through the real MASK_FC so this can never recur silently.
- Re-cut required: chroma destroyed in all blend-path atoms (not
  repairable - red and white collapse onto the green axis). Green builds
  moved nondestructively to M:\hyperporn_green_builds_backup_20261202\.
  State entries for atoms/assemble/build_qc invalidated; re-cut ~5h.
- Retimed sources verified clean (bug was s04-only); old episode
  builders (build_episodes/v8_full/v9_extend) verified safe (gbrp).

## 2026-12-01 - Atom-cutting performance fix (v1.3.2)

- s04_atoms.py: killed the O(n^2) seek bug (output-seek re-decoded each
  clip from frame 0 per atom; 19.7s deep into a clip). Now input-seek
  first with frame-count verification + automatic output-seek fallback
  (the documented input-seek drift affects raw 4K sources, not our clean
  retimed clips; fallback keeps it bulletproof).
- s04_atoms.py: dip filter moved from full-res geq (13.3s/atom) to a
  cached 2x2 mask video multiplied via compiled blend (0.6s/atom,
  identical math - the dip is spatially uniform). 22x filter speedup.
- Net effect: atom cutting ~2/h -> ~3,900/h (measurements in-session);
  the full three-speed run went from "months" to hours.
- run_all.py: chain driver with per-stage fingerprints (config+sources
  hash) so reruns skip completed stages; all heavy work BelowNormal.
- s03_beatgrid.py / s05_assemble.py: minor robustness for the chain
  driver (config plumbing, fewer hard-coded paths).

## 2026-11-30 - Neutral naming sweep (v1.3.1)

- Filenames and note wording neutralized across both checkouts (154/137
  renames, ~110 text files): pool A/B sources, bed_mix audio, audio_src/,
  framecheck clip codes, v8_autodj/v8_bedmix/v9_extended finals,
  archive/scripts scrubbed. Original title catalog values rewritten in
  new_videos.json/new_sm.json. Paths/URLs kept accurate on purpose.
- mux_v8_hypno.py -> mux_v8_bed.py (identifiers fixed: pool_b/bed_audio).
- upscale_max.py: RAM gate (ram_wait) + 3x per-segment retry + queue
  survives clip failures (OOM-resilient restart 2026-11-30).
- parse_pi.py (archive): fixed pre-existing escaped-quote syntax error.

## 1.3.0 — 2026-11-26 — Roast cleanup, governance docs, QC/tests
- Coordinated via Edge CDP :9222 with muse.ai (Bobbi), ChatGPT, Gemini
  (markers HPN-COORD/ROAST-1126, identity "[model in harness in cwd]").
  ChatGPT verdict: KEEP the project, KILL the uncontrolled optimization
  loop. Gemini was still web-searching at commit time; Bobbi had not
  yet replied - both threads carry the same prompt for later harvest.
- Fixes landed: A/B quality gate (`AB_TEST.md`: x2 VMAF 77.8 vs max
  43.3 against lanczos ref, with the interpolation caveat recorded);
  76 scripts archived to `archive/scripts/` (15 canonical remain);
  `qc_check.py` + `QC_REPORT.md` (all episodes fold 0.17-0.18);
  `tests/test_pipeline.py` (5 tests, all passing); `VISION.md`,
  `MEMORY.md`, `DEPLOY.md`, `IDEAS.md`, `STORAGE.md` added;
  `ROADMAP.md` rewritten with a Definition of DONE; heavy jobs
  pinned to BelowNormal priority.
- Ultramix ep3 rebuilt fixed (`ultramix_ep3_1080p60.mp4` is now the
  locked-mask build; drifting original backed up on M:).

## 1.2.0 — 2026-11-23 — Catch-up, new-video catalog/rename, v9 extension
- Reviewed prior Muse sessions plus Antigravity session `5d99ed74` and both
  checkouts (`G:\hyperporn`, `~/workspace/hyperporn`); see
  `CATCHUP_2026-11-23.md`. Fast-forwarded G to `origin/main` (`0e1d2e0`).
- Upscaling corrected: Topaz 4K60 was never run on a full master
  (watermarked, ~42 d on GTX 1060); the settled free path is Real-ESRGAN
  (A/B verified, no watermark, ~110 d at 4K — 1080p/chunks only).
- 15 videos added 2026-11-19/20 cataloged (`NEW_VIDEOS.md`,
  `new_videos.json`, `catalog_new_videos.py`) and renamed to `ext01..ext15.mp4`.
- `build_v9_extend.py`: prior processes applied to the new MVs (720p60,
  GOP 26, strobe mask, own audio AAC 192k) and appended to the v8 master
  → `v9_extended.mp4` (media git-ignored, local only).
- `.gitignore`: `tools/` (downloaded ffmpeg) now ignored.

## 1.1.0 — 2026-11-07 — Repository sync & v8 pipeline consolidation
- Merged v8 SM pipeline into `main`: `build_v8_full.py`, `mux_v8.py`,
  `rebuild_v8_smtrims.py`, `make_trim_sheets(2).py`, `probe_sm_trims.py`,
  `verify_trim_sheets.py`, plus `sm_trim_report_v8.json` and
  `framecheck/trimcheck/` verification sheets.
- Retired `intermediates/poolA_parts4/` (consumed into `poolA_gop26_v2.mp4`);
  current parts live in `intermediates/poolA_parts5/`.
- Policy: databases (`catalog.db`, `hypernexus.db`) and memory/sessions are now
  tracked; machine-local `.stfolder/` markers are ignored.
- Batch scripts (`run_topaz_*.bat`) verified — absolute paths match current layout.
- `backup/wip-leader-sync-20261107` reviewed: only a Syncthing marker, not merged.

## 1.0.0 — 2026-11-07 and earlier
- Full creation pipeline documented (`PIPELINE.md`, `PROJECT_BRIEF.md`).
- Topaz 4K60 upscale stage (`TOPAZ_4K_UPSCALE.md`, `upscale_topaz.py`).
- bed v5 audio builds, GOP26 intermediates, strobe/liveset-60fps tooling.

## 1.3.1 - 2026-11-26 - Roast fixes round 2
- ROAST_FIXES.md consolidates ChatGPT+Gemini roasts; Gemini BPM drift verified by measurement (beds ~138-147, not 140 - grid never kick-locked; fix needs measured tempo, user decision).
- preflight.py (Gemini #6) PASS; vram_wait() VRAM backoff in upscale_max.py (Gemini #7).
