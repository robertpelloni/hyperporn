# Build QC (pipeline/qc/build_qc.py)

| Build | Spec | Frames (plan) | Duration | Size | Dip ratio | Verdict |
|---|---|---:|---:|---:|---:|---|
| 1x_bpm140_w100 | 1920x1080 @973092864/16218209 | 1900572f (1900572f) | 31676s | 34.99GB | 0.30 | OK |

Dip ratio = min/median luminance over a per-atom window (sampled 40x/build, shift-robust); healthy ~0.15-0.35 (mask floor 0.188
plus content bleed), ~1.0 = mask missing. Frame counts must match
the weave plan exactly. Keeper choice is aesthetic: compare speeds
visually (contact sheets in pipeline/qc/) once all rows are OK.
