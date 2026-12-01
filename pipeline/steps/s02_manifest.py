"""s02_manifest - measure every retimed clip and freeze the facts.

Writes pipeline/out/manifest/<speed>x.json:

    { "<stem>": {"frames": F, "dur": D, "fps": 60, "w": 1920, "h": 1080,
                 "pool": "a"|"b"}, ... }

Everything downstream (beatgrid, atoms, assemble) reads ONLY this
manifest - never re-probes - so the timeline math is reproducible even
if sources later change.

Run: python pipeline/steps/s02_manifest.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib


def main():
    cfg = lib.load_config()
    out_root = lib.WORK / cfg["paths"]["retimed"]
    man_root = lib.WORK / cfg["paths"]["manifest"]
    man_root.mkdir(parents=True, exist_ok=True)
    for speed in cfg["speeds"]:
        tag = f"{speed:g}x"
        rows = {}
        for pool in ("a", "b"):
            for src in sorted((lib.WORK / cfg["source"][pool]).glob("*.mp4")):
                p = out_root / tag / f"{lib.clip_stem(src)}.mp4"
                if not p.exists():
                    lib.log(f"missing {tag} {lib.clip_stem(src)} (run s01 first)")
                    continue
                i = lib.probe(p)
                rows[lib.clip_stem(src)] = {"frames": i["frames"], "dur": i["dur"],
                                  "fps": i["fps"], "w": i["w"], "h": i["h"],
                                  "pool": pool}
        out = man_root / f"{tag}.json"
        out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        total = sum(r["frames"] for r in rows.values())
        lib.log(f"{tag}: {len(rows)} clips, {total} frames -> {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
