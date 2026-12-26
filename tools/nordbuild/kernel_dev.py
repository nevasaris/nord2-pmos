"""Development kernel tree, DT and module targets (phase 4).

Runs on the build host without sudo using a user-namespace bwrap sandbox with
the cross toolchain from the cached pmbootstrap buildroot. Never installs or
loads modules and never writes release packages or the pinned donor files.
"""

from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time

from .remote_ops import (
    PipelineError,
    _artifact_manifest,
    _recipe_from_snapshot,
    atomic_json,
    atomic_write,
    finalize_artifact,
    sha256_bytes,
    sha256_file,
)

ARCH = "arm64"
TOOLCHAIN_CC = "aarch64-alpine-linux-musl-gcc"
REQUIRED_DT_COMPATIBLES = (b"oneplus,denniz", b"mediatek,MT6893")
PATCH_LINE = re.compile(r"^patching file (.+)$", re.MULTILINE)


def _paths(ctx) -> dict[str, Path]:
    base = ctx.kernel_dev
    return {
        "base": base,
        "pristine": base / "pristine",
        "tree": base / "tree",
        "out": base / "out",
        "toolchain": base / "toolchain",
        "state": base / "state.json",
        "patchcache": base / "patchcheck.json",
        "patches": base / "patches",
        "handoff": base / "handoff",
    }


def linux_inputs_info(files: dict[str, bytes]) -> dict:
    recipe = _recipe_from_snapshot(files, "linux-oneplus-denniz")
    prefix = "device/testing/linux-oneplus-denniz/"
    tarball = None
    for source in recipe.sources:
        if source.url is not None and source.name.endswith(".tar.gz"):
            tarball = source.name
            break
    if tarball is None:
        raise PipelineError("linux recipe has no pinned tarball source")
    commit = recipe.variables.get("_commit")
    if not commit:
        match = re.match(r"linux-denniz-([0-9a-f]+)\.tar\.gz$", tarball)
        if not match:
            raise PipelineError(f"cannot determine kernel commit from {tarball}")
        commit = match.group(1)
    flavor = recipe.variables.get("_flavor")
    if not flavor:
        raise PipelineError("linux recipe missing _flavor")
    patches = []
    digest = hashlib_sha()
    digest.update(f"commit:{commit}\n".encode())
    for source in recipe.sources:
        if not source.name.endswith(".patch"):
            continue
        key = prefix + source.name
        if key not in files:
            raise PipelineError(f"linux patch missing from snapshot: {source.name}")
        data = files[key]
        patches.append(source.name)
        digest.update(source.name.encode() + b"\0" + sha256_bytes(data).encode() + b"\n")
    if not patches:
        raise PipelineError("linux recipe has no patches")
    handoff_c = files.get(prefix + "denniz_fastboot_handoff.c")
    handoff_kbuild = files.get(prefix + "denniz-handoff.Kbuild")
    if handoff_c is None or handoff_kbuild is None:
        raise PipelineError("snapshot lacks handoff module sources")
    return {
        "tarball": tarball,
        "commit": commit,
        "patches": patches,
        "patches_digest": digest.hexdigest(),
        "localversion": "-" + flavor,
        "handoff_c": handoff_c,
        "handoff_kbuild": handoff_kbuild,
    }


def hashlib_sha():
    import hashlib

    return hashlib.sha256()


def _bwrap_base(ctx, mod: Path | None = None) -> list[str]:
    paths = _paths(ctx)
    toolchain = paths["toolchain"]
    tree = paths["tree"]
    out = paths["out"]
    if not (toolchain / "usr/bin" / TOOLCHAIN_CC).exists():
        raise PipelineError(
            f"dev toolchain missing at {toolchain}; run `make bootstrap` on the host "
            "or copy ~/nord2-work/denniz-port/handoff-build/root"
        )
    command = [
        "bwrap", "--bind", str(toolchain), "/", "--dev", "/dev", "--proc", "/proc",
        "--tmpfs", "/tmp",
        "--bind", str(tree), "/tree", "--bind", str(out), "/out",
        "--chdir", "/tree",
        "--setenv", "PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "--setenv", "HOME", "/tmp",
    ]
    if mod is not None:
        command += ["--bind", str(mod), "/mod"]
    return command + ["--"]


