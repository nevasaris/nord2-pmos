#!/usr/bin/env python3
"""Turn the rootfs chroot into boot.img and oneplus-denniz.img without loop devices.

Runs as root of the user namespace set up by run.sh, after "pmbootstrap install --no-image".
Layout and contents follow pmbootstrap 3.13.1 install_system_image(): a GPT with 4096-byte
sectors, pmOS_boot (ext2) and pmOS_root (ext4), and mkinitfs run again once fstab has the UUIDs.

Usage: make-image.py PIPELINE_ROOT EXPORT_DIR
"""

from __future__ import annotations

import glob
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

DEVICE = "oneplus-denniz"
SECTOR = 4096
MIB = 1024 * 1024
BOOT_START, BOOT_END = 2048 * SECTOR, 488 * MIB  # as in the r3 image
UID = 10000
ESP = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"
ROOT_ARM64 = "B921B045-1DF0-41C3-AF44-4C6F280D3FAE"


def run(*command: object, **kwargs) -> subprocess.CompletedProcess:
    command = [str(part) for part in command]
    print("+", " ".join(command), flush=True)
    return subprocess.run(command, check=True, **kwargs)


def set_login(rootfs: Path, user: str, hash_file: Path) -> None:
    """Replace the throwaway password with the owner's existing hash. Never print it."""
    if not hash_file.is_file():
        raise SystemExit(f"missing {hash_file}: without it sudo would have no usable password")
    value = hash_file.read_text().strip()
    if not value.startswith("$") or ":" in value:
        raise SystemExit(f"{hash_file} is not a password hash")
    shadow = rootfs / "etc/shadow"
    lines = shadow.read_text().splitlines()
    fields = [line.split(":") for line in lines]
    found = [entry for entry in fields if entry[0] == user]
    if len(found) != 1:
        raise SystemExit(f"no single shadow entry for {user}")
    found[0][1] = value
    root = next(entry for entry in fields if entry[0] == "root")
    if not root[1].startswith("!"):
        raise SystemExit("root is not locked")
    mode = shadow.stat()
    shadow.write_text("\n".join(":".join(entry) for entry in fields) + "\n")
    os.chown(shadow, mode.st_uid, mode.st_gid)
    shadow.chmod(mode.st_mode & 0o7777)


def tree_size(path: Path) -> int:
    return int(run("du", "-xks", path, capture_output=True, text=True).stdout.split()[0]) * 1024


def copy_rootfs(rootfs: Path, target: Path, work: Path, pmb: Path, config: dict[str, str]) -> None:
    run("cp", "-a", f"{rootfs}/.", target)
    for leftover in ("in-pmbootstrap", "tmp/apk_progress_fifo", "usr/bin/qemu-aarch64-static"):
        (target / leftover).unlink(missing_ok=True)
    for directory in (target / "mnt", target / "home", target / "dev"):
        shutil.rmtree(directory)
        directory.mkdir(mode=0o755)

    home = target / "home" / config["user"]
    if (target / "etc/skel").is_dir():
        run("cp", "-a", target / "etc/skel", home)
    else:
        home.mkdir()
    run("chown", "-R", str(UID), home)
    keys = [Path(name).read_text() for name in sorted(glob.glob(config["ssh_key_glob"]))]
    if not keys:
        raise SystemExit("no SSH public key: the rescue login would not work")
    ssh = home / ".ssh"
    ssh.mkdir(mode=0o700, exist_ok=True)
    (ssh / "authorized_keys").write_text("".join(keys))
    run("chown", "-R", f"{UID}:{UID}", ssh)

    for key in [*(pmb / "pmb/data/keys").glob("*.pub"), *(work / "config_apk_keys").glob("*.pub")]:
        shutil.copy(key, target / "etc/apk/keys")
    repositories = target / "etc/apk/repositories"
    repositories.write_text("".join(
        line for line in repositories.read_text().splitlines(True) if "/mnt/pmbootstrap/packages" not in line
    ))
    # The local packages keep working: they are recorded as installed, and nothing newer exists.


def main() -> None:
    root, export = Path(sys.argv[1]), Path(sys.argv[2])
    remote = json.loads((root / "remote.json").read_text())
    work = root / "work"
    rootfs = work / f"chroot_rootfs_{DEVICE}"
    pmb_script = Path(remote["pmbootstrap_script"].replace("~", str(root.parent.parent), 1))
    config = {}
    for line in (root / "pmbootstrap.cfg").read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            config[key.strip()] = value.strip()
    if not (rootfs / "etc/os-release").exists():
        raise SystemExit(f"no rootfs in {rootfs}")

    set_login(rootfs, config["user"], root / "private/login-hash")
    boot_uuid, root_uuid = str(uuid.uuid4()), str(uuid.uuid4())
    (rootfs / "etc/fstab").write_text(
        "# <file system> <mount point> <type> <options> <dump> <pass>\n"
        f"UUID={root_uuid} / ext4 defaults 0 0\n"
        f"UUID={boot_uuid} /boot ext2 nodev,nosuid,noexec 0 0\n"
    )
    pmb = [sys.executable, pmb_script, "--as-root", "-y", "-c", root / "pmbootstrap.cfg", "-w", work,
           "-p", root / "pmaports"]
    run(*pmb, "chroot", "-r", "--", "mkinitfs")
    run(*pmb, "shutdown")

    export.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work, prefix="image-") as name:
        tmp = Path(name)
        staging = tmp / "root"
        staging.mkdir(mode=0o755)
        copy_rootfs(rootfs, staging, work, pmb_script.parent, config)
        boot_files = tmp / "boot"
        run("cp", "-a", staging / "boot", boot_files)
        shutil.rmtree(staging / "boot")
        (staging / "boot").mkdir(mode=0o755)

        boot_size = BOOT_END - BOOT_START
        root_size = (int(tree_size(staging) * 1.20) // MIB + 100) * MIB
        total = BOOT_END + root_size + MIB  # room for the backup GPT
        image = tmp / f"{DEVICE}.img"
        with image.open("wb") as stream:
            stream.truncate(total)
        run("sfdisk", "--quiet", "--sector-size", SECTOR, image, text=True, input=(
            "label: gpt\nunit: sectors\n"
            f"start={BOOT_START // SECTOR}, size={boot_size // SECTOR}, type={ESP}, name=primary\n"
            f"start={BOOT_END // SECTOR}, size={root_size // SECTOR}, type={ROOT_ARM64}, name=primary\n"))
        run("mke2fs", "-q", "-t", "ext2", "-L", "pmOS_boot", "-U", boot_uuid, "-b", SECTOR, "-d", boot_files,
            "-E", f"offset={BOOT_START}", image, boot_size // SECTOR)
        run("mke2fs", "-q", "-t", "ext4", "-L", "pmOS_root", "-U", root_uuid, "-b", SECTOR, "-i", 8192,
            "-d", staging, "-E", f"offset={BOOT_END}", image, root_size // SECTOR)

        shutil.copyfile(boot_files / "boot.img", export / "boot.img")
        shutil.move(image, export / f"{DEVICE}.img")
    for path in export.iterdir():
        path.chmod(0o600)
    print(f"wrote {export}/boot.img and {export}/{DEVICE}.img")


if __name__ == "__main__":
    main()
