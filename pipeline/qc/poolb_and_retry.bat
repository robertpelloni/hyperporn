@echo off
rem poolb_and_retry.bat - the tail of the tier-rebuild chain, gated on
rem tier_blacktrim.done so it never races the black-trim pass for an
rem NVENC session (that contention is exactly what starved ext02/03/04
rem in the first place). Order inside: (1) retry the 3 failed shadow
rem bakes, (2) tier the last un-tiered source poolB_src through the
rem x4 -> 4K -> 1080p supersample route (user 2026-12-06).
:wait
if not exist G:\hyperporn\pipeline\qc\tier_blacktrim.done (
  timeout /t 60 /nobreak >nul
  goto wait
)

echo [%date% %time%] retrying ext02/ext03/ext04 shadow bake >> G:\hyperporn\pipeline\qc\poolb_and_retry.log
python G:\hyperporn\pipeline\qc\tier_shadowpass.py ext02_1080p60 ext03_1080p60 ext04_1080p60 >> G:\hyperporn\pipeline\qc\poolb_and_retry.log 2>&1

echo [%date% %time%] starting poolB_src x4 -^> 4K -^> 1080p tier cut >> G:\hyperporn\pipeline\qc\poolb_and_retry.log
python G:\hyperporn\upscale1080.py poolB_src >> G:\hyperporn\pipeline\qc\poolb_and_retry.log 2>&1

echo [%date% %time%] done >> G:\hyperporn\pipeline\qc\poolb_and_retry.log
echo %date% %time% > G:\hyperporn\pipeline\qc\poolb_and_retry.done
