# Bed analysis — autodj_mix.flac (measured 2026-12-01, `qc/bed_check.py`)

## Verdict: NOT one straight BPM

The mix chains tracks at **different tempos**. Psytrance kicks are indeed
locked *within* each track, but the AutoDJ mix concatenates tracks at
different BPMs. Measured tempo sections (high-confidence windows,
octave-folded):

| start | end | min | BPM |
|---|---|---|---|
| 39.9s | 2691.8s | 44.2 | 142.796 |
| 2699.8s | 4177.5s | 24.6 | 143.464 |
| 4201.5s | 4545.0s | 5.7 | 140.275 |
| 4584.9s | 5192.0s | 10.1 | 140.278 |
| 5208.0s | 5671.2s | 7.7 | 142.739 |
| 5743.1s | 6134.5s | 6.5 | 140.276 |
| 6166.5s | 6278.3s | 1.9 | 142.782 |
| 6286.3s | 6613.8s | 5.5 | 142.811 |
| 7101.0s | 7955.7s | 14.2 | 137.395 |
| 8562.8s | 10376.0s | 30.2 | 141.904 |
| 10415.9s | 11150.8s | 12.2 | 140.329 |
| 11182.7s | 11294.6s | 1.9 | 140.258 |

- Global window median 141.96, std 3.18 (the std is dominated by the
  real track changes, not measurement noise).
- First strong onset: **2.833 s** (mix does not begin on a kick at t=0).
- Gaps: the detector flagged quiet stretches near track transitions
  (crossfades) — see `qc/bed_check.py` output.

## What this means for the beat grid

1. **Within a track** the premise holds: locked kicks, one grid, no
   drift — our `beat_cut_positions` math (independent rounding, <0.5
   frame error) locks perfectly once BPM + phase are right.
2. **Across the mix** a single BPM target (e.g. 140) drifts against the
   bed wherever the track tempo differs (142.8 sections are 2% off).
3. Two fixes, pick one:
   - **A. perfect the mix** (user's instinct): re-mix the AutoDJ at ONE
     tempo (tempo-lock every track to e.g. 142.8 or 140) and start the
     first kick at a known t. Then `config.json: bpm` + a phase offset
     give a mathematically perfect grid start-to-finish. Also fixes the
     2.833s dead-head at the start.
   - **B. per-section grid**: feed this tempo map into `s03` (extend the
     grid JSON to a tempo map) — cuts lock per section, but transitions
     still wobble.

**Recommendation: A.** The mix is the input to everything; a constant
tempo makes every downstream stage trivial and provably exact.

## Re-running

```bash
python pipeline/qc/bed_check.py <audio>      # full report
```
