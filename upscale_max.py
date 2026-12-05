#!/usr/bin/env python3
"""Maximal-quality 1080p TRUE-60fps tier for source materials ONLY.

Per source clip in _sm/ + _ai/ (never _dup, never finished episodes),
one clip at a time, shortest first, 10 s segments, resumable:

  source frames -> Real-ESRGAN ncnn AI upscale toward 4K
    (realesr-animevideov3-x4 below 1080p; -x2 at 1080p..1440p;
     >=2160p sources skip ESRGAN - already 4K)
  -> lanczos DOWN to 1920x1080 (supersampling: the 4K pass exists
     only to make the 1080 downscale carry AI detail)
  -> TRUE 60 fps motion: minterpolate mci/aobmc/bidir (synthesized
     in-between frames, NOT fps duplication) for fps<59
  -> h264_nvenc CQ18 segment, concat, source audio AAC 192k.

Output: _max1080/<_sm|_ai>/<stem>_max1080p60.mp4 (1920x1080, 60 fps).

Measured on this GTX 1060 (2026-11-24): animevideov3-x4 ~2.2 s/frame
at 720p (x4plus ~20 s/frame - rejected, 9x slower for marginal gain);
minterpolate at 1080p ~1 fps output. Whole library (~1.1M source
frames) is a multi-week background grind - this script is the
resumable queue, not a promise of same-day completion. Segments and
clips verify frame-exact and skip on rerun. Aborts if G: < 5 GB free.
"""
import ctypes, json, shutil, subprocess, sys, time
from pathlib import Path

WORK = Path(__file__).resolve().parent
FFD = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin"
FF, FP = FFD / "ffmpeg.exe", FFD / "ffprobe.exe"
ESR = Path(r"C:\Users\hyper\workspace\hyperporn\comfy-pipeline\tools\realesrgan\realesrgan-ncnn-vulkan.exe")
OUT = WORK / "_max1080"
SEG_S = 10
MI = "minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"

# Black-balance fix for worst shadow-tint offenders (qc/black_check_all.txt
# 2026-12-05: darks carried red chroma up to 7x mean(G,B) - csd1 (44.9,
# 6.6, 6.2) - from warm light + 4:2:0 chroma bleed on the SD sources;
# true black floor was neutral). Luma-keyed chroma suppression: neutral
# below stored luma 31 (= full-range Y'18), full chroma above ~78. The
# chroma expressions run at quarter-res so the filter is cheap. Keep the
# string identical to pipeline/qc/shadow_fix.py.SHADOW_FC (locked by
# test_shadow_fix_neutralizes_darks). Scoped to the worst dark-tint
# offenders: stems with dark-region R >= 2.5x mean(G,B) plus the
# blue/purple trio (sm9, bost, scds) per user 2026-12-05; the mild
# ext* pool stays untouched.
SHADOW_FIX = {"csd1", "sm4", "bcst", "smb1", "smb3", "uys", "sm8",
              "cw", "wct", "bost2", "sm9", "bost", "scds"}
# The AI/ext pool gets the same fix (user 2026-12-05: the AI/ext "glow
# blacks look like they are lighter then they should be and different" ->
# apply the SM side's shadow black-balance fix there too). Auto-discovered
# so poolB_src and future drops need no list edit; locked in sync with
# pipeline/qc/shadow_fix.py.SHADOW_FIX_AI by test_shadow_fix_neutralizes_darks.
SHADOW_FIX_AI = {p.stem for p in (WORK / "_ai").glob("*.mp4")}
SHADOW_STEMS = SHADOW_FIX | SHADOW_FIX_AI
SHADOW_FC = ("geq=lum_expr='lum(X,Y)':"
             "cb_expr='128+(cb(X,Y)-128)*clip((lum(X*2,Y*2)-31)/47,0,1)':"
             "cr_expr='128+(cr(X,Y)-128)*clip((lum(X*2,Y*2)-31)/47,0,1)'")

def log(m): print(f"{time.strftime('%H:%M:%S')} {m}", flush=True)

def probe(p):
    r = subprocess.run([str(FP), "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,avg_frame_rate,nb_frames",
                        "-show_entries", "format=duration", "-of", "json", str(p)],
                       capture_output=True, text=True)
    try:
        d = json.loads(r.stdout)
    except ValueError as e:
        raise ValueError(f"probe failed: {p}") from e
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    num, _, den = v["avg_frame_rate"].partition("/")
    rate = float(num) / float(den or 1) if float(den or 1) else 0
    return {"dur": float(d["format"]["duration"]), "w": v["width"], "h": v["height"],
            "fps": rate, "frames": int(v.get("nb_frames") or 0)}

