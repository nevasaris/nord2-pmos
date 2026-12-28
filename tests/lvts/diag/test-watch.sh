#!/bin/bash
# Offline only. Argument: Boot B directory with watch.sh and fake/ssh.
set -eu
cd "${1:?Boot B directory required}"
root=$PWD
export PATH="$root/fake:$PATH"
[[ $(command -v ssh) == "$root/fake/ssh" && -x fake/ssh ]] || exit 1
T=$(mktemp -d "$root/watch-test.XXXXXX")
trap 'rm -rf "$T"' EXIT
for c in good early preflight absent abort frozen mask broken warn battery hot missing mode notours gpuzone; do
    if CASE=$c timeout 20 bash watch.sh "$T/$c" >"$T/$c.log"; then rc=0; else rc=$?; fi
    case $c in
        good|early) [[ $rc == 0 && -s $T/$c/data ]]; grep -q '^DONE:.*REBOOT NOW' "$T/$c.log" ;;
        *) [[ $rc == 1 && ! -e $T/$c/data ]]; grep -q '^STOP:.*REBOOT NOW' "$T/$c.log" ;;
    esac
    echo "PASS $c"
done
[[ -e $T/early/connected && -e $T/early/probing ]]
grep -q 'preflight' "$T/preflight.log"
grep -q '90 s uptime' "$T/absent.log"
