@echo off
rem topaz_build_deps.bat - step 1 of the complete FFmpeg-topaz-v5.1.3.1
rem build (INSTALL-Topaz.md steps 7+): install the dependency set via the
rem tree's own install-dependencies.sh, under MSYS2 with the MSVC
rem toolchain sourced. The VEAI SDK (veai.h / veai.lib) lives at
rem D:\topaz-ffmpeg-redistributables-win-5.1.0.24 for the later configure.
call "C:\Program Files\Microsoft Visual Studio\18\Insiders\VC\Auxiliary\Build\vcvarsall.bat" x64 >nul
set DEPENDENCIES_DIR=D:\topaz-deps
set MSYSTEM=MINGW64
C:\msys64\usr\bin\bash.exe -lc "cd /d/FFmpeg-topaz-v5.1.3.1 && export DEPENDENCIES_DIR=/d/topaz-deps && source build-scripts/win/setup-msvc-toolchain.sh && bash build-scripts/win/install-dependencies.sh" > G:\hyperporn\pipeline\qc\topaz_build_deps.log 2>&1
echo DEPS_EXIT=%ERRORLEVEL% >> G:\hyperporn\pipeline\qc\topaz_build_deps.log
