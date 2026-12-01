"""s04_atoms - cut beat-grid atoms from each retimed clip.

For every atom [start,end) in the beatgrid, write a frame-exact segment:

    pipeline/out/atoms/<speed>x_bpm<bpm>/<stem>/a<idx:05d>.mp4

Stream-copy cuts are not frame-exact, so atoms are re-encoded at CQ18
from the retimed source (fast: no AI stage here) and the one-period
triangular dip mask (config.dip, RGB multiply via geq) is baked in at
cut time - one dip per atom, position per config. Frame counts verified.

Resumable: verified atoms are skipped. The assembler only consumes
verified atoms, so an interrupted run never corrupts an output.

Run: python pipeline/steps/s04_atoms.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib


def cut_atom(src, dst, start, end, fps, enc, dip):
    want = end - start
    if lib.verify(dst, want):
        return "skip"
    dst.parent.mkdir(parents=True, exist_ok=True)
    m = lib.dip_multiplier_expr(want, dip["floor"], dip["position"])
    vf = f"geq=r='r(X,Y)*({m})':g='g(X,Y)*({m})':b='b(X,Y)*({m})'"
    # Output seek: counts frames exactly (input seek drops frames at
    # segment starts on some sources - see upscale_max.py ext12 note).
    r = lib.run([str(lib.FF), "-y", "-hide_banner", "-loglevel", "error",
                 "-i", str(src), "-ss", f"{start / fps:.6f}",
                 "-t", f"{want / fps:.6f}", "-vf", vf,
                 "-c:v", enc["codec"], "-preset", enc["preset"],
                 "-cq", str(enc["cq"]), "-b:v", "0", "-an",
                 "-frames:v", str(want), str(dst)])
    if r.returncode != 0 or not lib.verify(dst, want):
        return f"FAIL {(r.stderr or '')[-160:]}"
    return "ok"


def main():
    cfg = lib.load_config()
    enc = cfg["encoder"]
    ret_root = lib.WORK / cfg["paths"]["retimed"]
    grid_root = lib.WORK / cfg["paths"]["beatgrid"]
    atm_root = lib.WORK / cfg["paths"]["atoms"]
    bpm = cfg["bpm"]
    for speed in cfg["speeds"]:
        tag = f"{speed:g}x"
        grid_f = grid_root / f"{tag}_bpm{bpm:g}.json"
        if not grid_f.exists():
            lib.log(f"no beatgrid for {tag} (run s03 first)")
            continue
        grid = json.loads(grid_f.read_text(encoding="utf-8"))["clips"]
        out_dir = atm_root / f"{tag}_bpm{bpm:g}"
        for stem, atoms in grid.items():
            src = ret_root / tag / f"{stem}.mp4"
            if not src.exists():
                lib.log(f"missing {tag}/{stem}.mp4 (run s01 first)")
                continue
            n_ok = n_skip = 0
            for idx, (start, end) in enumerate(atoms):
                res = cut_atom(src, out_dir / stem / f"a{idx:05d}.mp4",
                               start, end, cfg["fps"], enc, cfg["dip"])
                if res == "skip":
                    n_skip += 1
                elif res == "ok":
                    n_ok += 1
                else:
                    lib.log(f"{tag} {stem} atom{idx}: {res}")
                    break
            lib.log(f"{tag} {stem}: ok={n_ok} skip={n_skip} of {len(atoms)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
