# OnePlus Nord 2 5G — local postmarketOS port

Target: unlocked DN2103 (`denniz`) on the tested OxygenOS 11 A.20 bootloader. This is a local headless port, not an upstream submission or an installer proven on hardware. The trial directory remains read-only.

## Packages

- `device/testing/linux-oneplus-denniz`: MT6891-Mainline `b47fa6cd6f7c`, with the exact source changes from the 25-patch trial at `eef0384d9c17` consolidated into `denniz.patch`. Uses the trial's `denniz_defconfig`; package builds will have their own kernel release and matching modules.
- `device/testing/device-oneplus-denniz`: standard initramfs, kernel arguments, and Android v2 image generation. The LK-facing DT table and recovery DTBO are separate from the Denniz DT built into `Image.gz`. The two checksum-pinned donor files are intentionally not tracked. Version 0.2 also autoloads the fastboot handoff module (see [FASTBOOT-HANDOFF.md](docs/FASTBOOT-HANDOFF.md)), sets `lvts_thermal hw_reset_mode=3` by default, and pulls in `systemd-logind`. No debug ramdisk or SSH keys are shipped.
- `device/testing/firmware-oneplus-denniz-private`: **local only.** Wi-Fi/BT firmware plus this handset's Wi-Fi calibration and Bluetooth address, from its own vendor/nvdata backup. The blobs are gitignored and staged only on the build host; never publish the package.

## Experimental mobile image (R6 to R8)

[R6-MOBILE.md](docs/R6-MOBILE.md) describes a separate image with touch, a mobile shell on the Mali-G77 and audio over Bluetooth or USB. It uses only the upper 70% of this handset's damaged panel. It runs on the phone, since upgraded to [R8](docs/R8-MOBILE.md): touch works and loads at boot, and Phosh with software drawing was used by touch for about 3 minutes. Longer sessions and the GPU on R8 are untested, and the phone must not run unattended. It has its own build directory and outputs.

## Build on `build-host.example.invalid`

The local recipes are staged in `~/nord2-work/denniz-port/pmaports` on the build host, a separate checkout based on `9fdaf1a495`. The donor files come from the already-present `~/nord2-work/denniz-console/build/{stock.dtbtable,recovery.dtbo}`. Restage a donor only from those exact files; do not copy private backups or artifacts into the local repo.

Run interactively on the build host so `pmbootstrap` can request `sudo`. The pinned upstream `3.13.1` checkout fixes the multiline package index parser; do not use the server's `3.13.0`. Use the separate config and work directory to avoid replacing the existing handset environment:

```sh
cd ~/nord2-work/denniz-port
pmb() { ./pmbootstrap-3.13.1/pmbootstrap.py -c "$PWD/pmbootstrap.cfg" -w "$PWD/work" -p "$PWD/pmaports" "$@"; }
[ -f pmbootstrap.cfg ] || pmb init
pmb build firmware-oneplus-denniz-private
pmb build linux-oneplus-denniz
pmb build device-oneplus-denniz
```

Select `oneplus-denniz`, `systemd-edge`, and `none` for UI. A build does not touch the phone. For later host-only image generation, use `pmb install` without a device target, then `pmb export`. Run `python3 verify-recovery-image.py /path/to/boot.img` against the generated Android image. The verifier checks image structure and the known DT payloads, not runtime root discovery or recovery.

## Before any write

Verify the generated initramfs includes the storage dependencies and can discover the proposed pmOS root in `userdata`; confirm the restore route and obtain separate approval for writing. The saved `recovery.img` is TWRP, and there is no `userdata` backup. The only candidate targets are `recovery` and `userdata`. If they do not work, stop rather than format `super` or alter bootloader, GPT, or calibration partitions. Automatic kernel flashing is disabled.

First boot is supervised. Headless release requires repeatable cold boot, USB SSH, Wi-Fi with automatic time sync, and verified thermal and charging behavior. The trial defconfig lacks active CPU frequency control and does not load LVTS by default: do not leave this build running unattended.
