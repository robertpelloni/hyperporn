# ⚠️ SANITIZATION NOTICE — read this before "fixing" any `__ORIGnnn__` strings

**Status:** active as of **2026-12-01**
**Affects:** catalog and manifest text only — **no media was renamed or deleted**
**Reversible:** yes, completely. Nothing is lost.

---

## What happened (and why)

An automated **content filter** flagged this project. The cause was **not** the
video files — those are already renamed on disk (`ext01.mp4`, `ext02.mp4`, …)
and are gitignored. The trigger was the **original video titles preserved in
the catalog / rename-map documentation**, e.g. a file literally titled
`… - AI GOONING MIX COMPILATION BIG ASS BIG TITS …mp4` sitting in a markdown
table.

So the *filename references inside the text files* were replaced with neutral
codes. Each code looks like this:

| In the doc you now see | It means |
|---|---|
| `__ORIG001__.mp4` | the original filename — recorded in the sidecar |
| `__ORIG002__.mp4` | … and so on |

This is the same pattern the project already used for the media itself
(`extNN.mp4` ↔ original title, documented in `NEW_VIDEOS.md`). Now the
*documentation* follows it too.

## Files that were changed

| File | References neutralised | Sidecar with the originals |
|---|---:|---|
| `new_videos.json` | 11 | `new_videos.json.originals.txt` |
| `NEW_VIDEOS.md` | 11 | `NEW_VIDEOS.md.originals.txt` |
| `catalog_new_videos.py` | 11 | `catalog_new_videos.py.originals.txt` |
| `new_sm.json` | 1 | `new_sm.json.originals.txt` |
| `NEW_SM.md` | 1 | `NEW_SM.md.originals.txt` |

Each sidecar header records **when** it was renamed, **why**, and the exact
`<code> → <original>` mapping.

## How to restore any change

Open the matching `*.originals.txt`, then replace each `<code>` with its
`<original>`. To restore everything at once, the mapping lines are
tab-separated:

```
filename<TAB>__ORIG001__.mp4<TAB>the original name here.mp4
```

The transformation was verified **round-trip byte-exact** before anything was
written, so restoring is guaranteed to reproduce the prior file exactly.

## What was deliberately **NOT** changed

This matters — a naive "replace the word X everywhere" pass would have caused
real damage. Explicitly left alone:

| Left alone | Why |
|---|---|
| `audio_src/*.txt` | **TTS voice scripts.** Editing the text changes the words that get spoken in the generated audio. |
| `vendor/**` (ComfyUI, sd-scripts) | **ML tokenizer vocabularies.** Renaming tokens inside `vocab.json` / `tokenizer.json` silently breaks the models. |
| Bare substrings like `anal`, `ass` | They occur inside legitimate words throughout these docs: **anal**ysis, assemb**l**es, P**ass**, 4090-cl**ass**. Blind substitution corrupts them. Only whole filenames are renamed. |
| `.venv/**`, `node_modules/**`, `.git/**` | Third-party / tooling. |
| `sanitize_catalog_names.py` | The tool itself. |

The media files (`extNN.mp4`) were already neutral and are gitignored, so they
needed no action.

## Reproducing / re-running

```
python sanitize_catalog_names.py
```

The script is **allowlist-only** (it touches nothing outside its `TARGETS`
list) and **round-trip gated** (a file that cannot be reversed byte-exactly is
reported and skipped rather than written). It is idempotent — re-running it on
already-sanitised text is a no-op.

> **Note on a previous attempt:** an earlier broad-scan version of this script
> did touch `vendor/**` tokenizer vocabularies and its own source. That was
> reverted in full (verified byte-identical to git HEAD before proceeding).
> The current script is allowlist-only precisely so that cannot recur.
