#!/usr/bin/env python3
"""Build the ready-to-play release zips: one for Windows, one for Linux. Each holds
everything a player needs: the Wolf3D TC, this mod's pack, the staged game data, the
official UZDoom for that system, the launchers (Windows: play.bat, which falls back to
OpenGL when UZDoom fails to start, and play-safe.bat; Linux: play.sh), the LICENSE and
README. Settings and saves stay in the game folder.

usage: release.py VERSION UZDOOM_WINDOWS_DIR UZDOOM_LINUX_APPIMAGE [OUTDIR]

UZDOOM_WINDOWS_DIR: the unpacked Windows-UZDoom-Release-x86_64.zip (uzdoom.exe inside);
UZDOOM_LINUX_APPIMAGE: Linux-UZDoom-Release-x86_64.AppImage (github.com/UZDoom/UZDoom).
Run tools/stage.py and tools/build.py first.
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOP = "Team RayCast TC"
STEM = "RayCast-TC"

BAT = r"""@echo off
rem Team RayCast TC on the Wolf3D TC. Double-click to play. Uses the UZDoom in the uzdoom
rem folder next to this file; set UZDOOM to another uzdoom.exe to use that one instead.
rem
rem Settings (uzdoom-tc.ini), saves and the log (play.log) are kept next to the game,
rem or in %LOCALAPPDATA%\RayCast-TC when Windows won't let anything be written here
rem (Program Files, a folder OneDrive keeps online). If UZDoom stops before it has
rem finished starting up, it's tried again with OpenGL, which is then kept (delete
rem use-opengl.txt beside the log to go back).
setlocal EnableDelayedExpansion

rem Wait minimized behind the game, rather than as an open window
if not defined WOLFTC_LAUNCHED (
	set "WOLFTC_LAUNCHED=1"
	start "Team RayCast TC" /min cmd /c ""%~f0" %*"
	exit /b
)

cd /d "%~dp0"
if not defined UZDOOM if exist "%~dp0uzdoom\uzdoom.exe" set "UZDOOM=%~dp0uzdoom\uzdoom.exe"
if not defined UZDOOM set "UZDOOM=uzdoom"

set "DATA=%~dp0"
copy /y nul "%~dp0.writetest" >nul 2>&1
if exist "%~dp0.writetest" (
	del "%~dp0.writetest" >nul 2>&1
) else (
	set "DATA=%LOCALAPPDATA%\RayCast-TC\"
	if not exist "!DATA!" mkdir "!DATA!"
	if not exist "!DATA!uzdoom-tc.ini" if exist "%~dp0uzdoom-tc.ini" copy "%~dp0uzdoom-tc.ini" "!DATA!" >nul
)

set "FILES=@MOD@.pk3"
if exist "@MOD@-data.pk3" set "FILES=!FILES! @MOD@-data.pk3"
for %%F in (VSWAP.* GAMEMAPS.* MAPTEMP.* MAPHEAD.*) do set "FILES=!FILES! %%F"
set "RENDER="
if exist "%DATA%use-opengl.txt" set "RENDER=+vid_preferbackend 0"

"%UZDOOM%" -iwad Wolf3D-TC.ipk3 -file !FILES! -config "%DATA%uzdoom-tc.ini" -savedir "%DATA%saves" +logfile "%DATA%play.log" %RENDER% %*
set "CODE=%ERRORLEVEL%"

rem Quit normally, already on OpenGL, or it got as far as the game: done
if "%CODE%"=="0" exit /b 0
if defined RENDER exit /b %CODE%
findstr /c:"Init complete." "%DATA%play.log" >nul 2>&1 && exit /b %CODE%

rem It stopped while starting up, most often Vulkan on basic graphics: OpenGL
rem from now on, keeping the first try's log
copy /y "%DATA%play.log" "%DATA%play-vulkan.log" >nul 2>&1
echo UZDoom stopped while starting up (code %CODE%), so OpenGL is used instead.> "%DATA%use-opengl.txt"
"%UZDOOM%" -iwad Wolf3D-TC.ipk3 -file !FILES! -config "%DATA%uzdoom-tc.ini" -savedir "%DATA%saves" +logfile "%DATA%play.log" +vid_preferbackend 0 %*
exit /b %ERRORLEVEL%
"""

SAFE = r"""@echo off
rem Team RayCast TC in safe mode, for computers play.bat doesn't run well on: OpenGL in
rem place of Vulkan, no dynamic lights and no distance shading. These are saved like
rem any other setting, so they stay that way when play.bat is used again; they can
rem all be turned back on in the options.
call "%~dp0play.bat" +vid_preferbackend 0 +g_dynamiclights 0 @SHADE@ %*
"""

SH = r"""#!/bin/bash
# Team RayCast TC on the Wolf3D TC. Uses $UZDOOM if set, else the UZDoom AppImage next to this
# file, else uzdoom from PATH. Settings (uzdoom-tc.ini) and saves stay in this folder.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
if [ -z "$UZDOOM" ] && [ -x ./UZDoom-x86_64.AppImage ]; then
	UZDOOM=./UZDoom-x86_64.AppImage
	# Without FUSE the AppImage can still run by unpacking itself on each start
	[ -e /dev/fuse ] || export APPIMAGE_EXTRACT_AND_RUN=1
