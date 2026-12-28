#!/usr/bin/env python3
"""Nord 2 build pipeline command line entry point (local and `_remote` modes)."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))

from nordbuild import apkbuild, config as config_mod, snapshot as snapshot_mod  # noqa: E402
from nordbuild import remote_ops  # noqa: E402
from nordbuild.remote_ops import PipelineError, atomic_write  # noqa: E402

HELP = """\
Nord 2 build pipeline

First setup:
  make bootstrap      Provision pipeline checkout/config/work dir on the build host
  make doctor         Read-only local + host checks; see docs/BUILD-PIPELINE.md for each failure
  make check          Validate local recipes and SHA-512 entries; no network

Planning and building:
  make plan [DIRTY=1] Preview snapshot, files to send and rebuild decisions
  make checksums      Update eligible changed local checksum entries (reviewable diff)
  make device         Build the device APK (reusing valid dependencies)
  make firmware       Build the private firmware APK (stages host-only inputs)
  make linux          Build the release kernel APK only
  make image          Build needed packages, generate + verify a matched image pair
  make full           Clean committed build of packages, image pair and verification

Development targets (separate from release packages):
  make kernel         Build the development kernel and matching modules
  make dtb            Rebuild the embedded Denniz board DT and Image.gz
  make module BASE=<id>  Build denniz_fastboot_handoff.ko against matching BASE
  make bench          Time cold/warm development kernel builds

History and verification:
  make builds         List build IDs, kind, status, elapsed time and host paths
  make verify BUILD=<id>  Recompute hashes and re-run read-only pair verification

Variables:
  DIRTY=1   Include reviewed tracked edits and staged files (never untracked files)
  BASE=<id> Build ID used as the kernel base for `make module`
  BUILD=<id> Build ID used by `make verify`
