"""timescale_quad - 2x2 comparison of the speed axis with half-width dip.

Same content start, same half-width strobe, four timescales:

  top-left     1.0x   (build candidate)
  top-right    1.15x  (build candidate)
  bottom-left  1.25x  (build candidate)
  bottom-right 1.5x   (PROBE ONLY - not a configured build speed)

All tiles are 30s wall-clock at 60fps on the 140 BPM beat grid, so the
same 26-frame half-width mask applies to every tile (the dip lives in
the output timeline - identical beat grid at every speed, which is the
whole point of the retimed pipeline). Tiles are content-aligned: all
start at original t=60s; faster tiles consume proportionally more
content in their 30s window (1.15x shows 34.5s of content, 1.5x
shows 45s) - that IS the timescale difference you're comparing.

The 1.5x probe retimes the 1x clip with the pipeline's exact method
(setpts=PTS/speed,fps=60 from s01_retime), so what you see is what a
real 1.5x build would look like.

Masks come from dip_variants' numpy generator; multiply runs through
s04_atoms.MASK_FC (tested gbrp blend - color-safe).

Run: python pipeline/qc/timescale_quad.py
Out: pipeline/qc/variants/ts_quad_1080p.mp4 + ts_tile_*.mp4 + ts_quad_preview.gif
"""
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib

_here = Path(__file__).resolve().parent
for _m in ("dip_variants",):
    _spec = importlib.util.spec_from_file_location(
        _m, _here / f"{_m}.py")
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    globals().update({k: v for k, v in vars(_mod).items()
                      if not k.startswith("__")})

# s04 for the tested color-safe blend
_spec4 = importlib.util.spec_from_file_location(
    "s04mod", _here.parent / "steps" / "s04_atoms.py")
s04 = importlib.util.module_from_spec(_spec4)
_spec4.loader.exec_module(s04)

OUT = lib.WORK / "pipeline" / "qc" / "variants"

# (tile id, label, speed, is_probe)
TILES = [
    ("s100", "1.0x speed", 1.00, False),
    ("s115", "1.15x speed", 1.15, False),
    ("s125", "1.25x speed", 1.25, False),
    ("s150", "1.5x speed (probe)", 1.50, True),
]

CONTENT_START = 60.0   # original-content seconds; all tiles start here


def render_tile(tid, label, speed, is_probe):
    """One 30s wall-clock tile at `speed`, half-width dip applied."""
    out = OUT / f"ts_tile_{tid}.mp4"
    mask = OUT / "mask_width.mp4"          # half-width, 1800f, from dip_variants
    if not mask.exists():
        mask = write_mask("width", mult_width)   # regenerate if missing
    if is_probe:
        # retime from the 1x clip with s01's exact method; needs 30s*speed
        # of source content compressed back to 30s wall-clock
        src = lib.WORK / cfg["paths"]["retimed"] / "1x" / "csd1.mp4"
        ss, t = CONTENT_START, SECS * speed
        pre = f"setpts=PTS/{speed},fps={FPS}"
    else:
        # already-retimed clip: content time = retimed time * speed
        src = lib.WORK / cfg["paths"]["retimed"] / f"{speed:g}x" / "csd1.mp4"
        ss, t = CONTENT_START / speed, SECS
        pre = None
    if not src.exists():
        return None, f"missing {src}"
    vchain = (f"[0:v]{pre},format=gbrp[v];" if pre
              else "[0:v]format=gbrp[v];")
    fc = (f"{vchain}[1:v]scale=1920:1080,format=gbrp[m];"
          f"[v][m]blend=all_mode=multiply:shortest=1,format=yuv420p")
    r = lib.run([str(lib.FF), "-y", "-v", "error",
                 "-ss", f"{ss:.3f}", "-t", f"{t:.3f}", "-i", str(src),
                 "-i", str(mask), "-filter_complex", fc,
                 "-frames:v", str(NFRAMES),
                 "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "18",
                 "-b:v", "0", "-an", str(out)])
    if r.returncode != 0:
        return None, (r.stderr or "")[-200:]
    return out, None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # colon-free font (see dip_variants: drawtext vs drive-letter colons)
    font_dst = OUT / "_arial.ttf"
    if not font_dst.exists():
        shutil.copy(Path(r"C:\Windows\Fonts\arial.ttf"), font_dst)

    tiles = {}
    for tid, label, speed, is_probe in TILES:
        t, err = render_tile(tid, label, speed, is_probe)
        if t is None:
            lib.log(f"{tid}: RENDER FAIL {err}")
            return 1
        tiles[tid] = (t, label)
        lo, med = gray_min_med(t)
        lib.log(f"tile {tid}: min luma {lo:5.1f} / median {med:5.1f}")

    fc_parts = []
    for i, (tid, (t, label)) in enumerate(tiles.items()):
        fc_parts.append(
            f"[{i}:v]scale=960:540,drawtext=text='{label}':"
            f"fontfile=_arial.ttf:fontsize=26:"
            f"fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=10:"
            f"x=18:y=18[t{i}]")
    fc_parts.append("[t0][t1][t2][t3]xstack=inputs=4:"
                    "layout=0_0|w0_0|0_h0|w0_h0[v]")
    quad = OUT / "ts_quad_1080p.mp4"
    cmd = [str(lib.FF), "-y", "-v", "error"]
    for tid, (t, _) in tiles.items():
        cmd += ["-i", str(t)]
    cmd += ["-filter_complex", ";".join(fc_parts), "-map", "[v]",
            "-frames:v", str(NFRAMES),
            "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "18",
            "-b:v", "0", str(quad)]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(OUT))
    if r.returncode != 0:
        lib.log(f"quad FAIL {(r.stderr or '')[-300:]}")
        return 1

    gif = OUT / "ts_quad_preview.gif"
    lib.run([str(lib.FF), "-y", "-v", "error", "-ss", "2.0", "-t", "3.0",
             "-i", str(quad), "-vf",
             "fps=20,scale=768:432:flags=lanczos,split[s0][s1];"
             "[s0]palettegen[p];[s1][p]paletteuse", str(gif)])

    d = lib.run([str(lib.FP), "-v", "error", "-select_streams", "v",
                 "-show_entries", "stream=nb_frames,width,height",
                 "-of", "json", str(quad)])
    info = json.loads(d.stdout)["streams"][0]
    ok = (info["width"], info["height"]) == (1920, 1080) \
        and abs(int(info["nb_frames"]) - NFRAMES) <= 3
    lib.log(f"quad: {info['width']}x{info['height']} "
            f"{info['nb_frames']}f -> {'OK' if ok else 'MISMATCH'}")
    return 0 if ok else 1


cfg = lib.load_config()
if __name__ == "__main__":
    sys.exit(main())
