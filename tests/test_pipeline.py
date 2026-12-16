"""Regression tests for the HPN pipeline state.

Run: python -m pytest tests/ -x -q
Probes only (no encodes). These lock the verified facts that the
builders rely on, so a future session detects drift early:
sources present, trims sane, finals frame-exact, upscale
libraries at spec, dedupe pool intact.
"""
import importlib.util, json, shutil, subprocess
from pathlib import Path

WORK = Path(__file__).resolve().parent.parent
FP = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffprobe.exe"


def _load_module(name, path):
    """Load a repo .py as a module.

    spec_from_file_location returns Optional; asserting the loader up
    front keeps the dynamic import type-clean (Pyright strict) and
    fails loudly if the file ever goes missing."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, path
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def probe(p):
    r = subprocess.run([str(FP), "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,avg_frame_rate,nb_frames",
                        "-show_entries", "format=duration", "-of", "json", str(p)],
                       capture_output=True, text=True)
    d = json.loads(r.stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    return v, float(d["format"]["duration"])

def test_sources_exist():
    kept = json.loads((WORK / "dedupe_report.json").read_text())["kept_pool"]
    assert kept, "empty SM pool"
    for stem in kept:
        assert (WORK / "_sm" / f"{stem}.mp4").exists(), f"missing _sm/{stem}"
    for i in range(1, 16):
        assert (WORK / "_ai" / f"ext{i:02d}.mp4").exists(), f"missing ext{i:02d}"

def test_trims_within_durations():
    trims = json.loads((WORK / "trims_v2.json").read_text())
    assert len(trims) >= 25
    for name, t in trims.items():
        assert 0 <= t["head_trim_s"] <= 45, name
        assert 0 <= t["tail_trim_s"] <= 90, name
        assert t["head_trim_s"] + t["tail_trim_s"] < t["dur"], name

def test_ultramix_episodes_frame_exact():
    expect = {"ultramix_ep1_1080p60.mp4": 512408,
              "ultramix_ep2_1080p60.mp4": 512408,
              "ultramix_ep3_1080p60.mp4": 470132}
    for name, frames in expect.items():
        v, dur = probe(WORK / name)
        assert (v["width"], v["height"]) == (1920, 1080), name
        assert int(v["nb_frames"]) == frames, name
        assert abs(dur - frames / 60) < 1.0, name

def test_upscale_library_specs():
    outs = list((WORK / "_up1080").rglob("*_1080p60.mp4"))
    assert len(outs) >= 49
    for p in outs[:8]:  # sample: full sweep is slow
        v, _ = probe(p)
        assert (v["width"], v["height"]) == (1920, 1080), p.name

def test_max_library_specs():
    outs = list((WORK / "_max1080").rglob("*_max1080p60.mp4"))
    assert len(outs) >= 10
    for p in outs:
        v, _ = probe(p)
        assert (v["width"], v["height"]) == (1920, 1080), p.name
        num, _, den = v["avg_frame_rate"].partition("/")
        assert abs(float(num) / float(den) - 60) < 0.6, p.name

def test_dip_multiplier_width():
    """Dip shape knobs: depth (floor) and width (trough fraction) are
    independent; width<1 clamps the V to full brightness outside its
    window (half-width = same depth, half the time dark)."""
    lib = _load_module("lib", WORK / "pipeline" / "lib.py")
    L, floor = 25, 0.188   # odd length: a frame sits exactly on the trough
    full = [lib.dip_multiplier_value(j, L, floor, "center", 1.0)
            for j in range(L)]
    half = [lib.dip_multiplier_value(j, L, floor, "center", 0.5)
            for j in range(L)]
    # depth identical at the trough (width never touches depth)
    assert abs(min(full) - min(half)) < 1e-9
    assert abs(min(full) - floor) < 1e-9
    # edges fully bright in both
    assert full[0] == half[0] == 1.0
    # half-width: clamped to full brightness near the edges, full-width: not
    assert half[2] == 1.0 and half[-3] == 1.0
    assert full[2] < 1.0
    # half-width spends visibly less time dark
    dark = lambda v: sum(1 for x in v if x < 0.6)
    assert dark(half) < dark(full) / 2 + 1
    # frame counts: masks are exact-length (regression: 2x2 rawwriter)
    m = WORK / "pipeline" / "out" / "_masks" / "_test_width.mp4"
    m.parent.mkdir(parents=True, exist_ok=True)
    assert lib.write_mask_video(m, half)
    r = subprocess.run([str(FP), "-v", "error", "-select_streams", "v",
                        "-show_entries", "stream=nb_frames", "-of",
                        "csv=p=0", str(m)], capture_output=True, text=True)
    assert int(r.stdout.strip()) == L, r.stdout


def test_dist_bitrate_math():
    """2GB budget: video bits = target - audio - 1% muxing overhead."""
    m = _load_module("dist2gb", WORK / "pipeline" / "dist_2gb.py")
    # 1000s with audio: total 2e9*8*0.99 = 15.84e9 bits, audio 128e3*1000
    bps = m.video_bitrate(1000, 2_000_000_000, 128, True)
    assert abs(bps - (2e9 * 8 * 0.99 - 128_000 * 1000) / 1000) < 2
    # no audio: whole budget to video
    bps2 = m.video_bitrate(1000, 2_000_000_000, 128, False)
    assert bps2 > bps
    # 2.4h episode-style budget lands ~1.9 Mbps (the documented softness)
    bps3 = m.video_bitrate(8540, 2_000_000_000, 128, True)
    assert 1.5e6 < bps3 < 2.2e6, bps3
    # guard rails: garbage durations/undersized targets must raise,
    # never encode at 0 bitrate
    for bad in (0, -1):
        try:
            m.video_bitrate(bad, 2_000_000_000, 128, True)
            assert False, "accepted bad duration"
        except ValueError:
            pass
    try:
        m.video_bitrate(1000, 1000, 128, True)   # audio alone over budget
        assert False, "accepted impossible budget"
    except ValueError:
        pass


def test_weave_plan_totals():
    """Lock the s05 weave plan: alternating A/B atom sequence totals.

    Pure data (manifest + beatgrid), no encodes. These numbers are the
    contract between s04 cutting and s05 assembly - if config bpm/speeds
    or source pools change intentionally, update them here too."""
    import json
    tot = {}
    for speed in (1.0, 1.15, 1.25):
        tag = f"{speed:g}x"
        grid = json.loads((WORK / "pipeline" / "out" / "beatgrid" /
                           f"{tag}_bpm140.json").read_text())["clips"]
        man = json.loads((WORK / "pipeline" / "out" / "manifest" /
                          f"{tag}.json").read_text())
        a = sorted(s for s, r in man.items() if r["pool"] == "a")
        b = sorted(s for s, r in man.items() if r["pool"] == "b")
        assert a and b, tag
        # every manifest stem must have grid positions
        for s in a + b:
            assert grid.get(s), f"{tag}/{s} missing from beatgrid"
        tot[tag] = sum(len(grid[s]) for s in a + b)
    # 2026-12-07 full-material re-plan (user 2026-12-05): 1x is the
    # whole _up1080 library (31a + 19b = 50 clips, 62400 atoms).
    # 1.15x/1.25x stay locked to the older 18-clip keeper weave until
    # they are rebuilt on purpose - update this table when they are.
    assert tot == {"1x": 62400, "1.15x": 6140, "1.25x": 5650}, tot

def test_mask_multiply_color():
    """The s04 mask multiply must happen in real RGB, never YUV.

    blend's format negotiation picks yuv420p even with one rgb24 arm
    (packed rgb24 is not a blend format), which multiplies the
    offset-encoded chroma planes by the mask's neutral 128 - chroma
    halves around zero and everything goes green. Solid red measured
    (0,42,0) through the buggy graph; PIPELINE.md documents this exact
    failure ("multiply in RGB (format=gbrp), never YUV"). This test
    runs solid red and white through s04's actual MASK_FC constant so
    the fast path can never regress again unnoticed."""
    s04 = _load_module("s04mod", WORK / "pipeline" / "steps" / "s04_atoms.py")
    FFB = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin"
    mask = WORK / "pipeline" / "out" / "_masks" / "_test_mask26.mp4"
    mask.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(FFB / "ffmpeg.exe"), "-y", "-v", "error",
                    "-f", "lavfi", "-i", "color=white:s=2x2:r=60:d=0.44",
                    "-vf", "format=rgb24,geq=r='r(X,Y)*(0.2)':"
                           "g='g(X,Y)*(0.2)':b='b(X,Y)*(0.2)'",
                    "-frames:v", "26", "-c:v", "libx264", "-preset",
                    "ultrafast", "-qp", "0", str(mask)],
                   check=True, capture_output=True)
    for name, lavfi in [("red", "color=red:s=1920x1080:r=60:d=0.4"),
                        ("white", "color=white:s=1920x1080:r=60:d=0.4")]:
        out = WORK / "pipeline" / "out" / f"_masks/_test_{name}.mp4"
        subprocess.run([str(FFB / "ffmpeg.exe"), "-y", "-v", "error",
                        "-f", "lavfi", "-i", lavfi, "-i", str(mask),
                        "-filter_complex", s04.MASK_FC,
                        "-frames:v", "8", str(out)],
                       check=True, capture_output=True)
        r = subprocess.run([str(FFB / "ffmpeg.exe"), "-v", "error",
                            "-i", str(out), "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-"],
                           capture_output=True, check=True)
        d = r.stdout
        n = len(d) // 3
        R = sum(d[0::3]) / n
        G = sum(d[1::3]) / n
        B = sum(d[2::3]) / n
        if name == "red":
            # red must stay red-dominant after the 0.2 multiply
            assert R > 2 * max(G, B) + 5, (R, G, B)
        else:
            # white must stay neutral: equal channels
            assert max(R, G, B) - min(R, G, B) < 8, (R, G, B)


def test_frames_agree_arbitrates_headers():
    """Frame preservation is judged against the source's REAL decodable
    count, not its container header.

    Container nb_frames can overstate reality (ep3 dist run 2026-12-04:
    header 470132 vs 470116 decodable - encoder-tail metadata from chunk
    assembly), so when a cheap header check disagrees, dist_2gb settles
    it with a decode count (lib.probe_real_frames). A variant that
    preserves the real count is correct even if the header lies; a
    variant that really lost frames must still fail."""
    m = _load_module("dist2gb", WORK / "pipeline" / "dist_2gb.py")
    lib = _load_module("lib", WORK / "pipeline" / "lib.py")
    FFB = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin"
    tmp = WORK / "pipeline" / "out" / "_masks"
    tmp.mkdir(parents=True, exist_ok=True)
    src = tmp / "_test_fa_src.mp4"
    same = tmp / "_test_fa_same.mp4"
    short = tmp / "_test_fa_short.mp4"
    for p, frames in ((src, 30), (same, 30), (short, 15)):
        subprocess.run([str(FFB / "ffmpeg.exe"), "-y", "-v", "error",
                        "-f", "lavfi", "-i", "color=red:s=1920x1080:r=60:d=1",
                        "-frames:v", str(frames), "-c:v", "libx264",
                        "-preset", "ultrafast", "-qp", "0", str(p)],
                       check=True, capture_output=True)
    # ground truth: decode count, not header
    assert lib.probe_real_frames(src) == 30
    # agree path: header claim matches, no arbitration needed
    assert m.frames_agree(same, src, 30) == (True, 30)
    # lying/wrong claim: falls through to the decode count and passes
    assert m.frames_agree(same, src, 40) == (True, 30)
    assert m.frames_agree(same, src, 10) == (True, 30)
    # a variant that really lost frames fails even when the header
    # overstates - the ep3 failure mode, caught instead of shipped
    assert m.frames_agree(short, src, 30) == (False, 30)


def test_singlepass_segments_exact():
    """The 4K direct-branch fast path (single-pass muxer cut) is
    frame-exact and complete.

    Locked after proto_muxseg 2026-12-04: without -fps_mode
    passthrough the framework falls back to a 25fps rate assumption,
    the sink duplicates frames at the encoder boundary (non-monotonic
    dts) and the muxer NEVER SPLIT (1 seg of 502 frames). With it:
    exact frame counts and an IDR at every bounds-grid split.
    """
    m = _load_module("upmax", WORK / "upscale_max.py")
    FFB = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin"
    tmp = WORK / "pipeline" / "out" / "_masks" / "_test_sp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    src4k = tmp / "src4k.mp4"
    subprocess.run([str(FFB / "ffmpeg.exe"), "-y", "-v", "error",
                    "-f", "lavfi", "-i", "testsrc2=s=3840x2160:r=30:d=2.2",
                    "-c:v", "libx264", "-preset", "ultrafast", "-qp", "20",
                    str(src4k)], check=True, capture_output=True)
    info = {"w": 3840, "h": 2160, "fps": 30.0, "dur": 2.2}
    bounds = [(0.0, 1.0), (1.0, 1.0), (2.0, 0.2)]   # tail merge, like run_clip
    assert m.singlepass_cut(src4k, info, bounds, tmp), "singlepass failed"
    for si, (_, d) in enumerate(bounds):
        assert m.seg_ok(tmp / f"seg_{si:04d}.mp4", round(d * 60)),             f"seg{si} failed the seg_ok gate"


def test_shadow_fix_neutralizes_darks():
    """Black-balance fix: luma-keyed chroma suppression neutralizes
    dark-region tint while midtone chroma survives.

    Locked after the 2026-12-05 shadow-tint report (qc/black_check_all
    .txt: worst offenders carried red chroma in darks up to 7x
    mean(G,B), e.g. csd1 (44.9, 6.6, 6.2); true black floor stayed
    neutral). Also asserts upscale_max.SHADOW_FC == shadow_fix.SHADOW_FC
    so the tier chain and the QC generator can never drift apart."""
    upmax = _load_module("upmax2", WORK / "upscale_max.py")
    sfix = _load_module("shadow_fix", WORK / "pipeline" / "qc" / "shadow_fix.py")
    assert upmax.SHADOW_FC == sfix.SHADOW_FC, "SHADOW_FC drift"
    assert upmax.SHADOW_FIX == set(sfix.SHADOW_FIX), "SHADOW_FIX drift"
    assert upmax.SHADOW_FIX_AI == set(sfix.SHADOW_FIX_AI), "SHADOW_FIX_AI drift"
    FFB = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin"
    tmp = WORK / "pipeline" / "out" / "_masks" / "_test_sf"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    # synthetic: top half dark red (shadow), bottom half bright red
    # (midtone) - the fix must neutralize only the top
    src4 = tmp / "src.mp4"
    subprocess.run([str(FFB / "ffmpeg.exe"), "-y", "-v", "error",
                    "-f", "lavfi", "-i",
                    "color=c=gray:s=64x64:r=10:d=0.4,"
                    "drawbox=x=0:y=0:w=64:h=32:color=0x300806:t=fill,"
                    "drawbox=x=0:y=32:w=64:h=32:color=0xCC2211:t=fill",
                    "-c:v", "libx264", "-preset", "ultrafast", "-qp", "0",
                    str(src4)], check=True, capture_output=True)
    out = tmp / "fixed.mp4"
    subprocess.run([str(FFB / "ffmpeg.exe"), "-y", "-v", "error",
                    "-i", str(src4), "-vf", f"format=yuv420p,{upmax.SHADOW_FC}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-qp", "0",
                    str(out)], check=True, capture_output=True)
    r = subprocess.run([str(FFB / "ffmpeg.exe"), "-v", "error", "-i", str(out),
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True, check=True)
    d = r.stdout

    def region_mean(y0, y1):
        s = [0.0, 0.0, 0.0]
        n = 0
        for y in range(y0, y1):
            for x in range(64):
                i = (y * 64 + x) * 3
                s[0] += d[i]
                s[1] += d[i + 1]
                s[2] += d[i + 2]
                n += 1
        return [v / n for v in s]

    top = region_mean(0, 32)    # dark red -> must go neutral
    bot = region_mean(32, 64)   # bright red -> must stay red
    assert max(top) - min(top) < 8, f"darks not neutral: {top}"
    assert bot[0] > 2 * max(bot[1], bot[2]), f"midtone lost red: {bot}"


def test_weave_cycles_shorter_pool():
    """The shorter pool restarts so 1:1 alternation never dies mid-build
    (user 2026-12-05 "Cycle the AI pool"): total = 2 * max(|A|, |B|), the
    longer pool's atoms appear exactly once, and repeats of the shorter
    pool keep EVEN weave spacing - period-2 dip parity (every=2) sees the
    same parity at every occurrence, so one shared atom file (cut once,
    listed twice in concat) serves both slots. s04 enumerates the GRID
    (unique atoms), s05 lists the seq (with repeats)."""
    lib = _load_module("lib", WORK / "pipeline" / "lib.py")
    grid = {"a1": [[0, 1], [1, 2], [2, 3]], "b1": [[0, 1]]}
    plan = lib.weave(grid, ["a1"], ["b1"])
    assert len(plan) == 6  # 2 * max(3, 1)
    assert [e[0] for e in plan] == ["a1", "b1"] * 3
    # longer pool: each (stem, idx) exactly once
    assert sorted(e[1] for e in plan if e[0] == "a1") == [0, 1, 2]
    # shorter pool: idx 0 repeats at even weave spacing (parity-safe)
    assert all(e[1] == 0 for e in plan if e[0] == "b1")
    pos = [i for i, e in enumerate(plan) if e[0] == "b1"]
    assert [pos[i + 1] - pos[i] for i in range(len(pos) - 1)] == [2, 2]
    # an empty pool is a hard error (a single-side "weave" is never valid)
    try:
        lib.weave(grid, ["a1"], [])
        raise RuntimeError("weave accepted an empty pool")
    except ValueError:
        pass


def test_recipe_match_none_safe():
    """A missing recipe stamp must not crash the skip-guard.

    2026-12-12: s05 wrote build.recipe.json only AFTER a successful
    assemble, so a crash/kill in that window left plan+mp4 with no
    stamp. The next run hit recipe_match(None, cfg) and died with
    AttributeError instead of re-assembling (killed the whole
    render_variants chain). None/non-dict stamps are a hard non-match;
    callers self-heal a verified build by stamping it."""
    lib = _load_module("lib", WORK / "pipeline" / "lib.py")
    cfg = {
        "dip": {"floor": 0.188, "position": "center",
                "width": 0.5, "every": 1},
        "bpm": 140, "fps": 60, "encoder": "h264_nvenc",
    }
    assert lib.recipe_match(None, cfg) is False
    assert lib.recipe_match({}, cfg) is False  # empty dict has no dip
    good = lib.recipe(cfg)
    assert lib.recipe_match(good, cfg) is True
    # old-format stamp (no width/every) matches ONLY the default-width
    # equivalent - a width=0.5 cfg is a real drift, not a format gap
    old = {"dip": {"floor": 0.188, "position": "center"},
           "bpm": 140, "fps": 60, "encoder": "h264_nvenc"}
    assert lib.recipe_match(old, cfg) is False
    flat = dict(cfg, dip={"floor": 0.188, "position": "center",
                          "width": 1.0, "every": 1})
    assert lib.recipe_match(old, flat) is True
    drifted = dict(good, bpm=141)
    assert lib.recipe_match(drifted, cfg) is False


def test_verify_tol_strictness():
    """verify(tol=0) must reject a 1-frame-short file that verify(tol=3) accepts.

    FRAME_TOL=3 at the atom level let ~50% of atoms drift 1 frame short
    (2026-12-14: 25->24, 26->25), and the drift accumulated to 24,506
    frames at build level.  s04 now passes tol=0 so short atoms are
    re-cut instead of waved through; the default FRAME_TOL=3 remains
    for build-level checks that sum exact plan counts.
    """
    lib = _load_module("lib", WORK / "pipeline" / "lib.py")
    FFB = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin"
    tmp = WORK / "pipeline" / "out" / "_masks"
    tmp.mkdir(parents=True, exist_ok=True)
    short = tmp / "_test_tol_short.mp4"
    exact = tmp / "_test_tol_exact.mp4"
    for p, frames in ((short, 25), (exact, 26)):
        subprocess.run([str(FFB / "ffmpeg.exe"), "-y", "-v", "error",
                        "-f", "lavfi", "-i", "color=red:s=1920x1080:r=60:d=1",
                        "-frames:v", str(frames), "-c:v", "libx264",
                        "-preset", "ultrafast", "-qp", "0", str(p)],
                       check=True, capture_output=True)
    # 25-frame file vs want=26: tol=0 rejects, default tol=3 accepts
    assert lib.verify(short, 26, tol=0) is False
    assert lib.verify(short, 26) is True
    assert lib.verify(short, 26, tol=1) is True
    # 26-frame file vs want=26: always passes
    assert lib.verify(exact, 26, tol=0) is True
    assert lib.verify(exact, 26) is True


def test_cut_atom_frame_exact():
    """MASK_FC + trim must produce exactly want frames (no blend drop).

    blend=shortest=1 dropped 1 frame on ~50% of atoms due to PTS
    misalignment between mask and source-after-seek (2026-12-14).
    cut_atom uses shortest=0 + trim=end_frame=N to bound the output.
    This test runs the same filter chain s04 builds and checks the
    frame count is exact.  Companion to test_mask_multiply_color
    (which checks colour, not count).
    """
    s04 = _load_module("s04mod", WORK / "pipeline" / "steps" / "s04_atoms.py")
    FFB = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin"
    tmp = WORK / "pipeline" / "out" / "_masks"
    tmp.mkdir(parents=True, exist_ok=True)
    want = 26
    mask = tmp / f"_test_fe_mask{want}.mp4"
    src = tmp / "_test_fe_src.mp4"
    out = tmp / "_test_fe_out.mp4"
    # 26-frame mask (same recipe as test_mask_multiply_color)
    subprocess.run([str(FFB / "ffmpeg.exe"), "-y", "-v", "error",
                    "-f", "lavfi", "-i", f"color=white:s=2x2:r=60:d=0.44",
                    "-frames:v", str(want), "-c:v", "libx264", "-preset",
                    "ultrafast", "-qp", "0", str(mask)],
                   check=True, capture_output=True)
    # 40-frame source (longer than want, like a real clip)
    subprocess.run([str(FFB / "ffmpeg.exe"), "-y", "-v", "error",
                    "-f", "lavfi", "-i", "color=red:s=1920x1080:r=60:d=1",
                    "-frames:v", "40", "-c:v", "libx264", "-preset",
                    "ultrafast", "-qp", "0", str(src)],
                   check=True, capture_output=True)
    # Same filter chain cut_atom builds: MASK_FC + trim=end_frame=want
    fc = s04.MASK_FC + f",trim=end_frame={want}"
    subprocess.run([str(FFB / "ffmpeg.exe"), "-y", "-v", "error",
                    "-i", str(src), "-i", str(mask),
                    "-filter_complex", fc,
                    "-frames:v", str(want), str(out)],
                   check=True, capture_output=True)
    lib = _load_module("lib", WORK / "pipeline" / "lib.py")
    i = lib.probe(out)
    assert i["frames"] == want, f"frame-exact cut: want={want} got={i['frames']}"



def test_probe_fps_prefers_nominal_rate():
    """probe()["fps"] must come from r_frame_rate when it is a clean integer.

    avg_frame_rate (nb_frames/duration) lies on concat output at
    ~70k-seam scale: the 1.05x 33 GB build probed 64.0 with
    r_frame_rate=60/1 while every atom was exact 60 fps (2026-12-14).
    verify()'s fps gate reads probe()["fps"], so this decides whether
    a frame-exact full build can ever pass.  Non-integer nominal rates
    (NTSC 30000/1001) and unknown 0/0 fall back to the average.
    """
    lib = _load_module("lib", WORK / "pipeline" / "lib.py")
    # concat-scale lie: avg drifted, nominal clean -> nominal wins
    assert lib._fps_from_rates("1343607241/20993558", "60/1") == 60.0
    # agreement: both clean and equal
    assert lib._fps_from_rates("60/1", "60/1") == 60.0
    # NTSC: nominal is not an integer -> average
    assert abs(lib._fps_from_rates("30000/1001", "30000/1001")
               - 30000 / 1001) < 1e-9
    # both non-integer (setpts-era 62.4 output) -> average
    assert abs(lib._fps_from_rates("624/10", "312/5") - 62.4) < 1e-9
    # unknown nominal 0/0 -> average, never 0
    assert lib._fps_from_rates("60/1", "0/0") == 60.0


def test_run_timeout_synthetic_failure():
    """lib.run must not hang a step: timeout returns rc=1 + TIMEOUT stderr."""
    import sys
    lib = _load_module("lib", WORK / "pipeline" / "lib.py")
    r = lib.run([sys.executable, "-c", "import time; time.sleep(3)"], timeout=1)
    assert r.returncode == 1
    assert "TIMEOUT" in (r.stderr or "")
