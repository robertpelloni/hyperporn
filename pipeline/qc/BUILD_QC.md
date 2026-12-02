# Build QC (pipeline/qc/build_qc.py)

| Build | Spec | Frames (plan) | Duration | Size | Dip ratio | Verdict |
|---|---|---:|---:|---:|---:|---|
| 1x_bpm140 | MISSING | - | - | - | - | not built |
| 1.15x_bpm140 | MISSING | - | - | - | - | not built |
| 1.25x_bpm140 | MISSING | - | - | - | - | not built |

Dip ratio = center/edge luminance per atom, sampled 40x/build; healthy ~0.19-0.35 (mask floor 0.188
plus content bleed), ~1.0 = mask missing. Frame counts must match
the weave plan exactly. Keeper choice is aesthetic: compare speeds
visually (shots.py contact extraction) once all rows are OK.
