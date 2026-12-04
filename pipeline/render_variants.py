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
}
ORDER = ["w100", "w100e2", "w75"]

LOG = lib.PIPE / "render_variants.log"


def w(msg):
    line = f"{time.strftime('%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def cfg_for(label):
    """Base config + this variant's dip overrides. config.json is never
    mutated; the recipe stamp in each build documents settings
    permanently, and out_key keeps the dirs disjoint.

    Share-source variants keep their atoms after the build (purge off):
    a dependent rate variant seeds from those atoms, so they must
    survive until then. The driver purges them right after seeding -
    same "verified build makes atoms disposable" semantics as s05.
    """
    cfg = json.loads((lib.PIPE / "config.json").read_text(encoding="utf-8"))
    cfg["dip"].update(VARIANTS[label][0])
    if any(share == label for _, share in VARIANTS.values() if share):
        cfg["purge_atoms_after_build"] = False
    return cfg


def variant_cfg_file(label, cfg):
    vdir = lib.PIPE / "out" / "variant_cfgs"
    vdir.mkdir(parents=True, exist_ok=True)
    p = vdir / f"cfg_{label}.json"
    p.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return p


def weave_seq(cfg, tag):
    """The build's atom order - needed for rate-parity seeding."""
    grid = json.loads(
        (lib.WORK / cfg["paths"]["beatgrid"] /
         f"{lib.grid_tag(cfg, tag)}.json").read_text(encoding="utf-8"))["clips"]
    man = json.loads(
        (lib.WORK / cfg["paths"]["manifest"] / f"{tag}.json")
        .read_text(encoding="utf-8"))
    sa = sorted(s for s, r in man.items() if r["pool"] == "a")
    sb = sorted(s for s, r in man.items() if r["pool"] == "b")
    return lib.weave(grid, sa, sb)


def seed_dipped(tag, from_label, to_label):
    """Copy the atoms the rate variant DIPS from the full variant.

    Byte-identical by construction (same source/frames/mask/encoder;
    `every` only chooses WHICH atoms dip), so s04's verify-skip treats
    them as already cut. Parity is weave-order: only positions divisible
    by `every` dip; the rest are cut fresh with flat masks.
    """
    cfg_to = cfg_for(to_label)
    cfg_from = cfg_for(from_label)
    every = int(cfg_to["dip"].get("every", 1))
    if every <= 1:
        return 0, 0
    seq = weave_seq(cfg_to, tag)
    src_d = lib.WORK / cfg_to["paths"]["atoms"] / lib.out_key(cfg_from, tag)
    dst_d = lib.WORK / cfg_to["paths"]["atoms"] / lib.out_key(cfg_to, tag)
    n = 0
    for pos, (stem, idx, _, _) in enumerate(seq):
        if pos % every != 0:
            continue
        a = src_d / stem / f"a{idx:05d}.mp4"
        b = dst_d / stem / f"a{idx:05d}.mp4"
        if a.exists() and not b.exists():
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(a, b)
            n += 1
    return n, len(seq)


def run_variant(label, share_ok=False):
    cfg = cfg_for(label)
    cfgp = variant_cfg_file(label, cfg)
    tag = f"{cfg['speeds'][0]:g}x"
    w(f"=== {label}: dip={cfg['dip']} -> {lib.out_key(cfg, tag)}")
    share_from = VARIANTS[label][1]
    if share_from:
        n, total = seed_dipped(tag, share_from, label)
        w(f"    seeded {n}/{total} dipped atoms from {share_from}")
        # seeding done - the source's atoms are disposable now, but
        # ONLY if its build verified (share_ok). Purging after a failed
        # build would destroy the fallback and force a full re-cut on
        # retry; a failed source keeps its atoms until it succeeds.
        # (Seeding itself is safe either way: s04's verify-skip re-cuts
        # any atom that is missing or corrupt.)
        src_dir = lib.WORK / cfg["paths"]["atoms"] / \
            lib.out_key(cfg_for(share_from), tag)
        if src_dir.exists():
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


def main():
    results = {}
    ok = {}
    for label in ORDER:
        share_from = VARIANTS[label][1]
        results[label] = run_variant(label, share_ok=bool(share_from)
                                     and ok.get(share_from, False))
        ok[label] = results[label]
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
