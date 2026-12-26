#!/usr/bin/env python3
"""Check a Denniz recovery image before any device write."""

import argparse
import gzip
import hashlib
from pathlib import Path
import struct
import zlib


MAX_SIZE = 128 * 1024**2


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(path):
    with path.open("rb") as stream:
        image = stream.read(MAX_SIZE + 1)
    require(2048 <= len(image) <= MAX_SIZE, "image exceeds recovery or is truncated")
    require(image[:8] == b"ANDROID!", "missing Android boot magic")
    ks, ka, rs, ra, ss, sa, ta, page, version, os_version = struct.unpack_from("<10I", image, 8)
    require((ka, ra, ss, sa, ta, page, version, os_version) ==
            (0x40080000, 0x51100000, 0, 0, 0x47C80000, 2048, 2, 0x16000164),
            "boot header differs from the tested DN2103 layout")
    overlay_size, overlay_at, header_size, dt_size, dt_address = struct.unpack_from("<IQIIQ", image, 1632)
    require((header_size, dt_address) == (1660, 0x47C80000), "incorrect v2 DT header")
    require(all(size > 0 for size in (ks, rs, overlay_size, dt_size)), "empty boot component")

    def aligned(size):
        return (size + page - 1) // page * page

    require(overlay_at == page + aligned(ks) + aligned(rs), "incorrect recovery DTBO offset")
    dt_at = overlay_at + aligned(overlay_size)
    require(len(image) == dt_at + aligned(dt_size), "truncated or unexpected trailing data")
    require(hashlib.sha256(image[overlay_at:overlay_at + overlay_size]).hexdigest() ==
            "9aba3051073b81f78e80178902c70e12a70e86e93cf37cf01ac90b3350884aa2", "recovery DTBO mismatch")
    require(hashlib.sha256(image[dt_at:dt_at + dt_size]).hexdigest() ==
            "21464d535ed9df5338fba53a97ce9dcd9a190d03bce072bf25333800948cbf35", "LK DT table mismatch")
    cmdline = image[64:576].split(b"\0", 1)[0] + b" " + image[608:1632].split(b"\0", 1)[0]
    require({b"bootopt=64S3,32N2,64N2", b"buildvariant=user"}.issubset(cmdline.split()),
            "missing tested boot arguments")
    kernel = gzip.decompress(image[page:page + ks])
    require(kernel[0x38:0x3C] == b"ARM\x64", "not an AArch64 Linux Image")
    require(b"oneplus,denniz\0mediatek,MT6893\0" in kernel, "Denniz DT compatible not found in kernel")
    print(f"PASS: {path} ({len(image)} bytes), DN2103 Android v2 layout and DT inputs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    try:
        verify(args.image)
    except (OSError, EOFError, ValueError, zlib.error) as error:
        parser.exit(1, f"FAIL: {error}\n")
