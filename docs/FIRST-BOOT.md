# First persistent boot on the OnePlus Nord 2 5G

> **Destructive, one-device test.** Run this yourself from the computer that has the USB cable attached, not from the build server. This runbook is for the unlocked **DN2103 on OxygenOS 11 A.20**, using the image pair built on December 25, 2026. **Flashing `userdata` erases Android user data and internal storage.** There is no `userdata` backup. The accepted fallback is TWRP, not a verified stock Android restore.

This test writes to **`userdata` and `recovery` only**. Do not write to `boot`, `super`, `dtbo`, `vbmeta`, GPT, or calibration partitions. Do not run any generic erase, wipe, or relock step. Stop on any error or mismatch.

## 1. Copy and verify the images

From the local port checkout, run:

```sh
verifier="$PWD/verify-recovery-image.py"
stage=$(mktemp -d "$HOME/denniz-first-boot.example")
scp 'build-host.example.invalid:nord2-work/denniz-port/work/chroot_rootfs_oneplus-denniz/boot/boot.img' "$stage/boot.img"
scp 'build-host.example.invalid:nord2-work/denniz-port/work/chroot_native/home/pmos/rootfs/oneplus-denniz.img' "$stage/oneplus-denniz.img"
cd "$stage"
```

Then verify the exact pair and the accepted fallback:

```sh
sha256sum --check <<'EOF'
f4631c0038af7b4a3c08c25df8d32cf347a03eccc50c34279f821d58fa31760c  boot.img
9693d894a5fbad6b6f7d2e81cf9f9bd86605dada08b9d25355a2ee1762f5804a  oneplus-denniz.img
d3fad26d2c30f2e9081a44ce5e74e2a4218d2577bb5d9a6519bebb503ec63839  ~/Projects/oneplusnord2-5g/backup-from-twrp/recovery.img
EOF
python3 "$verifier" boot.img
```

Require three `OK` results and `PASS` from the verifier. These checksums are for the existing images only. If either image was rebuilt, **stop**: verify the new boot image and root UUIDs as a matched pair rather than reusing these hashes.

## 2. Confirm the target

The phone was left in bootloader fastboot. Connect only this phone. If it is back in Android, enter bootloader fastboot again before querying it.

```sh
fastboot devices
fastboot getvar is-userspace
fastboot getvar product
fastboot getvar partition-size:recovery
fastboot getvar partition-size:userdata
fastboot getvar max-download-size
```

Expect one device, `is-userspace: no`, `product: oplus6893`, `recovery` size `0x8000000` (128 MiB), `userdata` size `0x1ac7ff8000` (107.12 GiB), and max download `0x8000000` (128 MiB). LK can print the partition sizes without the `0x` prefix. `product` alone does not distinguish every MT6893 handset; use the **same phone** previously confirmed in Android as DN2103 A.20. Do not proceed if more than one device appears.

## 3. Flash and boot

Run **one command at a time**. The first is the point of no return for Android user data:

```sh
fastboot -S 120M flash userdata oneplus-denniz.img
```

`-S 120M` asks the host fastboot client to send sparse chunks smaller than the bootloader's 128 MiB download limit. The `pmOS_boot` and `pmOS_root` subpartitions are inside the image written to `userdata`; the handset's own GPT is not a target. Wait for every chunk to report `OKAY` and for the command to finish successfully. If a chunk fails, stop; do not retry on `super` or use `--force`.

Only after `userdata` succeeds:

```sh
fastboot flash recovery boot.img
```

When that reports success, boot the **recovery** target, not normal Android:

```sh
fastboot reboot recovery
```

If the client does not accept that reboot target, use the handset's boot menu to select **Recovery**. Do not flash another partition to work around a reboot problem.

## 4. Check the first boot

- Supervise the boot. Do not start a heavy workload or leave the phone charging unattended; thermal and charging behavior are not validated.
- Look for the Linux console. The bottom of this particular panel is damaged, so missing display output there is not conclusive. Check whether a new USB network interface appears on the host. SSH was enabled during image generation; use the username and password selected when running `pmbootstrap install`. Do not assume the private RAM trial's SSH keys or ACM shell are present.
- Once logged in, run `uname -r`, `findmnt -no SOURCE,FSTYPE /`, and `lsblk -o NAME,TYPE,FSTYPE,LABEL,MOUNTPOINTS`. Expect `7.3.3-oneplus-denniz`, an ext4 root, and a mounted root traceable to `pmOS_root` inside `userdata`. If the root source is unclear, record the output before retrying. Do not count a boot logo or a working USB link as a successful persistent boot.
- On failure, record console text and the last successful fastboot command. Do not keep retrying or alter other partitions. If the device becomes unusually hot, disconnect USB power and shut it down.

## TWRP fallback

If recovery does not boot and you can return to **bootloader fastboot**, recheck the device and the TWRP checksum from step 1. Then restore **only** the backed-up recovery image:

```sh
fastboot flash recovery ~/Projects/oneplusnord2-5g/backup-from-twrp/recovery.img
fastboot reboot recovery
```

That image is the previously installed TWRP. Restoring it does **not** restore Android user data or undo the `userdata` write. Do not allow TWRP to format or modify storage just to see whether it boots.