fi
# OpenAL Soft's own PipeWire backend can crash as UZDoom quits, before it has
# saved its settings; its PulseAudio one (served by PipeWire too) doesn't
export ALSOFT_DRIVERS=${ALSOFT_DRIVERS:-pulse}
files=(@MOD@.pk3)
[ -f @MOD@-data.pk3 ] && files+=(@MOD@-data.pk3)
for f in VSWAP.* GAMEMAPS.* MAPTEMP.* MAPHEAD.*; do [ -f "$f" ] && files+=("$f"); done
exec "${UZDOOM:-uzdoom}" -iwad Wolf3D-TC.ipk3 -file "${files[@]}" -config ./uzdoom-tc.ini -savedir ./saves "$@"
"""


def shade_cvar():
    """The pack's distance-shading option (CVarInfo *_shadestrength), for play-safe.bat."""
    import re
    p = ROOT / "CVarInfo.txt"
    m = re.search(r"\b(\w+_shadestrength)\b", p.read_text()) if p.is_file() else None
    return f"+{m.group(1)} 0" if m else ""


def add(z, path, arc, executable=False):
    info = zipfile.ZipInfo.from_file(path, arc)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = (0o100755 if executable else 0o100644) << 16
    with open(path, "rb") as f:
        z.writestr(info, f.read())


def addtext(z, text, arc, executable=False):
    info = zipfile.ZipInfo(arc)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = (0o100755 if executable else 0o100644) << 16
    z.writestr(info, text)


def common(z, mod):
    run = ROOT / "run"
    names = ["Wolf3D-TC.ipk3", f"{mod}.pk3", f"{mod}-data.pk3"]
    for pat in ("VSWAP.*", "GAMEMAPS.*", "MAPTEMP.*", "MAPHEAD.*"):
        names += [p.name for p in sorted(run.glob(pat))]
    for n in names:
        p = run / n
        if not p.is_file():
            sys.exit(f"missing run/{n}: run tools/stage.py and tools/build.py first")
        add(z, p, f"{TOP}/{n}")
    for rel in ("LICENSE", "README.md"):
        p = ROOT / rel
        if p.is_file():
            add(z, p, f"{TOP}/{p.name}")


def main() -> None:
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    version, windir, appimage = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    outdir = Path(sys.argv[4]) if len(sys.argv) > 4 else ROOT / "dist"
    if not (windir / "uzdoom.exe").is_file():
        sys.exit(f"no uzdoom.exe in {windir}")
    if not appimage.is_file():
        sys.exit(f"no {appimage}")
    mods = [p.stem for p in (ROOT / "run").glob("*.pk3") if not p.stem.endswith(("-data", "-test"))]
    if len(mods) != 1:
        sys.exit(f"expected one mod pack in run/, found {mods}")
    mod = mods[0]
    outdir.mkdir(parents=True, exist_ok=True)

    win = outdir / f"{STEM}-{version}-windows.zip"
    with zipfile.ZipFile(win, "w") as z:
        common(z, mod)
        bat = BAT.replace("@MOD@", mod).replace("Team RayCast TC", TOP).replace("RayCast-TC", STEM)
        addtext(z, bat.replace("\n", "\r\n"), f"{TOP}/play.bat")
        safe = SAFE.replace("Team RayCast TC", TOP).replace("@SHADE@", shade_cvar())
        addtext(z, safe.replace("\n", "\r\n"), f"{TOP}/play-safe.bat")
        for p in sorted(windir.rglob("*")):
            if p.is_file() and p.name != "updater.exe":
                add(z, p, f"{TOP}/uzdoom/{p.relative_to(windir).as_posix()}")
    lin = outdir / f"{STEM}-{version}-linux.zip"
    with zipfile.ZipFile(lin, "w") as z:
        common(z, mod)
        addtext(z, SH.replace("@MOD@", mod).replace("Team RayCast TC", TOP), f"{TOP}/play.sh", executable=True)
        add(z, appimage, f"{TOP}/UZDoom-x86_64.AppImage", executable=True)
    for p in (win, lin):
        print(f"{p} ({p.stat().st_size // (1024 * 1024)} MB)")


if __name__ == "__main__":
    main()
