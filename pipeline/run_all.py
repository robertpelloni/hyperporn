"""run_all - one-command driver for the whole speed/BPM pipeline.

Dependency-driven: each stage records a fingerprint of its inputs
(config + input files); a stage reruns only when that fingerprint
changed or its outputs are missing. Safe to interrupt and re-run at
any point - it continues where it stopped.

    python pipeline/run_all.py            # run all stages
    python pipeline/run_all.py --status   # just show state
    python pipeline/run_all.py --force    # rerun everything

Stages (in order): retiming -> manifest -> beatgrid -> atoms -> assemble -> build_qc.
"""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

STAGES = [
    ("retiming", "steps/s01_retime.py"),
    ("manifest", "steps/s02_manifest.py"),
    ("beatgrid", "steps/s03_beatgrid.py"),
    ("atoms", "steps/s04_atoms.py"),
    ("assemble", "steps/s05_assemble.py"),
    ("build_qc", "qc/build_qc.py"),
]
STATE = lib.PIPE / "out" / "state.json"


def state_file(cfg):
    """Per-speed-per-dip stage state.

    Several dip recipes AND several speeds run through this chain
    (render_variants.py). A key of only dip_tag makes 1x_w100 and
    1.15x_w100 share one file: each run invalidates the other's
    fingerprints and pays a full atom verify-tax on resume. out_key
    (speed+bpm+dip) is the same identity the atoms/builds dirs use.
    """
    tag = f"{cfg['speeds'][0]:g}x"
    return lib.PIPE / "out" / f"state_{lib.out_key(cfg, tag)}.json"


def fingerprint(cfg, sources):
    """Hash of everything a stage's output depends on."""
    h = hashlib.sha256()
    h.update(json.dumps(cfg, sort_keys=True).encode())
    for p in sorted(sources):
        try:
            st = Path(p).stat()
            h.update(f"{p}:{st.st_size}:{st.st_mtime_ns}".encode())
        except OSError:
            h.update(f"{p}:missing".encode())
    return h.hexdigest()[:16]


def stage_sources(cfg, name):
    """Files a stage's output depends on (beyond config).

    Chain propagation matters: each stage fingerprints its upstream
    stage's outputs (via mtime), so a changed source clip re-enters at
    retiming and cascades all the way to assemble. Without this, a
    source edit would silently skip downstream rebuilds.
    """
    srcs = []
    paths = cfg["paths"]
    if name == "retiming":
        for pool in ("a", "b"):
            srcs += list((lib.WORK / cfg["source"][pool]).glob("*.mp4"))
    elif name == "manifest":
        srcs += list((lib.WORK / paths["retimed"]).rglob("*.mp4"))
    elif name == "beatgrid":
        srcs += list((lib.WORK / paths["manifest"]).glob("*.json"))
    elif name == "atoms":
        srcs += list((lib.WORK / paths["beatgrid"]).glob("*.json"))
    elif name == "assemble":
        # atoms are 18k files - too many to stat; the beatgrid is the
        # cutting plan and its mtime moves whenever atoms would change
        srcs += list((lib.WORK / paths["beatgrid"]).glob("*.json"))
    elif name == "build_qc":
        srcs += list((lib.WORK / paths["builds"]).glob("*/build.mp4"))
    return srcs


def main():
    cfg = lib.load_config()
    force = "--force" in sys.argv
    status_only = "--status" in sys.argv
    STATE = state_file(cfg)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    out_root = lib.WORK / cfg["paths"]["retimed"]

    for name, script in STAGES:
        fp = fingerprint(cfg, stage_sources(cfg, name))
        prev = state.get(name, {})
        done = prev.get("fingerprint") == fp and not force
        marker = "SKIP(done)" if done else "RUN"
        if not status_only:
            lib.log(f"--- {name}: {marker}")
        if status_only or done:
            continue
        t0 = time.time()
        r = subprocess.run(
            [sys.executable, str(lib.PIPE / script)],
            capture_output=True, text=True)
        tail = (r.stdout or "").strip().splitlines()[-2:]
        for line in tail:
            lib.log(f"    {line}")
        if r.returncode != 0:
            # capture_output swallows the stage's stderr - without this,
            # every traceback dies invisible (the 2026-12-06 retiming
            # crash cost hours because rc=1 arrived with no cause)
            for line in (r.stderr or "").strip().splitlines()[-8:]:
                lib.log(f"    ! {line}")
            lib.log(f"--- {name}: FAILED rc={r.returncode}")
            return r.returncode
        state[name] = {"fingerprint": fp,
                       "finished_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "elapsed_s": round(time.time() - t0)}
        STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")

    if status_only:
        lib.log("pipeline state:")
        for name, _ in STAGES:
            s = state.get(name, {})
            lib.log(f"  {name:10s} {s.get('finished_at', 'never')} "
                    f"({s.get('elapsed_s', '-')}s)")
        for speed in cfg["speeds"]:
            tag = f"{speed:g}x"
            n = len(list((out_root / tag).glob("*.mp4"))) if (out_root / tag).exists() else 0
            lib.log(f"  retimed {tag}: {n} clips")
    else:
        lib.log("ALL STAGES DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
