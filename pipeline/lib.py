"""pipeline.lib - shared helpers for the speed/BPM pipeline.

Everything here is pure or subprocess-thin so it is testable. The step
scripts in pipeline/steps/ contain only orchestration and docs.
"""
import json
import os
import re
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
    # HPN_CONFIG env override: variant renders run the whole chain
    # against an alternate config without thrashing config.json
    p = Path(os.environ.get("HPN_CONFIG", PIPE / "config.json"))
    try:
        cfg = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"config unreadable or invalid: {p}") from e
    cfg["fps"] = 60.0
    return cfg


def _fps_from_rates(avg_s, r_s):
    """Pick fps from ffprobe's two rate fields.

    avg_frame_rate (nb_frames/duration) lies on concat-demuxer output
    at ~70k-seam scale: a 33 GB build of exact 60 fps atoms probed
    64.0 while r_frame_rate stayed 60/1 (2026-12-14) - the duration
    header is the lying field.  Prefer the declared nominal rate when
    it is a clean positive integer; otherwise use the average (NTSC
    30000/1001, unknown 0/0)."""
    def _rate(s):
        num, _, den = s.partition("/")
        d = float(den or 1)
        return float(num) / d if d else 0.0
    avg, nom = _rate(avg_s), _rate(r_s)
    return nom if (nom.is_integer() and nom > 0) else avg