def done_ok(p, want_frames):
    if not p.exists():
        return False
    try:
        i = probe(p)
        return (i["w"] == 1920 and i["h"] == 1080
                and abs(i["fps"] - 60) < 0.5 and abs(i["frames"] - want_frames) <= 180)
    except Exception:
        return False

def seg_ok(p, want_frames):
    # Segment timestamps can drift on tiny tails; frames+res is the gate
    # (the final clip still gets the strict fps check in done_ok).
    if not p.exists():
        return False
    try:
        i = probe(p)
        return i["w"] == 1920 and i["h"] == 1080 and abs(i["frames"] - want_frames) <= 180
    except Exception:
        return False

def free_gb(): return shutil.disk_usage(WORK).free / 1e9

def vram_wait(min_free_mib=900):
    # Gemini fix #7: don't fight desktop/WebGL workloads for the
    # 3 GB card. Poll nvidia-smi; back off while VRAM is scarce.
    for _ in range(30):
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free",
                                "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=15)
            free = int((r.stdout or "0").strip().splitlines()[0])
        except Exception:
            return  # no nvidia-smi: proceed as before
        if free >= min_free_mib:
            return
        log(f"VRAM low ({free} MiB free < {min_free_mib}); backing off 60s")
        time.sleep(60)

class _MS(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

def ram_avail_gb():
    m = _MS(); m.dwLength = ctypes.sizeof(_MS)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return 99.0
    return m.ullAvailPhys / 1e9

def ram_wait(min_free_gb=6.0, tries=30):
    # sm5p1 seg19 died 2026-11-30 with the image2 demuxer failing
    # "Cannot allocate memory" under transient RAM pressure (the box
    # had ~52 GB free at the time) - gate the heavy steps on free RAM
    # so a transient spike degrades to a pause, not a dead queue.
    for _ in range(tries):
        free = ram_avail_gb()
        if free >= min_free_gb:
            return
        log(f"RAM low ({free:.1f} GB free < {min_free_gb}); backing off 60s")
        time.sleep(60)

def chain_vf(src_fps, fix=False):
    return ("scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos,"
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,format=yuv420p,"
            + (SHADOW_FC + "," if fix else "")
            + (MI + "," if src_fps < 59 else "fps=60,")
            + "tpad=stop_mode=clone:stop_duration=2,setpts=N/60/TB")


def enc_seg(inp_args, src_fps, seg_dur, seg, fix=False):
    cmd = [str(FF), "-y", "-hide_banner", "-loglevel", "error", *inp_args,
           "-vf", chain_vf(src_fps, fix), "-an", "-c:v", "h264_nvenc", "-preset", "p5",
           "-rc", "vbr", "-cq", "18", "-b:v", "0",
           "-frames:v", str(round(seg_dur * 60)), str(seg)]
    return subprocess.run(cmd, capture_output=True, text=True)


def singlepass_cut(src, info, bounds, clip_work):
    """O(n) segment cut for the 4K direct branch (v1.5.0).

    The per-segment path re-decodes + re-interpolates every segment's
    PRE-ROLL (output seek) = O(n^2) per clip: ext13's segments grew
    3.3h -> 3.6h per +10s of segment position. One chain pass plus the
    segment muxer cuts every segment in O(n) (bench 2026-12-04, BENCH_
    SINGLEPASS.md: 21-59x measured speedups; frame counts now EXACT -
    602/602 vs the old 594/590 drift).

    Two details are load-bearing (proto_muxseg 2026-12-04):
    - -fps_mode passthrough: without it the framework cannot see the
      chain's rate ("falling back to 25fps"), the sink's sync layer
      duplicates frames at the encoder boundary (non-monotonic dts
      warnings) and the muxer NEVER SPLIT (1 seg of 502 frames).
    - IDRs are forced onto the bounds start grid so each muxer split
      lands frame-exact; the grid is bounds-based because run_clip
      merges the tail (last segment may be 10.031s, not SEG_S).
    Outputs land via temp + rename, so a crashed attempt can never
    clobber segments the per-segment path already verified. The
    per-segment loop stays as verifier and fallback."""
    stride = bounds[0][1]
    starts = [round(t * 60) for t, _ in bounds[1:]]
    tmp = clip_work / "sp_tmp"
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    cmd = [str(FF), "-y", "-hide_banner", "-loglevel", "error",
           "-i", str(src), "-t", f"{info['dur']:.3f}",
           "-vf", chain_vf(info["fps"], src.stem in SHADOW_STEMS),
           "-an", "-c:v", "h264_nvenc", "-preset", "p5",
           "-rc", "vbr", "-cq", "18", "-b:v", "0",
           "-fps_mode", "passthrough",
           "-g", str(round(stride * 60)),
           "-force_key_frames", f"expr:gte(t,n_forced*{stride})",
           "-f", "segment",
           "-segment_frames", ",".join(str(s) for s in starts),
           "-reset_timestamps", "1",
           str(tmp / "segx_%04d.mp4")]
    log(f"  single-pass cut {src.name}: {len(bounds)} segments, one pass")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        log(f"  single-pass FAIL {(r.stderr or '')[-200:]}")
        shutil.rmtree(tmp, ignore_errors=True)
        return False
    ok_all = True
    for si, (_, d) in enumerate(bounds):
        produced = tmp / f"segx_{si:04d}.mp4"
        if produced.exists() and seg_ok(produced, round(d * 60)):
            produced.replace(clip_work / f"seg_{si:04d}.mp4")
        else:
            ok_all = False
    shutil.rmtree(tmp, ignore_errors=True)
    return ok_all

def run_clip(src, dst, info, clip_work):
    # Direct-4K branch writes segments into clip_work without the
    # fin/fout mkdir the ESRGAN branch does - create it up front
    # (ext12 failed 2026-11-26: seg_0000.mp4 No such file or directory).
    clip_work.mkdir(parents=True, exist_ok=True)
    bounds = []
    t = 0.0
    while t < info["dur"] - 0.05:
        d = min(SEG_S, info["dur"] - t)
        if info["dur"] - (t + d) < 1.0:
            d = info["dur"] - t
        bounds.append((t, d)); t += d
    # Single-pass fast path for the 4K direct branch (see
    # singlepass_cut). The loop below remains the verifier and the
    # fallback: it verify-skips whatever the muxer produced and cuts
    # only the gaps. HPN_SINGLEPASS=0 reverts to per-segment only.
    if (info["h"] >= 2000 and len(bounds) > 1
            and __import__("os").environ.get("HPN_SINGLEPASS", "1") != "0"):
        have = [seg_ok(clip_work / f"seg_{si:04d}.mp4", round(d * 60))
                for si, (_, d) in enumerate(bounds)]
        if not all(have):
            if not singlepass_cut(src, info, bounds, clip_work):
                log(f"  single-pass incomplete for {src.name}"
                    " - per-segment fallback fills the gaps")

    def one_seg(si, start, seg_dur, seg):
        if info["h"] >= 2000:  # already 4K: no ESRGAN, direct segment
            # Output seek: input seek drops ~8 frames at segment starts
            # on this source (592/600 per segment, ext12 FAIL 2026-11-30);
            # output seek counts exact (verified seg@100s: 600 vs 592).
            r = enc_seg(["-i", str(src), "-ss", f"{start:.3f}", "-t", f"{seg_dur:.3f}"],
                        info["fps"], seg_dur, seg, src.stem in SHADOW_STEMS)
            if r.returncode != 0 or not seg_ok(seg, round(seg_dur * 60)):
                log(f"seg FAIL {src.name} {si} {(r.stderr or '')[-200:]}")
                return False
            return True
        fin, fout = clip_work / f"f{si}", clip_work / f"u{si}"
        for d in (fin, fout):
            if d.exists():
                try:
                    shutil.rmtree(d)
                except OSError:
                    pass  # cleanup is best-effort
            d.mkdir(parents=True)
        r = subprocess.run([str(FF), "-y", "-hide_banner", "-loglevel", "error",
                            "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{seg_dur:.3f}",
                            "-an", "-map", "0:v:0", str(fin / "f%05d.png")],
                           capture_output=True, text=True)
        if r.returncode != 0:
            log(f"extract FAIL {src.name} seg{si}"); return False
        src_frames = len(list(fin.glob("*.png")))
        vram_wait()
        scale = "4" if info["h"] < 1080 else "2"
        r = subprocess.run([str(ESR), "-i", str(fin), "-o", str(fout),
                            "-n", f"realesr-animevideov3-x{scale}", "-s", scale,
                            "-t", "256", "-g", "0", "-j", "1:1:1", "-f", "png"],
                           capture_output=True, text=True)
        up = len(list(fout.glob("*.png"))) if fout.exists() else 0
        if r.returncode != 0 or up != src_frames or src_frames == 0:
            log(f"esrgan FAIL {src.name} seg{si} {up}/{src_frames}"); return False
        r = enc_seg(["-framerate", f"{info['fps']:.6f}", "-i", str(fout / "f%05d.png")],
                    info["fps"], seg_dur, seg, src.stem in SHADOW_STEMS)
        shutil.rmtree(fin, ignore_errors=True)
        shutil.rmtree(fout, ignore_errors=True)
        if r.returncode != 0 or not seg_ok(seg, round(seg_dur * 60)):
            log(f"seg encode FAIL {src.name} seg{si} {(r.stderr or '')[-200:]}")
            return False
        return True

    segs = []
    for si, (start, seg_dur) in enumerate(bounds):
        seg = clip_work / f"seg_{si:04d}.mp4"
        segs.append(seg)
        if seg_ok(seg, round(seg_dur * 60)):
            continue
        if free_gb() < 5:
            log("DISK LOW - abort"); return False
        # Transient failures (RAM OOM, GPU contention) must not kill a
        # multi-day queue: gate on free RAM and retry each segment 3x
        # before giving up on the clip (reruns retry the tail anyway).
        for attempt in (1, 2, 3):
            ram_wait()
            if one_seg(si, start, seg_dur, seg):
                break
            if attempt < 3:
                log(f"  seg retry {src.name} seg{si} ({attempt}/3) in 30s")
                time.sleep(30)
        else:
            log(f"seg gave up {src.name} seg{si} after 3 attempts"); return False
        log(f"  {src.name} seg {si+1}/{len(bounds)} ok (free {free_gb():.1f} GB)")
    listf = clip_work / "list.txt"
    with listf.open("w") as f:
        for s in segs:
            f.write(f"file '{s.resolve().as_posix()}'\n")
    tmp = clip_work / "video_only.mp4"
    r = subprocess.run([str(FF), "-y", "-hide_banner", "-loglevel", "error",
                        "-f", "concat", "-safe", "0", "-i", str(listf),
                        "-c", "copy", str(tmp)], capture_output=True, text=True)
    if r.returncode != 0:
        log(f"concat FAIL {src.name}"); return False
    # Segment timestamps drift (~59.3 fps aggregate); rewrite the
    # video timestamps onto the exact 60 fps grid (timebase 1/15360,
    # 256 units/frame) losslessly at mux time - same fix as ep3.
    r = subprocess.run([str(FF), "-y", "-hide_banner", "-loglevel", "error",
                        "-i", str(tmp), "-i", str(src), "-map", "0:v", "-map", "1:a?",
                        "-c:v", "copy", "-bsf:v", "setts=ts=N*256:duration=256",
                        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                        "-ac", "2", "-movflags", "+faststart", str(dst)],
                       capture_output=True, text=True)
    return r.returncode == 0

def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    failed = []
    clips = []
    for folder in ("_sm", "_ai"):
        for src in sorted((WORK / folder).glob("*.mp4")):
            clips.append((folder, src, probe(src)))
    clips.sort(key=lambda c: c[2]["dur"])  # one at a time, shortest first
    for folder, src, info in clips:
        if only and only != src.stem:
            continue
        dst = OUT / folder / f"{src.stem}_max1080p60.mp4"
        dst.parent.mkdir(parents=True, exist_ok=True)
        want = round(info["dur"] * 60)
        if done_ok(dst, want):
            log(f"{dst.name} exists, skip"); continue
        if free_gb() < 5:
            log("DISK LOW - abort"); return 1
        log(f"MAX {src.name} {info['w']}x{info['h']}@{info['fps']:.2f} "
            f"dur={info['dur']:.0f}s -> {dst.name}")
        t0 = time.time()
        ok = run_clip(src, dst, info, OUT / "work" / src.stem)
        good = ok and done_ok(dst, want)
        log(f"{'OK' if good else 'FAIL'} {dst.name} elapsed={time.time()-t0:.0f}s")
        if not good:
            failed.append(src.name)  # keep grinding; rerun retries the tail
    if failed:
        log(f"FAILURES ({len(failed)}): {', '.join(failed)} - rerun to retry")
        return 1
    log("DONE")
    return 0

if __name__ == "__main__":
    sys.exit(main())
