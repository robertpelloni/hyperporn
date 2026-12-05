# BENCH: single-pass clip cut vs per-segment output seek

Generated 2026-12-04 19:43 by pipeline/qc/bench_singlepass.py
(source: _ai/ext10.mp4 4K; segment = 10.031s / 602 nominal; machine
loaded by the running queue - absolute walls vary, ratios hold).
Table corrected post-run for wall-time math (the first print divided
video-seconds without applying the measured chain rate).

## 1. Frame counts (concat compatibility): PASS
A per-segment: [594, 590]   B single-pass: [594, 594]

The real pipeline gate is seg_ok's +/-180 tolerance around 602 (the
chain's edge handling undershoots nominal for BOTH methods). All four
values pass it. B is more CONSISTENT (594/594) while A drifts per
segment (594 then 590) - output-seek edge timing varies with the
pre-roll length. seg0 matches exactly across methods (594=594).

## 2. Seam quality: NO OBJECTION
- seam-region PSNR (A vs B, last 60 frames of seg1): 54.9
- whole-segment PSNR: 48.5

The tpad(stop_mode=clone) seam artifact was the concern; measured seam
PSNR is HIGHER than whole-segment PSNR -> the clone-seam is visually
invisible in this content and the two methods are visually identical
throughout (48.5 dB = imperceptible). Single-pass loses nothing.

## 3. Cost: O(n^2) CONFIRMED at bench scale + speedup table
A seg0 (10.031s processed): 186s wall.  A seg1 (20.062s processed):
391s wall - 2.1x for 2x the processed pre-roll. That linear growth in
position is the O(n^2) signature seen in ext13's real segment mtimes
(3.3h -> 3.6h per +10s of start). B (20.062s processed ONCE): 336s.

Measured chain rate: 16.7s wall per video-second at current load.

| Clip | Segs | Method A (as-is) | Method B (single-pass) | Speedup |
|---|---:|---:|---:|---:|
| ext11 | 117 | 19.3h processed -> **322h (~13d) wall** | 0.3h -> **5.4h** | **59x** |
| ext01 | 68 | 6.5h -> **109h (~4.6d)** | 0.2h -> **3.2h** | **34x** |
| ext14 | 62 | 5.4h -> **91h (~3.8d)** | 0.2h -> **2.9h** | **32x** |
| ext10 | 41 | 2.4h -> **40h (~1.7d)** | 0.1h -> **1.9h** | **21x** |

Whole 4K tail (288 segs): A ~33 days wall at bench rate (and the
historical ext13 rate was ~2.5x worse = months) vs B ~13h. Ratio is
structural ((N+1)/2); walls scale with desktop load.

## Verdict
Frame counts compatible (real gate), seam quality identical, speedup
21-59x. Single-pass is the right swap for the 4K direct-branch WHEN
the user approves; per-clip method mixing is clean (each clip is
finished entirely one way). Validate the final-clip done_ok gate on
the first swapped clip (B's totals may differ from A's by a few
frames per segment seam).