def probe(path):
    """Return dict(w,h,fps,frames,dur) for a video file."""
    r = subprocess.run(
        [str(FP), "-v", "error", "-show_entries",
         "stream=codec_type,width,height,avg_frame_rate,r_frame_rate,nb_frames",
         "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=900)
    try:
        d = json.loads(r.stdout)
        v = next(s for s in d["streams"] if s["codec_type"] == "video")
    except (ValueError, KeyError, StopIteration) as e:
        raise ValueError(f"probe failed: {path}") from e
    return {"w": v["width"], "h": v["height"],
            "fps": _fps_from_rates(v["avg_frame_rate"], v["r_frame_rate"]),
            "frames": int(v.get("nb_frames") or 0),
            "dur": float(d["format"]["duration"])}


_PTSCOUNT_CACHE = Path(__file__).resolve().parent / "out" /     "_ptscount_cache.json"


def _ptscount_cache_load():
    try:
        return json.loads(_PTSCOUNT_CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def probe_real_frames(path):
    """Playable timeline count - ground truth for frame preservation.

    A container's nb_frames header counts SAMPLES, not timeline
    moments: ep3 (2026-12-04) has 470132 packets but only 470115
    distinct PTS - 17 duplicated timestamps at the chunk-assembly
    seams (~448.9s apart) where concat double-emitted a sample. A
    player collapses duplicate-PTS frames, so the timeline is what a
    distribution variant must preserve (ep3's 470116-frame cut is
    correct: it matches the timeline within tolerance).

    Counted at the DEMUX layer (distinct valid PTS + count of missing
    ones) - seconds, no decode. Earlier methods were both wrong AND
    slow: ffprobe -count_frames and the decoder's -f null output both
    report the packet count here (470132) and cost a full decode per
    call. Results cached by (path, mtime, size); zero never cached."""
    p = Path(path)
    try:
        st = p.stat()
        key = f"{p.resolve()}|{st.st_mtime_ns}|{st.st_size}"
    except OSError:
        return 0
    cache = _ptscount_cache_load()
    if key in cache:
        try:
            return int(cache[key])
        except (TypeError, ValueError):
            pass  # corrupt cache entry: fall through to a fresh count
    try:
        r = subprocess.run(
            [str(FP), "-v", "error", "-select_streams", "v:0",
             "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        return 0  # never cached; a later call retries
    rows = [x.strip() for x in (r.stdout or "").splitlines() if x.strip()]
    if not rows:
        return 0
    missing = sum(1 for x in rows if x == "N/A")
    n = len({x for x in rows if x != "N/A"}) + missing
    if n > 0:
        cache[key] = n
        try:
            _PTSCOUNT_CACHE.parent.mkdir(parents=True, exist_ok=True)
            tmp = _PTSCOUNT_CACHE.with_suffix(".tmp")
            tmp.write_text(json.dumps(cache), encoding="utf-8")
            os.replace(tmp, _PTSCOUNT_CACHE)   # atomic
        except OSError:
            pass
    return n


def free_gb(path=None):
    return shutil.disk_usage(path or WORK).free / 1e9


def verify(path, expect_frames, expect_fps=60.0, expect_wh=(1920, 1080), tol=None):
    """Frame-exact verification gate: True only if the file matches spec.

    tol: frame-count tolerance; defaults to FRAME_TOL.  Pass 0 for
    atom-level cuts where per-atom drift accumulates over ~70k atoms
    and the build-level check sums exact plan counts.
    """
    if tol is None:
        tol = FRAME_TOL
    if not Path(path).exists():
        return False
    try:
        i = probe(path)
    except Exception:
        return False
    return (abs(i["frames"] - expect_frames) <= tol
            and abs(i["fps"] - expect_fps) < 0.5
            and (i["w"], i["h"]) == expect_wh)


def grid_tag(cfg, tag):
    """Output key for a beatgrid generation: speed + bpm + snap mode."""
    snap = cfg.get("snap", {}).get("mode", "off")
    suffix = "" if snap == "off" else f"_snap{snap}"
    return f"{tag}_bpm{cfg['bpm']:g}{suffix}"


def dip_tag(cfg):
    """Suffix naming which dip recipe a build carries (atoms/builds dirs
    and QC reports). The beatgrid itself is dip-independent, so only
    outputs that bake the dip in get this suffix - that's what keeps a
    full-width render from ever overwriting the half-width keeper."""
    d = cfg.get("dip", {})
    w = float(d.get("width", 1.0))
    e = int(d.get("every", 1))
    t = f"_w{round(w * 100):g}"
    if e > 1:
        t += f"e{e}"
    return t


def out_key(cfg, tag):
    """Directory key for dip-baked outputs (atoms + builds).

    The beatgrid/manifest are dip-independent and keep plain grid_tag
    names; everything that bakes the dip in gets the dip suffix so a
    variant render can never overwrite another variant's outputs."""
    return grid_tag(cfg, tag) + dip_tag(cfg)


def recipe_match(saved, cfg):
    """True if a stored recipe stamp equals the current config's.

    Both sides are normalized: stamps written before width/every keys
    existed still match their equivalent config (missing = default).
    A format bump must never invalidate finished builds.
    """
    # A missing/None stamp never matches: the caller must rebuild (or
    # self-heal a verified build). Passing None here used to crash the
    # whole assemble step on the second run of a failed build.
    if not isinstance(saved, dict):
        return False

    def norm(r):
        d = dict(r.get("dip", {}))
        return {"dip": {"floor": d.get("floor"),
                        "position": d.get("position"),
                        "width": float(d.get("width", 1.0)),
                        "every": int(d.get("every", 1)),
                        "skip_openings": bool(d.get(
                            "skip_openings", False))},
                "bpm": r.get("bpm"), "fps": r.get("fps"),
                "encoder": r.get("encoder")}
    return norm(saved) == norm(recipe(cfg))


SCD_THRESHOLD = 10.0
# A "scene" for the openings remedy lasts at least this long. These
# sources strobe hard enough that raw scdet fires ~1,700 times on a
# single clip (bcst, measured 2026-12-15); flashes arrive in bursts,
# real scene starts are isolated. Keeping only the first frame of
# each >= MIN_SCENE_FRAMES cluster cuts bcst to ~115 scenes (~4s
# average shot length, its actual editing pace) while the specimen
# hard cut (score 27.9) survives with a wide margin.
MIN_SCENE_FRAMES = 120


def scene_cuts(cfg, tag, stem, src):
    """Frame indices where a new scene starts in a retimed clip.

    Cached per (tag, stem) under paths["scenecuts"]; the cache records
    the source size/mtime and is recomputed when either changes.
    Detection: ffmpeg's scdet filter (threshold=0 tags every frame
    with lavfi.scd.score); a frame whose score >= SCD_THRESHOLD is
    the FIRST frame of a new scene. Calibrated 2026-12-15 on bcst:
    the known hard cut at frame 3964 scores 27.9 while in-scene
    motion stays <= ~3.5, so 10.0 separates with a wide margin.
    (The select-filter 'scene' value was tried first and is useless
    on this material: the same cut scores < 0.4 there because the
    two scenes share a mean luma.)
    """
    cdir = WORK / cfg["paths"].get("scenecuts", "pipeline/out/scenecuts")
    cf = cdir / tag / f"{stem}.json"
    try:
        st = src.stat()
        sig = {"size": st.st_size, "mtime": int(st.st_mtime),
               "threshold": SCD_THRESHOLD,
               "min_scene": MIN_SCENE_FRAMES}
    except OSError:
        return []
    if cf.exists():
        try:
            saved = json.loads(cf.read_text(encoding="utf-8"))
            if all(saved.get(k) == v for k, v in sig.items()):
                return saved["cuts"]
        except (OSError, ValueError, KeyError):
            pass
    cmd = [str(FF), "-hide_banner", "-i", str(src),
           "-vf", "scdet=threshold=0,metadata=print",
           "-f", "null", "-"]
    r = run(cmd)
    # metadata=print emits one Parsed_metadata score line per frame,
    # in decode order (= presentation order in these files), so the
    # running index IS the frame number. (No frame: header lines are
    # printed in this mode; an earlier parser that waited for them
    # silently found zero cuts - caught by the bcst specimen check.)
    cuts = []
    frame = -1
    for line in (r.stderr or "").splitlines():
        if "Parsed_metadata" not in line:
            continue
        m = re.search(r"lavfi\.scd\.score=([0-9.]+)", line)
        if not m:
            continue
        frame += 1
        if float(m.group(1)) >= SCD_THRESHOLD:
            cuts.append(frame)
    cuts = sorted(set(cuts))
    clustered, last = [], -MIN_SCENE_FRAMES
    for c in cuts:
        if c - last >= MIN_SCENE_FRAMES:
            clustered.append(c)
            last = c
    cuts = clustered
    cf.parent.mkdir(parents=True, exist_ok=True)
    cf.write_text(json.dumps({**sig, "cuts": cuts}), encoding="utf-8")
    return cuts


def opening_atoms(cfg, tag, stem, src, atoms):
    """Indices of atoms that OPEN a scene in their source clip.

    Atom 0 always opens. Any atom whose [start, end) span holds the
    first frame of a new scene is an opening atom, and so is the atom
    immediately after it (the new scene's first FULL atom - together
    they are the ~0.9s the eye reads as the scene's opening). Remedy
    for the held-first-frame read at scene beginnings (diagnosis
    2026-12-15): opening atoms are never dipped - the dip's
    brightness pulse on a fresh scene's opening frames is what makes
    the opening read as one held/stretched frame under the strobe
    weave.
    """
    cuts = scene_cuts(cfg, tag, stem, src)
    out = {0}
    for idx, (start, end) in enumerate(atoms):
        if any(start <= c < end for c in cuts):
            out.add(idx)
            if idx + 1 < len(atoms):
                out.add(idx + 1)
    return out


def weave(grid, stems_a, stems_b):
    """Alternating A,B atom sequence: [[stem, idx, start, end], ...].

    Single source of truth for build order. s04 needs it too: rate
    variants (dip every Nth beat) must count parity in WEAVE order -
    the interleave means per-clip indices can't decide which beats dip.

    1:1 alternation runs the WHOLE build: the shorter pool CYCLES
    (restarts) until the longer pool is consumed exactly once, so the
    overlap effect never dies mid-build (user 2026-12-05: "Cycle the AI
    pool"). A repeated (stem, idx) atom is cut once and listed twice in
    concat.txt; repeats are spaced 2*pool_len weave positions apart (an
    even number), so period-2 dip selection (every=2) sees the same
    parity at every occurrence - no mask conflict for shared atoms.
    Total = 2 * max(|A|, |B|).
    """
    na = sum(len(grid[s]) for s in stems_a)
    nb = sum(len(grid[s]) for s in stems_b)
    if na == 0 or nb == 0:
        raise ValueError(f"weave needs both pools non-empty: |A|={na} |B|={nb}")
    ia = ib = pa = pb = 0
    out = []
    for _ in range(max(na, nb)):
        s = stems_a[ia]
        out.append([s, pa, *grid[s][pa]])
        pa += 1
        if pa >= len(grid[s]):
            ia += 1
            pa = 0
            if ia >= len(stems_a):
                ia = 0  # shorter pool restarts; the longer never wraps
        s = stems_b[ib]
        out.append([s, pb, *grid[s][pb]])
        pb += 1
        if pb >= len(grid[s]):
            ib += 1
            pb = 0
            if ib >= len(stems_b):
                ib = 0
    return out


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
    return {"dip": {"floor": cfg["dip"]["floor"],
                    "position": cfg["dip"]["position"],
                    "width": float(cfg["dip"].get("width", 1.0)),
                    "every": int(cfg["dip"].get("every", 1)),
                    "skip_openings": bool(cfg["dip"].get(
                        "skip_openings", False))},
            "bpm": cfg["bpm"], "fps": cfg["fps"],
            "encoder": cfg["encoder"]}


def run(cmd, timeout=4 * 3600):
    """Subprocess with a hard timeout.

    2026-12-08: an orphaned s01 sat blocked for 50 min on a hung
    child and stalled the whole chain - a grinder must fail a step,
    never hang it. On timeout the child is killed and a synthetic
    failure is returned so callers' rc checks behave normally."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            cmd, 1, "", f"TIMEOUT (killed after {timeout}s)")
