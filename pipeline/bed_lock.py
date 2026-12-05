"""pipeline/bed_lock.py - the tempo-locked 140 BPM psytrance bed.

The beatgrid is 140 BPM at EVERY speed (measured 2026-12-05: 25.68-frame
beats at 60 fps across the 1x / 1.15x / 1.25x grids), so one tempo-locked
bed serves every build - "each build has a bed at 140 that the music
builds on" (user 2026-12-05). The kick lands ON every beat frame, so the
strobe pulses, the dip troughs and the kick all hit together.

Pure numpy synthesis - no samples, no assets:
  kick   four-on-the-floor (pitch-swept sine + click)
  bass   offbeat rolling saw, LP-shaped, short env
  hats   closed offbeats + open on the and-of-4
  clap   beats 2/4
  pad    detuned minor triad, slow filter/level movement
  fx     risers into drops, downlifters after, impacts on section starts

Arrangement sections scale with the bar count: intro -> build -> drop ->
groove -> breakdown -> drop2 -> outro, so the music builds ON the bed
across the loop. Bar = 4 beats at 140 BPM = 1.7142857 s.

Usage:
  python pipeline/bed_lock.py [--bars 140] [--out pipeline/out/beds/bed140.wav]

The bed starts and ends on a bar-1 kick with 1 ms fades, so it loops at
bar lines without a click. ffmpeg mux (stream-copy the build):
  -i build.mp4 -i bed140.wav -filter_complex \
    "[1:a]aloop=loop=N:size=S,atrim=0:BUILD_DUR[out]" -map 0:v -map "[out]" \
    -c:v copy -c:a aac -b:a 256k -shortest out.mp4
"""
import argparse
import wave
from pathlib import Path

import numpy as np

SR = 48000
BPM = 140.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT
RNG = np.random.default_rng(140)


# ---------------------------------------------------------------- shaping

def _env(n, attack, decay, hold=0.0):
    """Linear attack, optional hold, exponential decay - float32 (n,)."""
    t = np.arange(n, dtype=np.float32)
    a = max(1, int(SR * attack))
    h = int(SR * hold)
    e = np.ones(n, dtype=np.float32)
    e[:a] = np.linspace(0, 1, a, dtype=np.float32)
    d = np.exp(-(t - a - h) / max(1.0, SR * decay))
    e[a + h:] = np.maximum(0, d[a + h:]).astype(np.float32)
    return e


def _fft_shape(x, lo=None, hi=None):
    """Zero-phase spectral shaping of a short buffer: bandpass lo..hi Hz."""
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    g = np.ones_like(f, dtype=np.float32)
    if lo:
        g *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4)      # high-pass-ish
    if hi:
        g *= 1 / (1 + (np.maximum(f, 1) / hi) ** 4)      # low-pass-ish
    return (np.fft.irfft(X * g, n)).astype(np.float32)


def _noise(n):
    return RNG.standard_normal(n).astype(np.float32)


# ------------------------------------------------------------------ voices

def kick():
    n = int(SR * 0.30)
    t = np.arange(n, dtype=np.float32) / SR
    f = 55.0 * (1.0 + 1.2 * np.exp(-t / 0.014))          # ~120 Hz -> 55 Hz
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * _env(n, 0.001, 0.085)
    click = _noise(n) * _env(n, 0.0002, 0.002) * 0.30
    return np.tanh(1.8 * (body + click)).astype(np.float32)


def bass(note_hz):
    n = int(SR * 0.16)
    t = np.arange(n, dtype=np.float32) / SR
    saw = 2 * ((t * note_hz) % 1.0) - 1.0
    x = _fft_shape(saw, hi=220.0) * _env(n, 0.002, 0.045)
    return (x * 0.9).astype(np.float32)


def hat(open_=False):
    n = int(SR * (0.14 if open_ else 0.035))
    x = _fft_shape(_noise(n), lo=6500.0)
    return (x * _env(n, 0.0004, 0.11 if open_ else 0.012) * 0.5).astype(np.float32)


def clap():
    n = int(SR * 0.18)
    x = np.zeros(n, dtype=np.float32)
    for tap, g in ((0.0, 1.0), (0.011, 0.8), (0.023, 0.6)):
        i = int(SR * tap)
        seg = _noise(n - i) * _env(n - i, 0.0004, 0.014) * g
        x[i:] += seg
    x += _noise(n) * _env(n, 0.004, 0.09) * 0.25
    return (_fft_shape(x, lo=1200.0) * 0.6).astype(np.float32)


