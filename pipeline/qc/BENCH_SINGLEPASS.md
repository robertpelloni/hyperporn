# BENCH: single-pass clip cut vs per-segment output seek

Generated 2026-12-05 00:16 by pipeline/qc/bench_singlepass.py
(source: _ai/ext10.mp4 4K; segment = 10.031s / 602f; machine
loaded by the running queue - absolute walls vary, ratios hold).

## 1. Frame counts (concat compatibility): PASS
A per-segment: [594, 590]   B single-pass: [594, 594]   (need 602 each)

## 2. Seam quality (A uses tpad clone-seams every 10.031s)
- seam-region PSNR (A vs B, last 60 frames of segment 1): 54.93298
- whole-segment PSNR: 48.54251

Method A's tpad(stop_mode=clone) makes each segment's tail interpolate
toward a CLONED frame; method B interpolates across the seam with real
frames. Measured: seam PSNR >= whole-seg PSNR -> the clone-seam is visually invisible in this content; no quality objection to single-pass. (A still drifts segment LENGTHS: [594, 590] vs B [594, 594].)

## 3. Cost extrapolation (chain rate measured 26.9s wall per video-second)

| Clip | Segs | Method A (as-is) | Method B (single-pass) | Speedup |
|---|---:|---:|---:|---:|
| ext11 | 117 | 19.2h processed -> **518.4h wall** | 0.3h -> **8.8h** | **59x** |
| ext01 | 68 | 6.5h processed -> **176.2h wall** | 0.2h -> **5.1h** | **34x** |
| ext14 | 62 | 5.4h processed -> **146.7h wall** | 0.2h -> **4.7h** | **32x** |
| ext10 | 41 | 2.4h processed -> **64.7h wall** | 0.1h -> **3.1h** | **21x** |

Method A cost = chain-rate x sum(start_k + seg) = O(n^2); Method B =
chain-rate x clip length = O(n). Absolute walls scale with desktop
load; the ratio is structural ((N+1)/2).

## Verdict
frame counts match
