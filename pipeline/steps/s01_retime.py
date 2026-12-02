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

Resumable: frame-verified skip. Re-run to continue after interruption.

Run: python pipeline/steps/s01_retime.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib


def retime(src, dst, speed, enc):
    expect = round(lib.probe(src)["frames"] / speed)
    if lib.verify(dst, expect):
        return "skip"
    dst.parent.mkdir(parents=True, exist_ok=True)
    vf = f"setpts=PTS/{speed},fps=60"
    r = lib.run([str(lib.FF), "-y", "-hide_banner", "-loglevel", "error",
                 "-i", str(src), "-vf", vf,
                 "-af", f"atempo={speed}",
                 "-c:v", enc["codec"], "-preset", enc["preset"],
                 "-cq", str(enc["cq"]), "-b:v", "0",
                 "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                 "-movflags", "+faststart", str(dst)])
    if r.returncode != 0 or not lib.verify(dst, expect):
        return f"FAIL {(r.stderr or '')[-160:]}"
    return f"ok ({expect}f)"


def main():
    cfg = lib.load_config()
    enc = cfg["encoder"]
    out_root = lib.WORK / cfg["paths"]["retimed"]
    n_ok = n_skip = 0
    for pool in ("a", "b"):
        srcs = sorted((lib.WORK / cfg["source"][pool]).glob("*.mp4"))
        for speed in cfg["speeds"]:
            tag = f"{speed:g}x"
            for src in srcs:
                dst = out_root / tag / f"{lib.clip_stem(src)}.mp4"
                res = retime(src, dst, speed, enc)
                lib.log(f"{tag} {src.name}: {res}")
                if res == "skip":
                    n_skip += 1
                elif res.startswith("ok"):
                    n_ok += 1
                else:
                    lib.log(f"  giving up on {src.name} {tag}")
    lib.log(f"DONE ok={n_ok} skip={n_skip}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
