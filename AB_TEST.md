# A/B: is the maximal tier worth it? (ChatGPT roast fix #1)

Sample: `sm4.mp4` (720p30, 171 s), 20 s window at 60 s.
Reference for VMAF: source scaled lanczos to 1920x1080, fps=60
(duplication) — i.e. "do almost nothing" at the same spec.

| Version | VMAF vs lanczos ref | Encode cost (measured) |
|---|---:|---|
| `_up1080` (ESRGAN x2 -> 1080, dup 60) | **77.77** | ~2.3 min per 10 s segment |
| `_max1080` (ESRGAN x4 -> down 1080, interpolated 60) | **43.35** | ~15-19 min per 10 s segment |

Caveat (important): VMAF compares against a *duplicated-frame*
reference, so interpolated in-between frames are penalized for
differing temporally even when they look smoother to a viewer.
43.35 therefore does NOT prove the max tier looks worse; it
proves it diverges far more from the cheap version while
costing ~7x more per segment.

Decision gate (recorded in ROADMAP): the max queue continues
(it was an explicit user directive and its motion is the one
thing the x2 tier cannot do), but any *future* tier change
requires a fairer test first: VMAF-motion + a no-reference
sharpness metric on at least 3 content types, or a rented-GPU
trial. No new enhancement stage gets a multi-week queue on
extrapolation alone again.

---

# A/B: keeper pick - dip intensity x timescale (2026-12-03)

Method: two 2x2 quad renders of the same 30s content window
(pipeline/qc/dip_variants.py, pipeline/qc/timescale_quad.py) -
one axis at a time, eyeballed by the user.

| Axis | Candidates | Pick |
|---|---|---|
| Dip intensity | original / half-depth / half-width / half-rate | **half-width** (dip.width=0.5) |
| Timescale | 1.0x / 1.15x / 1.25x / 1.5x (probe) | **1.15x** |

Deliverable: pipeline/out/builds/1.15x_bpm140/build.mp4 (v1.3.6,
half-width dip @ 1.15x, BPM 140). Rationale: half-width keeps the
strobe's punch (same trough depth) while halving the time dark -
less eye fatigue than full-width; 1.15x adds motion energy without
the 1.25x sprint. Config knobs stay open (dip.width/dip.floor/
speeds[]) and every build is recipe-stamped, so re-picks are safe.

Veto rule (same spirit as the tier gate above): any future dip or
speed change gets a quad render first, then a keeper re-pick -
no rebuilding on extrapolation alone.

## Real-build confirmation quad (2026-12-04)

The 12-03 pick above was made from SYNTHETIC tiles (dip_variants.py).
Now that all four full-length builds exist (w50 keeper / w75 / w100 /
w100e2, all 157700f frame-exact), pipeline/qc/build_quad.py renders
the same 2x2 comparison from the REAL builds - same window in every
tile (shared weave plan = same content; the dip is the only
variable):

- pipeline/qc/variants/builds_quad_1080p.mp4 - 30s at full speed
- pipeline/qc/variants/builds_quad_slowmo.mp4 - 4s at 0.25x (the
  width axis is a blink at full speed; slow-mo makes 13f vs 6f of
  dark visible)

Self-check PASS (60fps tile sampling; fixed an aliased-at-2fps bug):
pulses w50/w75/w100 ~equal (~70 beats) and w100e2 = half (38) - rate
axis; dark duty 0.343 < 0.421 < 0.474 for w50 < w75 < w100 - width
axis. Tiles proven labeled correctly.

The keeper pick stands UNCHANGED until the user eyeballs these and
rules (quads-first veto). If the pick moves to another recipe (or a
blend), re-run dist_2gb for the chosen build only.