"""


class LocalError(Exception):
    pass


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _shell_path(path_text: str) -> str:
    if path_text == "~":
        return '"$HOME"'
    if path_text.startswith("~/"):
        return '"$HOME"/' + shlex.quote(path_text[2:])
    return shlex.quote(path_text)


def _ssh_prefix(cfg, tty: bool = False) -> list[str]:
    target = f"{cfg.ssh_user}@{cfg.ssh_host}" if cfg.ssh_user else cfg.ssh_host
    command = ["ssh", "-p", cfg.ssh_port]
    if tty:
        command += ["-tt"]
    else:
        command += ["-o", "BatchMode=yes"]
    command += ["-o", "ConnectTimeout=15", target]
    return command


def _ssh_script(cfg, script: str, stream: bool = True, check: bool = True) -> subprocess.CompletedProcess:
    command = _ssh_prefix(cfg) + ["bash -s"]
    if stream:
        result = subprocess.run(command, input=script.encode())
    else:
        result = subprocess.run(command, input=script.encode(), capture_output=True)
    if check and result.returncode != 0:
        detail = ""
        if result.stderr:
            detail = result.stderr.decode(errors="replace").strip().splitlines()[-1]
        raise PipelineError(f"remote command failed (status {result.returncode}): {detail}")
    return result


def _ensure_root(cfg) -> None:
    root = _shell_path(cfg.remote_root)
    _ssh_script(cfg, f"umask 077; mkdir -p {root}/incoming {root}/tools && chmod 700 {root}\n", stream=False)


def _tar_gz_bytes(entries: list[tuple[str, Path]]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for arcname, path in entries:
            archive.add(path, arcname=arcname, recursive=True)
    return buffer.getvalue()


def _sync_tools(cfg) -> None:
    repo = _repo_root()
    entries: list[tuple[str, Path]] = [("tools", repo / "tools"), ("verify-recovery-image.py", repo / "verify-recovery-image.py")]
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for arcname, path in entries:
            if path.is_dir():
                for item in sorted(path.rglob("*")):
                    if "__pycache__" in item.parts or item.suffix == ".pyc":
                        continue
                    archive.add(item, arcname=str(Path(arcname) / item.relative_to(path)), recursive=False)
            else:
                archive.add(path, arcname=arcname)
    root = cfg.remote_root
    command = _ssh_prefix(cfg) + [
        f"umask 077; mkdir -p {_shell_path(root)} && cd {_shell_path(root)} && tar -xzf -"
    ]
    result = subprocess.run(command, input=buffer.getvalue())
    if result.returncode != 0:
        raise PipelineError("failed to sync pipeline tools to build host")


def _write_remote_config(cfg) -> None:
    root = _shell_path(cfg.remote_root)
    payload = (json.dumps(cfg.remote_config(), indent=2, sort_keys=True) + "\n").encode()
    command = _ssh_prefix(cfg) + [
        f"umask 077; mkdir -p {root} && cat > {root}/remote.json.tmp && mv {root}/remote.json.tmp {root}/remote.json"
    ]
    result = subprocess.run(command, input=payload)
    if result.returncode != 0:
        raise PipelineError("failed to write remote pipeline configuration")


def _upload(cfg, name: str, payload: bytes) -> str:
    root = _shell_path(cfg.remote_root)
    remote_path = f"{cfg.remote_root}/incoming/{name}"
    command = _ssh_prefix(cfg) + [
        f"umask 077; mkdir -p {root}/incoming && cat > {_shell_path(remote_path)} && chmod 600 {_shell_path(remote_path)}"
    ]
    result = subprocess.run(command, input=payload)
    if result.returncode != 0:
        raise PipelineError(f"failed to upload {name} to build host")
    return remote_path


def _upload_snapshot(cfg, snap) -> str:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for path, data in sorted(snap.files.items()):
            if not path.startswith("device/testing/"):
                continue
            info = tarfile.TarInfo(path)
            info.size = len(data)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(data))
    name = f"snap-{uuid.uuid4().hex}.tar.gz"
    return _upload(cfg, name, buffer.getvalue())


def _run_remote(cfg, args: list[str], tty: bool = False, stream: bool = True,
                stdin_data: bytes | None = None) -> subprocess.CompletedProcess:
    root = _shell_path(cfg.remote_root)
    remote_command = (
        f"cd {root} && python3 tools/build.py _remote "
        + " ".join(shlex.quote(str(arg)) for arg in args)
        + f" --root {shlex.quote(cfg.remote_root)}"
    )
    command = _ssh_prefix(cfg, tty=tty) + [remote_command]
    if stream:
        result = subprocess.run(command, input=stdin_data)
    else:
        result = subprocess.run(command, input=stdin_data, capture_output=True)
    return result


def _make_build_id(snap, suffix: str = "") -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    short = snap.commit[:7]
    dirty = "-dirty" if snap.dirty else ""
    return f"{stamp}-{short}{dirty}{('-' + suffix) if suffix else ''}"


def _current_snapshot(cfg, dirty: bool):
    try:
        return snapshot_mod.collect(_repo_root(), dirty=dirty)
    except snapshot_mod.SnapshotError as error:
        raise PipelineError(str(error)) from error


# --------------------------------------------------------------------------
# Local commands


def command_check(cfg) -> int:
    repo = _repo_root()
    problems = []
    for package in config_mod.PACKAGES:
        path = repo / "device" / "testing" / package / "APKBUILD"
        if not path.is_file():
            problems.append(f"missing recipe: {path}")
            continue
        try:
            recipe = apkbuild.parse(path)
        except apkbuild.RecipeError as error:
            problems.append(str(error))
            continue
        problems.extend(f"{package}: {item}" for item in apkbuild.validate_structure(recipe))
        tracked = snapshot_mod.tracked_in_package(repo, package)
        checksum_map = recipe.checksum_map()
        for source in recipe.sources:
            if source.url is not None:
                print(f"skip  {package}: {source.name} (pinned upstream, not verifiable offline)")
                continue
            expected = checksum_map.get(source.name)
            if expected is None:
                continue
            full = path.parent / source.name
            if full.is_file():
                digest = hashlib.sha512(full.read_bytes()).hexdigest()
                if digest != expected:
                    problems.append(
                        f"{package}: checksum mismatch for local file {source.name} "
                        f"(run `make checksums` after reviewing the change)"
                    )
                else:
                    print(f"ok    {package}: {source.name}")
            elif source.name in tracked:
                problems.append(f"{package}: tracked source file missing locally: {source.name}")
            else:
                print(f"host  {package}: {source.name} (host-only input, checked by `make doctor`)")
    if problems:
        print("FAIL: local recipe check failed:")
        for problem in problems:
            print(f"  {problem}")
        return 1
    print("PASS: local recipe syntax, source lists and locally available checksums")
    return 0


def command_checksums(cfg) -> int:
    repo = _repo_root()
    for package in config_mod.PACKAGES:
        path = repo / "device" / "testing" / package / "APKBUILD"
        recipe = apkbuild.parse(path)
        tracked = snapshot_mod.tracked_in_package(repo, package)
        checksum_map = recipe.checksum_map()
        updates = {}
        for source in recipe.sources:
            if source.url is not None:
                continue
            full = path.parent / source.name
            if source.name not in tracked or not full.is_file():
                continue
            digest = hashlib.sha512(full.read_bytes()).hexdigest()
            if digest != checksum_map.get(source.name):
                updates[source.name] = digest
        if not updates:
            continue
        new_text = apkbuild.replace_checksums(recipe, updates)
        atomic_write(path, new_text.encode(), path.stat().st_mode & 0o777)
        for name in updates:
            print(f"updated {package}: {name} -> {updates[name][:16]}…")
    print("checksum update complete; review `git diff -- device/testing/`")
    return 0


def _require_bootstrap(cfg, error: Exception) -> int:
    message = str(error)
    print(f"FAIL: {message}")
    if "bootstrap" in message or "not provisioned" in message or "remote.json" in message:
        print("Run `make bootstrap` once to provision the pipeline workspace on the build host.")
    return 1


def command_doctor(cfg) -> int:
    local_failures = 0
    print("local checks:")
    for tool in ("git", "python3", "ssh", "rsync", "tar", "make"):
        path = subprocess.run(["sh", "-c", f"command -v {tool}"], capture_output=True, text=True).stdout.strip()
        status = "OK  " if path else "FAIL"
        local_failures += 0 if path else 1
        print(f"{status}  tool {tool}: {path or 'not found'}")
    known = subprocess.run(["ssh-keygen", "-F", cfg.ssh_host], capture_output=True, text=True)
    if known.returncode == 0 and known.stdout.strip():
        print(f"OK    ssh host key entry present in known_hosts for {cfg.ssh_host}")
    else:
        print(f"WARN  ssh host key for {cfg.ssh_host} not found in default known_hosts; verify through a trusted channel")
    if cfg.path:
        print(f"OK    local config: {cfg.path}")
    else:
        print("OK    local config: defaults (copy pipeline.conf.example to pipeline.conf to override)")
    if local_failures:
        return 1
    snap = _current_snapshot(cfg, dirty=True)
    _ensure_root(cfg)
    _sync_tools(cfg)
    _write_remote_config(cfg)
    try:
        remote_path = _upload_snapshot(cfg, snap)
        result = _run_remote(
            cfg,
            ["doctor", "--snapshot", remote_path, "--commit", snap.commit, "--digest", snap.digest,
             "--dirty", "1" if snap.dirty else "0"],
            stream=True,
        )
        return result.returncode or local_failures
    except PipelineError as error:
        return _require_bootstrap(cfg, error)


def command_bootstrap(cfg) -> int:
    _ensure_root(cfg)
    _sync_tools(cfg)
    _write_remote_config(cfg)
    result = _run_remote(cfg, ["bootstrap"], stream=True)
    return result.returncode


def command_plan(cfg, dirty: bool, force: bool = False) -> int:
    snap = _current_snapshot(cfg, dirty)
    _ensure_root(cfg)
    _sync_tools(cfg)
    try:
        remote_path = _upload_snapshot(cfg, snap)
        result = _run_remote(
            cfg,
            ["plan", "--snapshot", remote_path, "--commit", snap.commit, "--digest", snap.digest,
             "--dirty", "1" if snap.dirty else "0"] + (["--force"] if force else []),
            stream=True,
        )
        return result.returncode
    except PipelineError as error:
        return _require_bootstrap(cfg, error)


def command_build(cfg, only: list[str] | None, dirty: bool) -> int:
    snap = _current_snapshot(cfg, dirty)
    _ensure_root(cfg)
    _sync_tools(cfg)
    remote_path = _upload_snapshot(cfg, snap)
    build_id = _make_build_id(snap)
    args = [
        "build", "--snapshot", remote_path, "--build-id", build_id,
        "--commit", snap.commit, "--digest", snap.digest,
        "--dirty", "1" if snap.dirty else "0",
    ]
    for package in only or []:
        args += ["--only", package]
    tty = sys.stdin.isatty() and sys.stdout.isatty()
    if not tty:
        print("note: no terminal attached; pmbootstrap may need an interactive sudo prompt (run in a terminal)")
    result = _run_remote(cfg, args, tty=tty, stream=True)
    return result.returncode


def command_image(cfg, kind: str, dirty: bool) -> int:
    if kind == "full" and dirty:
        print("FAIL: `make full` requires a clean committed snapshot (remove DIRTY=1 or commit changes)")
        return 1
    snap = _current_snapshot(cfg, dirty)
    _ensure_root(cfg)
    _sync_tools(cfg)
    remote_path = _upload_snapshot(cfg, snap)
    build_id = _make_build_id(snap)
    args = [
        "image", "--kind", kind, "--snapshot", remote_path, "--build-id", build_id,
        "--commit", snap.commit, "--digest", snap.digest,
        "--dirty", "1" if snap.dirty else "0",
    ]
    tty = sys.stdin.isatty() and sys.stdout.isatty()
    if not tty:
        print("note: no terminal attached; pmbootstrap install/build may need an interactive sudo prompt")
    result = _run_remote(cfg, args, tty=tty, stream=True)
    return result.returncode


def command_dev(cfg, mode: str, dirty: bool) -> int:
    snap = _current_snapshot(cfg, dirty)
    _ensure_root(cfg)
    _sync_tools(cfg)
    remote_path = _upload_snapshot(cfg, snap)
    build_id = _make_build_id(snap, suffix=mode)
    result = _run_remote(
        cfg,
        [mode, "--snapshot", remote_path, "--build-id", build_id,
         "--commit", snap.commit, "--digest", snap.digest,
         "--dirty", "1" if snap.dirty else "0"],
        stream=True,
    )
    return result.returncode


def command_module(cfg, base: str | None, dirty: bool) -> int:
    if not base:
        print("FAIL: `make module` requires BASE=<build id>; list IDs with `make builds`")
        return 1
    snap = _current_snapshot(cfg, dirty)
    _ensure_root(cfg)
    _sync_tools(cfg)
    remote_path = _upload_snapshot(cfg, snap)
    build_id = _make_build_id(snap, suffix="module")
    result = _run_remote(
        cfg,
        ["module", "--base", base, "--snapshot", remote_path, "--build-id", build_id,
         "--commit", snap.commit, "--digest", snap.digest,
         "--dirty", "1" if snap.dirty else "0"],
        stream=True,
    )
    return result.returncode


def command_verify(cfg, build: str | None) -> int:
    if not build:
        print("FAIL: `make verify` requires BUILD=<build id>; list IDs with `make builds`")
        return 1
    _sync_tools(cfg)
    result = _run_remote(cfg, ["verify", "--build", build], stream=True)
    return result.returncode


def command_builds(cfg) -> int:
    _sync_tools(cfg)
    result = _run_remote(cfg, ["builds"], stream=True)
    return result.returncode


def command_bench(cfg, dirty: bool) -> int:
    snap = _current_snapshot(cfg, dirty)
    _ensure_root(cfg)
    _sync_tools(cfg)
    remote_path = _upload_snapshot(cfg, snap)
    result = _run_remote(
        cfg,
        ["bench", "--snapshot", remote_path, "--commit", snap.commit, "--digest", snap.digest,
         "--dirty", "1" if snap.dirty else "0"],
        stream=True,
    )
    return result.returncode


# --------------------------------------------------------------------------
# Remote dispatch


def _parse_remote(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="build.py _remote")
    parser.add_argument("op")
    parser.add_argument("--root", default="~/nord2-work/denniz-pipeline")
    parser.add_argument("--snapshot")
    parser.add_argument("--build-id")
    parser.add_argument("--build")
    parser.add_argument("--base")
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--kind", default="image")
    parser.add_argument("--mode", default="kernel")
    parser.add_argument("--commit", default="")
    parser.add_argument("--digest", default="")
    parser.add_argument("--dirty", default="0")
    args = parser.parse_args(argv)
    if hasattr(args, "snapshot") and args.snapshot:
        args.snapshot = str(Path(args.snapshot).expanduser())
    root = Path(args.root).expanduser()
    dirty = args.dirty in ("1", "true", "yes")

    if args.op == "bootstrap":
        # Context requires remote.json, which the local bootstrapper uploaded first.
        ctx = remote_ops.Context(root)
        with remote_ops.exclusive_lock(ctx.root):
            return remote_ops.bootstrap(ctx)

    try:
        ctx = remote_ops.Context(root)
        readonly_ops = {"doctor", "plan", "verify", "builds", "checksums"}
        lock_readonly = args.op in readonly_ops
        with remote_ops.exclusive_lock(ctx.root, readonly=lock_readonly):
            if args.op == "doctor":
                files = remote_ops.read_snapshot_tar(Path(args.snapshot))
                try:
                    return remote_ops.doctor(ctx, files)
                finally:
                    Path(args.snapshot).unlink(missing_ok=True)
            if args.op == "plan":
                return remote_ops.plan(
                    ctx, Path(args.snapshot), args.commit, dirty, args.digest, force=False
                )
            if args.op == "checksums":
                return remote_ops.verify_checksum_command(ctx, Path(args.snapshot))
            if args.op == "build":
                files = remote_ops.read_snapshot_tar(Path(args.snapshot))
                Path(args.snapshot).unlink(missing_ok=True)
                try:
                    remote_ops.build_packages(
                        ctx, files, args.build_id, only=args.only or None
                    )
                    print(f"package build {args.build_id} complete")
                    return 0
                except remote_ops.PipelineError as error:
                    print(f"FAILED: {error}")
                    print(f"logs: {ctx.logs / args.build_id}")
                    return 1
            if args.op == "image":
                files = remote_ops.read_snapshot_tar(Path(args.snapshot))
                Path(args.snapshot).unlink(missing_ok=True)
                return remote_ops.make_image(
                    ctx, files, args.build_id, args.commit, dirty, args.digest, kind=args.kind
                )
            if args.op == "kernel":
                from nordbuild import kernel_dev

                files = remote_ops.read_snapshot_tar(Path(args.snapshot))
                Path(args.snapshot).unlink(missing_ok=True)
                return kernel_dev.build_dev(
                    ctx, files, args.build_id, "kernel", args.commit, dirty, args.digest
                )
            if args.op == "dtb":
                from nordbuild import kernel_dev

                files = remote_ops.read_snapshot_tar(Path(args.snapshot))
                Path(args.snapshot).unlink(missing_ok=True)
                return kernel_dev.build_dev(
                    ctx, files, args.build_id, "dtb", args.commit, dirty, args.digest
                )
            if args.op == "module":
                from nordbuild import kernel_dev

                files = remote_ops.read_snapshot_tar(Path(args.snapshot))
                Path(args.snapshot).unlink(missing_ok=True)
                return kernel_dev.build_module(
                    ctx, files, args.build_id, args.base or "", args.commit, dirty, args.digest
                )
            if args.op == "bench":
                from nordbuild import kernel_dev

                files = remote_ops.read_snapshot_tar(Path(args.snapshot))
                Path(args.snapshot).unlink(missing_ok=True)
                return kernel_dev.bench(ctx, files, args.build_id, args.commit, dirty, args.digest)
            if args.op == "verify":
                return remote_ops.verify_build(ctx, args.build)
            if args.op == "builds":
                return remote_ops.list_builds(ctx)
        raise PipelineError(f"unknown remote operation: {args.op}")
    except remote_ops.LockBusy as error:
        print(f"FAILED: {error}")
        return 3
    except remote_ops.PipelineError as error:
        print(f"FAILED: {error}")
        return 1


# --------------------------------------------------------------------------
# Local entry point


def main(argv: list[str]) -> int:
    if argv and argv[0] == "_remote":
        try:
            return _parse_remote(argv[1:])
        except remote_ops.PipelineError as error:
            print(f"FAILED: {error}")
            return 1

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("command", nargs="?")
    parser.add_argument("--dirty", action="store_true")
    parser.add_argument("--base")
    parser.add_argument("--build")
    parser.add_argument("--kind")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--help", "-h", action="store_true")
    args = parser.parse_args(argv)
    command = args.command

    if command in (None, "help") or args.help:
        print(HELP)
        return 0

    cfg = config_mod.load(_repo_root())
    try:
        if command == "check":
            return command_check(cfg)
        if command == "checksums":
            return command_checksums(cfg)
        if command == "doctor":
            return command_doctor(cfg)
        if command == "bootstrap":
            return command_bootstrap(cfg)
        if command == "plan":
            return command_plan(cfg, args.dirty, force=args.force)
        if command in ("device", "linux", "firmware"):
            mapping = {
                "device": "device-oneplus-denniz",
                "linux": "linux-oneplus-denniz",
                "firmware": "firmware-oneplus-denniz-private",
            }
            return command_build(cfg, [mapping[command]], args.dirty)
        if command == "packages":
            return command_build(cfg, None, args.dirty)
        if command in ("image", "full"):
            return command_image(cfg, command, args.dirty)
        if command in ("kernel", "dtb"):
            return command_dev(cfg, command, args.dirty)
        if command == "module":
            return command_module(cfg, args.base, args.dirty)
        if command == "verify":
            return command_verify(cfg, args.build)
        if command == "builds":
            return command_builds(cfg)
        if command == "bench":
            return command_bench(cfg, args.dirty)
        print(f"unknown command: {command}\n")
        print(HELP)
        return 2
    except (PipelineError, snapshot_mod.SnapshotError, apkbuild.RecipeError) as error:
        print(f"FAILED: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
