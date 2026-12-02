"""bed_check - verify a music bed is straight-BPM, gapless, phase-locked.

For psytrance/locked-kick beds the premise is: one BPM start to finish,
kicks aligned. This script PROVES or refutes it per bed:

  1. decode to mono PCM (ffmpeg pipe, 22050 Hz)
  2. onset envelope (spectral flux, cheap numpy FFT)
  3. BPM per window (autocorrelation) -> constancy report
  4. precise global BPM (median of window estimates)
  5. phase: first strong onset time + offset of beat 0 grid
  6. gap/break detection (low-energy stretches)

Run: python pipeline/qc/bed_check.py <audio> [window_s]
"""
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib

SR = 22050


def decode(path, sr=SR):
    r = subprocess.run(
        [str(lib.FF), "-v", "error", "-i", str(path),
         "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
        capture_output=True)
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def onset_envelope(x, hop=512, nfft=1024):
    n = 1 + (len(x) - nfft) // hop
    win = np.hanning(nfft)
    spec = np.abs(np.fft.rfft(x[np.arange(n)[:, None] * hop +
                                np.arange(nfft)[None, :]] * win, axis=1))
    flux = np.maximum(0.0, np.diff(spec, axis=0)).sum(axis=1)
    return np.concatenate([[0.0], flux])


def window_bpms(env, sr, hop, win_s=16.0, step_s=8.0, lo=125.0, hi=155.0):
    out = []
    win = int(win_s * sr / hop)
    step = int(step_s * sr / hop)
    for a in range(0, max(1, len(env) - win), step):
        seg = env[a:a + win]
        seg = seg - seg.mean()
        if seg.std() < 1e-9:
            continue
        ac = np.correlate(seg, seg, "full")[len(seg) - 1:]
        ac /= ac[0]
        fps = sr / hop  # envelope rate
        lag_lo, lag_hi = int(fps * 60 / hi), int(fps * 60 / lo)
        if lag_hi >= len(ac):
            continue
        lag = lag_lo + int(np.argmax(ac[lag_lo:lag_hi]))
        # parabolic refine
        if 1 <= lag < len(ac) - 1:
            y0, y1, y2 = ac[lag - 1], ac[lag], ac[lag + 1]
            d = (y0 - 2 * y1 + y2)
            if abs(d) > 1e-12:
                lag = lag + 0.5 * (y0 - y2) / d
        out.append((a * hop / sr, 60.0 * fps / lag, ac[min(int(lag), len(ac) - 1)]))
    return out


def main():
    path = Path(sys.argv[1])
    x = decode(path)
    dur = len(x) / SR
    hop, nfft = 512, 1024
    env = onset_envelope(x, hop, nfft)
    wins = window_bpms(env, SR, hop)
    if not wins:
        print("no measurable windows")
        return 1
    bpms = np.array([b for _, b, _ in wins])
    confs = np.array([c for _, _, c in wins])
    med = float(np.median(bpms))
    print(f"bed: {path.name}")
    print(f"duration: {dur:.1f}s ({dur/60:.1f} min)")
    print(f"windows: {len(wins)}  BPM median={med:.3f}  "
          f"min={bpms.min():.2f} max={bpms.max():.2f}  std={bpms.std():.3f}")
    # outliers (tempo breaks / fades / wrong tracks)
    for t, b, c in wins:
        if abs(b - med) > 0.75:
            print(f"  TEMPO DEVIATION at {t:7.1f}s: BPM {b:.2f} (conf {c:.2f})")
    # gaps: low RMS stretches > 1.5s
    frame = SR // 4
    rms = np.sqrt(np.mean(x[:len(x) // frame * frame].reshape(-1, frame) ** 2, axis=1))
    quiet = rms < 1e-4
    run = 0
    for i, q in enumerate(quiet):
        run = run + 1 if q else 0
        if run == int(1.5 * 4):
            print(f"  GAP at {i / 4 - 1.5:.1f}s (quiet stretch)")
    # beat 0 phase: strongest onset in first 4s as reference
    fps = SR / hop
    head = env[: int(4 * fps)]
    peak_i = int(np.argmax(head))
    t0 = peak_i / fps
    period = 60.0 / med
    frac = (t0 % period) / period
    print(f"first strong onset: {t0:.3f}s; beat period {period:.4f}s")
    print(f"phase offset (onset within beat cell): {frac:.4f} "
          f"= {frac * 360:.1f} deg")
    print(f"VERDICT: {'STRAIGHT - grid math valid' if bpms.std() < 0.5 else 'NOT constant - needs per-section grid'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
