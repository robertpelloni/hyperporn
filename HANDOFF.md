# HANDOFF - 2026-12-09 - AUTONOMOUS ORCHESTRATION PASS + x2 SWEEP LIVE (v1.5.3)

## State at handoff
- poolB_src tier cut mid-flight: 232/539 segs at 15:50. x2 from seg 165
  (USER DECISION 2026-12-09: x2 over x4 for 540p - the 164 x4 segments
  are kept and the quality seam sits ~27 min into the clip). Pace tracks
  workstation load: ~2 min/seg overnight, 8-10 min/seg under daytime
  contention. Do not trust a single pace sample for ETA math.
- Chain self-heals: schtask `hyperporn-fullchain` restarts the bat every
  15 min (IgnoreNew, no execution limit). An UNIDENTIFIED external killer
  hit it 3x on 12-09 (2 silent python terminations + 1 console Ctrl+C;
  Task Scheduler operational log disabled so attribution failed).
- realesr-animevideov3-x2.bin was MISSING from the install (only the
  .param skeleton + x4 weights): ESRGAN crashed on model load
  (rc=3221226505, 0/300 frames, WER Event 1000 x3) and 3 instant retries
  looked like a corrupt segment. x2+x3 weights restored from the official
  realesrgan-ncnn-vulkan-20220424-windows.zip. Lesson: a .param without
  its .bin is a crash, not a warning.
- 3 zombie ESRGAN processes (crashed 12:34:29-12:35:11) are UNKILLABLE -
  `taskkill /F` is refused, they are stuck in the GPU driver post-crash
  and likely hold VRAM on the 3GB GTX 1060 (32 GPU contexts listed).
  Only a REBOOT clears them - the same reboot that lands the system-
  managed pagefile. This is the highest-value maintenance action.
- Git: main at 0690081+ (v1.5.2), pushed. 172 extracted content frames +
  2 .pid files untracked per VISION ("public repo carries code and docs,
  never media or frames"); files preserved on disk, but they remain in
  PUSHED HISTORY - a filter-repo purge would rewrite public history and
  force-push, so it is a USER DECISION.
- Submodules initialized at pinned commits (vendor/ComfyUI, vendor/
  sd-scripts, vendor/topaz-ffmpeg). Fork sync measured 2026-12-09:
  4,229 commits behind FFmpeg/FFmpeg master with 1,019 own commits
  (Azure/conan/packaging tooling). A test merge conflicts in 64 core
  files -> scheduled as ROADMAP Next #7 (batch-merge with build infra),
  never a drive-by resolution.
- Secrets sweep clean (no keys/tokens in tracked text; keyword hits are
  lyrics + prose). `pi_tail.txt` is session-log debris tracked in the
  public repo (no secrets) - user call whether to untrack.
- Multi-model consensus BLOCKED on user input: the muse.ai tab serves
  the logged-out landing page, no ChatGPT/Gemini tabs exist (37 tabs
  audited), and the HyperNexus session bus is empty. The prepared debate
  prompt is `pipeline/qc/HPN-CONSENSUS-1209.md` - paste it into the HPN
  Muse thread once the lane is up and fold the verdicts into ROADMAP.

## What the next session should do
1. Chain health: `schtasks /Query /TN hyperporn-fullchain` +
   `tail pipeline/qc/full_chain.log`. The 15-min tick revives anything
   dead; a frozen log + no python = waiting on the tick.
2. REBOOT at the next natural pause (or any kill window): clears the 3
   unkillable zombie ESRGANs and lands the pagefile fix. Expect the
   segment pace to recover toward ~2 min/seg afterwards.
3. Run HPN-CONSENSUS-1209.md through muse.ai when logged in.
4. After stage 4: previous handoff's steps still stand (user eyeballs
   the 6 builds + beds -> AB_TEST.md; then update
   test_weave_plan_totals for the new grids).

---

# HANDOFF - 2026-12-07 - CHAIN RECOVERY + FULL-MATERIAL BUILD RUN (v1.5.1)

## State at handoff
- One unattended chain is doing everything (schtask `hyperporn-fullchain`,
  pipeline/qc/chain_full_builds.bat, log pipeline/qc/full_chain.log,
  done marker pipeline/qc/full_chain.done). Stage 1 retiming prep is
  running (19:52+); stage 2 poolB_src tier cut is the ~31h pole; stage
  3 re-retimes stragglers + poolB_src; stage 4 render_variants builds
  1x + 1.05x x w50/w100/w100e2 and muxes the 140 BPM bed onto each.
