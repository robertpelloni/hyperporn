"""s01_retime - bake every source clip at each configured speed.

For each clip in the configured pools and each speed in config.speeds,
produce pipeline/out/retimed/<speed>x/<stem>.mp4:

    video: setpts=PTS/speed  ->  fps=60   (drop mode: true 60fps out,
                                           frames = round(src/speed))
    audio: atempo=speed      ->  AAC 192k (pitch preserved)

Rationale (user discovery, 2026-12-01): the 1080p60 masters look more
realistic at ~1.25x playback. We bake 1.0/1.15/1.25 so downstream beat
math can be recalculated exactly per speed, instead of players doing
lossy realtime speedup.

Resumable: frame-verified + freshness skip (the output must be newer
than the source - a retimed clip cut before its tier source was
rewritten by a shadow-fix bake or black-trim pass keeps passing a
frame-count verify while silently carrying stale content; see the
2026-12-06 ext02/ext03/ext04 incident). Re-run to continue after
interruption.

Robustness: one clip's failure (unreadable source, spawn failure
under memory pressure, encode error) logs FAIL and moves on; the
stage exits non-zero at the end so a partial retime can never feed a
silent partial manifest. Re-running continues where it stopped.

Run: python pipeline/steps/s01_retime.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib


def _fresh(dst, src):
    """True if dst was built from the current src file.

    Frame verify alone can't see content staleness - same tier,
    same frame count, different pixels (pre-bake colors, a different
    tier's clip). mtime ordering is the cheap freshness signal."""
    try:
        return Path(dst).stat().st_mtime_ns >= Path(src).stat().st_mtime_ns
    except OSError:
        return False


def retime(src, dst, speed, enc):
    expect = round(lib.probe(src)["frames"] / speed)
    if _fresh(dst, src) and lib.verify(dst, expect):
        return "skip"
    dst.parent.mkdir(parents=True, exist_ok=True)
    vf = f"setpts=PTS/{speed},fps=60,setpts=PTS-STARTPTS"
    r = lib.run([str(lib.FF), "-y", "-hide_banner", "-loglevel", "error",
                 "-i", str(src), "-vf", vf,
                 "-af", f"atempo={speed}",
                 "-c:v", enc["codec"], "-preset", enc["preset"],
                 "-cq", str(enc["cq"]), "-b:v", "0",
                 "-c:a", "flac", "-ar", "48000",
                 "-movflags", "+faststart", str(dst)])
    if r.returncode != 0 or not lib.verify(dst, expect):
        return f"FAIL {(r.stderr or '')[-160:]}"
    return f"ok ({expect}f)"


def main():
    cfg = lib.load_config()
    enc = cfg["encoder"]
    out_root = lib.WORK / cfg["paths"]["retimed"]
    n_ok = n_skip = n_fail = 0
    for pool in ("a", "b"):
        srcs = sorted((lib.WORK / cfg["source"][pool]).glob("*.mp4"))
        for speed in cfg["speeds"]:
            tag = f"{speed:g}x"
            for src in srcs:
                dst = out_root / tag / f"{lib.clip_stem(src)}.mp4"
                try:
                    res = retime(src, dst, speed, enc)
                except Exception as e:  # one bad clip must not kill the stage
                    res = f"FAIL {type(e).__name__}: {str(e)[-120:]}"
                lib.log(f"{tag} {src.name}: {res}")
                if res == "skip":
                    n_skip += 1
                elif res.startswith("ok"):
                    n_ok += 1
                else:
                    n_fail += 1
                    lib.log(f"  giving up on {src.name} {tag}")
    lib.log(f"DONE ok={n_ok} skip={n_skip} fail={n_fail}")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
