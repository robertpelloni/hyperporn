# ROADMAP (rewritten 2026-11-26 after the ChatGPT/Gemini roast cycle)

## Done
- v8 masters (autodj + bed-audio, 646,464f) and v9 extended cut (1,711,400f, 7.92h)
- Ultramix ep1/ep2/ep3 at 1080p60 (1,494,948f total, 6.92h), ep3 rebuilt with locked mask timestamps
- Source pools organized (_sm 32 deduped / _ai 21), trims + dedupe verified perceptually
- _up1080 x2 library 49/53; _max1080 maximal tier started (10/53 at rewrite time)
- Storage relieved via M: junctions; episodes all in G:
- Roast cleanup: 76 scripts archived, tests + QC report added, A/B decision gate recorded
- Speed/BPM pipeline (pipeline/, v1.3.2-v1.3.7): s01-s05 chain (retiming, manifest,
  beat-grid, atoms with triangular dip, concat assemble) + build_qc; atom cutting
  1500x faster after the seek+blend perf fix; recipe-stamped builds (guards can't
  reuse stale-recipe output); dip knobs = floor/width/every + speed, all renderable
  via quads first (dip_variants.py, timescale_quad.py) then full builds
  (render_variants.py, resumable, out_key-isolated per recipe)
- Keeper delivered: half-width dip @ 1.15x, BPM 140 (builds/1.15x_bpm140_w50,
  157,700f, recipe-stamped, chroma-verified). Green-bug incident (v1.3.3)
  fixed and locked by test_mask_multiply_color - blend multiply needs gbrp
  on both arms (MEMORY.md "THE blend COLOR TRAP").
- 2GB distribution tooling (dist_2gb.py): size-targeted + frame-verified +
  VMAF-audited encodes; after_pid.py sequences heavyweight GPU jobs

## Definition of DONE (ChatGPT fix #10)
The project is DONE when: (1) _max1080 queue finishes or is explicitly frozen by the user,
(2) episodes are either accepted as-is or rebuilt from the max library by user choice,
(3) tests + QC pass, (4) docs and git are clean and pushed. No new enhancement tier
starts without a benchmark + A/B gate (AB_TEST.md).

## Next (ranked)
0. REBOOT the box when the chain pauses naturally: lands the system-
   managed pagefile (registry-set 2026-12-08) AND clears 3 unkillable
   zombie ESRGAN processes (crashed 2026-12-09 12:34, stuck in the GPU
   driver - survive taskkill /F; suspected VRAM hogs on the 3GB card).
1. User picks/blends among keeper + dip variants (w50/w100/w100e2/w75) once
   render_variants.py finishes - record pick in AB_TEST.md (veto rule: quads first)
2. Finish or freeze the _max1080 queue (tail: drip1/ext05/ext06/pool-B; or one rented-GPU day - IDEAS.md)
3. 2GB distribution variants: 3/4 SHIPPED 2026-12-04 (keeper build_2gb +
   ep1 + ep2 in G:\hyperporn\dist, each frame-verified + size-targeted);
   ep3's cut is correct but was failed by a lying container header
   (470132 claimed vs 470116 decodable) - frame arbitration landed
   (v1.4.0) and is settling it. If (1) picks a different recipe,
   re-run dist_2gb for the chosen build only
4. Optional episode remasters from the max library; optional strobe-free variants (mask-depth flag)
5. Manifest-driven single pipeline + content-addressed stage cache (ChatGPT #2/#3) - partially done (run_all fingerprints + recipe stamps)
6. Git lock resolution when the external holder releases (resync main index)
7. vendor/topaz-ffmpeg upstream sync (measured 2026-12-09: 4,229 commits
   behind FFmpeg/FFmpeg master, 1,019 fork commits - mostly Azure/conan/
   packaging tooling). A test merge conflicts in 64 core files, so this
   is a scheduled batch-merge project (the fork's own history shows
   'merge: upstream/master - N new FFmpeg commits' style syncs), not a
   drive-by. Cherry-pick fork features forward; never resolve 64 files
   without the icx/conan build to verify.

## Layout
Single repo with three pinned submodules under `vendor/` (ComfyUI,
sd-scripts, topaz-ffmpeg - initialized 2026-12-09 at their recorded
commits; the C: checkout carries parallel copies). `vendor/topaz-ffmpeg`
is a fork of FFmpeg/FFmpeg (see Next #7 for its sync plan). See
STORAGE.md and DEPLOY.md for the working layout.
