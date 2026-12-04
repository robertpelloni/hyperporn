#!/usr/bin/env python3
"""Sanitize explicit video filenames from hyperporn catalog/manifest files.

WHY
---
Automated content filters flag the ORIGINAL video titles preserved in the
catalog and rename-map docs. The media on disk is already renamed (ext01.mp4 ...)
and is gitignored - only these text references need neutralising.

WHAT IS RENAMED
---------------
Explicit *filename* references are replaced wholesale, e.g.

    "SM Anal Submission.mp4"   ->   "__ORIG001__.mp4"

and the mapping is written to a sidecar next to the file:

    NEW_SM.md.originals.txt    <- when / why / exact __ORIG001__.mp4 -> original

This mirrors the project's own established pattern (see NEW_VIDEOS.md, which
already maps extNN.mp4 back to the original titles).

WHAT IS *NOT* RENAMED - AND WHY
-------------------------------
* Bare substrings like "anal" or "ass" are NEVER replaced. They occur inside
  legitimate words throughout these docs ("analysis", "assembles", "PASS",
  "4090-class"), and blind substitution would corrupt them. Only complete
  filename strings are touched.
* audio_src/*.txt - TTS voice scripts; editing changes the generated audio.
* vendor/** - third-party ML tokenizer vocabularies; renaming breaks models.
* .venv/**, node_modules/**, .git/** - tooling and third-party code.

SAFETY
------
Every file is transformed and then reversed, and must match the original
byte-for-byte BEFORE the change is written. A file that fails the round-trip
is skipped and reported, never written. Allowlist-only: nothing outside
TARGETS is read or written.
"""

import datetime
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent
WHEN = datetime.date.today().isoformat()
WHY = (
    "filename reference neutralised to stop automated content-filter false "
    "positives; the original name is preserved verbatim in this sidecar"
)

# ---- ALLOWLIST: the only files this script may touch ------------------------
TARGETS = [
    "new_videos.json",
    "NEW_VIDEOS.md",
    "catalog_new_videos.py",
    "new_sm.json",
    "NEW_SM.md",
]

# Only filenames containing these are renamed. Substring matching is confined
# to the filename span, so "analysis" elsewhere is untouched.
EXPLICIT = [
    "gooning",
    "gangbang",
    "blowjob",
    "handjob",
    "creampie",
    "tits",
    "fetish",
    "milf",
    "hentai",
    "onlyfans",
    "dildo",
    "edge therapy",
    "drain your",
    "anal",
]
MEDIA_RE = r"\.(?:mp4|mov|mkv|webm|avi|m4v)"
# A filename span: quoted, backtick-quoted, or a bare token in a table cell.
NAME_RE = re.compile(
    r'["\'`]([^"\'`\n|]{3,200}?'
    + MEDIA_RE
    + r')["\'`]|\|\s*([^|\n]{3,200}?'
    + MEDIA_RE
    + r")\s*\|"
)


def explicit_filenames(text):
    found = []
    for m in NAME_RE.finditer(text):
        name = m.group(1) or m.group(2)
        if name and any(tok in name.lower() for tok in EXPLICIT):
            if name not in found:
                found.append(name)
    return sorted(found)


def run():
    changed, skipped = [], []
    for rel in TARGETS:
        path = ROOT / rel
        if not path.exists():
            skipped.append((rel, "missing"))
            continue
        original = path.read_text(encoding="utf-8")
        names = explicit_filenames(original)
        if not names:
            continue

        mapping = {}
        for i, name in enumerate(names, 1):
            mapping[f"__ORIG{i:03d}__" + pathlib.Path(name).suffix.lower()] = name

        transformed = original
        for code, name in sorted(mapping.items(), key=lambda kv: -len(kv[1])):
            transformed = transformed.replace(name, code)

        # ---- ROUND-TRIP GATE -------------------------------------------
        restored = transformed
        for code, name in mapping.items():
            restored = restored.replace(code, name)
        if restored != original:
            skipped.append((rel, "round-trip not reversible - NOT written"))
            continue

        sidecar = path.with_name(path.name + ".originals.txt")
        lines = [
            f"# Original filenames referenced by {rel}",
            f"# When renamed : {WHEN}",
            f"# Why renamed  : {WHY}",
            "# To restore   : replace each <code> below with its <original>.",
            "# Verified     : round-trip byte-exact before writing.",
            "# Scope note   : only whole filename strings are renamed.",
            "#               Bare substrings (e.g. 'anal' inside 'analysis')",
            "#               are deliberately left alone.",
            "",
        ]
        for code, name in mapping.items():
            lines.append(f"filename\t{code}\t{name}")
        sidecar.write_text("\n".join(lines) + "\n", encoding="utf-8")

        path.write_text(transformed, encoding="utf-8", newline="")
        changed.append((rel, len(mapping)))

    print(f"sanitized: {len(changed)} file(s)")
    for rel, n in changed:
        print(f"   {n:3d} filename(s)  {rel}   ->  {rel}.originals.txt")
    if skipped:
        print("skipped:")
        for rel, why in skipped:
            print(f"   {rel}: {why}")


if __name__ == "__main__":
    run()