- USER DECISIONS 2026-12-07: (1) build the 50-clip material - wait for
  poolB_src, drip1/ext05/ext06 stay out; (2) fix the paging file (I
  set C: to system-managed; the UAC prompt needs their click and the
  change lands on next boot).
- Why the 12-06 chain died (both crashes had one root cause: the box
  ran out of COMMIT SPACE): s01 died on an ffprobe spawn failure with
  its traceback swallowed by run_all's capture_output (rc=1, no
  cause), and ESRGAN seg10 died 0xC0000005 in the poolB cut. Fixes
  landed: s01 per-clip try/except + freshness-aware verify-skip (a
  retimed clip must be newer than its source - frame verify is
  content-blind and would have kept pre-shadow-fix colors and old-tier
  ext07/ext12/magnific forever), run_all logs stage stderr tails,
  render_variants tolerates a not-yet-existing beatgrid at seed time,
  upscale1080 retries each segment 3x.
- Storage re-plan (STORAGE.md): atoms + builds junctions -> C: (1.1TB
  free). 6 full-material builds + beds ≈ 350GB; the 12-05 targets
  (I: 87GB / L: 52GB) could not hold it. retimed stays on D: (85GB).
- Tests: 13/13 green at handoff. test_weave_plan_totals still locks
  the OLD 18-clip beatgrid totals - it MUST be updated once the new
  1x/1.05x grids land (intentional drift, TODO notes it).

## What the next session should do
1. `tail pipeline/qc/full_chain.log` + `schtasks /Query /TN
   hyperporn-fullchain` to see where the chain is. All stages are
   verify-skip resumable: re-running the bat continues, never
   restarts. If stage 2 died twice in a row, check commit space first
   (`Get-CimInstance Win32_OperatingSystem | select FreeVirtualMemory`)
   before touching code.
2. When stage 4 finishes: user eyeballs the 6 builds + beds -> pick or
   blend -> AB_TEST.md (veto rule: quads first).
3. After the new beatgrids exist: update test_weave_plan_totals with
   the new expected atom totals, run pytest, commit.
4. Deferred: _sm/_ai rename to neutral codes (only after the queue
   drains); episode rebuild from the up1080 library; the max tier
   stays frozen until full Topaz works.

---

# HANDOFF - 2026-12-03 - KEEPER DELIVERED + VARIANTS GRINDING (v1.3.7)

## State at handoff
- THE deliverable is done: pipeline/out/builds/1.15x_bpm140_w50/build.mp4
  (renamed from 1.15x_bpm140 when out_key naming landed - recipe guards
  picked it up with zero re-cutting)
  - half-width dip (dip.width=0.5) @ 1.15x speed, BPM 140
  - 157,700 frames (exact vs weave plan), 2628s, 10.47GB
  - build.recipe.json stamps dip+bpm+fps+encoder (guards verified;
    recipe_match normalizes old-format stamps so they still match)
  - chroma CLEAN (min/max 0.53-0.89), dip signature verified
    (median luma 94.2 = half-width), contact sheet eyeballed - natural
    colors, no green cast.
- Pick supported by two quad viewers (pipeline/qc/variants/):
  quad_1080p.mp4 (dip axis: depth/width/rate) + ts_quad_1080p.mp4
  (timescale axis: 1.0/1.15/1.25/1.5x) - user chose half-width + 1.15x.
- AUTONOMOUS CHAIN RUNNING (all BelowNormal):
  1. render_variants.py (PID 110672): full-length dip variants
     w100 / w100e2 / w75 -> builds/1.15x_bpm140_w{100,100e2,75}.
     w100e2 seeds dipped atoms from w100 by copy (byte-identical:
     `every` only selects WHICH atoms dip), share-source runs with
     purge off, driver reclaims post-seed. First w100 atoms verified
     full-width signature (median 29-67 vs keeper 94).
  2. after_pid.py (PID 23292): fires dist_2gb.py when (1) exits -
     2GB cuts of keeper + 3 episodes (size-targeted, retry-to-target,
     frame-verified, VMAF-spot-audited). Episodes land ~1.7-1.9 Mbps
     (that IS 2GB for 2.4h of 1080p60; keeper ~6 Mbps comfortable).
