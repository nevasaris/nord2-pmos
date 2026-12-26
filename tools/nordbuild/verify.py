"""Wrapper that runs the standalone pair verifier on the build host."""

from __future__ import annotations

import gzip
from pathlib import Path
import re
import struct
import subprocess
import sys

from .remote_ops import PipelineError, atomic_write, sha256_file  # noqa: F401


def verify_pair(ctx, boot: Path, root: Path, device_dir: Path, config_path: Path, log_path: Path) -> list[str]:
    script = ctx.root / "tools" / "verify-pair.py"
    if not script.is_file():
        raise PipelineError(f"pair verifier not staged: {script}")
    command = [
        sys.executable, str(script), str(boot), str(root),
        "--device-dir", str(device_dir),
        "--kernel-config", str(config_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    output = result.stdout + result.stderr
    log_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(log_path, output.encode(), 0o600)
    if result.returncode != 0:
        detail = output.strip().splitlines()[-1] if output.strip() else f"status {result.returncode}"
        raise PipelineError(f"pair verification failed: {detail}")
    checks = [line for line in output.splitlines() if line.startswith("PASS:")]
    if not checks:
        raise PipelineError("pair verifier produced no PASS lines")
    return checks


def boot_kernel_release(boot: Path) -> str:
    with boot.open("rb") as stream:
        image = stream.read(128 * 1024 * 1024 + 1)
    if len(image) < 2048 or image[:8] != b"ANDROID!":
        raise PipelineError("boot image has no Android header")
    ks, _ka, _rs, _ra, _ss, _sa, _ta, page, _version, _os_version = struct.unpack_from("<10I", image, 8)
    try:
        kernel = gzip.decompress(image[page:page + ks])
    except OSError as error:
        raise PipelineError(f"cannot decompress boot kernel: {error}") from error
    match = re.search(rb"Linux version (\S+)", kernel)
    if not match:
        raise PipelineError("no Linux version banner in boot kernel")
    return match.group(1).decode()
