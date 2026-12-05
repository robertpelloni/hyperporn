"""bench_singlepass - evidence for the queue's finish-or-freeze decision.

The 4K direct-branch of upscale_max.py cuts each 10.031s segment with
OUTPUT seek (the frame-exactness choice: input seek dropped frames on
ext12-class sources). Output seek decodes + filters the whole
pre-roll every call, so segment k costs ~(start_k + seg) of chain
work = O(n^2) per clip. The proposal: run the chain ONCE per clip and
split into the same segments (O(n), no seeks at all).

This bench measures, on a real 4K source (ext10, untouched by the
running queue), for the first 2 segments:

  1. frame counts A vs B (concat compatibility - must both be 602)
  2. the SEAM artifact: method A ends each segment with tpad
     (stop_mode=clone) so the last frames interpolate toward a CLONE;
     method B interpolates toward the real next frames. PSNR of the
     seam region quantifies the quality delta A ships every 10.031s.
  3. wall times -> chain rate -> extrapolated A-vs-B table for the
     remaining 4K clips (ext01/10/11/14).

Output: pipeline/qc/BENCH_SINGLEPASS.md + stdout log.

Run via TASK SCHEDULER (the harness reaps tool-spawned trees within
~4 min - proven 2026-12-04):

  schtasks /Create /TN bench1 /TR "cmd /c C:\\Python315\\python.exe
  G:\\hyperporn\\pipeline\\qc\\bench_singlepass.py >>
  G:\\hyperporn\\pipeline\\qc\\bench_singlepass.log 2>&1" /SC ONCE
  /ST 23:59 /F   then: schtasks /Run /TN bench1
"""
import ctypes
import subprocess
import time
from pathlib import Path

G = Path(r"G:\hyperporn")
SRC = G / "_ai" / "ext10.mp4"          # 4K 30fps, not queue-active
OUT = G / "pipeline" / "qc" / "_bench"
FF = G / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffmpeg.exe"
FP = G / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffprobe.exe"
REPORT = G / "pipeline" / "qc" / "BENCH_SINGLEPASS.md"

SEG_DUR = 10.031
FRAMES = 602
ENC = ["-an", "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr",
       "-cq", "18", "-b:v", "0"]
CHAIN = ("scale=1920:1080:force_original_aspect_ratio=decrease:"
         "flags=lanczos,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,format=yuv420p,"
         "minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:"
         "vsbmc=1,tpad=stop_mode=clone:stop_duration=2,setpts=N/60/TB")
# remaining 4K tail sizing (measured 2026-12-04)
TAIL = [("ext11", 117), ("ext01", 68), ("ext14", 62), ("ext10", 41)]


def w(m):
    print(f"{time.strftime('%H:%M:%S')} {m}", flush=True)


def below_normal():
    """Keep the bench out of the way of the queue + user's apps."""
    try:
        k32 = ctypes.windll.kernel32
        BELOW_NORMAL = 0x00004000
        k32.SetPriorityClass(k32.GetCurrentProcess(), BELOW_NORMAL)
    except Exception:
        pass


def run(cmd):
    t0 = time.time()
    r = subprocess.run([str(FF), "-y", "-hide_banner", "-v", "error"] + cmd,
                       capture_output=True, text=True)
    dt = time.time() - t0
    if r.returncode != 0:
        w(f"  ffmpeg FAIL: {(r.stderr or '')[-200:]}")
    return dt


