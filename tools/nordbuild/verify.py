"""Wrapper that runs the standalone pair verifier on the build host."""

from __future__ import annotations

import gzip
from pathlib import Path
import re
import struct
import subprocess
import sys
import zlib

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
    if ctx.cfg.get("variant") == "mobile":
        mobile = subprocess.run([sys.executable, str(ctx.root / "tools/verify-mobile.py"), str(boot), str(root)],
                                capture_output=True, text=True)
        atomic_write(log_path, (output + mobile.stdout + mobile.stderr).encode(), 0o600)
        if mobile.returncode != 0:
            raise PipelineError("mobile verification failed: " + (mobile.stdout + mobile.stderr).strip()[-500:])
        checks += [line for line in mobile.stdout.splitlines() if line.startswith("PASS:")]
    return checks


def _boot_kernel(boot: Path) -> bytes:
    with boot.open("rb") as stream:
        image = stream.read(128 * 1024 * 1024 + 1)
    if len(image) < 2048 or image[:8] != b"ANDROID!":
        raise PipelineError("boot image has no Android header")
    ks, _ka, _rs, _ra, _ss, _sa, _ta, page, _version, _os_version = struct.unpack_from("<10I", image, 8)
    try:
        return gzip.decompress(image[page:page + ks])
    except (OSError, EOFError, zlib.error) as error:
        raise PipelineError(f"cannot decompress boot kernel: {error}") from error


def boot_kernel_config(boot: Path) -> bytes:
    """The .config the kernel was built with, as embedded by CONFIG_IKCONFIG."""
    kernel = _boot_kernel(boot)
    start = kernel.find(b"IKCFG_ST\x1f\x8b")
    end = kernel.find(b"IKCFG_ED", start)
    if start < 0 or end < 0:
        raise PipelineError("boot kernel has no embedded configuration (CONFIG_IKCONFIG)")
    try:
        return gzip.decompress(kernel[start + 8:end])
    except (OSError, EOFError, zlib.error) as error:
        raise PipelineError(f"cannot read the embedded kernel configuration: {error}") from error


def boot_kernel_release(boot: Path) -> str:
    match = re.search(rb"Linux version (\S+)", _boot_kernel(boot))
    if not match:
        raise PipelineError("no Linux version banner in boot kernel")
    return match.group(1).decode()