def _run(ctx, args: list[str], mod: Path | None = None, log_path: Path | None = None, capture: bool = True):
    command = _bwrap_base(ctx, mod) + args
    if capture:
        result = subprocess.run(command, capture_output=True, text=True)
        output = (result.stdout + result.stderr)
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(log_path, output.encode(), 0o600)
        return result.returncode, output
    log_handle = None
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_handle = log_path.open("wb")
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert process.stdout is not None
        chunks = []
        for line in process.stdout:
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()
            chunks.append(line)
            if log_handle:
                log_handle.write(line)
        rc = process.wait()
    finally:
        if log_handle:
            log_handle.close()
    return rc, b"".join(chunks).decode("utf-8", "replace")


def compiler_version(ctx) -> str | None:
    paths = _paths(ctx)
    if not (paths["toolchain"] / "usr/bin" / TOOLCHAIN_CC).exists():
        return None
    command = [
        "bwrap", "--bind", str(paths["toolchain"]), "/", "--dev", "/dev", "--proc", "/proc",
        "--tmpfs", "/tmp", "--chdir", "/", "--",
        "/usr/bin/" + TOOLCHAIN_CC, "--version",
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise PipelineError(f"cannot run dev cross compiler: {result.stderr.strip()}")
    return (result.stdout or result.stderr).strip().splitlines()[0]


def _ensure_pristine(ctx, tarball: str) -> Path:
    paths = _paths(ctx)
    pristine = paths["pristine"]
    marker = pristine / ".nord-pristine"
    if marker.is_file() and marker.read_text().strip() == tarball and (pristine / "Makefile").is_file():
        return pristine
    candidates = [
        ctx.work / "cache_distfiles" / tarball,
        ctx.manual_root / "work" / "cache_distfiles" / tarball,
        ctx.root / "cache" / tarball,
    ]
    source = next((path for path in candidates if path.is_file()), None)
    if source is None:
        raise PipelineError(f"pinned kernel tarball not found in caches: {tarball}")
    paths["base"].mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = paths["base"] / f".pristine.tmp{os.getpid()}"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    result = subprocess.run(
        ["tar", "-xzf", str(source), "-C", str(tmp), "--strip-components=1"],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        shutil.rmtree(tmp, ignore_errors=True)
        raise PipelineError(f"cannot extract kernel tarball: {result.stderr.strip()}")
    if not (tmp / "Makefile").is_file():
        shutil.rmtree(tmp, ignore_errors=True)
        raise PipelineError("extracted kernel tarball has no Makefile")
    (tmp / ".nord-pristine").write_text(tarball + "\n")
    if pristine.exists():
        shutil.rmtree(pristine)
    os.replace(tmp, pristine)
    print(f"extracted pristine kernel source at {pristine}")
    return pristine


def validate_patches(ctx, files: dict[str, bytes]) -> str:
    info = linux_inputs_info(files)
    pristine = _ensure_pristine(ctx, info["tarball"])
    paths = _paths(ctx)
    cache = {}
    if paths["patchcache"].is_file():
        cache = json.loads(paths["patchcache"].read_text())
    key = info["patches_digest"]
    if key in cache:
        entry = cache[key]
        if entry.get("ok"):
            return f"{len(info['patches'])} patches apply to pinned kernel {info['commit'][:12]}"
        raise PipelineError("linux patches do not apply:\n" + entry.get("output", "(no output)"))
    work = paths["base"] / f".patchcheck{os.getpid()}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    tree = work / "tree"
    copy = subprocess.run(["cp", "-a", "--reflink=auto", str(pristine), str(tree)],
                          capture_output=True, text=True)
    if copy.returncode != 0:
        shutil.rmtree(work, ignore_errors=True)
        raise PipelineError(f"cannot copy kernel tree for patch check: {copy.stderr.strip()}")
    outputs = []
    ok = True
    failure = ""
    try:
        paths["patches"].mkdir(parents=True, exist_ok=True, mode=0o700)
        for name in info["patches"]:
            patch_file = paths["patches"] / name
            atomic_write(patch_file, files[f"device/testing/linux-oneplus-denniz/{name}"], 0o600)
            result = subprocess.run(
                ["patch", "-p1", "-N", "-i", str(patch_file)],
                cwd=tree, capture_output=True, text=True,
            )
            outputs.append(f"$ patch -p1 -N -i {name}\n{result.stdout}{result.stderr}")
            if result.returncode != 0:
                ok = False
                failure = f"patch {name} failed:\n{result.stdout}{result.stderr}".strip()
                break
    finally:
        shutil.rmtree(work, ignore_errors=True)
    output = "\n".join(outputs).strip()
    cache[key] = {"ok": ok, "output": output if ok else failure}
    atomic_json(paths["patchcache"], cache)
    if not ok:
        raise PipelineError("linux patches do not apply:\n" + failure)
    return f"{len(info['patches'])} patches apply to pinned kernel {info['commit'][:12]}"


def _apply_patches(ctx, files: dict[str, bytes], info: dict) -> set[str]:
    paths = _paths(ctx)
    touched: set[str] = set()
    paths["patches"].mkdir(parents=True, exist_ok=True, mode=0o700)
    for name in info["patches"]:
        patch_file = paths["patches"] / name
        atomic_write(patch_file, files[f"device/testing/linux-oneplus-denniz/{name}"], 0o600)
        result = subprocess.run(
            ["patch", "-p1", "-N", "-i", str(patch_file)],
            cwd=paths["tree"], capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise PipelineError(
                f"patch {name} failed while preparing dev tree:\n{result.stdout}{result.stderr}".strip()
            )
        touched.update(match.strip() for match in PATCH_LINE.findall(result.stdout))
    return {path for path in touched if (paths["tree"] / path).is_file()}


def ensure_dev_tree(ctx, files: dict[str, bytes]):
    paths = _paths(ctx)
    info = linux_inputs_info(files)
    validate_patches(ctx, files)
    pristine = _ensure_pristine(ctx, info["tarball"])
    paths["base"].mkdir(parents=True, exist_ok=True, mode=0o700)
    if not paths["tree"].exists():
        print("creating development kernel tree from pristine source")
        result = subprocess.run(
            ["rsync", "-a", str(pristine) + "/", str(paths["tree"]) + "/"],
            capture_output=True, text=True,
        )
    else:
        result = subprocess.run(
            ["rsync", "-a", "--checksum", "--delete", str(pristine) + "/", str(paths["tree"]) + "/"],
            capture_output=True, text=True,
        )
    if result.returncode != 0:
        raise PipelineError(f"cannot synchronize dev kernel tree: {result.stderr.strip()}")

    previous_state = {}
    if paths["state"].is_file():
        previous_state = json.loads(paths["state"].read_text())
    previous_touched = previous_state.get("touched", {})

    touched = _apply_patches(ctx, files, info)
    now_ns = time.time_ns()
    new_touched = {}
    for rel in sorted(set(touched) | set(previous_touched)):
        path = paths["tree"] / rel
        if not path.is_file():
            continue
        digest = sha256_file(path)
        old = previous_touched.get(rel)
        if old and old.get("sha256") == digest:
            mtime_ns = int(old.get("mtime_ns", 0))
            if mtime_ns > 0:
                os.utime(path, ns=(mtime_ns, mtime_ns))
        elif old is not None:
            os.utime(path, ns=(now_ns, now_ns))
        new_touched[rel] = {"sha256": digest, "mtime_ns": path.stat().st_mtime_ns}

    paths["out"].mkdir(parents=True, exist_ok=True, mode=0o700)
    jobs = int(ctx.cfg.get("jobs") or 0) or (os.cpu_count() or 4)
    make_base = [
        "/usr/bin/make", f"ARCH={ARCH}", "CROSS_COMPILE=aarch64-alpine-linux-musl-",
        f"CC={TOOLCHAIN_CC}",
        f"LOCALVERSION={info['localversion']}", "O=/out",
    ]
    if not (paths["out"] / ".config").is_file():
        print("configuring development kernel (denniz_defconfig)")
        rc, output = _run(ctx, make_base + ["denniz_defconfig"])
        if rc != 0:
            raise PipelineError("denniz_defconfig failed:\n" + output.strip())
    rc, output = _run(ctx, make_base + ["olddefconfig"])
    if rc != 0:
        raise PipelineError("kernel olddefconfig failed:\n" + output.strip())

    defconfig = paths["tree"] / "arch/arm64/configs/denniz_defconfig"
    if not defconfig.is_file():
        raise PipelineError("patched kernel tree lacks arch/arm64/configs/denniz_defconfig")
    meta = {
        "tarball": info["tarball"],
        "commit": info["commit"],
        "patches_digest": info["patches_digest"],
        "localversion": info["localversion"],
        "defconfig_sha256": sha256_file(defconfig),
        "compiler_version": compiler_version(ctx),
        "config_sha256": sha256_file(paths["out"] / ".config"),
    }
    state = {"inputs": meta, "touched": new_touched, "patches": info["patches"]}
    atomic_json(paths["state"], state)
    return info, meta


def _kernel_release(ctx, prefix: str = "") -> str:
    paths = _paths(ctx)
    candidates = [
        paths["out"] / "include/config/kernel.release",
        paths["out"] / "include/generated/utsrelease.h",
    ]
    for candidate in candidates:
        if candidate.is_file():
            text = candidate.read_text()
            if candidate.name == "utsrelease.h":
                match = re.search(r'"([^"]+)"', text)
                if match:
                    return match.group(1)
            elif text.strip():
                return text.strip()
    raise PipelineError(f"kernel release unavailable {prefix}; build the kernel first")


def _read_vermagic(path: Path) -> str | None:
    data = path.read_bytes()
    match = re.search(rb"vermagic=([^\x00\n]+)", data)
    return match.group(1).decode("utf-8", "replace") if match else None


def _config_values(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if line.startswith("CONFIG_") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value.strip().strip('"')
        elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
            values[line.split()[1]] = "n"
    return values


def vermagic_from_config(config_path: Path, release: str) -> str:
    values = _config_values(config_path)
    if values.get("CONFIG_RANDSTRUCT_FULL") == "y" or values.get("CONFIG_RANDSTRUCT_PERFORMANCE") == "y":
        raise PipelineError("randstruct vermagic cannot be computed without the build seed")
    parts = [release, " "]
    if values.get("CONFIG_SMP") == "y":
        parts.append("SMP ")
    if values.get("CONFIG_PREEMPT_RT") == "y":
        parts.append("preempt_rt ")
    elif values.get("CONFIG_PREEMPT_BUILD") == "y" or values.get("CONFIG_PREEMPT") == "y":
        parts.append("preempt ")
    if values.get("CONFIG_MODULE_UNLOAD") == "y":
        parts.append("mod_unload ")
    if values.get("CONFIG_MODVERSIONS") == "y":
        parts.append("modversions ")
    parts.append("aarch64")
    return "".join(parts)


def _vermagic_from_out(ctx) -> str | None:
    paths = _paths(ctx)
    out = paths["out"]
    config = out / ".config"
    if not config.is_file():
        return None
    try:
        release = _kernel_release(ctx)
    except PipelineError:
        return None
    return vermagic_from_config(config, release)


def _make_targets(ctx, base: str, info: dict, targets: list[str], log_path: Path) -> None:
    paths = _paths(ctx)
    jobs = int(ctx.cfg.get("jobs") or 0) or (os.cpu_count() or 4)
    args = [
        "/usr/bin/make", f"ARCH={ARCH}", "CROSS_COMPILE=aarch64-alpine-linux-musl-",
        f"CC={TOOLCHAIN_CC}",
        f"LOCALVERSION={info['localversion']}", "O=/out", f"-j{jobs}", *targets,
    ]
    print("running: " + " ".join(targets))
    rc, output = _run(ctx, args, log_path=log_path, capture=False)
    if rc != 0:
        tail = "\n".join(output.splitlines()[-20:])
        raise PipelineError(f"kernel build failed (status {rc}):\n{tail}\nsee {log_path}")
    assert paths["out"].is_dir()


def _board_dtb(ctx) -> Path | None:
    paths = _paths(ctx)
    dts_dir = paths["out"] / "arch/arm64/boot/dts"
    if not dts_dir.is_dir():
        return None
    matches = []
    for dtb in sorted(dts_dir.rglob("*.dtb")):
        data = dtb.read_bytes()
        if all(token in data for token in REQUIRED_DT_COMPATIBLES):
            matches.append(dtb)
    if not matches:
        return None
    matches.sort(key=lambda path: path.stat().st_size, reverse=True)
    return matches[0]


def _dtb_embedded(ctx, dtb: Path) -> bool:
    paths = _paths(ctx)
    image_gz = paths["out"] / "arch/arm64/boot/Image.gz"
    if not image_gz.is_file():
        return False
    image = gzip.decompress(image_gz.read_bytes())
    return dtb.read_bytes() in image


def _modules_tar(ctx, log_dir: Path) -> tuple[Path, int]:
    paths = _paths(ctx)
    out = paths["out"]
    modules = sorted(path for path in out.rglob("*.ko") if path.is_file())
    target = log_dir / "modules.tar.gz"
    with tarfile.open(target, "w:gz") as archive:
        for module in modules:
            archive.add(module, arcname=str(module.relative_to(out)))
    target.chmod(0o600)
    return target, len(modules)


def build_dev(ctx, files: dict[str, bytes], build_id: str, mode: str, commit: str, dirty: bool, snapshot_digest: str) -> int:
    started = time.time()
    log_dir = ctx.logs / build_id
    log_dir.mkdir(parents=True, exist_ok=True)
    log_dir.chmod(0o700)
    info, meta = ensure_dev_tree(ctx, files)
    targets = ["Image.gz"] if mode == "dtb" else ["Image.gz", "modules"]
    log_path = log_dir / f"dev-{mode}.log"
    verification: list[str] = []
    manifest = {
        "created": started,
        "commit": commit,
        "dirty": dirty,
        "snapshot_digest": snapshot_digest,
        "notes": [],
    }
    files_to_archive: list[tuple[Path, str]] = []
    try:
        build_started = time.time()
        _make_targets(ctx, "dev", info, targets, log_path)
        manifest["timings"] = {"build": time.time() - build_started}

        if mode == "dtb":
            dtb = _board_dtb(ctx)
            if dtb is None:
                raise PipelineError("no DTB with Denniz compatible found in build output")
            if not _dtb_embedded(ctx, dtb):
                print("embedded DT check failed; falling back to clean kernel build")
                manifest["notes"].append("clean rebuild fallback after embed check failure")
                fallback_started = time.time()
                shutil.rmtree(_paths(ctx)["out"])
                ensure_dev_tree(ctx, files)
                _make_targets(ctx, "dev", info, ["Image.gz", "modules"], log_path)
                manifest["timings"]["fallback_full_build"] = time.time() - fallback_started
                dtb = _board_dtb(ctx)
                if dtb is None or not _dtb_embedded(ctx, dtb):
                    raise PipelineError("DTB with Denniz compatible is not embedded in Image.gz after full rebuild")
                manifest["fallback"] = True
            verification.append(
                f"board DT embedded in Image.gz: {dtb.name} sha256 {sha256_file(dtb)[:16]}…"
            )
            manifest["board_dtb"] = dtb.name
            files_to_archive.append((dtb, dtb.name))
        else:
            verification.append("developer kernel and matching modules built")

        release = _kernel_release(ctx)
        config_path = _paths(ctx)["out"] / ".config"
        vermagic = vermagic_from_config(config_path, release)
        built_modules = sorted(_paths(ctx)["out"].rglob("*.ko"))
        observed = None
        for candidate in built_modules[:50]:
            observed = _read_vermagic(candidate)
            if observed:
                break
        if observed and observed != vermagic:
            raise PipelineError(
                f"built module vermagic {observed!r} does not match computed {vermagic!r}"
            )
        kernel_state = dict(meta)
        kernel_state.update({
            "release": release,
            "config_sha256": sha256_file(config_path),
            "vermagic": vermagic,
        })
        manifest["kernel_state"] = kernel_state
        manifest["kernel_release"] = release
        manifest["elapsed"] = time.time() - started

        image_gz = _paths(ctx)["out"] / "arch/arm64/boot/Image.gz"
        files_to_archive += [
            (image_gz, "Image.gz"),
            (config_path, "kernel.config"),
        ]
        release_file = log_dir / "kernel.release"
        atomic_write(release_file, (release + "\n").encode(), 0o600)
        files_to_archive.append((release_file, "kernel.release"))
        symvers = _paths(ctx)["out"] / "Module.symvers"
        if symvers.is_file():
            files_to_archive.append((symvers, "Module.symvers"))
        if mode == "kernel":
            modules_tar, count = _modules_tar(ctx, log_dir)
            files_to_archive.append((modules_tar, "modules.tar.gz"))
            verification.append(f"{count} kernel modules built for {release}")
        for log_file in sorted(log_dir.glob("*.log")):
            files_to_archive.append((log_file, f"logs/{log_file.name}"))

        kind = "dev-dtb" if mode == "dtb" else "dev-kernel"
        final = finalize_artifact(ctx, build_id, kind, manifest, files_to_archive, verification, success=True)
        print(f"development {mode} artifact {build_id} archived at {final}")
        print(f"kernel release: {release}; vermagic: {vermagic}")
        print("development output only; release packages and donor files unchanged")
        return 0
    except (PipelineError, OSError, ValueError) as error:
        manifest["elapsed"] = time.time() - started
        manifest["error"] = str(error)
        log_files = [(path, f"logs/{path.name}") for path in sorted(log_dir.glob("*.log"))]
        try:
            final = finalize_artifact(ctx, build_id, "dev-" + mode, manifest, log_files, verification, success=False)
            print(f"FAILED: {error}\nfailed dev build kept at {final}")
        except Exception as archive_error:  # noqa: BLE001
            print(f"FAILED: {error}\n(also failed to archive: {archive_error})")
        return 1


def bench(ctx, files: dict[str, bytes], build_id: str, commit: str, dirty: bool, snapshot_digest: str) -> int:
    """Measure cold and warm development kernel build times (no artifact)."""
    started = time.time()
    log_dir = ctx.logs / build_id
    log_dir.mkdir(parents=True, exist_ok=True)
    log_dir.chmod(0o700)
    info, _meta = ensure_dev_tree(ctx, files)
    timings = {}
    try:
        out = _paths(ctx)["out"]
        if out.exists():
            shutil.rmtree(out)
        ensure_dev_tree(ctx, files)
        timings["cold_kernel"] = _timed_make(ctx, info, ["Image.gz", "modules"], log_dir / "cold.log")
        timings["warm_kernel"] = _timed_make(ctx, info, ["Image.gz", "modules"], log_dir / "warm.log")
        timings["dtb_noop"] = _timed_make(ctx, info, ["Image.gz"], log_dir / "dtb.log")
        payload = {
            "build_id": build_id,
            "commit": commit,
            "dirty": dirty,
            "snapshot_digest": snapshot_digest,
            "created": started,
            "elapsed": time.time() - started,
            "timings": timings,
            "jobs": int(ctx.cfg.get("jobs") or 0) or (os.cpu_count() or 4),
            "ccache": bool(shutil.which("ccache")),
            "notes": [
                "development tree timings only; release package builds need interactive sudo and are timed in their manifests",
            ],
        }
        target = ctx.kernel_dev / "benchmarks" / f"{build_id}.json"
        atomic_json(target, payload)
        print("benchmark timings (seconds):")
        for name, value in timings.items():
            print(f"  {name:14} {value:8.1f}")
        print(f"saved to {target}")
        return 0
    except (PipelineError, OSError, ValueError) as error:
        print(f"FAILED: {error}")
        return 1


def _timed_make(ctx, info: dict, targets: list[str], log_path: Path) -> float:
    started = time.time()
    _make_targets(ctx, "bench", info, targets, log_path)
    return round(time.time() - started, 2)


def build_module(ctx, files: dict[str, bytes], build_id: str, base_id: str, commit: str, dirty: bool, snapshot_digest: str) -> int:
    started = time.time()
    log_dir = ctx.logs / build_id
    log_dir.mkdir(parents=True, exist_ok=True)
    log_dir.chmod(0o700)
    verification: list[str] = []
    manifest = {
        "created": started,
        "commit": commit,
        "dirty": dirty,
        "snapshot_digest": snapshot_digest,
        "base_build": base_id,
    }
    try:
        base = _artifact_manifest(ctx, base_id)
        if base.get("status") != "success":
            raise PipelineError(f"base build {base_id} is not successful (status {base.get('status')})")
        base_state = base.get("kernel_state")
        if not base_state:
            raise PipelineError(f"base build {base_id} lacks kernel compatibility metadata; rebuild it")
        info, meta = ensure_dev_tree(ctx, files)
        paths = _paths(ctx)
        symvers = paths["out"] / "Module.symvers"
        if not symvers.is_file():
            vmlinux_symvers = paths["out"] / "vmlinux.symvers"
            if vmlinux_symvers.is_file():
                shutil.copyfile(vmlinux_symvers, symvers)
                manifest["notes"] = [
                    "Module.symvers seeded from vmlinux.symvers (built-in exports only); "
                    "modpost refuses missing in-tree module symbols"
                ]
            else:
                raise PipelineError(
                    "prepared kernel is not built yet; run `make kernel` (or `make dtb`) "
                    "for this source state before building a module"
                )
        current_release = _kernel_release(ctx)
        current_vermagic = _vermagic_from_out(ctx)
        if current_vermagic is None:
            raise PipelineError("prepared kernel config missing; run `make kernel` or `make dtb` first")
        current = dict(meta)
        current.update({
            "release": current_release,
            "config_sha256": sha256_file(paths["out"] / ".config"),
            "vermagic": current_vermagic,
        })
        mismatches = []
        for key in ("release", "patches_digest", "defconfig_sha256", "compiler_version",
                    "config_sha256", "localversion"):
            expected = base_state.get(key)
            if expected is None:
                mismatches.append(f"{key}: base build has no recorded value; rebuild the base")
            elif expected != current.get(key):
                mismatches.append(f"{key}: base={expected!r} prepared={current.get(key)!r}")
        if mismatches:
            raise PipelineError(
                "prepared kernel state does not match base build " + base_id + ":\n  "
                + "\n  ".join(mismatches)
                + "\nRun `make kernel` with the matching source state or choose another BASE."
            )
        expected_vermagic = base_state.get("vermagic") or current_vermagic
        if not expected_vermagic:
            raise PipelineError("cannot determine vermagic for base build; run `make kernel` first")

        paths["handoff"].mkdir(parents=True, exist_ok=True, mode=0o700)
        for stale in paths["handoff"].glob("*"):
            if stale.is_file():
                stale.unlink()
        atomic_write(paths["handoff"] / "denniz_fastboot_handoff.c", info["handoff_c"], 0o644)
        atomic_write(paths["handoff"] / "Kbuild", info["handoff_kbuild"], 0o644)

        jobs = int(ctx.cfg.get("jobs") or 0) or (os.cpu_count() or 4)
        log_path = log_dir / "module.log"
        args = [
            "/usr/bin/make", f"ARCH={ARCH}", "CROSS_COMPILE=aarch64-alpine-linux-musl-",
            f"CC={TOOLCHAIN_CC}",
            f"LOCALVERSION={info['localversion']}", "O=/out", f"-j{jobs}",
            "M=/mod", "modules",
        ]
        print("building out-of-tree handoff module")
        rc, output = _run(ctx, args, mod=paths["handoff"], log_path=log_path, capture=False)
        if rc != 0:
            tail = "\n".join(output.splitlines()[-20:])
            raise PipelineError(f"module build failed (status {rc}):\n{tail}\nsee {log_path}")
        ko = paths["handoff"] / "denniz_fastboot_handoff.ko"
        if not ko.is_file():
            raise PipelineError("module build produced no denniz_fastboot_handoff.ko")
        vermagic = _read_vermagic(ko)
        if vermagic != expected_vermagic:
            raise PipelineError(
                f"module vermagic mismatch: expected {expected_vermagic!r}, got {vermagic!r}"
            )
        if current_release not in (vermagic or ""):
            raise PipelineError(f"module vermagic {vermagic!r} does not contain release {current_release}")

        nm = "/usr/bin/aarch64-alpine-linux-musl-nm"
        rc, nm_output = _run(ctx, [nm, "-u", "/mod/denniz_fastboot_handoff.ko"], mod=paths["handoff"])
        if rc != 0:
            raise PipelineError(f"nm failed on built module: {nm_output.strip()}")
        undefined = set()
        for line in nm_output.splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[0] == "U":
                undefined.add(fields[1])
        exported = set()
        for line in (paths["out"] / "Module.symvers").read_text().splitlines():
            fields = line.split("\t")
            if len(fields) >= 2:
                exported.add(fields[1])
        missing = sorted(symbol for symbol in undefined if symbol not in exported)
        if missing:
            raise PipelineError(
                "module needs symbols not exported by base kernel: " + ", ".join(missing)
            )
        verification.append(f"vermagic matches base: {vermagic}")
        verification.append(f"all {len(undefined)} undefined symbols exported by kernel")
        verification.append("module was not installed and not loaded")
        manifest["kernel_state"] = current
        manifest["kernel_release"] = current_release
        manifest["module"] = {
            "name": "denniz_fastboot_handoff.ko",
            "sha256": sha256_file(ko),
            "undefined_symbols": sorted(undefined),
            "vermagic": vermagic,
        }
        manifest["elapsed"] = time.time() - started
        files_to_archive = [(ko, ko.name)]
        for log_file in sorted(log_dir.glob("*.log")):
            files_to_archive.append((log_file, f"logs/{log_file.name}"))
        final = finalize_artifact(ctx, build_id, "module", manifest, files_to_archive, verification, success=True)
        print(f"module artifact {build_id} archived at {final}")
        print(f"denniz_fastboot_handoff.ko sha256 {manifest['module']['sha256']} (not installed, not loaded)")
        return 0
    except (PipelineError, OSError, ValueError) as error:
        manifest["elapsed"] = time.time() - started
        manifest["error"] = str(error)
        log_files = [(path, f"logs/{path.name}") for path in sorted(log_dir.glob("*.log"))]
        try:
            final = finalize_artifact(ctx, build_id, "module", manifest, log_files, verification, success=False)
            print(f"FAILED: {error}\nfailed module build kept at {final}")
        except Exception as archive_error:  # noqa: BLE001
            print(f"FAILED: {error}\n(also failed to archive: {archive_error})")
        return 1
