# Build QC (pipeline/qc/build_qc.py)

| Build | Spec | Frames (plan) | Duration | Size | Dip ratio | Verdict |
|---|---|---:|---:|---:|---:|---|
| 1x_bpm140 | 1920x1080 @1816858607/30280967 | 181357f (181357f) | 3023s | 13.00GB | 0.27 | OK |
| 1.15x_bpm140 | 1920x1080 @2102407877/35040120 | 157700f (157700f) | 2628s | 9.93GB | 0.22 | OK |
| 1.25x_bpm140 | 1920x1080 @557122560/9285373 | 145084f (145084f) | 2418s | 9.33GB | 0.24 | OK |

Dip ratio = min/median luminance over a per-atom window (sampled 40x/build, shift-robust); healthy ~0.15-0.35 (mask floor 0.188
plus content bleed), ~1.0 = mask missing. Frame counts must match
the weave plan exactly. Keeper choice is aesthetic: compare speeds
visually (contact sheets in pipeline/qc/) once all rows are OK.
