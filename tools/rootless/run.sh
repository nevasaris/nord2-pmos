#!/bin/sh
# Run a command as root of an unprivileged user namespace: no sudo, no host root, no loop devices.
# Usage: run.sh PIPELINE_ROOT READ_ONLY_DIR COMMAND...
set -eu
root=$1 ro=$2
shift 2
here=$(cd "$(dirname "$0")" && pwd)
tag=localhost/nord-pmb:$(sha256sum < "$here/Containerfile" | cut -c1-12)
podman image exists "$tag" || podman build -q -t "$tag" "$here" >&2
# --privileged here only lifts the container's own limits inside the caller's user namespace.
exec podman run --rm --privileged --pids-limit=-1 --log-driver=none \
	-v "$root:$root" -v "$ro:$ro:ro" -w "$root" \
	-e "PATH=$here/shim:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" \
	"$tag" "$@"
