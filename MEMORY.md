# MEMORY - architecture & traits (maintained, not a session log)

- Canonical builders only in root (15 `.py`): v8/v9/episode
  builders, three upscale tiers, catalog/trim/dedupe tools.
  Everything iterated lives in `archive/scripts/` (see its
  README). Do not resurrect archived files; copy snippets.
- Two content pools: `_sm/` (32 deduped studio files) and
  `_ai/` (pool-B original + ext01-15 + magnific). `_sm/_dup/`
  quarantines perceptually-verified duplicates.
- Outputs: `_up1080/` (x2 tier, 49/53) and `_max1080/`
  (maximal tier, in progress) are junctions to
  `M:\hyperporn_media\`; episode scratch `C:\hyperporn_ultra_work`
  junctions to `M:\hyperporn_ultra_work`. Scripts use the
  G:/C: paths unchanged (see STORAGE.md).
- Finals: ultramix ep1-3 + v8 masters + v9 extended. Episodes
  are built from lanczos intermediates (UPSCALE_1080.md) - the
  ESRGAN libraries are per-clip deliverables, not (yet)
  episode inputs.
- Verification culture: ffprobe frame counts, fold ratios,
  aHash sequence matching, VMAF. `tests/test_pipeline.py`
  locks these facts; run it after any move/rebuild.
- Verify-skip is CONTENT-BLIND (2026-12-07): a frame-count verify
  happily reuses an output baked from the WRONG pixels - retimed
  clips cut while their tier file was being re-baked (shadow fix),
  or from a previous tier's source with matching frame counts.
  Cheap fix: skip only when the output's mtime >= its source's
  (s01_retime._fresh). Apply the same rule anywhere verify-skip
  reuses derived media.
- capture_output swallows tracebacks (2026-12-07): run_all ran
  stages with capture_output=True and logged only the stdout tail,
  so an uncaught exception arrived as a bare 'rc=1' with no cause -
  cost hours of misdiagnosis. Any orchestrator that captures a
  child's output MUST print the stderr tail on failure.
- Commit space is a real resource (2026-12-07): free PHYSICAL ram
  is not the limit - Windows commit (pagefile) was exhausted by
  Ableton/node/Tabby + three ffmpeg passes and surfaced as an
  ffprobe spawn failure and an ESRGAN 0xC0000005 mid-segment.
  When processes die with spawn errors or AV codes under load,
  check FreeVirtualMemory before debugging code. Heavy grinds run
  serialized; the pagefile is system-managed on C: after a reboot.
- ffmpeg seek semantics (learned the hard way, v1.3.2): output
  seek (`-i f -ss t`) decodes from frame 0 every call - fine for
  one-offs, O(n^2) for per-atom cutting (~2 atoms/h at scale).
  Input seek (`-ss t -i f`) is ~33x faster and exact enough on
  our self-authored retimed clips; always frame-count verify and
  keep an output-seek fallback for raw 4K sources (ext12 drift).
- Spatially-uniform per-frame filters (dips, strobes): do NOT
  evaluate `geq` at full res (13.3s/26f). Generate the multiplier
  as a tiny 2x2 `geq` mask video, then compiled
  `blend=all_mode=multiply` at full res (0.6s, identical math).
  22x speedup; masks cache per (length, position) in
  pipeline/out/atoms/_masks/.
- THE blend COLOR TRAP (v1.3.3 green-build incident): blend's
  format negotiation picks yuv420p EVEN when arms are format=rgb24
  (packed rgb24 is not a blend format) and multiplies the
  offset-encoded chroma planes by the mask's neutral 128 -> chroma
  halves around zero -> everything green (solid red measured
  (0,42,0)). ALWAYS force `format=gbrp` on BOTH arms of a
  blend multiply (see s04_atoms.MASK_FC, build_v8_full.py). Locked
  by tests/test_pipeline.py::test_mask_multiply_color (solid
  red/white through the real filtergraph).
- Priority is NOT I/O arbitration (learned 2026-12-03, cost ~2h): a
  multi-hour rate collapse that survived CPU-priority fixes was M:
  volume write contention - Windows derives I/O priority separately,
  so Idle CPU still hammers the disk. Diagnosis that cracked it:
  time the SAME code path manually (foreground) vs in-chain (low
  priority); a 2.5s-vs-15s gap on identical work = scheduling, not
  code. Also: workstation contention is real (Ableton/node/Tabby can
  hold 9+ cores) - active deliverables may run Normal; only true
  background grinders stay BelowNormal.
- Verify suspends/resumes empirically: this PowerShell build lacks
  Suspend-Process, and a naive echo printed "suspended" while the
  call had failed - processes kept running. pipeline/ps_hold.py
  (NtSuspendProcess) checks CPU deltas flatline after suspend. Never
  trust a lifecycle call without an observable effect.
- QC blindness lesson: luminance metrics (dip ratio, fold ratio,
  VMAF gray) CANNOT see chroma bugs - the green builds passed dip
  QC at 0.20-0.27. Always eyeball extracted frames (contact
  sheets) AND run solid-color filtergraph tests after any
  filter change.
- Disk-full masquerades as code breakage (2026-12-04, cost ~13h):
  M: hitting 0 bytes produced shutil CopyFile2 WinError 112 mid
  atom-seed and an ffmpeg spinning 2.3h on a 0-byte output - both
  looked like logic bugs to debug. When writes fail or stall, check
  free space on the volume the path RESOLVES to (junctions!) before
  touching code. Lossless recovery pattern: move the hot cache to
  another physical disk by copy -> byte-exact verify -> junction
  swap (see STORAGE.md 2026-12-04).
- Container nb_frames is a CLAIM, not a count (2026-12-04): ep3's
  header says 470132 but the file only decodes 470116 (encoder-tail
  metadata summed across concat chunks). The old verify was
  "frame-exact" against a lying header and failed a CORRECT dist
  cut. Ground truth = decode count (lib.probe_real_frames);
  dist_2gb.frames_agree settles disagreements lazily so the fast
  path stays fast. Preserve what the source DECODES.
- Git: media is ignored (plus regenerable QC output dirs); normal
  index commits since 2026-12-03 (the external index.lock holder
  era is over - `reset --mixed HEAD` verified no-op then).
- GPU is a GTX 1060 3GB: every AI stage must be benchmarked
  per-frame before a queue is promised. Heavy jobs run
  BelowNormal priority.
- Coordination lanes: Muse Code (this, G:), muse.ai sidechat
  (Bobbi), ChatGPT and Gemini tabs via Edge CDP :9222. Each
  identifies as "[model in harness in cwd on laptop]" and
  leaves markers (HPN-*) in-thread.
