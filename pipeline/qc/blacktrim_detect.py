"""pipeline/qc/blacktrim_detect.py - find black intros/outros in sources.

User 2026-12-05: "cutting off all black intros and outros on all source
material". Ripped material carries dead-black bookends; in the weave they
land on beats as empty flashes. This detector is read-only and scans only
the head/tail windows (black bookends only live there), then records
per-clip lead/tail trim seconds to pipeline/out/blacktrim.json.

The trims are APPLIED at every ingest point - tier_blacktrim.py re-trims
the already-cut _up1080 tiers, and the cutters' post-pass hook keeps new
cuts clean (poolB_src lands in ~37h) - so the raw sources stay untouched
as the archive while nothing downstream sees a black bookend again.

Usage: python pipeline/qc/blacktrim_detect.py [--window 30] [--write]
"""
import json
import subprocess
import sys
from pathlib import Path

WORK = Path(__file__).resolve().parents[2]
FF = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffmpeg.exe"
FP = WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / "ffprobe.exe"
OUT = WORK / "pipeline" / "out" / "blacktrim.json"
BLACK_FC = "blackdetect=d=0.05:pix_th=0.10"


def dur_of(p):
    r = subprocess.run([str(FP), "-v", "error", "-show_entries",
                        "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def scan(src, w0, w1):
    """Black segments as ABSOLUTE seconds inside [w0, w1]."""
    r = subprocess.run([str(FF), "-hide_banner", "-v", "info",
                        "-ss", f"{w0:.3f}", "-t", f"{max(0.05, w1 - w0):.3f}",
                        "-i", str(src), "-vf", BLACK_FC, "-an",
                        "-f", "null", "-"], capture_output=True, text=True)
    segs = []
    for line in (r.stderr or "").splitlines():
        if "black_start" not in line:
            continue
        d = {}
        for kv in line.split("]")[-1].split():
            k, _, v = kv.partition(":")
            if _ and v:
                try:
                    d[k] = float(v)
                except ValueError:
                    pass
        if "black_start" in d and "black_end" in d:
            segs.append((w0 + d["black_start"], w0 + d["black_end"]))
    return segs


def edge_trims(src, dur, window):
    """(lead, tail) black seconds to cut from the two edges."""
    lead = tail = 0.0
    if dur <= 1.0:
        return lead, tail
    hw = min(window, dur / 2)
    for s, e in scan(src, 0.0, hw):
        if s <= 0.15:                       # black hugging t=0
            lead = max(lead, min(e, hw))
    for s, e in scan(src, max(0.0, dur - hw), dur):
        if e >= dur - 0.15:                 # black hugging the end
            tail = max(tail, min(dur - s, hw))
    if lead + tail >= dur - 1.0:            # never eat the whole clip
        lead = min(lead, (dur - 1.0) / 2)
        tail = min(tail, dur - 1.0 - lead)
    return lead, tail


def main():
    args = sys.argv[1:]
    window = 30.0
    if "--window" in args:
        window = float(args[args.index("--window") + 1])
    rows = {}
    for pool in ("_sm", "_ai"):
        for p in sorted((WORK / pool).glob("*.mp4")):
            dur = dur_of(p)
            lead, tail = edge_trims(p, dur, window)
            key = f"{pool}/{p.stem}"
            rows[key] = {"src": str(p.relative_to(WORK)),
                         "dur": round(dur, 3),
                         "lead": round(lead, 3), "tail": round(tail, 3)}
            flag = (f"  TRIM lead={lead:.2f}s tail={tail:.2f}s"
                    if (lead > 0.05 or tail > 0.05) else "")
            print(f"{key}: {dur:.1f}s{flag}", flush=True)
    if "--write" in args:
        OUT.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        print(f"wrote {OUT.name} ({len(rows)} clips)")
    n = sum(1 for r in rows.values()
            if r["lead"] > 0.05 or r["tail"] > 0.05)
    print(f"blacktrim: {n}/{len(rows)} clips carry black bookends")
    return 0


if __name__ == "__main__":
    sys.exit(main())