- Backups (zero-loss): full-width builds at
  M:\hyperporn_fullwidth_builds_20261203\; green-bug builds at
  M:\hyperporn_green_builds_backup_20261202\. Delete the green set only
  after user confirmation.
- _max1080 queue still RUNNING separately (resumable).

## Key standing lessons (see MEMORY.md for detail)
- blend multiply needs format=gbrp on BOTH arms (green-bug incident).
- Luminance QC is chroma-blind: always eyeball extraction frames.
- Recipe stamps (build.recipe.json) make config changes safe: guards
  can't reuse stale-dip builds.
- Input-seek + 2x2 mask blend = 1500x atom speedup.

## Next actions
1. When chain completes: user eyeballs keeper + w100/w100e2/w75 + dist
   cuts -> pick or blend (knobs combine freely) -> AB_TEST.md.
2. dist_2gb runs pre-emptively on current recipes; if (1) picks a
   different recipe, re-run dist_2gb for the chosen build only.
3. User confirmation -> delete green-build backup.
4. ROADMAP 'Definition of DONE' leftovers: episode acceptance/rebuild
   choice; _max1080 finish-or-freeze.
5. Optional: scene-snap A/B (only if user wants it).

---

# HANDOFF ADDENDUM - 2026-12-04 17:20 - ALL VARIANTS DONE + QUEUE RESTARTED (v1.4.0)

(Verified by pi session --C--Users-hyper-workspace-hyperporn--; the
state below supersedes the 12-03 state above where they differ.)

## DONE - all four builds frame-exact + QC'd (pipeline/qc/BUILD_QC_*.md)

| Build | dip recipe | Size | Frames | Verdict |
|---|---|---|---|---|
| w50 (KEEPER) | width 0.5 | 10.47GB | 157700f (exact) | OK (user-picked) |
| w100 | width 1.0, every 1 | 10.4GB | 157700f (exact) | OK |
| w100e2 | width 1.0, every 2 | 10.11GB | 157700f (exact) | OK |
| w75 | width 0.75 | 10.53GB | 157700f (exact) | OK |

- Recipe stamps verified for all four (floor 0.188 center; width/every as named).
- Share-purge guard worked as designed: w100 atoms survived until w100e2
  seeded from them, then purged only after build verification.
- Storage split holds (junctions verified healthy 17:12): atoms ->
  C:\hyperporn_variant_work\atoms, builds -> G:\hyperporn_variant_work\builds.
  Free: C: 43.7GB / G: 30.2GB / M: 32.3GB.
- 10/10 tests pass (re-verified after the v1.4.0 arbitration change).