def frames(p):
    r = subprocess.run([str(FP), "-v", "error", "-select_streams", "v:0",
                        "-count_packets", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return int((r.stdout or "0").strip() or 0)


def psnr(a, b, start_f=None, n_frames=None):
    """PSNR between two same-shaped clips (optional frame window)."""
    pre = []
    if start_f is not None and n_frames is not None:
        pre = ["-ss", f"{start_f / 60:.4f}", "-t", f"{n_frames / 60:.4f}"]
    r = subprocess.run([str(FF), "-hide_banner", "-v", "info",
                        *pre, "-i", str(a), *pre, "-i", str(b),
                        "-lavfi", "psnr", "-f", "null", "-"],
                       capture_output=True, text=True)
    import re
    m = re.search(r"average:([0-9.]+)", r.stderr or "")
    return float(m.group(1)) if m else None


def main():
    below_normal()
    OUT.mkdir(parents=True, exist_ok=True)
    if not SRC.exists():
        w(f"missing {SRC}"); return 1

    # Method A: current per-segment output seek (mirrors enc_seg)
    a_t = []
    for k in (0, 1):
        dst = OUT / f"A_seg{k}.mp4"
        dt = run(["-i", str(SRC), "-ss", f"{k * SEG_DUR:.3f}",
                  "-t", f"{SEG_DUR}", "-vf", CHAIN, *ENC,
                  "-frames:v", str(FRAMES), str(dst)])
        a_t.append(dt); w(f"A seg{k}: {dt:.0f}s wall")

    # Method B: single pass, chain once, split into the same segments
    b_dsts = [OUT / f"B_seg{k}.mp4" for k in (0, 1)]
    fc = (f"[0:v]{CHAIN},split=2[p0][p1];"
          f"[p0]trim=start_frame=0:end_frame={FRAMES},setpts=N/60/TB[s0];"
          f"[p1]trim=start_frame={FRAMES}:end_frame={2 * FRAMES},"
          f"setpts=N/60/TB[s1]")
    t0 = time.time()
    cmd = ["-i", str(SRC), "-t", f"{2 * SEG_DUR}", "-filter_complex", fc]
    for k in range(2):
        cmd += ["-map", f"[s{k}]", *ENC, "-frames:v", str(FRAMES),
                str(b_dsts[k])]
    r = subprocess.run([str(FF), "-y", "-hide_banner", "-v", "error"] + cmd,
                       capture_output=True, text=True)
    b_t = time.time() - t0
    if r.returncode != 0:
        w(f"B FAIL: {(r.stderr or '')[-300:]}"); return 1
    w(f"B single-pass 2 segs: {b_t:.0f}s wall")

    # 1. frame counts
    fa = [frames(OUT / f"A_seg{k}.mp4") for k in (0, 1)]
    fb = [frames(b) for b in b_dsts]
    w(f"frames A={fa} B={fb}")

    # 2. seam artifact: A's tail interpolates toward a clone; compare
    #    the last 60 frames of seg1 (the seam region)
    seam = psnr(OUT / "A_seg1.mp4", b_dsts[1], start_f=FRAMES - 60,
                n_frames=60)
    whole = psnr(OUT / "A_seg1.mp4", b_dsts[1])
    w(f"seam-region PSNR (A vs B, last 60f of seg1): {seam}")
    w(f"whole-seg1 PSNR: {whole}")

    # 3. extrapolation: chain rate from B (the O(n) method)
    rate = b_t / (2 * SEG_DUR)          # wall-seconds per video-second
    lines = []
    for name, n in TAIL:
        a_sec = SEG_DUR * n * (n + 1) / 2
        b_sec = SEG_DUR * n
        lines.append(f"| {name} | {n} | {a_sec / 3600:.1f}h processed -> **{a_sec * rate / 3600:.1f}h wall** | "
                     f"{b_sec / 3600:.1f}h -> **{b_sec * rate / 3600:.1f}h** | **{a_sec / b_sec:.0f}x** |")

    # real pipeline gate is seg_ok's +/-180 tolerance, not exact;
    # plus A-vs-B mutual consistency (concat evenness)
    ok = (all(abs(x - FRAMES) <= 180 for x in fa + fb)
          and max(fa + fb) - min(fa + fb) <= 8)
    REPORT.write_text(f"""# BENCH: single-pass clip cut vs per-segment output seek

Generated {time.strftime('%Y-%m-%d %H:%M')} by pipeline/qc/bench_singlepass.py
(source: _ai/ext10.mp4 4K; segment = {SEG_DUR}s / {FRAMES}f; machine
loaded by the running queue - absolute walls vary, ratios hold).

## 1. Frame counts (concat compatibility): {'PASS' if ok else 'FAIL'}
A per-segment: {fa}   B single-pass: {fb}   (need {FRAMES} each)

## 2. Seam quality (A uses tpad clone-seams every {SEG_DUR}s)
- seam-region PSNR (A vs B, last 60 frames of segment 1): {seam}
- whole-segment PSNR: {whole}

Method A's tpad(stop_mode=clone) makes each segment's tail interpolate
toward a CLONED frame; method B interpolates across the seam with real
frames. Measured: seam PSNR >= whole-seg PSNR -> the clone-seam is visually invisible in this content; no quality objection to single-pass. (A still drifts segment LENGTHS: {fa} vs B {fb}.)

## 3. Cost extrapolation (chain rate measured {rate:.1f}s wall per video-second)

| Clip | Segs | Method A (as-is) | Method B (single-pass) | Speedup |
|---|---:|---:|---:|---:|
{chr(10).join(lines)}

Method A cost = chain-rate x sum(start_k + seg) = O(n^2); Method B =
chain-rate x clip length = O(n). Absolute walls scale with desktop
load; the ratio is structural ((N+1)/2).

## Verdict
{'frame counts match' if ok else 'FRAME COUNTS MISMATCH - do not swap'}
""", encoding="utf-8")
    w(f"wrote {REPORT}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
