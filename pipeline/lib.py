"""pipeline.lib - shared helpers for the speed/BPM pipeline.

Everything here is pure or subprocess-thin so it is testable. The step
scripts in pipeline/steps/ contain only orchestration and docs.
"""
import json
import shutil
import subprocess
import time
from pathlib import Path

PIPE = Path(__file__).resolve().parent
WORK = PIPE.parent  # repo root (G:\\hyperporn or the C: checkout)
FFD = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin"
FF, FP = FFD / "ffmpeg.exe", FFD / "ffprobe.exe"

# Verified-OK tolerance for frame counts after retiming (encoder tail).
FRAME_TOL = 3


def clip_stem(path_or_name):
    """Clip stem with tier suffixes stripped: 'x_max1080p60' -> 'x'.

    Output naming stays clean no matter which tier library feeds the
    pipeline (_up1080, _max1080, or raw sources)."""
    stem = Path(path_or_name).stem
    for suffix in ("_max1080p60", "_1080p60"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
    return stem


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def load_config():
    cfg = json.loads((PIPE / "config.json").read_text(encoding="utf-8"))
    cfg["fps"] = 60.0
    return cfg


def probe(path):
    """Return dict(w,h,fps,frames,dur) for a video file."""
    r = subprocess.run(
        [str(FP), "-v", "error", "-show_entries",
         "stream=codec_type,width,height,avg_frame_rate,nb_frames",
         "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True)
    d = json.loads(r.stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    num, _, den = v["avg_frame_rate"].partition("/")
    rate = float(num) / float(den or 1) if float(den or 1) else 0.0
    return {"w": v["width"], "h": v["height"], "fps": rate,
            "frames": int(v.get("nb_frames") or 0),
            "dur": float(d["format"]["duration"])}


def free_gb(path=None):
    return shutil.disk_usage(path or WORK).free / 1e9


def verify(path, expect_frames, expect_fps=60.0, expect_wh=(1920, 1080)):
    """Frame-exact verification gate: True only if the file matches spec."""
    if not Path(path).exists():
        return False
    try:
        i = probe(path)
    except Exception:
        return False
    return (abs(i["frames"] - expect_frames) <= FRAME_TOL
            and abs(i["fps"] - expect_fps) < 0.5
            and (i["w"], i["h"]) == expect_wh)


def grid_tag(cfg, tag):
    """Output key for a beatgrid generation: speed + bpm + snap mode."""
    snap = cfg.get("snap", {}).get("mode", "off")
    suffix = "" if snap == "off" else f"_snap{snap}"
    return f"{tag}_bpm{cfg['bpm']:g}{suffix}"


def snap_bounds(bounds, shots, max_shift=8, mode="off", min_atom=6):
    """Shift interior atom boundaries onto nearby shot cuts.

    IMPORTANT: no footage is ever dropped or duplicated - snapping only
    moves where two consecutive atoms meet, so the tiling of [0, frames)
    stays exact. It changes WHERE cuts land, never WHAT is included.

    mode 'off'      : no snapping
    mode 'close'    : snap only when a shot cut lies within max_shift
    mode 'alternate': 'close' plus only every other boundary
    """
    if mode == "off" or not shots:
        return list(bounds)
    out = list(bounds)
    for i in range(1, len(out) - 1):
        if mode == "alternate" and i % 2 == 1:
            continue
        b = out[i]
        cand = min(shots, key=lambda s: abs(s - b))
        if abs(cand - b) <= max_shift:
            lo, hi = out[i - 1] + min_atom, out[i + 1] - min_atom
            if lo <= cand <= hi:
                out[i] = cand
    return out


def beat_cut_positions(frames, fps, bpm, beats_per_atom):
    """Drift-free atom boundaries for a clip.

    Beat i sits at frame round(i * fps * 60 / bpm). Independent rounding
    (not accumulation) keeps every boundary within 0.5 frame of the true
    grid forever - this is the fix for the 26-frame drift documented in
    ROAST_FIXES.md. Atom boundaries take every `beats_per_atom` beats.
    Frames beyond the last full atom form a trailing tail atom.
    Returns [(start, end), ...] covering [0, frames) exactly once.
    """
    if frames <= 0 or beats_per_atom <= 0:
        raise ValueError("frames and beats_per_atom must be positive")
    step = fps * 60.0 / bpm * beats_per_atom
    bounds = [0]
    k = 1
    while round(k * step) < frames:
        bounds.append(round(k * step))
        k += 1
    bounds.append(frames)
    return [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)
            if bounds[i + 1] > bounds[i]]


def dip_multiplier_value(j, atom_len, floor, position, width=1.0):
    """Brightness multiplier for frame j of one dip period.

    position='center': 1 at edges, `floor` at middle (no boundary flash).
    position='start' : `floor` at frame 0, 1 at last frame.
    width: fraction of the period the trough may occupy - the V is
    clamped to full brightness outside it (width=0.5 = half-width
    blink: same depth, half the time dark; width=1.0 = full V).

    Single source of truth for dip shape; masks are generated from
    these values (see write_mask_video) instead of hand-built geq
    expressions.
    """
    if atom_len > 1:
        if position == "center":
            tri = abs(2 * j / (atom_len - 1) - 1)
        elif position == "start":
            tri = j / (atom_len - 1)
        else:
            raise ValueError(f"unknown dip position: {position}")
        if width < 1.0:
            tri = min(1.0, tri / width)
    else:
        tri = 1.0
    return floor + (1 - floor) * tri


def write_mask_video(path, values, fps=60):
    """Tiny (2x2) gray mask video: pixel = 255 * multiplier per frame.

    Rawvideo pipe with exact per-frame values - no geq expression
    syntax to get wrong. 2x2 keeps it tiny; the dip is spatially
    uniform so scaling up (in MASK_FC) loses nothing.
    """
    raw = bytearray()
    for v in values:
        raw += bytes([max(0, min(255, round(v * 255)))]) * 12  # 2x2 rgb24
    r = subprocess.run(
        [str(FF), "-y", "-v", "error", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-s", "2x2", "-r", str(fps), "-i", "-",
         "-frames:v", str(len(values)), "-c:v", "libx264", "-preset",
         "ultrafast", "-qp", "0", "-pix_fmt", "yuv420p", str(path)],
        input=bytes(raw), capture_output=True)
    return r.returncode == 0


def recipe(cfg):
    """Identity of everything baked into atoms besides the frame plan.

    The frame plan (atom boundaries) is invisible to dip/encoder
    changes, so skip-guards that compare plans alone would happily
    reuse a build baked with the OLD settings. Every build stores this
    as build.recipe.json and both the s04 cutting guard and the s05
    skip check require an exact match before reusing anything.
    """
    return {"dip": cfg["dip"], "bpm": cfg["bpm"], "fps": cfg["fps"],
            "encoder": cfg["encoder"]}


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)
