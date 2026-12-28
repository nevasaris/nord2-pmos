"""Operations executed on the build host (build-host.example.invalid) by tools/build.py.

The same file is staged to the build host and invoked with `_remote <op>`.
It never asks for or stores credentials; interactive sudo prompts are handled
by the terminal connected to the SSH session.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import sys
import tarfile
import time

from . import apkbuild
from .config import PACKAGE_DEPENDS, PACKAGES, select_variant

REQUIRED_TOOLS = ["git", "python3", "rsync", "mkbootimg", "unpack_bootimg", "debugfs", "blkid", "flock", "patch", "bwrap"]
KERNEL_PATCHES_CACHE = "patchcheck.json"


class PipelineError(Exception):
    pass


class LockBusy(PipelineError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def sha512_bytes(data: bytes) -> str:
    return hashlib.sha512(data).hexdigest()


def sha512_file(path: Path) -> str:
    digest = hashlib.sha512()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    tmp.write_bytes(data)
    tmp.chmod(mode)
    os.replace(tmp, path)


def atomic_json(path: Path, payload: dict) -> None:
    atomic_write(path, (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode())


@contextlib.contextmanager
def exclusive_lock(root: Path, readonly: bool = False):
    lock_path = root / ".lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+")
    try:
        flags = fcntl.LOCK_SH if readonly else fcntl.LOCK_EX
        try:
            fcntl.flock(handle.fileno(), flags | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise LockBusy(
                f"another pipeline operation holds {lock_path}; wait for it to finish"
            ) from error
        yield
    finally:
        handle.close()


class Context:
    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        config_path = self.root / "remote.json"
        if not config_path.is_file():
            raise PipelineError(
                f"remote pipeline is not provisioned ({config_path} missing); run `make bootstrap`"
            )
        self.cfg = json.loads(config_path.read_text())
        select_variant(self.cfg.get("variant", "headless"))
        self.manual_root = Path(self.cfg["manual_root"]).expanduser()
        self.pmaports = self.root / "pmaports"
        self.work = self.root / "work"
        self.state_path = self.root / "state.json"
        self.artifacts = self.root / "artifacts"
        self.logs = self.root / "logs"
        self.kernel_dev = self.root / "kernel-dev"

    @property
    def cfg_path(self) -> Path:
        return self.root / "pmbootstrap.cfg"

    @property
    def pmbootstrap_script(self) -> Path:
        return Path(self.cfg["pmbootstrap_script"]).expanduser()

    @property
    def rootless(self) -> bool:
        return bool(self.cfg.get("rootless"))

    def container_cmd(self, *args: str) -> list[str]:
        return [str(self.root / "tools/rootless/run.sh"), str(self.root), str(self.manual_root), *args]

    def pmb_cmd(self, *args: str, extra_global: list[str] | None = None) -> list[str]:
        command = [
            *(self.container_cmd("python3") if self.rootless else [sys.executable]),
            str(self.pmbootstrap_script),
            "-c",
            str(self.cfg_path),
            "-w",
            str(self.work),
            "-p",
            str(self.pmaports),
        ]
        if self.rootless:
            command += ["--as-root", "-y"]
        if int(self.cfg.get("jobs") or 0) > 0:
            command += ["-j", str(self.cfg["jobs"])]
        if extra_global:
            command += list(extra_global)
        command += list(args)
        return command

    def load_state(self) -> dict:
        if self.state_path.is_file():
            return json.loads(self.state_path.read_text())
        return {"packages": {}, "toolchain": {}, "builds": {}}

    def save_state(self, state: dict) -> None:
        atomic_json(self.state_path, state)

    def package_dir(self, package: str) -> Path:
        return self.pmaports / "device" / "testing" / package

    def requirements(self) -> None:
        missing = [tool for tool in REQUIRED_TOOLS if shutil.which(tool) is None]
        if missing:
            raise PipelineError("missing required host tools: " + ", ".join(missing))
        if not self.pmbootstrap_script.is_file():
            raise PipelineError(f"pinned pmbootstrap not found: {self.pmbootstrap_script}")
        if not self.cfg_path.is_file():
            raise PipelineError(f"pmbootstrap config not found: {self.cfg_path}; run `make bootstrap`")


# --------------------------------------------------------------------------
# Snapshot tarballs


def read_snapshot_tar(tar_path: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    if not tar_path.is_file():
        raise PipelineError(f"snapshot upload missing: {tar_path}")
    with tarfile.open(tar_path, "r:gz") as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            name = member.name.lstrip("./")
            if name.startswith("/") or ".." in Path(name).parts:
                raise PipelineError(f"unsafe snapshot path: {member.name}")
            if not name.startswith("device/testing/"):
                raise PipelineError(f"non-allowlisted snapshot path: {name}")
            parts = Path(name).parts
            if len(parts) < 4 or parts[0] != "device" or parts[1] != "testing":
                raise PipelineError(f"malformed snapshot path: {name}")
            package = parts[2]
            if package not in PACKAGES:
                raise PipelineError(f"snapshot package not allowlisted: {package}")
            handle = archive.extractfile(member)
            assert handle is not None
            files[name] = handle.read()
    if not files:
        raise PipelineError("empty snapshot upload")
    return files


def _recipe_from_snapshot(files: dict[str, bytes], package: str) -> apkbuild.Apkbuild:
    rel = f"device/testing/{package}/APKBUILD"
    if rel not in files:
        raise PipelineError(f"snapshot lacks {rel}")
    tmp = Path(f"/tmp/nord-recipe-{os.getpid()}-{package}")
    tmp.mkdir(parents=True, exist_ok=True)
    path = tmp / "APKBUILD"
    path.write_bytes(files[rel])
    try:
        return apkbuild.parse(path)
    finally:
        path.unlink(missing_ok=True)
        tmp.rmdir()


def _installed_recipe(ctx: Context, package: str) -> apkbuild.Apkbuild:
    path = ctx.package_dir(package) / "APKBUILD"
    if not path.is_file():
        raise PipelineError(f"missing installed recipe {path}; run `make device` or `make bootstrap`")
    return apkbuild.parse(path)


def verify_checksums(files: dict[str, bytes], package_dirs: dict[str, Path]) -> list[str]:
    """Check every recipe checksum.

    Snapshot-provided files are checked from memory; host-only inputs (donors,
    private firmware) are checked from the build host package directory.
    Returns list of human-readable lines.
    """
    reports: list[str] = []
    problems: list[str] = []
    for package in PACKAGES:
        recipe = _recipe_from_snapshot(files, package)
        structural = apkbuild.validate_structure(recipe)
        if structural:
            problems.extend(f"{package}: {item}" for item in structural)
        checksum_map = recipe.checksum_map()
        prefix = f"device/testing/{package}/"
        for source in recipe.sources:
            if source.url is not None:
                reports.append(f"pinned upstream: {source.name} (not locally verifiable)")
                continue
            snap_key = prefix + source.name
            expected = checksum_map.get(source.name)
            if expected is None:
                continue
            if snap_key in files:
                actual = sha512_bytes(files[snap_key])
                origin = "local source"
            else:
                host_path = package_dirs[package] / source.name
                if not host_path.is_file():
                    problems.append(f"{package}: missing host-only input {source.name}")
                    continue
                actual = sha512_file(host_path)
                origin = "host-only input"
            if actual != expected:
                problems.append(
                    f"{package}: checksum mismatch for {source.name} ({origin}): "
                    f"expected {expected[:16]}…, got {actual[:16]}…"
                )
            else:
                reports.append(f"ok {package}: {source.name} ({origin})")
    if problems:
        raise PipelineError("checksum validation failed:\n  " + "\n  ".join(problems))
    return reports


# --------------------------------------------------------------------------
# Bootstrap


def _copy_caches(ctx: Context) -> list[str]:
    actions = []
    manual_work = ctx.manual_root / "work"
    targets = [
        "version", "apk.static", "workdir.cfg",
        "cache_distfiles", "cache_apk_aarch64", "cache_apk_x86_64",
    ]
    for name in targets:
        source = manual_work / name
        destination = ctx.work / name
        if not source.exists() or destination.exists():
            continue
        ctx.work.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            result = subprocess.run(
                ["rsync", "-a", "--no-owner", "--no-group", str(source) + "/", str(destination) + "/"],
                capture_output=True, text=True,
            )
        else:
            result = subprocess.run(["cp", "-a", str(source), str(destination)], capture_output=True, text=True)
        if result.returncode != 0:
            raise PipelineError(f"failed to seed {name} from manual work dir: {result.stderr.strip()}")
        actions.append(f"seeded work/{name} from manual work directory")
    return actions


def _copy_host_only_inputs(ctx: Context) -> list[str]:
    actions = []
    device_pkg = ctx.package_dir("device-oneplus-denniz")
    firmware_pkg = ctx.package_dir("firmware-oneplus-denniz-private")
    donor_dir = Path(ctx.cfg["donor_dir"]).expanduser()
    donors = {
        "denniz-lk.dtb": donor_dir / "stock.dtbtable",
        "denniz-recovery.dtbo": donor_dir / "recovery.dtbo",
    }
    for target_name, source in donors.items():
        destination = device_pkg / target_name
        if destination.is_file():
            continue
        if not source.is_file():
            raise PipelineError(f"donor input missing: {source}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        destination.chmod(0o600)
        actions.append(f"staged donor {target_name} from {source}")

    manual_firmware = ctx.manual_root / "pmaports" / "device" / "testing" / "firmware-oneplus-denniz-private"
    if manual_firmware.is_dir():
        for source in sorted(manual_firmware.iterdir()):
            if not source.is_file() or source.name == "APKBUILD":
                continue
            destination = firmware_pkg / source.name
            if destination.is_file():
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            destination.chmod(0o600)
            actions.append(f"staged private firmware input {source.name}")
    return actions


def _copy_toolchain(ctx: Context) -> list[str]:
    actions = []
    destination = ctx.kernel_dev / "toolchain"
    if destination.is_dir() and (destination / "usr/bin/aarch64-alpine-linux-musl-gcc").exists():
        return actions
    candidates = [
        ctx.manual_root / "handoff-build" / "root",
        ctx.work / "chroot_buildroot_aarch64",
        ctx.manual_root / "work" / "chroot_buildroot_aarch64",
    ]
    source = next((item for item in candidates if (item / "usr/bin/aarch64-alpine-linux-musl-gcc").exists()), None)
    if source is None:
        actions.append(
            "toolchain root not found; dev kernel targets need it "
            "(run one interactive package build, or check ~/nord2-work/denniz-port/handoff-build/root)"
        )
        return actions
    destination.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["rsync", "-a", "--no-owner", "--no-group", "--no-specials", "--no-devices",
         "--exclude=/dev", "--exclude=/proc", "--exclude=/sys", "--exclude=/tmp",
         str(source) + "/", str(destination) + "/"],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise PipelineError(f"failed to copy toolchain root: {result.stderr.strip()}")
    actions.append(f"copied dev toolchain root from {source}")
    return actions


def bootstrap(ctx: Context) -> int:
    ctx.root.mkdir(parents=True, exist_ok=True)
    ctx.root.chmod(0o700)
    for directory in (ctx.artifacts, ctx.logs, ctx.kernel_dev, ctx.root / "incoming", ctx.root / "tools"):
        directory.mkdir(parents=True, exist_ok=True)
        directory.chmod(0o700)
    atomic_json(ctx.root / "remote.json", ctx.cfg)

    commit = ctx.cfg["pmaports_commit"]
    if not ctx.pmaports.exists():
        manual_pmaports = ctx.manual_root / "pmaports"
        if not (manual_pmaports / ".git").exists():
            raise PipelineError(f"manual pmaports checkout missing: {manual_pmaports}")
        result = subprocess.run(
            ["git", "clone", "--no-hardlinks", str(manual_pmaports), str(ctx.pmaports)],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise PipelineError(f"pmaports clone failed: {result.stderr.strip()}")
        print(f"created pipeline pmaports checkout at {ctx.pmaports}")
    head = subprocess.run(
        ["git", "-C", str(ctx.pmaports), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    # pmbootstrap verifies the pmaports remote URL; the clone source may be a local path.
    remote_url = subprocess.run(
        ["git", "-C", str(ctx.pmaports), "remote", "get-url", "origin"],
        capture_output=True, text=True,
    ).stdout.strip()
    upstream = "https://gitlab.nura.eco/nura/pmaports.git"
    if remote_url != upstream:
        subprocess.run(
            ["git", "-C", str(ctx.pmaports), "remote", "set-url", "origin", upstream],
            check=True,
        )
        print(f"set pmaports origin URL to {upstream}")
    if head != commit:
        result = subprocess.run(
            ["git", "-C", str(ctx.pmaports), "cat-file", "-e", commit + "^{commit}"],
            capture_output=True,
        )
        if result.returncode != 0:
            raise PipelineError(
                f"pipeline pmaports lacks pinned commit {commit}; fetch it first (no automatic network fetch)"
            )
        checkout = subprocess.run(
            ["git", "-C", str(ctx.pmaports), "checkout", "--detach", commit],
            capture_output=True, text=True,
        )
        if checkout.returncode != 0:
            raise PipelineError(f"failed to check out {commit}: {checkout.stderr.strip()}")
        print(f"checked out pinned pmaports commit {commit[:12]}")

    if not ctx.cfg_path.exists():
        manual_cfg = ctx.manual_root / "pmbootstrap.cfg"
        if not manual_cfg.is_file():
            raise PipelineError(f"manual pmbootstrap config missing: {manual_cfg}")
        lines = []
        for line in manual_cfg.read_text().splitlines():
            if line.strip().startswith("aports") and "=" in line:
                line = f"aports = {ctx.pmaports}"
            elif line.strip().startswith("work") and "=" in line:
                line = f"work = {ctx.work}"
            elif line.strip().startswith("extra_packages") and ctx.cfg.get("variant") == "mobile":
                line += ",oneplus-denniz-mobile"
            lines.append(line)
        if not any(line.strip().startswith("aports") for line in lines):
            lines += ["[pmbootstrap]", f"aports = {ctx.pmaports}", f"work = {ctx.work}"]
        atomic_write(ctx.cfg_path, ("\n".join(lines) + "\n").encode(), 0o600)
        print(f"created pipeline pmbootstrap config at {ctx.cfg_path}")
    else:
        print("kept existing pipeline pmbootstrap config")

    for action in _copy_caches(ctx):
        print(action)
    for action in _copy_host_only_inputs(ctx):
        print(action)
    for action in _copy_toolchain(ctx):
        print(action)
    return 0


# --------------------------------------------------------------------------
# Doctor


def _command_version(command: list[str]) -> str:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise PipelineError(result.stderr.strip() or f"{command[0]} failed")
    return (result.stdout + result.stderr).strip().splitlines()[0]


def _kernel_patch_check(ctx: Context, snapshot_files: dict[str, bytes]) -> str:
    """Validate linux package patches against the pinned kernel source (cached)."""
    from . import kernel_dev

    return kernel_dev.validate_patches(ctx, snapshot_files)


def doctor(ctx: Context, snapshot_files: dict[str, bytes]) -> int:
    failures = 0
    warnings = 0

    def report(status: str, label: str, detail: str) -> None:
        nonlocal failures, warnings
        if status == "FAIL":
            failures += 1
        if status == "WARN":
            warnings += 1
        print(f"{status:4}  {label}: {detail}")

    usage = shutil.disk_usage(ctx.root)
    free_gb = usage.free // 1024**3
    minimum = int(ctx.cfg.get("min_free_gb") or 30)
    if free_gb >= minimum:
        report("OK", "disk", f"{free_gb} GiB free on build host (minimum {minimum})")
    else:
        report("FAIL", "disk", f"{free_gb} GiB free, need at least {minimum} GiB")

    cpus = os.cpu_count() or 0
    mem_gb = int(subprocess.run(["sh", "-c", "grep MemTotal /proc/meminfo | awk '{print int($2/1024/1024)}'"],
                                capture_output=True, text=True).stdout.strip() or 0)
    report("OK", "hardware", f"{cpus} CPUs, {mem_gb} GiB RAM")

    for tool in REQUIRED_TOOLS:
        path = shutil.which(tool)
        if path:
            report("OK", f"tool {tool}", path)
        else:
            report("FAIL", f"tool {tool}", "not found")
    for tool in ("ccache",):
        path = shutil.which(tool)
        if path:
            report("OK", "optional ccache", path)
        else:
            report("WARN", "optional ccache", "not installed; development builds use the persistent kernel tree only")

    try:
        version = _command_version([sys.executable, str(ctx.pmbootstrap_script), "--version"])
        expected = ctx.cfg["pmbootstrap_version"]
        if expected in version:
            report("OK", "pmbootstrap", version)
        else:
            report("FAIL", "pmbootstrap", f"{version} != pinned {expected}")
    except (OSError, PipelineError) as error:
        report("FAIL", "pmbootstrap", str(error))

    if not (ctx.pmaports / ".git").exists():
        report("FAIL", "pmaports", f"{ctx.pmaports} is not a git checkout (run `make bootstrap`)")
    else:
        head = subprocess.run(
            ["git", "-C", str(ctx.pmaports), "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip()
        if head == ctx.cfg["pmaports_commit"]:
            report("OK", "pmaports", head[:12])
        else:
            report("FAIL", "pmaports", f"HEAD {head[:12]} != pinned {ctx.cfg['pmaports_commit'][:12]}")

    if not ctx.cfg_path.is_file():
        report("FAIL", "pmbootstrap config", f"missing {ctx.cfg_path}; run `make bootstrap`")
    else:
        text = ctx.cfg_path.read_text()
        values = {}
        for line in text.splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
        if values.get("device") == "oneplus-denniz":
            report("OK", "device", "oneplus-denniz")
        else:
            report("FAIL", "device", f"expected oneplus-denniz, found {values.get('device')!r}")
        if values.get("ui") == "none":
            report("OK", "UI", "none (systemd-edge channel default)")
        else:
            report("FAIL", "UI", f"expected none, found {values.get('ui')!r}")
        if values.get("aports") == str(ctx.pmaports):
            report("OK", "aports path", str(ctx.pmaports))
        else:
            report("FAIL", "aports path", f"config points at {values.get('aports')}")
        if values.get("work") == str(ctx.work):
            report("OK", "work path", str(ctx.work))
        else:
            report("FAIL", "work path", f"config points at {values.get('work')}")

    if (ctx.pmaports / "device/testing/device-oneplus-denniz/deviceinfo").is_file():
        report("OK", "device package", "present in pipeline pmaports")
    else:
        report("WARN", "device package", "not yet staged; run a build once sources are staged")

    try:
        lines = verify_checksums(snapshot_files, {p: ctx.package_dir(p) for p in PACKAGES})
        for line in lines:
            if line.startswith("pinned upstream"):
                report("OK", "checksum", line)
        report("OK", "host-only inputs", "all donor and private firmware checksums match")
    except PipelineError as error:
        report("FAIL", "checksums", str(error))

    try:
        result = subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=10)
        if result.returncode == 0:
            report("OK", "sudo", "passwordless sudo available")
        else:
            report("OK", "sudo", "password required; interactive prompt will appear during builds")
    except (OSError, subprocess.TimeoutExpired):
        report("WARN", "sudo", "unable to probe sudo")

    toolchain = ctx.kernel_dev / "toolchain"
    if (toolchain / "usr/bin/aarch64-alpine-linux-musl-gcc").exists():
        version = _command_version([
            "bwrap", "--bind", str(toolchain), "/", "--dev", "/dev", "--proc", "/proc",
            "--ro-bind", "/", "/host", "--chdir", "/",
            "/usr/bin/aarch64-alpine-linux-musl-gcc", "--version",
        ])
        report("OK", "dev toolchain", version)
    else:
        report("WARN", "dev toolchain", f"{toolchain} missing; `make bootstrap` copies it when available")

    try:
        message = _kernel_patch_check(ctx, snapshot_files)
        report("OK", "linux patches", message)
    except PipelineError as error:
        report("FAIL", "linux patches", str(error))

    print(f"\n{len(PACKAGES)} packages checked; failures={failures} warnings={warnings}")
    return 1 if failures else 0


# --------------------------------------------------------------------------
# Staging and planning


def _snapshot_meta(tar_path: Path, commit: str, dirty: bool, digest: str) -> dict:
    return {"tar": str(tar_path), "commit": commit, "dirty": dirty, "digest": digest}


def _install_snapshot(ctx: Context, files: dict[str, bytes]) -> None:
    for name, data in sorted(files.items()):
        target = ctx.pmaports / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() == data:
            continue
        atomic_write(target, data, 0o644)
    print(f"installed {len(files)} source files into {ctx.pmaports}")


def _toolchain_digest(ctx: Context) -> str:
    payload = {
        "pmbootstrap_version": ctx.cfg["pmbootstrap_version"],
        "pmaports_commit": ctx.cfg["pmaports_commit"],
        "jobs": int(ctx.cfg.get("jobs") or 0),
        "ccache": ctx.cfg.get("ccache", "auto"),
    }
    if getattr(ctx, "rootless", False):  # the container is part of the build environment
        payload["rootless"] = {
            str(path.relative_to(ctx.root)): sha256_file(path)
            for path in sorted((ctx.root / "tools/rootless").rglob("*"))
            if path.is_file() and path.name != "make-image.py"
        }
    return sha256_bytes(json.dumps(payload, sort_keys=True).encode())


def _package_digests(files: dict[str, bytes]) -> dict[str, str]:
    result = {}
    for package in PACKAGES:
        prefix = f"device/testing/{package}/"
        digest = hashlib.sha256()
        digest.update(b"nord-package-v1\n")
        for path in sorted(files):
            if not path.startswith(prefix):
                continue
            rel = path[len(prefix):]
            digest.update(rel.encode() + b"\0" + sha256_bytes(files[path]).encode() + b"\n")
        result[package] = digest.hexdigest()
    return result


def compute_decision(ctx: Context, files: dict[str, bytes], force: bool = False) -> dict:
    state = ctx.load_state()
    toolchain = _toolchain_digest(ctx)
    digests = _package_digests(files)
    keys: dict[str, str] = {}
    decisions: list[dict] = []

    def effective_key(package: str) -> str:
        if package in keys:
            return keys[package]
        payload = {
            "digest": digests[package],
            "toolchain": toolchain,
            "deps": {dep: effective_key(dep) for dep in PACKAGE_DEPENDS[package]},
        }
        keys[package] = sha256_bytes(json.dumps(payload, sort_keys=True).encode())
        return keys[package]

    for package in PACKAGES:
        key = effective_key(package)
        previous = state.get("packages", {}).get(package)
        reasons = []
        if force:
            reasons.append("clean/forced build")
        if previous is None:
            reasons.append("no previous build")
        else:
            if previous.get("digest") != digests[package]:
                reasons.append("local package inputs changed")
            dep_changed = [
                dep for dep in PACKAGE_DEPENDS[package]
                if state.get("packages", {}).get(dep, {}).get("key") != keys[dep]
            ]
            if dep_changed:
                reasons.append("dependency rebuilt: " + ", ".join(dep_changed))
            if previous.get("toolchain") != toolchain:
                reasons.append("toolchain/configuration changed")
            apk_path = previous.get("apk")
            if apk_path:
                full = ctx.root / apk_path
                if not full.is_file():
                    reasons.append("previous APK missing on host")
                elif sha256_file(full) != previous.get("apk_sha256"):
                    reasons.append("previous APK digest changed")
            if previous.get("key") != key and not reasons:
                reasons.append("input key mismatch")
        # Deduplicate while preserving order
        unique_reasons = list(dict.fromkeys(reasons))
        decisions.append({
            "package": package,
            "digest": digests[package],
            "key": key,
            "rebuild": bool(unique_reasons),
            "reasons": unique_reasons or ["inputs, dependencies and toolchain unchanged"],
        })
    return {"toolchain_digest": toolchain, "decisions": decisions}


def plan(ctx: Context, snapshot_path: Path, commit: str, dirty: bool, digest: str, force: bool = False) -> int:
    files = read_snapshot_tar(snapshot_path)
    decision = compute_decision(ctx, files, force=force)
    print(f"snapshot: commit {commit[:12]}{'-dirty' if dirty else ''} digest {digest[:16]}…")
    print(f"files to send: {len(files)}")
    package_counts = {p: sum(1 for path in files if path.startswith(f"device/testing/{p}/")) for p in PACKAGES}
    print("package input counts: " + ", ".join(f"{p}={n}" for p, n in package_counts.items()))
    for item in decision["decisions"]:
        action = "REBUILD" if item["rebuild"] else "REUSE"
        print(f"{action:7} {item['package']}: {'; '.join(item['reasons'])}")
    snapshot_path.unlink(missing_ok=True)
    return 0


# --------------------------------------------------------------------------
# Package builds


SUDO_REFRESH_SECONDS = 60
SUDO_REFRESH_LIMIT = 2 * 60 * 60


def run_logged(ctx: Context, command: list[str], log_path: Path, interactive: bool = True) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    # Keep pmbootstrap on the SSH tty: a nested `script` creates a new sudo ticket per stage.
    refresh = interactive and not getattr(ctx, "rootless", False) and sys.stdin.isatty()
    if refresh:
        result = subprocess.run(["sudo", "-v"])
        if result.returncode:
            return result.returncode
    started = time.monotonic()
    due = started + SUDO_REFRESH_SECONDS
    with log_path.open("wb") as log_handle, subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=sys.stdin if refresh else (None if interactive else subprocess.DEVNULL),
    ) as process:
        os.fchmod(log_handle.fileno(), 0o600)
        assert process.stdout is not None
        while True:
            # Renew only while this stage runs, including silent kernel compilation.
            if refresh:
                now = time.monotonic()
                if now >= started + SUDO_REFRESH_LIMIT or process.poll() is not None:
                    refresh = False
                elif now >= due:
                    try:
                        result = subprocess.run(["sudo", "-n", "-v"], stdin=subprocess.DEVNULL,
                                                stderr=subprocess.DEVNULL, timeout=10)
                        refresh = result.returncode == 0
                    except subprocess.TimeoutExpired:
                        refresh = False
                    if not refresh:
                        print("sudo refresh unavailable; watch for terminal prompts", file=sys.stderr)
                    due = now + SUDO_REFRESH_SECONDS
                if refresh and not select.select([process.stdout], [], [], max(0, due - now))[0]:
                    continue
            line = process.stdout.read1(65536)
            if not line:
                break
            if hasattr(sys.stdout, "buffer"):
                sys.stdout.buffer.write(line)
                sys.stdout.buffer.flush()
            else:
                sys.stdout.write(line.decode("utf-8", "replace"))
                sys.stdout.flush()
            log_handle.write(line)
        return process.wait()


def _locate_apk(ctx: Context, package: str, recipe: apkbuild.Apkbuild, started: float) -> Path:
    pattern = f"{recipe.pkgname}-{recipe.version}.apk"
    packages_dir = ctx.work / "packages"
    candidates = [
        path for path in packages_dir.rglob(pattern)
        if path.is_file() and path.stat().st_mtime >= started - 2
    ]
    if not candidates:
        raise PipelineError(f"no freshly built APK for {package} matching {pattern} in {packages_dir}")
    candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return candidates[0]


def build_packages(
    ctx: Context,
    files: dict[str, bytes],
    build_id: str,
    force: bool = False,
    only: list[str] | None = None,
    clean: bool = False,
) -> tuple[dict, dict]:
    """Verify, decide, build packages. Returns (decision, build record)."""
    ctx.requirements()
    if only:
        unknown = [pkg for pkg in only if pkg not in PACKAGES]
        if unknown:
            raise PipelineError("unknown package: " + ", ".join(unknown))
    log_dir = ctx.logs / build_id
    log_dir.mkdir(parents=True, exist_ok=True)
    log_dir.chmod(0o700)

    files_for_check = files
    checksum_report = verify_checksums(files_for_check, {p: ctx.package_dir(p) for p in PACKAGES})
    print("checksums verified for all local and host-only inputs")
    _install_snapshot(ctx, files)

    decision = compute_decision(ctx, files, force=force)
    planned = [item for item in decision["decisions"] if item["rebuild"]]
    state = ctx.load_state()
    effective_only = None
    if only:
        effective_only = set(only)
        previous_packages = state.get("packages", {})
        for package in list(effective_only):
            for dependency in PACKAGE_DEPENDS[package]:
                if dependency not in previous_packages:
                    print(f"including {dependency}: required dependency has no previous build")
                    effective_only.add(dependency)
        planned = [item for item in planned if item["package"] in effective_only]
    print("plan:")
    for item in decision["decisions"]:
        action = "REBUILD" if item["rebuild"] else "REUSE"
        print(f"  {action:7} {item['package']}: {'; '.join(item['reasons'])}")

    need_patch_check = any(item["package"] == "linux-oneplus-denniz" for item in planned)
    if need_patch_check:
        message = _kernel_patch_check(ctx, files)
        print(f"linux patches: {message}")

    state = ctx.load_state()
    record = {
        "build_id": build_id,
        "started": time.time(),
        "timings": {},
        "packages": [],
        "clean": clean,
        "checksums": checksum_report,
    }

    if clean:
        print("cleaning chroot state for reproducible build (pmbootstrap zap)")
        zap_log = log_dir / "zap.log"
        rc = run_logged(ctx, ctx.pmb_cmd("zap"), zap_log)
        if rc != 0:
            raise PipelineError(f"pmbootstrap zap failed with status {rc}; see {zap_log}")
        state["packages"] = {}

    for package in PACKAGES:
        item = next(entry for entry in decision["decisions"] if entry["package"] == package)
        selected = effective_only is None or package in effective_only
        should_build = item["rebuild"] and selected
        if not should_build:
            if selected:
                print(f"reusing {package}")
            previous = state.get("packages", {}).get(package)
            if previous:
                record["packages"].append({**previous, "package": package, "rebuilt": False})
            continue
        recipe = _installed_recipe(ctx, package)
        log_path = log_dir / f"build-{package}.log"
        print(f"building {package} ({recipe.version}); log {log_path}")
        started = time.time()
        command = ctx.pmb_cmd(
            "build", "--force", package, extra_global=["--no-ccache"] if clean else None
        )
        rc = run_logged(ctx, command, log_path)
        elapsed = time.time() - started
        record["timings"][f"build:{package}"] = elapsed
        if rc != 0:
            raise PipelineError(f"build of {package} failed (status {rc}); see {log_path}")
        apk_path = _locate_apk(ctx, package, recipe, started)
        apk_rel = str(apk_path.relative_to(ctx.root))
        apk_sha = sha256_file(apk_path)
        entry = {
            "package": package,
            "version": recipe.version,
            "key": item["key"],
            "digest": item["digest"],
            "apk": apk_rel,
            "apk_sha256": apk_sha,
            "toolchain": decision["toolchain_digest"],
            "built_at": time.time(),
            "elapsed": elapsed,
            "rebuilt": True,
        }
        state.setdefault("packages", {})[package] = entry
        ctx.save_state(state)
        record["packages"].append(entry)
        print(f"built {package} {recipe.version} in {elapsed:.1f}s -> {apk_rel}")

    record["finished"] = time.time()
    record["elapsed"] = record["finished"] - record["started"]
    state.setdefault("builds", {})[build_id] = {
        "kind": "packages",
        "status": "success",
        "created": record["started"],
        "elapsed": record["elapsed"],
        "packages": [entry["package"] for entry in record["packages"]],
    }
    ctx.save_state(state)
    return decision, record


# --------------------------------------------------------------------------
# Image generation, verification, archival


def _artifact_manifest(ctx: Context, build_id: str) -> dict:
    path = ctx.artifacts / build_id / "manifest.json"
    if not path.is_file():
        raise PipelineError(f"unknown build id {build_id!r} (no {path})")
    return json.loads(path.read_text())


def finalize_artifact(
    ctx: Context,
    build_id: str,
    kind: str,
    manifest: dict,
    files: list[tuple[Path, str]],
    verification: list[str],
    success: bool,
) -> Path:
    """Create artifacts/<build_id> atomically with hashes and logs."""
    final = ctx.artifacts / build_id
    if final.exists() or final.is_symlink():
        raise FileExistsError(f"refusing to replace archived build: {build_id}")
    staging = ctx.artifacts / f".{build_id}.tmp{os.getpid()}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, mode=0o700)
    lines = []
    for source, name in files:
        destination = staging / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        destination.chmod(0o600)
        lines.append(f"{sha256_file(destination)}  {name}")
    manifest = dict(manifest)
    manifest.update({
        "build_id": build_id,
        "kind": kind,
        "status": "success" if success else "failed",
    })
    atomic_write(staging / "SHA256SUMS", ("\n".join(lines) + "\n").encode(), 0o600)
    verification_text = ("\n".join(verification) + "\n") if verification else "no verification run\n"
    atomic_write(staging / "verification.txt", verification_text.encode(), 0o600)
    manifest["verification"] = verification
    atomic_write(staging / "manifest.json", (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode(), 0o600)
    os.replace(staging, final)
    if success and kind in ("image", "full"):
        link = ctx.artifacts / "latest-verified"
        tmp_link = ctx.artifacts / f".latest-verified.tmp{os.getpid()}"
        if tmp_link.is_symlink() or tmp_link.exists():
            tmp_link.unlink()
        tmp_link.symlink_to(build_id)
        os.replace(tmp_link, link)
    state = ctx.load_state()
    state.setdefault("builds", {})[build_id] = {
        "kind": kind,
        "status": manifest["status"],
        "created": manifest.get("created", time.time()),
        "elapsed": manifest.get("elapsed", 0),
    }
    ctx.save_state(state)
    return final


def _find_export_image(export_dir: Path, name: str) -> Path:
    candidate = export_dir / name
    if not candidate.exists():
        raise PipelineError(f"expected exported image missing: {candidate}")
    resolved = candidate.resolve()
    if not resolved.is_file():
        raise PipelineError(f"exported image is not a file: {candidate} -> {resolved}")
    return resolved


def make_image(
    ctx: Context,
    files: dict[str, bytes],
    build_id: str,
    commit: str,
    dirty: bool,
    digest: str,
    kind: str = "image",
    interactive: bool = True,
) -> int:
    started = time.time()
    clean = kind == "full"
    if clean and dirty:
        raise PipelineError("`make full` requires a clean committed source snapshot (DIRTY=1 is rejected)")
    log_dir = ctx.logs / build_id
    log_dir.mkdir(parents=True, exist_ok=True)
    log_dir.chmod(0o700)
    manifest = {
        "created": started,
        "commit": commit,
        "dirty": dirty,
        "snapshot_digest": digest,
        "toolchain_digest": _toolchain_digest(ctx),
        "ccache": False,
    }
    verification: list[str] = []
    try:
        _, build_record = build_packages(
            ctx, files, build_id, force=clean, only=None, clean=clean
        )
        manifest["packages"] = [
            {
                "package": entry["package"],
                "version": entry.get("version"),
                "key": entry.get("key"),
                "digest": entry.get("digest"),
                "apk_sha256": entry.get("apk_sha256"),
                "rebuilt": entry.get("rebuilt"),
            }
            for entry in build_record["packages"]
        ]
        manifest["timings"] = dict(build_record.get("timings", {}))

        install_started = time.time()
        print("generating image with pmbootstrap install (host only; no phone connection)")
        # Host-only image generation; --no-split follows device style, phone is never touched.
        extra_global = ["--no-ccache"] if clean else None
        if ctx.rootless:
            # No loop devices here: pmbootstrap fills the rootfs, make-image.py writes the filesystems.
            # Start from an empty rootfs: make-image.py edits it.
            rc = run_logged(ctx, ctx.pmb_cmd("zap"), log_dir / "zap.log", interactive=interactive)
            if rc != 0:
                raise PipelineError(f"pmbootstrap zap failed (status {rc}); see {log_dir / 'zap.log'}")
            throwaway = os.urandom(16).hex()  # replaced by the hash in private/login-hash
            install_cmd = ctx.pmb_cmd("install", "--no-image", "--password", throwaway, extra_global=extra_global)
        else:
            install_cmd = ctx.pmb_cmd("install", extra_global=extra_global)
        rc = run_logged(ctx, install_cmd, log_dir / "install.log", interactive=interactive)
        manifest["timings"]["install"] = time.time() - install_started
        if rc != 0:
            raise PipelineError(f"pmbootstrap install failed (status {rc}); see {log_dir / 'install.log'}")

        export_dir = log_dir / "export"
        export_dir.mkdir(parents=True, exist_ok=True)
        export_started = time.time()
        if ctx.rootless:
            export_cmd = ctx.container_cmd(
                "python3", str(ctx.root / "tools/rootless/make-image.py"), str(ctx.root), str(export_dir)
            )
        else:
            export_cmd = ctx.pmb_cmd("export", str(export_dir))
        rc = run_logged(ctx, export_cmd, log_dir / "export.log", interactive=interactive)
        manifest["timings"]["export"] = time.time() - export_started
        if rc != 0:
            raise PipelineError(f"pmbootstrap export failed (status {rc}); see {log_dir / 'export.log'}")

        boot_img = _find_export_image(export_dir, "boot.img")
        root_img = _find_export_image(export_dir, "oneplus-denniz.img")

        from . import kernel_dev
        from . import verify as pair_verify

        # Only the kernel itself knows its configuration: abuild deletes the build tree, and
        # the development tree may be at another revision.
        config_path = log_dir / "kernel.config"
        atomic_write(config_path, pair_verify.boot_kernel_config(boot_img), 0o600)
        manifest["kernel_config_sha256"] = sha256_file(config_path)

        release = pair_verify.boot_kernel_release(boot_img)
        manifest["kernel_release"] = release
        linux_info = kernel_dev.linux_inputs_info(files)
        compiler = kernel_dev.compiler_version(ctx)
        manifest["kernel_state"] = {
            "release": release,
            "config_sha256": manifest["kernel_config_sha256"],
            "defconfig_sha256": None,  # not recorded, so `make module` refuses an image as BASE
            "compiler_version": compiler,
            "patches_digest": linux_info["patches_digest"],
            "localversion": linux_info["localversion"],
            "vermagic": kernel_dev.vermagic_from_config(config_path, release),
        }

        started_verify = time.time()
        device_dir = ctx.package_dir("device-oneplus-denniz")
        verification = pair_verify.verify_pair(
            ctx, boot_img, root_img, device_dir, config_path, log_dir / "verify.log"
        )
        manifest["timings"]["verify"] = time.time() - started_verify
        manifest["elapsed"] = time.time() - started

        files_to_archive = [
            (boot_img, "boot.img"),
            (root_img, "oneplus-denniz.img"),
            (config_path, "kernel.config"),
        ]
        for log_file in sorted(log_dir.glob("*.log")):
            files_to_archive.append((log_file, f"logs/{log_file.name}"))

        final = finalize_artifact(ctx, build_id, kind, manifest, files_to_archive, verification, success=True)
        print(f"build {build_id} verified and archived at {final}")
        print("boot.img + oneplus-denniz.img + SHA256SUMS + manifest.json + kernel.config")
        return 0
    except (PipelineError, OSError, ValueError) as error:
        manifest["elapsed"] = time.time() - started
        manifest["error"] = str(error)
        log_files = [(path, f"logs/{path.name}") for path in sorted(log_dir.glob("*.log"))]
        try:
            final = finalize_artifact(ctx, build_id, kind, manifest, log_files, verification, success=False)
            print(f"FAILED: {error}\nfailed build kept at {final} (latest-verified unchanged)")
        except Exception as archive_error:  # noqa: BLE001 - keep original failure visible
            print(f"FAILED: {error}\n(also failed to archive: {archive_error})")
        return 1


def verify_build(ctx: Context, build_id: str) -> int:
    directory = ctx.artifacts / build_id
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        raise PipelineError(f"unknown build id {build_id!r}")
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("kind") not in ("image", "full"):
        print(f"build {build_id} is kind {manifest.get('kind')}; pair verification only applies to images")
        return 1
    sums_path = directory / "SHA256SUMS"
    if not sums_path.is_file():
        raise PipelineError("SHA256SUMS missing")
    problems = []
    for line in sums_path.read_text().splitlines():
        if not line.strip():
            continue
        expected, name = line.split(None, 1)
        target = directory / name.strip()
        if not target.is_file():
            problems.append(f"missing file {name}")
            continue
        actual = sha256_file(target)
        if actual != expected:
            problems.append(f"hash mismatch for {name}")
    if problems:
        print("FAIL: " + "; ".join(problems))
        return 1
    boot = directory / "boot.img"
    root = directory / "oneplus-denniz.img"
    config = directory / "kernel.config"
    device_dir = ctx.package_dir("device-oneplus-denniz")
    if not device_dir.is_dir():
        print("FAIL: device package sources are not staged on host; cannot run pair verification")
        return 1
    from . import verify as pair_verify

    log_path = ctx.logs / f"verify-{build_id}-{int(time.time())}.log"
    try:
        if config.read_bytes() != pair_verify.boot_kernel_config(boot):
            raise PipelineError("kernel.config is not the configuration of the kernel in boot.img")
        checks = pair_verify.verify_pair(ctx, boot, root, device_dir, config, log_path)
    except (PipelineError, OSError, ValueError) as error:
        print(f"FAIL: {error}")
        return 1
    for line in checks:
        print(f"PASS: {line}")
    print(f"PASS: build {build_id} files match SHA256SUMS and pair verification")
    print("NOTE: verification is not hardware testing; no phone was touched")
    return 0


def list_builds(ctx: Context) -> int:
    if not ctx.artifacts.is_dir():
        print("no builds recorded")
        return 0
    latest = None
    link = ctx.artifacts / "latest-verified"
    if link.is_symlink():
        latest = os.readlink(link)
    rows = []
    for entry in sorted(ctx.artifacts.iterdir()):
        if entry.name.startswith(".") or entry.is_symlink() or not entry.is_dir():
            continue
        manifest = entry / "manifest.json"
        if not manifest.is_file():
            continue
        data = json.loads(manifest.read_text())
        elapsed = data.get("elapsed")
        elapsed_text = f"{elapsed:.0f}s" if isinstance(elapsed, (int, float)) else "-"
        created = data.get("created")
        created_text = time.strftime("%Y-%m-%d %H:%M", time.gmtime(created)) if created else "-"
        marker = "*" if entry.name == latest else " "
        rows.append(
            f"{marker} {entry.name:32} {data.get('kind', '?'):10} {data.get('status', '?'):8} "
            f"{created_text} {elapsed_text:>7}  {entry}"
        )
    print("* = latest-verified (known-good is never changed automatically)")
    for row in rows:
        print(row)
    if not rows:
        print("no builds recorded")
    state = ctx.load_state()
    packages = state.get("packages", {})
    if packages:
        print("\nlast successful package builds:")
        for package in PACKAGES:
            entry = packages.get(package)
            if entry:
                print(f"  {package}: {entry.get('version')} key {entry.get('key', '')[:12]}… apk {entry.get('apk')}")
    return 0


def verify_checksum_command(ctx: Context, snapshot_path: Path) -> int:
    files = read_snapshot_tar(snapshot_path)
    reports = verify_checksums(files, {p: ctx.package_dir(p) for p in PACKAGES})
    for line in reports:
        print(line)
    snapshot_path.unlink(missing_ok=True)
    return 0
