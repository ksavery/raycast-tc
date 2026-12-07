#!/bin/bash
set -u
# Test runs are stopped by timeout with SIGKILL: SIGTERM makes the engine abort on shutdown, and systemd-coredump records (and the desktop toasts) even when RLIMIT_CORE=1 skips the core file. RLIMIT_CORE=1
# tells the kernel to skip the core dump, so these runs raise no "process crashed" toasts
ulimit -c 1
root=$(cd "$(dirname "$0")/.." && pwd)
secs=${1:-30}
shift || true
python3 -I "$root/tools/build.py" -test >/dev/null || exit 1
engine=${UZDOOM:-$(command -v uzdoom || echo "$root/run/engine")}
cd "$root/run"
files=(RaycastTc-test.pk3)
[[ -f "RaycastTc-data.pk3" ]] && files+=("RaycastTc-data.pk3")
for f in VSWAP.* GAMEMAPS.* MAPTEMP.* MAPHEAD.*; do
  [[ -f "$f" ]] && files+=("$f")
done
SDL_VIDEODRIVER=offscreen ALSOFT_DRIVERS=null timeout -s KILL "$secs" stdbuf -oL -eL \
  "$engine" -iwad Wolf3D-TC-test.ipk3 -file "${files[@]}" -nosound -stdout \
  -config "$root/run/uzdoom-test.ini" -savedir "$root/run/test-saves" \
  +vid_preferbackend 0 +use_joystick 0 +use_mouse 0 "$@" </dev/null