def pad(freqs, dur):
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    x = np.zeros(n, dtype=np.float32)
    for f0 in freqs:
        for det in (-6.0, 0.0, 6.0):                     # cents-ish detune
            f = f0 * (2 ** (det / 1200))
            x += 2 * ((t * f + RNG.random()) % 1.0) - 1.0
    x /= (len(freqs) * 3)
    x = _fft_shape(x, hi=1500.0)
    swell = np.minimum(1.0, np.linspace(0, 1.6, n, dtype=np.float32))
    return (x * swell * 0.30).astype(np.float32)


def riser(dur):
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    sweep = np.sin(2 * np.pi * np.cumsum(220 + 1800 * (t / dur) ** 2) / SR)
    noise = _fft_shape(_noise(n), lo=800.0)
    env = (t / dur) ** 2
    return ((sweep * 0.4 + noise * 0.5) * env * 0.5).astype(np.float32)


def downlift(dur=1.2):
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    sweep = np.sin(2 * np.pi * np.cumsum(900 * (1 - t / dur) ** 2 + 60) / SR)
    return (sweep * _env(n, 0.002, dur / 3) * 0.5).astype(np.float32)


def impact():
    n = int(SR * 0.8)
    x = _fft_shape(_noise(n), hi=400.0) * _env(n, 0.001, 0.25)
    return (x * 0.9).astype(np.float32)


# ----------------------------------------------------------------- arrange

ROOT = 55.0                                            # A1
PROG = [[110.0, 130.81, 164.81],                       # Am  (A2 C3 E3)
        [87.31, 110.0, 130.81],                        # F
        [98.0, 123.47, 146.83],                        # G
        [110.0, 130.81, 164.81]]                       # Am


def _place(buf, start_s, clip, gain=1.0):
    i = int(start_s * SR)
    j = min(len(buf), i + len(clip))
    if i < len(buf):
        buf[i:j] += clip[:j - i] * gain


