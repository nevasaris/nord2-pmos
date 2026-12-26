#!/usr/bin/env python3
"""Read-only verifier for a matched Denniz boot.img / oneplus-denniz.img pair.

Fails closed: any check that cannot be completed is reported as a failure.
Does not modify the images and does not touch a phone.
"""

from __future__ import annotations

import argparse
import gzip
import lzma
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

MAX_IMAGE = 128 * 1024**2


class VerificationError(Exception):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def _zstd_decompress(data: bytes) -> bytes:
    try:
        from compression import zstd  # Python 3.14+
    except ImportError as error:
        raise VerificationError("zstd ramdisk unsupported: no zstd module") from error
    return zstd.decompress(data)


def decompress_ramdisk(data: bytes) -> bytes:
    if data[:2] == b"\x1f\x8b":
        return gzip.decompress(data)
    if data[:6] == b"\xfd7zXZ\x00":
        return lzma.decompress(data)
    if data[:4] == b"\x28\xb5\x2f\xfd":
        return _zstd_decompress(data)
    if data[:4] == b"\x04\x22\x4d\x18":
        raise VerificationError("lz4 ramdisk compression is not supported by this verifier")
    # Uncompressed newc cpio
    if data[:6] in (b"070701", b"070702"):
        return data
    raise VerificationError("unknown ramdisk compression format")


def parse_cpio(data: bytes) -> list[str]:
    names: list[str] = []
    pos = 0
    while pos + 110 <= len(data):
        header = data[pos:pos + 110]
        if header[:6] not in (b"070701", b"070702"):
            raise VerificationError(f"invalid cpio header at offset {pos}")
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        file_size = fields[6]
        name_size = fields[11]
        name_start = pos + 110
        name = data[name_start:name_start + name_size - 1].decode("utf-8", "replace")
        names.append(name)
        if name == "TRAILER!!!":
            break
        pos = (name_start + name_size + 3) & ~3
        pos = (pos + file_size + 3) & ~3
    require(bool(names), "empty initramfs cpio archive")
    return names


def parse_boot_image(path: Path) -> dict:
    with path.open("rb") as stream:
        image = stream.read(MAX_IMAGE + 1)
    require(2048 <= len(image) <= MAX_IMAGE, "boot image truncated or exceeds recovery partition")
    require(image[:8] == b"ANDROID!", "missing Android boot magic")
    ks, ka, rs, ra, ss, sa, ta, page, version, os_version = struct.unpack_from("<10I", image, 8)
    def aligned(size: int) -> int:
        return (size + page - 1) // page * page
    kernel_gz = image[page:page + ks]
    ramdisk = image[page + aligned(ks):page + aligned(ks) + rs]
    require(rs > 0 and ks > 0, "empty kernel or ramdisk")
    kernel = gzip.decompress(kernel_gz)
    cmdline = (
        image[64:576].split(b"\0", 1)[0] + b" " + image[608:1632].split(b"\0", 1)[0]
    ).decode("utf-8", "replace")
    return {"image": image, "kernel": kernel, "ramdisk": ramdisk, "cmdline": cmdline}


def kernel_release(kernel: bytes) -> str:
    match = re.search(rb"Linux version ([^\s]+)", kernel)
    require(match is not None, "no Linux version banner in kernel image")
    return match.group(1).decode()


def parse_gpt(image_path: Path, sector_size: int) -> list[dict]:
    with image_path.open("rb") as stream:
        stream.seek(sector_size)
        header = stream.read(512)
        require(header[:8] == b"EFI PART", "root image has no GPT header at sector 1")
        header_size = struct.unpack_from("<I", header, 12)[0]
        require(92 <= header_size <= 512, "unexpected GPT header size")
        entries_lba, entry_count, entry_size = struct.unpack_from("<QII", header, 72)
        require(0 < entry_count <= 4096 and 128 <= entry_size <= 4096, "implausible GPT entry table")
        stream.seek(entries_lba * sector_size)
        table = stream.read(entry_count * entry_size)
    partitions = []
    for index in range(entry_count):
        entry = table[index * entry_size:(index + 1) * entry_size]
        if len(entry) < 128 or not any(entry[:16]):
            continue
        first_lba, last_lba = struct.unpack_from("<QQ", entry, 32)
        if last_lba < first_lba:
            continue
        raw_name = entry[56:128].decode("utf-16le", "replace").split("\0", 1)[0]
        partitions.append({
            "name": raw_name,
            "offset": first_lba * sector_size,
            "size": (last_lba - first_lba + 1) * sector_size,
        })
    require(bool(partitions), "GPT contains no partitions")
    return partitions