## Running NOW
1. _max1080 queue RESTARTED ~17:15 (PIDs 40028 python + 48292 ffmpeg,
   by the muse/pi session's waiter). Live log is
   G:\hyperporn\upscale_max2.out.log (NOT upscale_max.log - that is a
   stale artifact of an old stdout redirect; log() only prints).
   Restart verified correct: 16 clips "exists, skip" at 17:15:16, then
   MAX ext13.mp4 3840x2160 dur=300s resumed at seg 29/30 (28 segments
   verify-skipped instantly). QUEUE PERF TRUTH: the 4K direct-branch
   uses output seek (documented frame-exactness choice - input seek
   drops 8 frames on ext12-class sources), which decodes the pre-roll
   every segment: seg 26->27->28 took 3.3h/3.6h each, cost growing
   with segment start = O(n^2) per clip. ext13 seg 29 (the last)
   started 17:15, ETA ~21:20. Remaining ~36 clips at this rate =
   weeks; the ROADMAP finish-or-freeze decision should weigh a
   single-pass clip cut (one decode + one minterpolate + split/trim
   per segment = O(n), frame-exact by construction, but changes the
   queue's cutting strategy mid-grind - user's call).
2. dist ep3 arbitration (PID 19552 + ffprobe 25056, since 15:19): still
   decoding (6500s+ CPU at 17:15) - full decode-count settling header
   470132 vs decodable 470116. Expected: the existing 1.71GB cut PASSES
   (the header was lying) or a frame-exact re-encode. Verdict lands in
   G:\hyperporn\pipeline\dist_2gb.log. No waiter attached - check that
   log before assuming either outcome.

## Dist cuts (G:\hyperporn\dist)
build_2gb 1.85GB OK | ep1 1.95GB OK | ep2 1.94GB OK | ep3 1.71GB (arbitration pending)
If the pick != w50 keeper: re-run dist_2gb for that build only.

## NEXT: user eyeball session (only blocking item)
Compare keeper w50 vs w75 vs w100 (WIDTH axis) vs w100e2 (RATE axis) +
the 4 dist cuts; contact sheets + quads in pipeline/qc/ and
pipeline/qc/variants/; record pick in AB_TEST.md (veto rule: quads first).

## Then
- User confirmation -> delete M:\hyperporn_green_builds_backup_20261202,
  prune stale logs + the drifting ep3 .bak.
- ROADMAP 'Definition of DONE' leftovers: episode acceptance/rebuild;
  _max1080 finish-or-freeze.
- Deferred until queue drains: _sm/_ai rename to neutral codes.

## Session archaeology (why the 12-04 chaos)
The 12:42 reboot killed every detached process mid-flight (w100e2 seed
crashed on M: 0-bytes = WinError 112, which masqueraded as a code bug).
Three harness sessions worked this since: opencode (storage split,
v1.4.0 arbitration, docs), a muse/pi session (chain restart 15:17,
queue-restart waiter 17:15), this pi session (verification + this
addendum). No collisions - verify-skip + recipe-stamp guards made
every restart idempotent.

## FINISH-OR-FREEZE decision brief (2026-12-04 19:00, measured)

Queue tail sizing (all verify-skip resumable, nothing lost either way):
53 clips total, ~16 done. The remaining PAIN is the 4K direct-branch
(ext01/10/11/14 = 288 segments; ext13's last seg running now). The
4K branch cuts with OUTPUT seek (frame-exact choice), which re-decodes
+ re-interpolates the pre-roll per segment: cost grows with segment
start (recent ext13 segs: 3.3-3.6h wall EACH, incl. contention).

- FINISH AS-IS: 288 segments x growing pre-roll = MONTHS (ext11 alone
  = 117 segs; extrapolates to ~2-3 months per big clip).
- FINISH + single-pass clip cut (recommended if finishing): one
  decode + one minterpolate pass per clip, split/trim into the same
  segments = O(n) and frame-exact by construction (no seeks at all -
  strictly better than the current exactness argument). Same segment
  outputs, concat unchanged. Cost = segment-proper work only:
  ~288 x 25-40 min = ~6-8 days for the whole 4K tail. Implementation
  gated per ROADMAP: benchmark first (2s slice), then swap the 4K
  branch's per-segment cut for the single-pass; per-segment verify
  (seg_ok) still gates each output.
  UPDATE 2026-12-04 19:45 - BENCHMARK DONE (pipeline/qc/
  BENCH_SINGLEPASS.md): O(n^2) confirmed at bench scale (seg0 186s vs
  seg1 391s = 2.1x for 2x pre-roll). Frame counts compatible with the
  real seg_ok gate (A [594,590] vs B [594,594] - B more consistent);
  seam quality identical (PSNR 54.9 seam vs 48.5 whole - the tpad
  clone-seam is invisible, no quality objection). Measured speedups:
  ext11 59x, ext01 34x, ext14 32x, ext10 21x. Whole 4K tail: A ~33d
  (bench rate) / months (historical rate) vs B ~13h. Await user
  approval to implement the swap (per ROADMAP gate).
- FREEZE: stop now; the 16 done clips + ep1-3 finals stay deliverable.
The non-4K tail (ESRGAN branch: _sm + magnific + ext02-09/15) has NO
pre-roll waste and is unaffected by the choice.
Also on the table (IDEAS.md): rented-GPU day for the max tier.
ep3 dist: SHIPPED 2026-12-04 19:21 - dist tier is 4/4 (build_2gb +
ep1 + ep2 + ep3, all frame-verified + size-targeted). The arbitration
took three counting methods to find truth: the source has 470132
packets but 470115 DISTINCT PTS (17 dup timestamps at chunk-assembly
seams); a player collapses dups, so the timeline is the truth and the
470116f cut preserves it (v1.4.2 counts distinct PTS at the demux
layer - seconds, not a 2h decode; cache namespace bumped so stale
method results can't poison later checks).

---

# HANDOFF - 2026-12-02 - GREEN BUILD BUG FIXED, re-cut running (v1.3.3)

## State at handoff
- CRITICAL bug found via contact sheets (thanks user): s04's fast-path
  mask multiply blended in yuv420p -> chroma halved -> all three
  builds green. ROOT CAUSE + fix in CHANGELOG v1.3.3 and MEMORY.md
  ("THE blend COLOR TRAP"). Fix: format=gbrp both blend arms
  (s04_atoms.MASK_FC), locked by test_mask_multiply_color (7/7 pass).
- Green builds preserved at M:\hyperporn_green_builds_backup_20261202\
  (1x 13.0GB, 1.15x 9.9GB, 1.25x 9.3GB). Safe to delete once user
  confirms replacements are good.
- RE-CUT chain RUNNING (PID 84072, BelowNormal, runall3.log): atoms
  stage re-cutting 18,851 atoms with gbrp filtergraph, then assemble
  + build_qc. Fresh atoms VERIFIED color-clean (min/max 0.52-0.80 vs
  bug's 0.03). ETA ~5h (v1.3.2 perf speedup still applies).
- state.json: atoms/assemble/build_qc entries invalidated deliberately
  (retiming/manifest/beatgrid preserved). build_qc runs via chain.

## Next actions (in order)
1. When chain exits: rerun `python pipeline/run_all.py` once if
   build_qc didn't run (watch_builds pattern), inspect BUILD_QC.md.
2. Regenerate contact sheets (pipeline/qc/contact_sheets.py) and
   EYEBALL them for color before declaring done - the whole point.
3. Sanity-check one solid-color region visually; then user picks
   keeper speed (1x/1.15x/1.25x) -> AB_TEST.md.
4. After user confirms: delete M:\hyperporn_green_builds_backup_20261202.

## Standing lessons (do not re-learn)
- blend multiply needs format=gbrp on BOTH arms (see MEMORY.md).
- Luminance QC is chroma-blind: always visual-check extraction frames.
- Input-seek + 2x2 mask blend = 1500x atom speedup (v1.3.2).

---

# HANDOFF - 2026-12-01 - Speed/BPM pipeline nearly done (v1.3.2)

## State at handoff
- `pipeline/run_all.py` chain (PID 79704, BelowNormal) driving
  retiming -> manifest -> beatgrid -> atoms -> assemble -> build_qc for
  1x/1.15x/1.25x at BPM 140. Atom progress at last check:
  1x 7061/7061 DONE, 1.15x ~5150/6140, 1.25x 19/5650 (starts after
  1.15x). ~2h to builds. Outputs land in pipeline/out/builds/
  {1x,1.15x,1.25x}_bpm140/build.mp4.
- When the chain exits: rerun `python pipeline/run_all.py` ONCE - the
  running instance predates the build_qc stage; fingerprints skip done
  stages so only build_qc executes. Then `python pipeline/qc/build_qc.py`
  output (BUILD_QC.md) is the comparison table. Pick keeper visually.
- _max1080 queue RUNNING separately (upscale_max.py, PID 38312,
  18/53 at handoff; sm4 seg 5/18). Resumable; do NOT move _sm/_ai
  sources while it runs.

## Key lesson (v1.3.2 perf fix)
- Atom cutting was ~2 atoms/h (would have taken months). Two causes:
  (1) output-seek re-decoded each clip from frame 0 per atom (O(n^2));
  now input-seek + frame-verify + output-seek fallback. (2) full-res
  geq dip cost 13.3s/atom; now cached 2x2 mask + compiled blend
  (0.6s). Net ~3,900 atoms/h (~1500x). Facts recorded in MEMORY.md.
- s05 weave plan regression-locked in tests/test_pipeline.py:
  1x=7061, 1.15x=6140, 1.25x=5650 atoms (18 clips: 11 pool A + 7 pool B).

## Next actions (in order)
1. After chain exit: rerun run_all.py (runs build_qc only) -> inspect
   BUILD_QC.md (all rows must be OK: frames == plan, dip ratio 0.10-0.55).
2. Visual keeper pick between the three speed builds (shots.py or
   spot-view); record in AB_TEST.md. Then optionally purge atom files
   (purge_atoms_after_build=true already frees them per successful build).
3. User-gated: logo/intro trim spots, strobe-free variants, scene-snap
   A/B (s05_snap_ab.py) - only after user reviews builds.

---

# HANDOFF - 2026-11-23 late - Ultramix episodes done, ESRGAN tier running (v1.2.0+)

Ultramix (1080p60, frame-verified): ultramix_ep1_1080p60.mp4 (G:, 512,408f, 8,540s),
ultramix_ep2_1080p60.mp4 (C: workspace checkout, 512,408f, 8,540s - G: was low),
ultramix_ep3_1080p60.mp4 (G:, 470,132f, 7,835.5s, batch-4 SM x ext07-11).
Rebuild: python build_episodes.py / build_episode3.py (scratch: C:\\hyperporn_ultra_work).
1080p60 library: PASS tier DONE (_up1080/, incl. ext15 fix for attached-pic streams);
AI/ESRGAN tier RUNNING via: python upscale1080.py ai  (resumable, frame-verified;
~21,100s of sub-1080 content at ~15x slow = multi-day background grind - rerun to continue).
SM pool deduped to 32 files (_sm/_dup/ quarantines 3). New SM drop-in: put files in _sm/,
then: python detect_trims_v2.py; python dedupe_newsm.py; python upscale1080.py ai.
Full state: CATCHUP_2026-11-23.md, UPSCALE_1080.md, NEW_VIDEOS.md, NEW_SM.md.

---

# HANDOFF - 2026-11-23 - Catch-up + v9 extension (v1.2.0)

Current state is in CATCHUP_2026-11-23.md (prior Muse + Antigravity
sessions, both checkouts, upscaling truth, SM-pool math). Finals on G:
v8_autodj.mp4 / v8_bedmix.mp4 (10,774.4 s) and
v9_extended.mp4 (v8 + ext01..ext15, 28,523.5 s, frame-verified).
New sources are ext01.mp4..ext15.mp4; original titles only in
NEW_VIDEOS.md. Rebuild/extend: python build_v9_extend.py (resumable;
segments in liveset60_v9_ext/). Upscaling: do not start a full 4K master
on the GTX 1060 - see the catch-up file.

---

# HANDOFF — 2026-11-07 — Repository sync & intelligent merge (v1.1.0)

## Step 1 — Upstream tracking & submodule sanitization
- `git fetch --all --tags`: clean, no new remote state.
- Upstream: none — `origin` IS `https://github.com/robertpelloni/hyperporn`; repo is not a fork, nothing to sync from a parent.
- Submodules: none — no `.gitmodules`, `git submodule status` empty. Working tree has no nested repos.

## Step 2 — Dual-direction merge engine
- Branches found: `main` + `backup/wip-leader-sync-20261107` (local and remote).
- `main` == `origin/main` (zero divergence).
- Backup branch inspected (`2f7ffd2`): single commit adding only `.stfolder/syncthing-folder-ae17ae.txt`
  (Syncthing folder marker). Fully redundant per protocol → NOT merged, left intact for retention.
- No feature branches with unique progress exist → no forward/reverse merges required, nothing cherry-picked, no conflicts.

## Step 3 — Cleanup, docs, build
- `.gitignore`: removed `*.db`/`*.sqlite` ignore (now tracking `catalog.db` 60KB, `hypernexus.db` 860KB);
  added `.stfolder/` ignore. Memory (`.hypernexus/`, `.mimocode/`) was already tracked — kept.
- Accepted deletion of `intermediates/poolA_parts4/list.txt` (whole dir consumed into `poolA_gop26_v2.mp4`;
  current parts are `poolA_parts5/`).
- Staged v8 pipeline scripts (7 new `.py`, all `py_compile` clean), trim report JSON, trimcheck sheets,
  sample frames, `performers.txt` images; plus `VERSION` (1.1.0), `CHANGELOG.md`, `ROADMAP.md`, `TODO.md`.
- Batch scripts: `run_topaz_*.bat` absolute paths verified against current layout — no changes needed.
- Build phase: NO full pipeline build executed — builds here are multi-hour ffmpeg/Topaz GPU jobs and the
  protocol forbids purging binaries. Validation = `py_compile` on all new scripts (ALL_COMPILE_OK) + `.bat` path check.
  No processes killed (none belonging to this session were running).
- Notable: `liveset60_v8/fade_chunk_01.mp4` is 0 bytes — next session should resume the v8 liveset from `chunk_list.txt`.

Layout update 2026-11-24: G: relieved - v9_extended.mp4 + hyperporn_v8_*.mp4 moved to C: workspace checkout; _up1080/ and _max1080/ moved to M:\hyperporn_media\ with junctions at their G: paths (scripts unchanged); episode scratch C:\hyperporn_ultra_work junctioned to M:\hyperporn_ultra_work. ultramix_ep2_1080p60.mp4 moved INTO G: - all 3 episodes now in G:\hyperporn. Frees: C 150GB, G ~77GB, M 156GB at move time.
