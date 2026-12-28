#!/bin/sh
# Touch bus speed check on a phone running R7 (docs/TOUCHSCREEN.md section 10). Installs nothing.
#   sudo sh clock.sh look    read the controller's setup, change nothing, unload again
#   sudo sh clock.sh time    record a baseline without changing the divider. Then: sh try.sh probe
#   sudo sh clock.sh apply   set CLOCK_DIV to 0x0004 until the next restart. Then: sh try.sh probe
#   sudo sh clock.sh show    recorded transfer durations and chip ID reads
set -eu
cd "$(dirname "$0")"
M=denniz_i2c0_diag
stop() { echo "STOP: $*" >&2; exit 1; }
log() { dmesg | grep "$M" | tail -n 11; }
case "${1:-}" in look|time|apply|show) ;; *) sed -n '2,6p' "$0"; exit 2 ;; esac
[ "$(id -u)" = 0 ] || stop "run this with sudo"
case "$PWD" in /run/*) ;; *) stop "copy this directory to /run first" ;; esac
sha256sum -c SHA256SUMS >/dev/null || stop "files are damaged"
if [ "$1" = show ]; then
	[ -d /sys/module/$M ] || stop "not recording in this boot"
	dmesg | grep 'ft3518 id' | tail -n 21
	cat /sys/module/$M/parameters/records
	exit
fi
[ "$(uname -r)" = 7.3.3-oneplus-denniz ] || stop "wrong kernel: $(uname -r)"
[ ! -d /sys/module/edt_ft5x06 ] || stop "a touch driver is inserted. Restart the phone first"
[ ! -d /sys/module/$M ] || stop "already applied in this boot"
div=0
[ "$1" != apply ] || div=5
insmod ./$M.ko div="$div" || { log; stop "not recording. Keep this output and go no further"; }
if [ "$1" = look ]; then
	rmmod "$M"; log; echo "PASS: setup as expected, nothing changed"
else
	log; echo "PASS: recording until the next restart"
fi
