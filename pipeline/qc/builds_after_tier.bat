@echo off
rem builds_after_tier.bat - wait for the tier shadow pass (the builds read
rem the _max1080 tiers; the pass bakes the black-balance fix into the 16
rem already-cut tier files first), then run the speed x variant builds.
rem render_variants runs each chain and muxes the tempo-locked 140 BPM
rem psytrance bed onto every verified build. Idempotent: run_all's
rem per-variant fingerprints + verify-skip make a re-run resume cleanly.
:wait
if not exist G:\hyperporn\pipeline\qc\tier_shadowpass.done (
  timeout /t 60 /nobreak >nul
  goto wait
)
:wait2
if not exist G:\hyperporn\pipeline\qc\tier_blacktrim.done (
  timeout /t 60 /nobreak >nul
  goto wait2
)
cd /d G:\hyperporn
python pipeline\render_variants.py > pipeline\render_variants_run.log 2>&1
