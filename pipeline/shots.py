"""shots - hard-cut detection via ffmpeg scene scores (CPU only).

Used by s03 to optionally snap beat boundaries onto real shot changes.
No frames are ever dropped: snapping only shifts where consecutive
atoms meet (see lib.snap_bounds).
"""
import re

import lib


def detect_shots(path, threshold=0.35, fps=60.0):
    """Return sorted frame numbers of hard cuts in a video file."""
    r = lib.run([str(lib.FF), "-hide_banner", "-i", str(path),
                 "-vf", f"select='gt(scene,{threshold})',showinfo",
                 "-f", "null", "-"])
    frames = set()
    for m in re.finditer(r"pts_time:([0-9.]+)", r.stderr or ""):
        frames.add(round(float(m.group(1)) * fps))
    return sorted(frames)
