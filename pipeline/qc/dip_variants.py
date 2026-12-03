"""dip_variants - quad-view comparison of three ways to halve the strobe.

The dip (one triangular trough per 26-frame beat, floor 0.188) has three
independent intensity axes, so "half as intense" can mean three
different things. Renders the SAME 30s source segment four ways and
stacks them into a 2x2 quad (plus individual tiles):

  top-left     ORIGINAL    floor 0.188, dip every beat (what the builds have)
  top-right    HALF DEPTH  floor 0.594 - trough half as dark (gentler wave)
  bottom-left  HALF WIDTH  floor 0.188, trough half as wide - brief blink
  bottom-right HALF RATE   floor 0.188, dip every 2nd beat - half as often

All four derive from the clean (undipped) retimed source so the dip is
the only variable. Masks are generated as tiny 2x2 rawvideo with numpy
(exact per-frame multipliers, no expression-syntax risk) and multiplied
through s04_atoms.MASK_FC - the tested gbrp blend, so color is
guaranteed correct (see test_mask_multiply_color).

Run: python pipeline/qc/dip_variants.py
Out: pipeline/qc/variants/quad_1080p.mp4 + tile_*.mp4 + quad_preview.gif
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib

# load s04 for its tested MASK_FC constant (the gbrp blend)
_spec = importlib.util.spec_from_file_location(
    "s04mod", Path(__file__).resolve().parents[1] / "steps" / "s04_atoms.py")
s04 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s04)

FPS = 60
SECS = 30
NFRAMES = FPS * SECS          # 1800 frames per tile
ATOM = 26                     # beat period in frames (140 BPM @ 60fps)
SRC_SS = 60.0                 # segment start in the clean retimed source

OUT = lib.WORK / "pipeline" / "qc" / "variants"


def mult_orig(j):
    """Current product dip: full triangle every beat."""
    return 0.188 + (1 - 0.188) * abs(2 * j / (ATOM - 1) - 1)


def mult_depth(j):
    """HALF DEPTH: darkening amount halved -> floor = 1 - 0.812/2."""
    return 0.594 + (1 - 0.594) * abs(2 * j / (ATOM - 1) - 1)


def mult_width(j):
    """HALF WIDTH: same depth, V-shape squeezed to the middle half of
    the beat (doubles the slope, clamps at 1) - brief blink."""
    return 0.188 + (1 - 0.188) * min(1.0, 2 * abs(2 * j / (ATOM - 1) - 1))


def mult_rate(j2):
    """HALF RATE: dip on the first beat of each 2-beat window, flat 1.0
    on the second (j2 is the index within the 52-frame window)."""
    if j2 < ATOM:
        return 0.188 + (1 - 0.188) * abs(2 * j2 / (ATOM - 1) - 1)
    return 1.0


VARIANTS = {
    "orig": ("ORIGINAL - dip every beat", mult_orig),
    "depth": ("HALF DEPTH - shallower", mult_depth),
    "width": ("HALF WIDTH - shorter blink", mult_width),
    "rate": ("HALF RATE - every 2nd beat", mult_rate),
}


def write_mask(name, fn):
    """2x2 gray mask video: pixel = 255 * multiplier per frame.

    numpy rawvideo pipe - exact values, no geq expression quoting to
    get wrong. 2x2 keeps it tiny; MASK_FC scales it up before blend
    (the dip is spatially uniform so 2x2 loses nothing).
    """
    out = OUT / f"mask_{name}.mp4"
    period = 2 * ATOM if name == "rate" else ATOM
    vals = np.empty((NFRAMES, 2, 2, 3), dtype=np.uint8)
    for n in range(NFRAMES):
        v = round(255 * fn(n % period))
        vals[n, :, :, :] = v
    r = subprocess.run(
        [str(lib.FF), "-y", "-v", "error", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-s", "2x2", "-r", str(FPS), "-i", "-",
         "-frames:v", str(NFRAMES), "-c:v", "libx264", "-preset",
         "ultrafast", "-qp", "0", "-pix_fmt", "yuv420p", str(out)],
        input=vals.tobytes(), capture_output=True)
    return out if r.returncode == 0 else None


def render_tile(name, mask, src):
    """Dip the clean source segment via the tested gbrp blend."""
    out = OUT / f"tile_{name}.mp4"
    r = lib.run([str(lib.FF), "-y", "-v", "error",
                 "-ss", f"{SRC_SS:.3f}", "-t", f"{SECS}", "-i", str(src),
                 "-i", str(mask), "-filter_complex", s04.MASK_FC,
                 "-frames:v", str(NFRAMES),
                 "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "18",
                 "-b:v", "0", "-an", str(out)])
    return out if r.returncode == 0 else None


def gray_min_med(p):
    """Cheap numeric fingerprint: min and median frame luminance.

    Reads rawvideo as bytes - lib.run decodes text and would choke on
    binary pixels.
    """
    r = subprocess.run([str(lib.FF), "-v", "error", "-i", str(p),
                        "-vf", "scale=160:90,format=gray", "-f",
                        "rawvideo", "-"], capture_output=True)
    d = r.stdout
    px = 160 * 90
    fr = [sum(d[i:i + px]) / px
          for i in range(0, len(d) - px + 1, px)]
    fr.sort()
    return min(fr), fr[len(fr) // 2]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    src = lib.WORK / cfg["paths"]["retimed"] / "1x" / "csd1.mp4"
    # drawtext + drive-letter paths = parser pain: this build's filter
    # graph splits on the colon in 'C:/...' even inside quotes or
    # backslash-escapes (probed both, both fail). Colon-free wins:
    # copy the font next to the outputs and run with cwd=OUT so the
    # fontfile reference is a bare filename.
    import shutil
    font_src = Path(r"C:\Windows\Fonts\arial.ttf")
    font_dst = OUT / "_arial.ttf"
    if not font_dst.exists():
        shutil.copy(font_src, font_dst)
    tiles = {}
    for name, (label, fn) in VARIANTS.items():
        m = write_mask(name, fn)
        t = render_tile(name, m, src)
        if t is None:
            lib.log(f"{name}: RENDER FAIL")
            return 1
        tiles[name] = t
        lo, med = gray_min_med(t)
        lib.log(f"tile {name:5s}: min luma {lo:5.1f} / median {med:5.1f}")
        (OUT / f"label_{name}.txt").write_text(label, encoding="utf-8")

    # 2x2 quad with labels
    layout = ["orig", "depth", "width", "rate"]
    fc_parts = []
    for i, name in enumerate(layout):
        label = VARIANTS[name][0]
        fc_parts.append(
            f"[{i}:v]scale=960:540,drawtext=text='{label}':"
            f"fontfile=_arial.ttf:fontsize=26:"
            f"fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=10:"
            f"x=18:y=18[t{i}]")
    fc_parts.append("[t0][t1][t2][t3]xstack=inputs=4:"
                    "layout=0_0|w0_0|0_h0|w0_h0[v]")
    quad = OUT / "quad_1080p.mp4"
    cmd = [str(lib.FF), "-y", "-v", "error"]
    for name in layout:
        cmd += ["-i", str(tiles[name])]
    cmd += ["-filter_complex", ";".join(fc_parts), "-map", "[v]",
            "-frames:v", str(NFRAMES),
            "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "18",
            "-b:v", "0", str(quad)]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(OUT))
    if r.returncode != 0:
        lib.log(f"quad FAIL {(r.stderr or '')[-300:]}")
        return 1

    # tiny animated preview for glancing without a player
    gif = OUT / "quad_preview.gif"
    lib.run([str(lib.FF), "-y", "-v", "error", "-ss", "2.0", "-t", "3.0",
             "-i", str(quad), "-vf",
             "fps=20,scale=768:432:flags=lanczos,split[s0][s1];"
             "[s0]palettegen[p];[s1][p]paletteuse", str(gif)])

    # frame-exact verification of the quad itself
    d = lib.run([str(lib.FP), "-v", "error", "-select_streams", "v",
                 "-show_entries", "stream=nb_frames,width,height",
                 "-of", "json", str(quad)])
    info = json.loads(d.stdout)["streams"][0]
    ok = (info["width"], info["height"]) == (1920, 1080) \
        and abs(int(info["nb_frames"]) - NFRAMES) <= 3
    lib.log(f"quad: {info['width']}x{info['height']} "
            f"{info['nb_frames']}f -> {'OK' if ok else 'MISMATCH'}")
    lib.log(f"outputs in {OUT}")
    return 0 if ok else 1


cfg = lib.load_config()
if __name__ == "__main__":
    sys.exit(main())