def partition_filesystem(image_path: Path, partition: dict) -> tuple[str, str]:
    blkid = shutil.which("blkid")
    require(blkid is not None, f"cannot identify filesystem UUID of {partition['name']} (no blkid)")
    result = subprocess.run(
        [blkid, "-p", "-O", str(partition["offset"]), "-S", str(partition["size"]),
         "-o", "export", str(image_path)],
        capture_output=True, text=True,
    )
    values = dict(
        line.split("=", 1) for line in result.stdout.splitlines() if "=" in line
    )
    if result.returncode != 0 or not values.get("UUID"):
        raise VerificationError(f"cannot identify filesystem UUID at offset {partition['offset']}")
    return values["UUID"].lower(), values.get("LABEL", "")


def _debugfs_read(partition_file: Path, command: str) -> str | None:
    debugfs = shutil.which("debugfs")
    require(debugfs is not None, "debugfs (e2fsprogs) is required for root filesystem checks")
    result = subprocess.run(
        [debugfs, "-R", command, str(partition_file)],
        capture_output=True, text=True,
    )
    if result.returncode != 0 or "File not found" in result.stderr:
        return None
    return result.stdout


def root_os_id(root_file: Path) -> str:
    release = _debugfs_read(root_file, "cat /etc/os-release")
    if not release:
        # debugfs cat does not follow the standard os-release symlink.
        stat = _debugfs_read(root_file, "stat /etc/os-release") or ""
        require('Fast link dest: "../usr/lib/os-release"' in stat, "cannot resolve /etc/os-release")
        release = _debugfs_read(root_file, "cat /usr/lib/os-release")
    ids = re.findall(r"^ID=(.*)$", release or "", re.MULTILINE)
    require(len(ids) == 1, "missing or ambiguous OS ID in os-release")
    match = re.fullmatch(r'''(["']?)(postmarketos|nura)\1''', ids[0])
    require(match is not None, "root filesystem is not postmarketOS/Nura")
    return match.group(2)


