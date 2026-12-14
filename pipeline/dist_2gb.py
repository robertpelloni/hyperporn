"""dist_2gb - size-targeted 2GB distribution variants.

The finals are 10-19 GB - unshippable. This encodes a 2GB-per-file
distribution cut of any build/episode:

  python pipeline/dist_2gb.py                    # keeper + episodes found
  python pipeline/dist_2gb.py path/to/thing.mp4  # explicit

Method: average-bitrate NVENC VBR at a computed rate
(video_bitrate() below), with a verify-and-shrink retry loop so the
size target is HIT, not hoped for. Two things are non-negotiable and
verified per file:

  1. size <= target (2 GB = 2e9 bytes - safely under both the decimal
     and GiB readings of a "2GB" upload limit)
  2. frame count preserved - against the source's REAL decodable
     count, not just its container header (headers can overstate;
     see frames_agree) (a distribution variant that drops frames
     is a different video, not a smaller one)

Quality is audited, not assumed: VMAF of the variant against its
source on sampled windows is logged in dist_2gb.log (VMAF is
optional; it degrades to n/a when libvmaf is absent) so the 2GB
tradeoff is a number the user can look at, not a surprise.

Bitrate budget: target_bits * 0.99 for muxing overhead, minus the
audio track (AAC 320k when the source has audio - high-quality,
size budget comes out of video, never audio), divided by duration. Episodes land at
~1.9 Mbps (1080p60 at that rate is soft but that IS the 2GB constraint
for 2.4h of content); the keeper lands at ~6 Mbps (comfortable).

Outputs: dist/<name>_2gb.mp4. Resumable: verified outputs skip.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

TARGET_BYTES = 2_000_000_000   # 2 GB decimal - safe under any "2GB" limit
AUDIO_KBPS = 320               # high-quality audio (spec 2b); video takes what is left
SIZE_SLACK = 0.98              # retry threshold: re-encode if >102% of target
VMAF_WINDOWS = [(0.3, 10.0), (0.6, 10.0)]  # (position fraction, seconds)

LOG = lib.PIPE / "dist_2gb.log"


def w(msg):
    line = f"{time.strftime('%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def video_bitrate(dur_s, target_bytes, audio_kbps, has_audio):
    """Bits/s for video so the whole file lands under target_bytes.

    Pure function (unit-tested): 1% for container/muxing overhead,
    audio subtracted first. dur_s<=0 or nonpositive budgets raise so
    a silent 0-bitrate encode can never happen.
    """
    if dur_s <= 0:
        raise ValueError(f"bad duration {dur_s}")
    total_bits = target_bytes * 8 * 0.99
    audio_bits = (audio_kbps * 1000 * dur_s) if has_audio else 0
    video_bits = total_bits - audio_bits
    if video_bits <= 0:
        raise ValueError("target too small for audio track")
    return int(video_bits / dur_s)


def probe_streams(p):
    r = lib.run([str(lib.FP), "-v", "error", "-show_entries",
                 "stream=codec_type", "-of", "csv=p=0", str(p)])
    kinds = (r.stdout or "").strip().splitlines()
    return "audio" in kinds


def encode_pass(src, dst, vbps, audio_kbps, has_audio, frames):
    """One NVENC VBR attempt at vbps. multipass=fullres refines quality
    within the pass budget; maxrate/bufsize keep spikes from blowing
    the size target."""
    cmd = [str(lib.FF), "-y", "-v", "error", "-i", str(src),
           "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr",
           "-b:v", str(vbps), "-maxrate", str(int(vbps * 1.5)),
           "-bufsize", str(vbps * 2), "-multipass", "fullres",
           "-pix_fmt", "yuv420p"]
    if has_audio:
        cmd += ["-c:a", "aac", "-b:a", f"{audio_kbps}k", "-ar", "48000"]
    else:
        cmd += ["-an"]
    cmd += ["-movflags", "+faststart", "-frames:v", str(frames), str(dst)]
    return lib.run(cmd)


def dist_verified(dst, src, src_info, target):
    """Size under target AND frames preserved (see frames_agree)."""
    if not dst.exists():
        return False
    if dst.stat().st_size > target:
        return False
    ok, _ = frames_agree(dst, src, src_info["frames"])
    return ok


def frames_agree(dst, src, want):
    """True if dst preserves the source's frame count.

    `want` is the source's header count (cheap). When dst disagrees
    with it, settle the dispute with a decode count of the source -
    container metadata can overstate reality (ep3 2026-12-04: header
    470132 vs 470116 decodable), and a distribution variant must
    preserve what the source actually decodes. Returns (ok, count)."""
    if lib.verify(dst, want):
        return True, want
    real = lib.probe_real_frames(src)
    return lib.verify(dst, real), real


def vmaf_spot(src, dst, dur_s):
    """Mean VMAF over sampled windows (source is the reference).

    Slow-ish (CPU) so windows are short; this is a sanity number for
    the report, not a benchmark suite.
    """
    scores = []
    for frac, secs in VMAF_WINDOWS:
        ss = max(0.0, dur_s * frac)
        r = lib.run([str(lib.FF), "-v", "error",
                     "-ss", f"{ss:.2f}", "-t", f"{secs:.2f}", "-i", str(dst),
                     "-ss", f"{ss:.2f}", "-t", f"{secs:.2f}", "-i", str(src),
                     "-lavfi", "libvmaf=n_threads=4", "-f", "null", "-"])
        import re
        m = re.findall(r"VMAF score:\s*([0-9.]+)", r.stderr or "")
        if m:
            scores.append(float(m[-1]))
    return sum(scores) / len(scores) if scores else None


def build_targets():
    """Keeper + episode finals, if present."""
    cfg = lib.load_config()
    tag = f"{cfg['speeds'][0]:g}x"
    out = []
    keeper = (lib.WORK / cfg["paths"]["builds"] /
              lib.out_key(cfg, tag) / "build.mp4")
    if keeper.exists():
        out.append(keeper)
    for name in ("ultramix_ep1_1080p60.mp4", "ultramix_ep2_1080p60.mp4",
                 "ultramix_ep3_1080p60.mp4"):
        p = lib.WORK / name
        if p.exists():
            out.append(p)
    return out


def run_one(src):
    dist = lib.WORK / "dist"
    dist.mkdir(exist_ok=True)
    dst = dist / f"{src.stem}_2gb.mp4"
    info = lib.probe(src)
    has_audio = probe_streams(src)
    if dist_verified(dst, src, info, TARGET_BYTES):
        w(f"{src.name}: exists+verified ({dst.stat().st_size/1e9:.2f}GB), skip")
        return True
    vbps = video_bitrate(info["dur"], TARGET_BYTES,
                         AUDIO_KBPS, has_audio)
    w(f"{src.name}: dur={info['dur']:.0f}s frames={info['frames']} "
      f"audio={has_audio} -> video {vbps/1e6:.2f} Mbps")
    for attempt in (1, 2, 3):
        t0 = time.time()
        r = encode_pass(src, dst, vbps, AUDIO_KBPS, has_audio, info["frames"])
        if r.returncode != 0:
            w(f"  attempt {attempt}: ENCODE FAIL {(r.stderr or '')[-160:]}")
            return False
        size = dst.stat().st_size
        w(f"  attempt {attempt}: {size/1e9:.2f}GB "
          f"({size/TARGET_BYTES*100:.1f}% of target) "
          f"in {(time.time()-t0)/60:.0f} min")
        if size <= TARGET_BYTES:
            ok, real = frames_agree(dst, src, info["frames"])
            if not ok:
                w(f"  FRAME COUNT MISMATCH - fail (src decodes {real}, "
                  f"header said {info['frames']})")
                return False
            if real != info["frames"]:
                w(f"  note: src header said {info['frames']} frames but "
                  f"decodes {real}; variant preserves the real count")
            score = vmaf_spot(src, dst, info["dur"])
            w(f"  vmaf spot: {score:.1f}" if score else "  vmaf: n/a")
            w(f"{src.name}: OK -> {dst}")
            return True
        # over target: scale rate by the overshoot and retry
        vbps = int(vbps * TARGET_BYTES / size * SIZE_SLACK)
        w(f"  over target - retrying at {vbps/1e6:.2f} Mbps")
    w(f"{src.name}: FAILED size target after 3 attempts")
    return False


def main():
    targets = [Path(a) for a in sys.argv[1:]] or build_targets()
    if not targets:
        w("no targets found")
        return 1
    results = {}
    for src in targets:
        results[src.name] = run_one(src)
    w("dist: " + ", ".join(f"{k}={'OK' if v else 'FAIL'}"
                           for k, v in results.items()))
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
