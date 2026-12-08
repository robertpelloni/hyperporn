@echo off
rem topaz_smoke.bat - prove the free Topaz ffmpeg + prob-4 model path on
rem this GPU (GTX 1060 3GB, DirectML; NO iGPU here so no QSV, and this
rem build's nvenc cannot open a session -> encode with libx264). 1 s of
rem 720p source -> 4x. Inference is minutes per source-second on this
rem card, so this runs as a scheduled task and the wall time is the
rem headline number.
set TVAI_MODEL_DIR=G:\hyperporn\topaz-models-min
set TVAI_MODEL_DATA_DIR=G:\hyperporn\topaz-models
"G:\hyperporn\topaz-extract\PFiles\Topaz Labs LLC\Topaz Video\ffmpeg.exe" -hide_banner -v info -y -ss 60 -t 1 -i G:\hyperporn\_sm\sm4.mp4 -vf tvai_up=model=prob-4:scale=4:device=-1,format=yuv420p -c:v h264_mf -b:v 20M -an G:\hyperporn\pipeline\qc\topaz_smoke_1s.mp4 > G:\hyperporn\pipeline\qc\topaz_smoke.log 2>&1
echo TOPAZ_EXIT=%ERRORLEVEL% >> G:\hyperporn\pipeline\qc\topaz_smoke.log
