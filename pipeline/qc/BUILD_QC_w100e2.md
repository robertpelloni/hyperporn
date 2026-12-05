# Build QC (pipeline/qc/build_qc.py)

| Build | Spec | Frames (plan) | Duration | Size | Dip ratio | Verdict |
|---|---|---:|---:|---:|---:|---|
| 1.15x_bpm140_w100e2 | 1920x1080 @2102407877/35040120 | 157700f (157700f) | 2628s | 10.11GB | 0.53 | OK |

Dip ratio = min/median luminance over a per-atom window (sampled 40x/build, shift-robust); healthy ~0.15-0.35 (mask floor 0.188
plus content bleed), ~1.0 = mask missing. Frame counts must match
the weave plan exactly. Keeper choice is aesthetic: compare speeds
visually (contact sheets in pipeline/qc/) once all rows are OK.
