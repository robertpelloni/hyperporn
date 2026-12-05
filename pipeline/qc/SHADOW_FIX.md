# Shadow black-balance fix — worst offenders (2026-12-05)

## Report

User: "some of the sm clips seem to have no black balance, black is
replaced with reddish hue." Measured with `qc/black_check.py` (dark =
luma<40 sampled at ~1fps):

- The pipeline is color-faithful: source / `_up1080` / `_max1080`
  measure identical per clip (csd1 44.9 / 43.5 / 43.1 mean R in darks).
- True black floor is neutral (0,0,0) everywhere - nothing lifted.
- The tint lives in the SHADOW REGIONS: warm scene light + 4:2:0
  chroma bleed on the low-bitrate SD encodes. Worst case csd1 darks
  (44.9, 6.6, 6.2) = red 7x mean(G,B). Universal across pools; the
  ext* pool is uniformly mild (~1.6x).

Full ranking: `qc/black_check_all.txt` (53 clips).

## Fix

Luma-keyed chroma suppression (`SHADOW_FC`, identical string in
`upscale_max.py` and `qc/shadow_fix.py` - locked by
`test_shadow_fix_neutralizes_darks`): neutral below stored luma 31
(= full-range Y'18), full chroma above ~78. Chroma expressions run at
quarter-res, so the filter is cheap. Gotcha locked in the test: in
geq chroma expressions X,Y are chroma-res coordinates while lum()
samples full-res - the key must read `lum(X*2,Y*2)` for 4:2:0 (reading
`lum(X,Y)` silently keys on the top-left corner).

Scope (user 2026-12-05): the 10 stems with dark-region R >= 2.5x
mean(G,B), plus the blue/purple trio (sm9, bost, scds - same defect
in a non-red hue) added on request the same day. The mild ~1.6x ext*
pool stays untouched.

## Result (`_shadowfix/<stem>.mp4`, source res/fps, audio copied)

| stem | before (R,G,B) | ratio | after | ratio | verdict |
|---|---|---|---|---|---|
| csd1 | (44.9, 6.6, 6.2) | 7.0x | (21.0, 14.2, 13.3) | 1.6x | baseline |
| sm4 | (26.5, 5.6, 5.0) | 5.0x | (13.5, 9.4, 8.6) | 1.5x | NEUTRAL |
| bcst | (30.7, 8.6, 5.4) | 4.4x | (15.2, 11.6, 10.4) | 1.4x | NEUTRAL |
| smb1 | (25.9, 8.7, 5.2) | 3.7x | (14.4, 11.6, 10.1) | 1.3x | NEUTRAL |
| smb3 | (24.4, 8.1, 5.4) | 3.6x | (13.2, 11.0, 9.9) | 1.3x | NEUTRAL |
| uys | (29.2, 9.9, 7.3) | 3.4x | (16.8, 13.3, 11.8) | 1.4x | NEUTRAL |
| sm8 | (37.7, 10.1, 14.5) | 3.1x | (20.8, 14.8, 15.5) | 1.4x | baseline |
| cw | (34.6, 12.3, 10.2) | 3.1x | (21.1, 16.4, 14.7) | 1.4x | baseline |
| wct | (28.4, 12.3, 8.4) | 2.7x | (17.4, 15.2, 13.7) | 1.3x | NEUTRAL |
| bost2 | (27.6, 13.7, 7.2) | 2.6x | (18.3, 15.5, 13.2) | 1.4x | baseline |
| sm9 | (20.3, 5.6, 31.6) | 5.6x* | (12.6, 9.6, 12.1) | 1.3x | NEUTRAL |
| bost | (30.5, 7.8, 32.3) | 4.2x* | (18.6, 13.9, 17.0) | 1.3x | NEUTRAL |
| scds | (15.6, 6.3, 16.1) | 2.5x* | (10.8, 8.5, 9.3) | 1.3x | NEUTRAL |

* blue/purple hue: ratio measured against the LOW channel (G) rather
than the red-dominance metric used for the first 10.

"baseline" = the tool's strict verdict still flags residual warm
spread (5-8 vs 20-39 before), but R-dominance now matches the
untouched ext* pool (1.5-1.6x) - the worst offenders no longer stand
out. Residual warmth is correct: content just above the shadow zone
keeps its color. A stronger key would gray legitimate warm shadows.

Visual evidence: `qc/shadow_tint_csd1_beforeafter.png`,
`qc/shadow_tint_bcst_beforeafter.png`.

## Tier re-cut (planned)

`upscale_max.py` applies SHADOW_FC to the 10 SHADOW_FIX stems in all
three encode sites (4K direct, single-pass muxer, ESRGAN branch).
After the _max1080 queue drains: delete those stems' tier outputs and
run the queue task once more - verify-skip re-cuts only them, first
gen, with the fix. The running queue is unaffected (code loaded at
start). Sources and current tier outputs are untouched meanwhile.
