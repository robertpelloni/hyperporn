@echo off
rem chain_full_builds.bat - 2026-12-07 recovery chain.
rem
rem Runs under schtask hyperporn-fullchain (HOURLY): every stage is
rem verify-skip resumable, so if the tree is killed mid-flight (commit
rem exhaustion got it on 12-07 02:40 and again before) the next hourly
rem trigger re-enters where it stopped. MultipleInstances=IgnoreNew
rem keeps two copies from ever writing the same outputs.
rem
rem User 2026-12-07: wait for poolB_src, then build the 50-clip material
rem at 1x + 1.05x x w50/w100/w100e2 (each with its tempo-locked 140 BPM
rem bed). Stage order is deliberate:
rem   1  retiming prep for the 49 tiered clips (both speeds) - fixes the
rem      stale/racy retimed outputs from the 12-06 crash run
rem   2  poolB_src x4 -> 4K -> 1080p tier cut (the long pole, ~31 h,
rem      verify-skip resumable, per-segment retries inside upscale1080)
rem   3  retiming final pass - stragglers from stage 1 + poolB_src
rem   4  render_variants: 6 builds + bed mux (resumable; one retry)
rem
rem Every stage is verify-skip resumable, so re-running this bat always
rem continues rather than restarting. Stage 1 failure must NOT block the
rem 31 h pole - stage 3 re-runs it. Logs: full_chain.log.
setlocal
set LOG=G:\hyperporn\pipeline\qc\full_chain.log
set HPN_CONFIG=G:\hyperporn\pipeline\out\variant_cfgs\cfg_full_speeds.json
cd /d G:\hyperporn

echo [%date% %time%] stage 1/4: retiming prep (1x + 1.05x) >> %LOG%
python pipeline\steps\s01_retime.py >> %LOG% 2>&1
echo [%date% %time%] stage 1 rc=%ERRORLEVEL% (stragglers retry in stage 3) >> %LOG%

echo [%date% %time%] stage 2/4: poolB_src tier cut (long pole) >> %LOG%
python upscale1080.py poolB_src >> %LOG% 2>&1
if errorlevel 1 (
  echo [%date% %time%] stage 2 rc=1 - retrying after 10 min >> %LOG%
  timeout /t 600 /nobreak >nul
  python upscale1080.py poolB_src >> %LOG% 2>&1
)
echo [%date% %time%] stage 2 exit >> %LOG%

echo [%date% %time%] stage 3/4: retiming final pass >> %LOG%
python pipeline\steps\s01_retime.py >> %LOG% 2>&1
if errorlevel 1 (
  echo [%date% %time%] stage 3 rc=1 - retrying after 10 min >> %LOG%
  timeout /t 600 /nobreak >nul
  python pipeline\steps\s01_retime.py >> %LOG% 2>&1
)
echo [%date% %time%] stage 3 exit >> %LOG%

echo [%date% %time%] stage 4/4: render_variants (6 builds + beds) >> %LOG%
python pipeline\render_variants.py >> %LOG% 2>&1
if errorlevel 1 (
  echo [%date% %time%] stage 4 rc=1 - retrying once >> %LOG%
  timeout /t 60 /nobreak >nul
  python pipeline\render_variants.py >> %LOG% 2>&1
)
echo [%date% %time%] CHAIN DONE >> %LOG%
echo %date% %time% > G:\hyperporn\pipeline\qc\full_chain.done
