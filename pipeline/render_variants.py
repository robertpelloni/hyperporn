"""render_variants - full-length dip-variant renders of the keeper.

The keeper (half-width @ 1.15x, w50) is chosen; these are the three
comparison renders requested alongside it, one knob each:

  w100   - full-width V, every beat     (the quad's ORIGINAL tile)
  w100e2 - full-width V, every 2nd beat (the quad's HALF RATE tile)
  w75    - 75%-width V, every beat      (interpolates keeper..full)

Rate semantics: `every` counts beats in WEAVE order (the A/B interleave
means per-clip indices land on the wrong beats - see lib.weave). Dipped
atoms keep the recipe's floor/width; undipped atoms get a flat mask
(floor=1.0) through the SAME encode path, so no variant can A/B-confound
on color handling.

Sharing: w100e2's dipped atoms are byte-identical to w100's (same
source, frames, mask, encoder - `every` only selects WHICH atoms dip),
so they are seeded by copy and s04's verify-skip cuts only the flat
ones. Saves ~half of that variant's cut.

Each variant runs the full chain via HPN_CONFIG (alternate config file;
config.json itself is never mutated) into its own out_key dir:
1.15x_bpm140_w100, ..._w100e2, ..._w75. Nothing can overwrite the
keeper (1.15x_bpm140_w50) or each other. Sequential on purpose: the
GTX 1060's NVENC session budget is already shared with the _max1080
queue, and parallel chains would thrash it.

Resumable: re-running the driver re-enters each variant where it left
off (run_all fingerprints + per-atom verify + post-build guards).

Run: python pipeline/render_variants.py
Log: pipeline/render_variants.log
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

VARIANTS = {
    # label: (dip overrides, share-dipped-atoms-from label or None)
    "w100": ({"width": 1.0, "every": 1}, None),
    "w100e2": ({"width": 1.0, "every": 2}, "w100"),
    "w75": ({"width": 0.75, "every": 1}, None),
    "w50": ({"width": 0.5, "every": 1}, None),
}
ORDER = ["w100", "w100e2", "w50"]
# User 2026-12-05: rebuild w50/w100/w100e2 at 1.00x and 1.05x (w75 was
# the 1.15x deliverable). The beatgrid is 140 BPM at EVERY speed (25.68f
# beats at 60 fps), so one tempo-locked bed serves every build.
SPEEDS = [1.0, 1.05]

LOG = lib.PIPE / "render_variants.log"


def w(msg):
    line = f"{time.strftime('%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def cfg_for(label, speed=None):
    """Base config + this variant's dip overrides. config.json is never
    mutated; the recipe stamp in each build documents settings
    permanently, and out_key keeps the dirs disjoint.

    Share-source variants keep their atoms after the build (purge off):
    a dependent rate variant seeds from those atoms, so they must
    survive until then. The driver purges them right after seeding -
    same "verified build makes atoms disposable" semantics as s05.
    """
    cfg = json.loads((lib.PIPE / "config.json").read_text(encoding="utf-8"))
    if speed is not None:
        cfg["speeds"] = [float(speed)]
    cfg["dip"].update(VARIANTS[label][0])
    if any(share == label for _, share in VARIANTS.values() if share):
        cfg["purge_atoms_after_build"] = False
    return cfg


def variant_cfg_file(label, cfg):
    vdir = lib.PIPE / "out" / "variant_cfgs"
    vdir.mkdir(parents=True, exist_ok=True)
    p = vdir / f"cfg_{cfg['speeds'][0]:g}x_{label}.json"
    p.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return p


def weave_seq(cfg, tag):
    """The build's atom order - needed for rate-parity seeding.

    None when the grid/manifest for this tag don't exist yet: seeding
    is an optimization (s04's verify-skip re-cuts anything missing),
    so a fresh speed whose chain hasn't reached beatgrid must not crash
    the driver (2026-12-07: FileNotFoundError killed a 6-variant run)."""
    try:
        grid = json.loads(
            (lib.WORK / cfg["paths"]["beatgrid"] /
             f"{lib.grid_tag(cfg, tag)}.json").read_text(encoding="utf-8"))["clips"]
        man = json.loads(
            (lib.WORK / cfg["paths"]["manifest"] / f"{tag}.json")
            .read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError):
        return None
    sa = sorted(s for s, r in man.items() if r["pool"] == "a")
    sb = sorted(s for s, r in man.items() if r["pool"] == "b")
    return lib.weave(grid, sa, sb)


def seed_dipped(tag, from_label, to_label, speed=None):
    """Copy the atoms the rate variant DIPS from the full variant.

    Byte-identical by construction (same source/frames/mask/encoder;
    `every` only chooses WHICH atoms dip), so s04's verify-skip treats
    them as already cut. Parity is weave-order: only positions divisible
    by `every` dip; the rest are cut fresh with flat masks.
    """
    cfg_to = cfg_for(to_label, speed)
    cfg_from = cfg_for(from_label, speed)
    every = int(cfg_to["dip"].get("every", 1))
    if every <= 1:
        return 0, 0
    seq = weave_seq(cfg_to, tag)
    if seq is None:
        return 0, 0
    src_d = lib.WORK / cfg_to["paths"]["atoms"] / lib.out_key(cfg_from, tag)
    dst_d = lib.WORK / cfg_to["paths"]["atoms"] / lib.out_key(cfg_to, tag)
    # Remedy (2026-12-15): opening atoms are never seeded either - the
    # full variant's copy may predate the no-dip-on-openings rule, and
    # s04 cuts openings fresh with a flat mask when they are absent.
    openings_cache = {}
    if cfg_to["dip"].get("skip_openings"):
        try:
            grid = json.loads((lib.WORK / cfg_to["paths"]["beatgrid"] /
                               f"{lib.grid_tag(cfg_to, tag)}.json")
                              .read_text(encoding="utf-8"))["clips"]
        except (OSError, ValueError, KeyError):
            grid = {}
        ret_root = lib.WORK / cfg_to["paths"]["retimed"]
        for stem, atoms in grid.items():
            openings_cache[stem] = lib.opening_atoms(
                cfg_to, tag, stem, ret_root / tag / f"{stem}.mp4", atoms)
    n = 0
    for pos, (stem, idx, _, _) in enumerate(seq):
        if pos % every != 0:
            continue
        if idx in openings_cache.get(stem, set()):
            continue
        a = src_d / stem / f"a{idx:05d}.mp4"
        b = dst_d / stem / f"a{idx:05d}.mp4"
        if a.exists() and not b.exists():
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(a, b)
            n += 1
    return n, len(seq)


def run_variant(label, speed=None, share_ok=False):
    cfg = cfg_for(label, speed)
    cfgp = variant_cfg_file(label, cfg)
    tag = f"{cfg['speeds'][0]:g}x"
    w(f"=== {label}: dip={cfg['dip']} -> {lib.out_key(cfg, tag)}")
    share_from = VARIANTS[label][1]
    if share_from:
        n, total = seed_dipped(tag, share_from, label, speed)
        w(f"    seeded {n}/{total} dipped atoms from {share_from}")
        # seeding done - the source's atoms are disposable now, but
        # ONLY if its build verified (share_ok). Purging after a failed
        # build would destroy the fallback and force a full re-cut on
        # retry; a failed source keeps its atoms until it succeeds.
        # (Seeding itself is safe either way: s04's verify-skip re-cuts
        # any atom that is missing or corrupt.)
        src_dir = lib.WORK / cfg["paths"]["atoms"] / \
            lib.out_key(cfg_for(share_from, speed), tag)
        if not total:
            w(f"    no grid for {tag} yet - seed skipped, source atoms kept")
        elif src_dir.exists():
            if share_ok:
                shutil.rmtree(src_dir)
                w(f"    purged {share_from} atoms (seeded, build verified)")
            else:
                w(f"    {share_from} build NOT verified - atoms kept")
    env = {**os.environ, "HPN_CONFIG": str(cfgp)}
    t0 = time.time()
    r = subprocess.run([sys.executable, str(lib.PIPE / "run_all.py")],
                       capture_output=True, text=True, env=env)
    for line in (r.stdout or "").strip().splitlines()[-4:]:
        w(f"    {line}")
    if r.returncode != 0:
        for line in (r.stderr or "").strip().splitlines()[-4:]:
            w(f"    ! {line}")
    w(f"=== {label}: rc={r.returncode} ({(time.time() - t0) / 60:.0f} min)")
    return r.returncode == 0


def _dur(path):
    """Container duration in seconds (ffprobe; header claim is fine for
    mux bookkeeping - frame-exactness lives in s04/s05)."""
    fp = lib.WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / \
        "ffprobe.exe"
    r = subprocess.run([str(fp), "-v", "error", "-show_entries",
                        "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def mux_bed(label, speed=None):
    """Give the build its tempo-locked 140 BPM psytrance bed (user
    2026-12-05: "each build has a bed at 140 that the music builds on").
    The bed (pipeline/bed_lock.py) loops at bar lines with 1 ms edge
    fades - click-free - and the build video is stream-copied, so
    build.mp4 stays pristine and build_140bed.mp4 is the deliverable."""
    cfg = cfg_for(label, speed)
    tag = f"{cfg['speeds'][0]:g}x"
    bdir = lib.WORK / cfg["paths"]["builds"] / lib.out_key(cfg, tag)
    src = bdir / "build.mp4"
    bed = lib.WORK / "pipeline" / "out" / "beds" / "bed140.wav"
    dst = bdir / "build_140bed.mp4"
    if not src.exists() or not bed.exists():
        w(f"    bed: missing {src.name if not src.exists() else bed.name}")
        return False
    dur = _dur(src)
    if dur <= 0:
        w(f"    bed: no duration for {src.name}")
        return False
    ff = lib.WORK / "tools" / "ffmpeg-7.1.1-essentials_build" / "bin" / \
        "ffmpeg.exe"
    r = subprocess.run(
        [str(ff), "-y", "-v", "error", "-i", str(src),
         "-stream_loop", "-1", "-i", str(bed),
         "-map", "0:v", "-map", "1:a", "-t", f"{dur:.3f}",
         "-c:v", "copy", "-c:a", "flac", "-ar", "48000", "-ac", "2",
         "-movflags", "+faststart", str(dst)],
        capture_output=True, text=True)
    if r.returncode != 0 or not dst.exists():
        w(f"    bed: FAIL {(r.stderr or '')[-160:]}")
        return False
    w(f"    bed: OK -> {dst.name} ({dur/60:.1f} min, 140 BPM loop)")
    return True


def main():
    results = {}
    ok = {}
    for speed in SPEEDS:
        for label in ORDER:
            share_from = VARIANTS[label][1]
            key = f"{speed:g}x_{label}"
            good = run_variant(label, speed,
                               share_ok=bool(share_from)
                               and ok.get(f"{speed:g}x_{share_from}", False))
            results[key] = ok[key] = good
            if good:
                mux_bed(label, speed)
    w("variants: " + ", ".join(f"{k}={'OK' if v else 'FAIL'}"
                               for k, v in results.items()))
    # summary table from the per-variant QC reports
    for label in ORDER:
        rep = (lib.WORK / "pipeline" / "qc" /
               f"BUILD_QC{lib.dip_tag(cfg_for(label))}.md")
        if rep.exists():
            w(f"--- {rep.name} ---")
            for line in rep.read_text(encoding="utf-8").splitlines():
                if line.startswith("|"):
                    w(f"    {line}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