def _debugfs_list(partition_file: Path, path: str) -> list[str]:
    debugfs = shutil.which("debugfs")
    require(debugfs is not None, "debugfs (e2fsprogs) is required for root filesystem checks")
    result = subprocess.run(
        [debugfs, "-R", f"ls -p {path}", str(partition_file)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        return []
    names = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line.startswith("/"):
            continue
        fields = line.split("/")
        # /inode/mode/uid/gid/name/size/
        if len(fields) >= 7 and fields[5] not in ("", ".", ".."):
            names.append(fields[5])
    return names


def extract_partition(image_path: Path, partition: dict, destination: Path) -> None:
    with image_path.open("rb") as source, destination.open("wb") as target:
        source.seek(partition["offset"])
        remaining = partition["size"]
        while remaining > 0:
            chunk = source.read(min(8 * 1024 * 1024, remaining))
            if not chunk:
                raise VerificationError("truncated root image while extracting partition")
            target.write(chunk)
            remaining -= len(chunk)


def kernel_config_values(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text().splitlines():
        match = re.match(r"^(CONFIG_[A-Z0-9_]+)=(.*)$", line)
        if match:
            values[match.group(1)] = match.group(2).strip().strip('"')
        elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
            values[line.split()[1]] = "n"
    return values


def verify_pair(
    boot: Path,
    root: Path,
    device_dir: Path,
    kernel_config: Path | None = None,
    sector_size: int = 4096,
) -> list[str]:
    notes: list[str] = []

    recovery_verifier = Path(__file__).resolve().parent.parent / "verify-recovery-image.py"
    require(recovery_verifier.is_file(), "verify-recovery-image.py not found next to tools/")
    result = subprocess.run(
        [sys.executable, str(recovery_verifier), str(boot)],
        capture_output=True, text=True,
    )
    require(result.returncode == 0, "verify-recovery-image.py failed: " + result.stderr.strip())
    notes.append("boot image passed verify-recovery-image.py")

    boot_info = parse_boot_image(boot)
    cmdline = boot_info["cmdline"]
    uuids = dict(
        re.findall(r"pmos_(boot|root)_uuid=([0-9a-fA-F-]+)", cmdline)
    )
    require("boot" in uuids and "root" in uuids, "boot cmdline is missing pmos_boot/root UUIDs")
    boot_uuid = uuids["boot"].lower()
    root_uuid = uuids["root"].lower()

    partitions = parse_gpt(root, sector_size)
    by_uuid = {}
    for partition in partitions:
        value, label = partition_filesystem(root, partition)
        require(value not in by_uuid, f"duplicate filesystem UUID {value}")
        by_uuid[value] = (partition, label)
    require(boot_uuid in by_uuid, "pmos_boot UUID in cmdline not found in root image partitions")
    require(root_uuid in by_uuid, "pmos_root UUID in cmdline not found in root image partitions")
    # pmbootstrap may name both GPT entries 'primary'; roles are filesystem labels.
    _, boot_label = by_uuid[boot_uuid]
    root_part, root_label = by_uuid[root_uuid]
    require(boot_label == "pmOS_boot", "pmos_boot UUID does not identify filesystem label pmOS_boot")
    require(root_label == "pmOS_root", "pmos_root UUID does not identify filesystem label pmOS_root")
    notes.append(f"root image GPT: {len(partitions)} partitions, pmOS_boot and pmOS_root UUIDs match cmdline")

    release = kernel_release(boot_info["kernel"])
    notes.append(f"kernel release: {release}")

    ramdisk_bytes = decompress_ramdisk(boot_info["ramdisk"])
    cpio_names = parse_cpio(ramdisk_bytes)
    module_prefix = (f"lib/modules/{release}/", f"usr/lib/modules/{release}/")
    initramfs_modules = [
        name for name in cpio_names
        if name.startswith(module_prefix) and (name.endswith(".ko") or ".ko." in name)
    ]
    require(bool(initramfs_modules), f"initramfs has no modules for kernel release {release}")

    modules_initfs = device_dir / "modules-initfs"
    require(modules_initfs.is_file(), f"missing {modules_initfs}; cannot check storage dependencies")
    required_modules = [
        line.strip().replace("-", "_")
        for line in modules_initfs.read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    require(bool(required_modules), "modules-initfs lists no modules")
    for module in required_modules:
        pattern = module.replace("_", "[-_]")
        require(
            any(re.search(pattern + r"\.ko", name) for name in initramfs_modules),
            f"initramfs is missing required module {module}",
        )
    notes.append("initramfs modules: " + ", ".join(required_modules))

    with tempfile.TemporaryDirectory() as tmp:
        root_file = Path(tmp) / "root-partition.img"
        extract_partition(root, root_part, root_file)
        os_id = root_os_id(root_file)
        module_dirs = _debugfs_list(root_file, "/usr/lib/modules")
        require(release in module_dirs, f"root filesystem lacks /usr/lib/modules/{release}")
        release_entries = _debugfs_list(root_file, f"/usr/lib/modules/{release}")
        require(bool(release_entries), f"/usr/lib/modules/{release} is empty")
        require(
            any("dm" in name.lower() and ".ko" in name for name in initramfs_modules),
            "no device-mapper module found for the kernel release",
        )
    notes.append(f"root filesystem: {os_id} with matching modules directory")

    if kernel_config is not None:
        values = kernel_config_values(kernel_config)
        for option in (
            "CONFIG_EXT4_FS=y",
            "CONFIG_SCSI_UFSHCD=y",
            "CONFIG_SCSI_UFSHCD_PLATFORM=y",
            "CONFIG_SCSI_UFS_MEDIATEK=y",
        ):
            key, expected = option.split("=", 1)
            require(values.get(key) == expected, f"kernel config lacks {option}")
        notes.append("kernel config: required storage options built in")

    return notes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boot", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("--device-dir", type=Path, required=True)
    parser.add_argument("--kernel-config", type=Path)
    parser.add_argument("--sector-size", type=int, default=4096)
    args = parser.parse_args()
    try:
        notes = verify_pair(
            args.boot, args.root, args.device_dir, args.kernel_config, args.sector_size
        )
    except (OSError, ValueError, VerificationError, EOFError, lzma.LZMAError) as error:
        print(f"FAIL: {error}")
        return 1
    for note in notes:
        print(f"PASS: {note}")
    print("PASS: matched Denniz image pair")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
