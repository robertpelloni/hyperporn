# _ai — AI / B-side source content

Moved 2026-11-23 (media is git-ignored; this note is tracked).

- `ext01.mp4` … `ext15.mp4` — the 15 MVs added 2026-11-19/20.
  Original titles, durations, codecs, SHA-256: `../NEW_VIDEOS.md`
  (+ `../new_videos.json`). Processed segments: `../liveset60_v9_ext/`.
- `poolB_src.mp4` — the
  original pool-B B-roll source (5,386.8 s); its GOP26 intermediate is
  `../intermediates/poolB_gop26.mp4`.
- `magnific_*.mp4` (5 files) — small Magnific AI clips.

Total: 23,135.9 s (6.43 h) including the pool-B original;
17,749.1 s (4.93 h) for `ext01..ext15` alone.
Rebuild path: `../build_v9_extend.py` reads `ext*.mp4` from here.
