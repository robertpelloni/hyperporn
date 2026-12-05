"""proto_muxseg - validate the segment-muxer single-pass cut design.

The swap for the 4K direct-branch cannot use N parallel NVENC outputs
in one call (GTX 1060 caps ~3 sessions). This prototype tests the
alternative: ONE encoder + the segment muxer, with forced IDR frames
at the exact segment boundaries on the normalized 60fps timeline.

Validated against the bench's B outputs (pipeline/qc/_bench/B_seg*.mp4,
same 20.062s window of _ai/ext10.mp4):
  1. segment frame counts (must pass seg_ok's +/-180 gate)
  2. each segment starts on an IDR (frame-exact split requirement)
  3. PSNR vs the reference B outputs (content equivalence)
  4. timing (one chain pass vs per-segment)

Run via Task Scheduler (harness reaps tool-spawned trees ~4 min).
"""
import subprocess
import time
from pathlib import Path

G = Path(r"G:\hyperporn")
SRC = G / "_ai" / "ext10.mp4"
OUT = G / "pipeline" / "qc" / "_bench" / "muxseg"
FF = G / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffmpeg.exe"
FP = G / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffprobe.exe"

SEG_DUR = 10.031
CHAIN = ("scale=1920:1080:force_original_aspect_ratio=decrease:"
         "flags=lanczos,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,format=yuv420p,"
         "minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:"
         "vsbmc=1,tpad=stop_mode=clone:stop_duration=2,setpts=N/60/TB")


def w(m):
    print(f"{time.strftime('%H:%M:%S')} {m}", flush=True)


def run(cmd):
    t0 = time.time()
    r = subprocess.run([str(FF), "-y", "-hide_banner", "-v", "error"] + cmd,
                       capture_output=True, text=True)
    return time.time() - t0, r


def frames(p):
    r = subprocess.run([str(FP), "-v", "error", "-select_streams", "v:0",
                        "-count_packets", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return int((r.stdout or "0").strip() or 0)


def idr_positions(p):
    """Frame indices of keyframes in the segment."""
    r = subprocess.run([str(FP), "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "frame=key_frame,pts_time",
                        "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    out = []
    for i, line in enumerate((r.stdout or "").splitlines()):
        parts = line.strip().split(",")
        if parts and parts[0] == "1":
            out.append(i)
    return out


def psnr(a, b):
    r = subprocess.run([str(FF), "-hide_banner", "-v", "info",
                        "-i", str(a), "-i", str(b),
                        "-lavfi", "psnr", "-f", "null", "-"],
                       capture_output=True, text=True)
    import re
    m = re.search(r"average:([0-9.]+)", r.stderr or "")
    return float(m.group(1)) if m else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("seg_*.mp4"):
        old.unlink()

    # One chain pass, one NVENC session, segment muxer splits at
    # forced IDRs on the normalized timeline.
    dt, r = run(["-i", str(SRC), "-t", f"{2 * SEG_DUR}", "-vf", CHAIN,
                 "-an", "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr",
                 "-cq", "18", "-b:v", "0",
                 "-fps_mode", "passthrough",
                 "-g", "602",
                 "-force_key_frames", f"expr:gte(t,n_forced*{SEG_DUR})",
                 "-f", "segment", "-segment_time", f"{SEG_DUR}",
                 "-reset_timestamps", "1",
                 str(OUT / "seg_%04d.mp4")])
    if r.returncode != 0:
        w(f"muxer FAIL: {(r.stderr or '')[-300:]}"); return 1
    w(f"single-pass muxer: {dt:.0f}s wall for 2 segments")

    segs = sorted(OUT.glob("seg_*.mp4"))
    w(f"segments produced: {len(segs)}")
    ok = True
    for i, s in enumerate(segs):
        f = frames(s)
        idrs = idr_positions(s)
        gate = abs(f - 602) <= 180
        first_is_idr = bool(idrs) and idrs[0] == 0
        ok = ok and gate and first_is_idr
        w(f"seg{i}: frames={f} (gate {'OK' if gate else 'FAIL'}) "
          f"idr_at={idrs[:4]} first_is_idr={first_is_idr}")
        ref = G / "pipeline" / "qc" / "_bench" / f"B_seg{i}.mp4"
        if ref.exists():
            p = psnr(s, ref)
            w(f"      PSNR vs bench B_seg{i}: {p}")

    count_ok = len(segs) == 2
    ok = ok and count_ok
    w(f"segment count {len(segs)} == 2: {count_ok}")
    w(f"PROTO VERDICT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
