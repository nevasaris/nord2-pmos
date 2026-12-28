#!/bin/sh
# Try the touch driver next to this file on a phone running R7. Installs nothing: copy the directory to /run.
#   sudo sh try.sh check | probe | test
# Run "probe" once per boot, right after a restart. See docs/TOUCHSCREEN.md section 9.
set -eu
cd "$(dirname "$0")"
stop() { echo "STOP: $*" >&2; exit 1; }
case "${1:-}" in check|probe|test) ;; *) sed -n '2,4p' "$0"; exit 2 ;; esac
[ "$(id -u)" = 0 ] || stop "run this with sudo"
case "$PWD" in /run/*) ;; *) stop "copy this directory to /run first" ;; esac
sha256sum -c SHA256SUMS >/dev/null || stop "files are damaged"
[ "$(uname -r)" = 7.3.3-oneplus-denniz ] || stop "wrong kernel: $(uname -r)"
apk info -v 2>/dev/null | grep -qx 'linux-oneplus-denniz-7.3.3-r7' || stop "this driver is for kernel package 7.3.3-r7"
[ ! -e /var/lib/denniz/touch-enabled ] || stop "touch loads at boot. Run denniz-touch disable and restart first"
export DENNIZ_LIB="$PWD/denniz-lib.sh" DENNIZ_TOUCH_KO="$PWD/edt-ft5x06.ko"
exec sh ./denniz-touch "$1"
