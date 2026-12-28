#!/usr/bin/env python3
"""Read-only check of the R6 mobile contents of a boot.img / oneplus-denniz.img pair.

Run after verify-pair.py has matched the images. Any check that cannot be completed fails.
"""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("verify_pair", HERE / "verify-pair.py")
pair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pair)
require = pair.require

USABLE = 1680


def device_tree(kernel: bytes) -> bytes:
    """The one Denniz board tree inside the kernel image."""
    trees, at = [], -1
    while (at := kernel.find(b"\xd0\x0d\xfe\xed", at + 1)) >= 0:
        size, = struct.unpack_from(">I", kernel, at + 4)
        blob = kernel[at:at + size]
        if 40 < size < 1 << 20 and b"oneplus,denniz\0" in blob:
            trees.append(blob)
    require(len(trees) == 1, f"expected one Denniz device tree in the kernel, found {len(trees)}")
    return trees[0]


def tree_nodes(blob: bytes) -> dict[str, dict[str, bytes]]:
    pos, strings = struct.unpack_from(">2I", blob, 8)
    path, nodes = [], {}
    while True:
        token, = struct.unpack_from(">I", blob, pos)
        pos += 4
        if token == 1:
            end = blob.index(0, pos)
            path.append(blob[pos:end].decode())
            nodes["/".join(path) or "/"] = {}
            pos = (end + 4) & ~3
        elif token == 2:
            path.pop()
        elif token == 3:
            length, name = struct.unpack_from(">2I", blob, pos)
            pos += 8
            key = blob[strings + name:blob.index(0, strings + name)].decode()
            nodes["/".join(path) or "/"][key] = blob[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == 9:
            return nodes
        else:
            require(token == 4, "malformed device tree")


def verify(boot: Path, root: Path) -> list[str]:
    notes = []
    info = pair.parse_boot_image(boot)
    nodes = tree_nodes(device_tree(info["kernel"]))
    u32 = lambda node, key: struct.unpack(">I", nodes[node][key])[0]  # noqa: E731
    screen, touch = "/chosen/framebuffer@78810000", "/i2c0@11015000/touchscreen@38"
    supply = "/i2c5@11F00000/subpmic@34/regulator/ldo2"
    for node in (screen, touch, supply):
        require(node in nodes, f"device tree lacks {node}")
    require(u32(screen, "height") == 2400 and u32(screen, "denniz,usable-height") == USABLE, "wrong usable display rows")
    require(u32(screen, "denniz,refresh-hz") == 30, "wrong refresh rate")
    require(nodes[touch]["compatible"] == b"focaltech,ft3518\0" and u32(touch, "denniz,usable-height") == USABLE,
            "wrong touch node")
    require(u32(supply, "regulator-min-microvolt") == u32(supply, "regulator-max-microvolt") == 3000000,
            "touch supply is not fixed at 3.0 V")
    require("operating-points-v2" not in nodes["/mali@13000000"], "the GPU has frequency scaling")
    notes.append(f"kernel device tree: display and touch use rows 0-{USABLE - 1}, 30 Hz, touch supply 3.0 V, "
                 "no GPU frequency table")

    cpio = pair.parse_cpio(pair.decompress_ramdisk(info["ramdisk"]))
    require(not any("edt-ft5x06" in name or "edt_ft5x06" in name for name in cpio), "touch driver in the initramfs")

    uuid = re.search(r"pmos_root_uuid=([0-9a-fA-F-]+)", info["cmdline"]).group(1).lower()
    parts = [p for p in pair.parse_gpt(root, 4096) if pair.partition_filesystem(root, p)[0] == uuid]
    require(len(parts) == 1, "root partition not found")
    with tempfile.TemporaryDirectory() as tmp:
        fs = Path(tmp) / "root.img"
        pair.extract_partition(root, parts[0], fs)
        check = subprocess.run(["e2fsck", "-fn", str(fs)], capture_output=True, text=True)
        require(check.returncode == 0, "root filesystem is not clean: " + check.stdout[-300:])
        notes.append("root filesystem: e2fsck clean")

        def read(path: str) -> str:
            text = pair._debugfs_read(fs, f"cat {path}")
            require(bool(text), f"image lacks {path}")
            return text

        def stat(path: str) -> str:
            text = pair._debugfs_read(fs, f"stat {path}") or ""
            require("Inode:" in text, f"image lacks {path}")
            return text

        packages = {}
        for record in read("/usr/lib/apk/db/installed").split("\n\n"):
            fields = dict(line.split(":", 1) for line in record.splitlines() if ":" in line)
            if "P" in fields:
                packages[fields["P"]] = fields["V"]
        for name in ("linux-oneplus-denniz", "device-oneplus-denniz", "firmware-oneplus-denniz-private",
                     "oneplus-denniz-mobile", "mesa", "mesa-dri-gallium", "mesa-gbm", "mesa-egl", "mesa-gles",
                     "phosh", "phoc", "stevia", "gnome-console", "firefox-esr", "portfolio", "networkmanager",
                     "bluez", "gnome-control-center", "pipewire", "wireplumber", "pipewire-spa-bluez",
                     "pipewire-pulse", "alsa-utils", "mpv", "amberol", "i2c-tools", "evtest", "openssh-server-pam"):
            require(name in packages, f"package {name} is not installed")
        require(packages["mesa"].startswith("9999"), f"stock Mesa {packages['mesa']} in the image")
        stock = [n for n in packages if n.startswith("mesa-") and packages[n] != packages["mesa"]]
        require(not stock, "other Mesa builds in the image: " + ", ".join(stock))
        for name in ("tinydm", "greetd", "swayidle", "postmarketos-usb-moded"):
            require(name not in packages, f"unwanted package {name}")
        notes.append("packages: " + ", ".join(f"{n} {packages[n]}" for n in (
            "linux-oneplus-denniz", "device-oneplus-denniz", "oneplus-denniz-mobile", "mesa", "phosh", "phoc",
            "pipewire", "wireplumber")) + f" ({len(packages)} in total)")

        library = next((n for n in pair._debugfs_list(fs, "/usr/lib") if re.fullmatch(r"libgallium-.*\.so", n)), None)
        require(library is not None, "image lacks libgallium")
        out = Path(tmp) / "libgallium.so"
        pair._debugfs_read(fs, f"dump /usr/lib/{library} {out}")
        data = out.read_bytes()
        require(b"G77\0" in data and b"panfrost\0" in data and b"kmsro" in data, "Mesa lacks the Mali-G77, Panfrost or kmsro")
        notes.append(f"{library}: Panfrost, kmsro and the Mali-G77 model are built in")

        modprobe = read("/usr/lib/modprobe.d/device-oneplus-denniz.conf")
        for line in ("options lvts_thermal hw_reset_mode=3", "blacklist edt_ft5x06", "install edt_ft5x06 /bin/false"):
            require(line in modprobe.splitlines(), f"modprobe configuration lacks: {line}")
        release = pair.kernel_release(info["kernel"])
        out = Path(tmp) / "edt-ft5x06.ko"
        pair._debugfs_read(fs, f"dump /usr/lib/modules/{release}/kernel/drivers/input/touchscreen/edt-ft5x06.ko {out}")
        data = out.read_bytes()
        require(b"oneplus,denniz\0" in data and b"parm=ft3518_chunk:" in data and
                f"vermagic={release} ".encode() in data, "touch driver without the FT3518 reader for this board")
        require("*/11015000.i2c0/*" in read("/usr/bin/denniz-touch"), "denniz-touch looks for the wrong I2C bus")
        notes.append("touch driver: FT3518 packet reader, single-register reads on this board")
        config = read("/etc/denniz/mobile.conf")
        for line in ("RENDERER=gpu", f"USABLE_HEIGHT={USABLE}"):
            require(line in config.splitlines(), f"mobile.conf lacks: {line}")
        for name in ("denniz-ui", "denniz-touch", "denniz-gpu", "denniz-usb", "denniz-gles-test"):
            require("Mode:  0755" in stat(f"/usr/bin/{name}"), f"{name} is not executable")
        for name in ("sleep", "suspend", "hibernate", "hybrid-sleep", "suspend-then-hibernate"):
            require('"/dev/null"' in stat(f"/etc/systemd/system/{name}.target"), f"{name}.target is not masked")
        wants = pair._debugfs_list(fs, "/etc/systemd/system/multi-user.target.wants")
        require("sshd.service" in wants and "NetworkManager.service" in wants, "sshd or NetworkManager is not enabled")
        require("denniz-ui.service" not in wants, "the shell must not start by itself on the first boot")
        state = pair._debugfs_list(fs, "/var/lib/denniz")
        require(not state, "the image claims finished hardware tests: " + ", ".join(state))
        notes.append("first boot: SSH and NetworkManager on; touch blocked, shell off, suspend masked, LVTS mode 3")

        user = pair._debugfs_list(fs, "/home")
        user = [name for name in user if name not in (".", "..")]
        require(len(user) == 1, "expected one user")
        require("Mode:  0700" in stat(f"/home/{user[0]}/.ssh") and
                read(f"/home/{user[0]}/.ssh/authorized_keys").startswith("ssh-"), "no SSH key for the rescue login")
        entries = {line.split(":")[0]: line.split(":")[1] for line in read("/etc/shadow").splitlines() if line}
        require(entries[user[0]].startswith("$") and entries["root"].startswith("!"), "login state is wrong")
        require("PasswordAuthentication no" in read("/etc/ssh/sshd_config.d/10-device-oneplus-denniz.conf"),
                "SSH password login is on")
        require("Mode:  0600" in stat("/usr/lib/firmware/mediatek/mt6893/WIFI"), "Wi-Fi calibration mode is wrong")
        require(not [n for n in pair._debugfs_list(fs, "/etc/ssh") if n.startswith("ssh_host_")], "SSH host keys in the image")
        notes.append("rescue: SSH key login, root locked, private Wi-Fi calibration present and root-only")
    return notes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boot", type=Path)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        notes = verify(args.boot, args.root)
    except (OSError, ValueError, KeyError, StopIteration, pair.VerificationError) as error:
        print(f"FAIL: {error}")
        return 1
    for note in notes:
        print(f"PASS: {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
