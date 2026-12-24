#!/bin/bash
# Screenshots of the redesign mockups, using the Chromium that Playwright installed. Usage: ./shoot.sh [a-week b-desk c-page]
cd "$(dirname "$0")"; mkdir -p shots
# On a machine without the browser's system libraries, unpack them somewhere and point PB_LIBS at that folder.
[ -n "$PB_LIBS" ] && export LD_LIBRARY_PATH="$PB_LIBS"
CH=$(ls -d ~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell | tail -1)
shot(){ "$CH" --no-sandbox --hide-scrollbars --force-device-scale-factor=${5:-1} --virtual-time-budget=6000 --window-size=$3 --screenshot="shots/$4.png" "file://$PWD/$1.html?$2" >/dev/null 2>&1; echo "shots/$4.png"; }
for f in ${@:-a-week b-desk c-page}; do o=${f%%-*}
  shot $f "screen=home" 1400,900 ${o}_home
  shot $f "screen=write" 1400,900 ${o}_write
  shot $f "screen=present&theme=dark" 1400,900 ${o}_present_dark
  shot $f "screen=write" 390,844 ${o}_phone 2
done