def build(bars):
    """Return the bed as float32 stereo (n, 2). Sections scale with bars."""
    n = int(bars * BAR * SR)
    L = np.zeros(n, dtype=np.float32)
    R = np.zeros(n, dtype=np.float32)
    k = kick()
    cl = clap()
    hc, ho = hat(False), hat(True)

    def frac(a, b):                                     # bar range for
        return int(a * bars), int(b * bars)             # section fractions

    intro = frac(0.00, 0.12)
    build1 = frac(0.12, 0.24)
    drop1 = frac(0.24, 0.46)
    groove = frac(0.46, 0.60)
    breakd = frac(0.60, 0.72)
    drop2 = frac(0.72, 0.94)
    outro = frac(0.94, 1.00)

    def full(bar0, bar1):
        for b in range(bar0, bar1):
            t0 = b * BAR
            chord = PROG[b % 4]
            _place(L, t0, k, 1.0); _place(R, t0, k, 1.0)
            for beat in range(1, 4):
                _place(L, t0 + beat * BEAT, k, 1.0); _place(R, t0 + beat * BEAT, k, 1.0)
            for off in (0.5, 1.5, 2.5, 3.5):             # rolling offbeat bass
                _place(L, t0 + off * BEAT, bass(ROOT), 0.95)
                _place(R, t0 + off * BEAT, bass(ROOT), 0.95)
            for off in (0.5, 1.5, 2.5, 3.5):
                _place(L, t0 + off * BEAT, hc, 0.8); _place(R, t0 + off * BEAT, hc, 0.8)
            _place(L, t0 + 3.5 * BEAT, ho, 0.7); _place(R, t0 + 3.5 * BEAT, ho, 0.7)
            for beat in (1, 3):
                _place(L, t0 + beat * BEAT, cl, 0.9); _place(R, t0 + beat * BEAT, cl, 0.9)
            _place(L, t0, pad(chord, BAR), 0.9)
            _place(R, t0, pad(chord, BAR), 0.9)

    # intro: kick + hats, pad swells in
    for b in range(*intro):
        t0 = b * BAR
        _place(L, t0, k, 1.0); _place(R, t0, k, 1.0)
        for beat in range(1, 4):
            _place(L, t0 + beat * BEAT, k, 1.0); _place(R, t0 + beat * BEAT, k, 1.0)
        for off in (0.5, 1.5, 2.5, 3.5):
            _place(L, t0 + off * BEAT, hc, 0.55); _place(R, t0 + off * BEAT, hc, 0.55)
        if b >= intro[0] + (intro[1] - intro[0]) // 2:
            _place(L, t0, pad(PROG[b % 4], BAR), 0.5)
            _place(R, t0, pad(PROG[b % 4], BAR), 0.5)

    # build1: add bass + claps, riser into the drop
    for b in range(*build1):
        t0 = b * BAR
        _place(L, t0, k, 1.0); _place(R, t0, k, 1.0)
        for beat in range(1, 4):
            _place(L, t0 + beat * BEAT, k, 1.0); _place(R, t0 + beat * BEAT, k, 1.0)
        for off in (0.5, 1.5, 2.5, 3.5):
            _place(L, t0 + off * BEAT, bass(ROOT), 0.8); _place(R, t0 + off * BEAT, bass(ROOT), 0.8)
            _place(L, t0 + off * BEAT, hc, 0.7); _place(R, t0 + off * BEAT, hc, 0.7)
        _place(L, t0, pad(PROG[b % 4], BAR), 0.8); _place(R, t0, pad(PROG[b % 4], BAR), 0.8)
    rs = riser(max(2.0, (build1[1] - build1[0]) * BAR * 0.5))
    _place(L, build1[1] * BAR - len(rs) / SR, rs, 0.9)
    _place(R, build1[1] * BAR - len(rs) / SR, rs, 0.9)

    full(*drop1)
    for b in (drop1[0], drop1[0] + 16):
        _place(L, b * BAR, impact(), 0.8); _place(R, b * BAR, impact(), 0.8)

    full(*groove)                                      # groove: full energy

    # breakdown: kick out, pad + hats, long riser into drop2
    for b in range(*breakd):
        t0 = b * BAR
        for off in (0.5, 1.5, 2.5, 3.5):
            _place(L, t0 + off * BEAT, hc, 0.35); _place(R, t0 + off * BEAT, hc, 0.35)
        _place(L, t0, pad(PROG[b % 4], BAR), 1.0); _place(R, t0, pad(PROG[b % 4], BAR), 1.0)
    rs2 = riser(max(3.0, (breakd[1] - breakd[0]) * BAR * 0.8))
    _place(L, breakd[1] * BAR - len(rs2) / SR, rs2, 1.0)
    _place(R, breakd[1] * BAR - len(rs2) / SR, rs2, 1.0)

    full(*drop2)
    for b in (drop2[0],):
        _place(L, b * BAR, impact(), 0.9); _place(R, b * BAR, impact(), 0.9)
    _place(L, drop2[1] * BAR, downlift(), 0.6); _place(R, drop2[1] * BAR, downlift(), 0.6)

    # outro: kick + bass tail down to the loop point
    for b in range(*outro):
        t0 = b * BAR
        _place(L, t0, k, 1.0); _place(R, t0, k, 1.0)
        for beat in range(1, 4):
            _place(L, t0 + beat * BEAT, k, 0.9); _place(R, t0 + beat * BEAT, k, 0.9)
        for off in (0.5, 1.5, 2.5, 3.5):
            _place(L, t0 + off * BEAT, bass(ROOT), 0.6); _place(R, t0 + off * BEAT, bass(ROOT), 0.6)

    # gentle stereo spread + 1 ms edge fades (loop-safe)
    m = (L + R) * 0.5
    s = (L - R) * 0.5 * 1.15
    L, R = (m + s).astype(np.float32), (m - s).astype(np.float32)
    f = int(SR * 0.001)
    for ch in (L, R):
        ch[:f] *= np.linspace(0, 1, f, dtype=np.float32)
        ch[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    peak = max(np.abs(L).max(), np.abs(R).max(), 1e-6)
    g = 0.89 / peak
    return np.stack([L * g, R * g], axis=1)


def write_wav(path, stereo):
    """16-bit PCM stereo WAV (stdlib only)."""
    pcm = np.clip(stereo, -1, 1)
    pcm = (pcm * 32767.0).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", type=int, default=140,
                    help="length in 4-beat bars (140 bars = 240 s)")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent
                                        / "pipeline" / "out" / "beds" / "bed140.wav"))
    a = ap.parse_args()
    buf = build(a.bars)
    out = Path(a.out)
    write_wav(out, buf)
    dur = len(buf) / SR
    print(f"bed: {out} {dur:.2f}s {a.bars} bars @ {BPM} BPM "
          f"({BAR:.4f}s/bar) peak={np.abs(buf).max():.3f}")


if __name__ == "__main__":
    main()
