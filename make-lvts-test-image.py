#!/usr/bin/env python3
"""Repack the first persistent-boot image with sensor-confirmed LVTS reset."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile


BASELINE = "f4631c0038af7b4a3c08c25df8d32cf347a03eccc50c34279f821d58fa31760c"
OPTION = "lvts_thermal.hw_reset_mode=3"


def make_image(source, destination):
    original = source.read_bytes()
    if hashlib.sha256(original).hexdigest() != BASELINE:
        raise ValueError("input is not the verified first-boot image")
    if destination.exists():
        raise ValueError("output already exists; choose a fresh path")

    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        options = subprocess.check_output([
            "unpack_bootimg", "--boot_img", str(source), "--out", tmp,
            "--format", "mkbootimg", "--null",
        ]).decode().rstrip("\0").split("\0")
        index = options.index("--cmdline") + 1
        current = options[index]
        if any(arg.startswith("lvts_thermal.hw_reset_mode=") for arg in current.split()):
            raise ValueError("baseline already specifies a thermal reset mode")
        options[index] = f"{current} {OPTION}"

        image = Path(tmp) / "candidate.img"
        subprocess.run(["mkbootimg", *options, "-o", str(image)], check=True)
        checked = image.read_bytes()
        # Android v2 stores the split command line at 64..575 and 608..1631.
        for start, stop in ((0, 64), (576, 608), (1632, None)):
            if original[start:stop] != checked[start:stop]:
                raise ValueError("repack changed bytes outside the command line")
        command_line = checked[64:576].split(b"\0", 1)[0] + checked[608:1632].split(b"\0", 1)[0]
        if command_line != options[index].encode():
            raise ValueError("repacked command line does not match the requested change")

        verifier = Path(__file__).with_name("verify-recovery-image.py")
        subprocess.run([sys.executable, str(verifier), str(image)], check=True)
        destination.hardlink_to(image)
        print(f"{hashlib.sha256(checked).hexdigest()}  {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        make_image(args.baseline.resolve(), args.output.absolute())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"FAIL: {error}\n")
