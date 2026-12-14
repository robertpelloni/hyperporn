"""remux_beds - land the 2026-12-10 audiofix after the chain exits.

The in-flight render_variants still has the old AAC mux_bed in memory
(do not restart it for this - that pays a 54k-atom verify-tax). Once
build.mp4 exists for each variant, this re-muxes build_140bed.mp4 with
the new FLAC 48k stereo path (same video stream copy).

Safe to re-run: skips a bed whose audio is already flac.

Run: python pipeline/remux_beds.py
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib
import render_variants as rv


def audio_codec(path):
    r = subprocess.run(
        [str(lib.FP), "-v", "error", "-select_streams", "a",
         "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True)
    return (r.stdout or "").strip().splitlines()[0] if r.stdout else ""


def main():
    todo = []
    for speed in rv.SPEEDS:
        for label in rv.ORDER:
            cfg = rv.cfg_for(label, speed)
            tag = f"{speed:g}x"
            bdir = lib.WORK / cfg["paths"]["builds"] / lib.out_key(cfg, tag)
            dst = bdir / "build_140bed.mp4"
            src = bdir / "build.mp4"
            key = f"{speed:g}x_{label}"
            if not src.exists():
                rv.w(f"    {key}: no build.mp4 yet - skip")
                continue
            if dst.exists() and audio_codec(dst) == "flac":
                rv.w(f"    {key}: bed already flac - skip")
                continue
            todo.append((key, label, speed))
    if not todo:
        rv.w("nothing to remux")
        return 0
    n_ok = 0
    for key, label, speed in todo:
        rv.w(f"    {key}: remux bed -> flac")
        if rv.mux_bed(label, speed):
            n_ok += 1
    rv.w(f"remux_beds: {n_ok}/{len(todo)} ok")
    return 0 if n_ok == len(todo) else 1


if __name__ == "__main__":
    sys.exit(main())
