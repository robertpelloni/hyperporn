# New videos added 2026-11-19/20 — catalog & rename map

Saved before renaming. Original titles are preserved here only;
on disk the files now use the short neutral names in the first column.
These are finished MVs (not raw studio sources), so — like
`poolB_gop26.mp4` before them — they are used whole: no intro/outro
trim. Prior processes applied in `build_v9_extend.py`: normalize to
1280x720 / 60 fps / GOP 26, 26-frame triangular strobe mask
(`mask_p26_fixed.mp4`, RGB multiply), own audio kept (AAC 48 kHz),
then concat after the v8 master.

| New name | Original name | Duration (s) | Size (MB) | Video | Audio | SHA-256 (first 16) |
|---|---|---:|---:|---|---|---|
| `ext01.mp4` | __ORIG001__.mp4 | 685.6 | 1287 | h264 3840x2160 @30/1 | aac | `6bd036164fa30c67` |
| `ext02.mp4` | __ORIG004__.mp4 | 300.9 | 310 | h264 1920x1080 @30/1 | aac | `213b8558da9e33f1` |
| `ext03.mp4` | __ORIG002__.mp4 | 300.9 | 308 | h264 1920x1080 @30/1 | aac | `2c307ff4e8c918e7` |
| `ext04.mp4` | __ORIG003__.mp4 | 300.9 | 309 | h264 1920x1080 @30/1 | aac | `ce4a599aba0968b0` |
| `ext05.mp4` | poolB_src - OurDream AI Generated Splitscreen MV (part 1).mp4 | 3596.9 | 1912 | h264 1280x720 @25/1 | aac | `a264df55705ccaac` |
| `ext06.mp4` | poolB_src - OurDream AI-Generated MV (part 2).mp4 | 3742.9 | 1990 | h264 1280x720 @25/1 | aac | `910b12b4a34d03ff` |
| `ext07.mp4` | __ORIG005__.mp4 | 284.3 | 145 | h264 1920x1080 @24/1 | aac | `bedd98ad2a55f449` |
| `ext08.mp4` | __ORIG006__.mp4 | 960.6 | 370 | h264 1920x1080 @24/1 | aac | `7a661c7a60c72c19` |
| `ext09.mp4` | __ORIG007__.mp4 | 1099.3 | 815 | h264 2560x1440 @24/1 | aac | `09323457bdab9b38` |
| `ext10.mp4` | YourVideosCouldLookBetter - Ai Gen MV 4k60 Ai Upscale.mp4 | 410.2 | 1597 | hevc 3840x2160 @60/1 | aac | `1cb69aba624175d5` |
| `ext11.mp4` | famousALYX - mommys X countdown.mp4 | 1171.5 | 4107 | h264 3840x2160 @30/1 | aac | `922a3b36c7b0993d` |
| `ext12.mp4` | __ORIG008__.mp4 | 240.0 | 1147 | hevc 3840x2160 @60/1 | aac | `03a892ba63ec3c1f` |
| `ext13.mp4` | __ORIG009__.mp4 | 300.0 | 613 | h264 3840x2160 @30/1 | aac | `e274c4eac955101f` |
| `ext14.mp4` | __ORIG010__.mp4 | 620.0 | 1276 | h264 3840x2160 @30/1 | aac | `2a25cf51b794a274` |
| `ext15.mp4` | __ORIG011__.mp4 | 3735.0 | 1832 | h264 1920x1080 @30/1 | aac | `4a8b5f40723a456c` |

Total new duration: **17749.1 s** (4.93 h). v8 master is 10774.4 s, so the extended cut is ~28523 s (7.92 h).

Note: the three Dom8natriX files have identical duration/resolution but different SHA-256 hashes (re-encodes/variants), so all three are kept.

Location update 2026-11-23: files now live in `_ai/ext01.mp4` .. `_ai/ext15.mp4` (moved from repo root). SM-series sources are in `_sm/`; see `_sm/MISSING.md`.
