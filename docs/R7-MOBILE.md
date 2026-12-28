# R7: R6 with working touch, for the OnePlus Nord 2 5G (DN2103)

**Status: replaced on the phone by [R8](R8-MOBILE.md) on 2026-12-28. Touch is not usable in R7:** the first supervised probe read chip ID `0x00 0x01` instead of `0x54 0x52`. **Do not run `load` or `enable` with this version.** The cause is a touch bus that runs too fast. R8 contains the fix. See [TOUCHSCREEN.md](TOUCHSCREEN.md) section 10.

**R6 is upgraded with two packages; do not reflash.** That keeps all data and does not touch `recovery`. [R6-MOBILE.md](R6-MOBILE.md) still describes everything not mentioned here.

| | |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID` (from uncommitted changes) |
| Image pair | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r7/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` | `LOCAL-ARTIFACT-DIGEST` |
| `oneplus-denniz.img` | `LOCAL-ARTIFACT-DIGEST` |
| Upgrade packages | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r7/upgrade-from-r6` |
| Its `SHA256SUMS` file | `LOCAL-ARTIFACT-DIGEST` |

The image contains private Wi-Fi calibration and a login hash. Do not share it. The upgrade packages contain neither.

## Restarting this phone

**Do not use a plain `reboot`.** Only this way back into Nura has been used and worked. It flashes nothing.

```sh
sudo sh -c 'sync; systemctl reboot --force --reboot-argument=bootloader'    # on the phone
fastboot devices                                                            # on the PC: exactly one device
fastboot reboot recovery
```

If the phone hangs, the watchdog should restart it; otherwise hold the power button. Then choose **Recovery** in the boot menu.

## What changed

| Part | Change |
| --- | --- |
| Kernel package `7.3.3-r7` | The FT3518 driver reads packets as OnePlus does and, **on this board only**, one register at a time. No module option is needed |
| `denniz-touch` (package `0.1-r1`) | Finds the right I2C bus (`11015000.i2c0`). `load` turns touch on for one boot. `load` and `enable` refuse a driver that has not passed `probe`, so R7 needs one new probe |
| `denniz-ui` | Its "touch is off" note now looks at the loaded driver |
| Everything else | Same recipes. Mesa was rebuilt from the same source |

Of 1594 kernel modules only `edt-ft5x06.ko` differs from R6. The thermal driver is the same apart from its build ID. The kernel itself differs in 75 bytes: build host, date and timestamps. **So the R6 kernel in `recovery` runs the R7 modules.**

`ft3518_chunk` still overrides the read size: 0 is the board default, 63 forces bursts. Other boards keep the stock reads.

## What R6 showed on the phone (2026-12-28)

| Test | Result |
| --- | --- |
| Chip ID | `0x54 0x52` on the successful boots; `0x00 0x01` once, cause unknown |
| Burst reads | Rejected again and again (`-74`): bytes arrive twice, sometimes one is missing. Reads of 8 bytes were sometimes wrong too |
| Single-register reads | Stable. Three taps and one drag gave 4 contacts and 4 releases, none out of range, last Y 1654, nothing from the lower part |
| Touch in Phosh, software drawing | Works, confirmed by the user |
| GPU off screen, 20 s | Passed on the Mali-G77 |
| Phosh on the GPU, 60 s | Compositor and two apps ran; no Panfrost faults, no duplicate touches |
| Highest sampled values with the GPU | SoC 38.4 °C, battery 29.3 °C |
| Timed stop of the shell | **Needed SIGKILL after the timeout with both renderers.** Not fixed in R7 |

The touch tests used the module `5922b4e0…b894fc` with `ft3518_chunk=1`. R7 has the same reader with that value built in, but it is a new binary.

## What was checked for R7

| Check | Result |
| --- | --- |
| Offline tests | 93 run, 8 skipped (they need built kernel files). Includes packets recorded on the phone, and a board that is not Denniz |
| `make check`, `make verify` | Pass: matched pair, packages, settings, touch driver, rescue access |
| R7 image in QEMU | Boots; SSH and NetworkManager on, touch blocked, shell off, suspend masked. The shell refuses to start without thermal sensors |
| Upgrade of the R6 image in QEMU | Exactly two packages change; own files, settings and package list stay; boots afterwards |
| Rollback in QEMU | Package list and touch module return to R6, and upgrading again works |

QEMU used a plain Linux 7.3.3, not the phone's kernel. It has no touch chip, Mali GPU or thermal sensors.

## Upgrade from R6 (needs approval to change the phone)

Kept for a phone that still has R6. Someone should be with the phone. Stop limits are unchanged: 60 °C on any SoC zone, 42 °C battery.

1. Copy the directory `upgrade-from-r6` to `/root/nord2-example-22` on the phone. Then, as root:
   ```sh
   cd /root/nord2-example-22 && sha256sum -c SHA256SUMS
   apk info -v | grep denniz       # expect linux 7.3.3-r6 and mobile 0.1-r0
   denniz-ui stop
   ```
2. Simulate, then upgrade. The long list of "no longer available" packages is harmless: only the local directory is used.
   ```sh
   U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-22/upgrade linux-oneplus-denniz oneplus-denniz-mobile"
   $U -s | tail -5                 # exactly two packages
   $U
   ```
   This rewrites `/boot/boot.img` on `userdata`. It never writes `recovery`. If `/etc/denniz/mobile.conf.apk-new` appears, keep your own file.
3. Restart as described above. Touch must still be off: `lsmod | grep edt` prints nothing.
4. Test touch only as described in docs/TOUCHSCREEN.md section 10, not with the installed driver. R7's driver stays inserted and publishes a touch device even when the chip ID is wrong.
5. `denniz-ui start` uses the renderer already set. For the GPU: `denniz-ui renderer gpu`. An earlier passed `denniz-gpu test` still counts.

If touch misbehaves, run `denniz-touch disable` and restart. Do not unload or reload the driver.

## Back to R6

**Only from R7, and only if `/root/nord2-example-22` exists.** It was absent when R8 was installed. From R8, first go back to R7 with `/root/nord2-example-23/rollback`: [R8-MOBILE.md](R8-MOBILE.md), "Back to R7".

```sh
denniz-touch disable; cp /etc/apk/world /root/nord2-example-35
apk add --repositories-file /dev/null -X /root/nord2-example-22/rollback linux-oneplus-denniz=7.3.3-r6 oneplus-denniz-mobile=0.1-r0
cp /root/nord2-example-35 /etc/apk/world    # drop the version pins
```

Then restart as described above.

R6's `denniz-touch` has the wrong bus path and its driver gives false touches, so leave touch off there.

## Flashing instead

Only for a phone without a working R6. **It replaces `userdata`: all data on the phone is lost, and there is no backup of it.** Flash both files of the pair with docs/FIRST-BOOT.md, then follow docs/R6-MOBILE.md section 5. The R6 pair and the r3 pair (`build-host.example.invalid:~/nord2-work/rollback-r3-on-phone`) are unchanged and match their checksums.

## Not proven

What is still open on the phone's present system is in [R8-MOBILE.md](R8-MOBILE.md). For R7:

- Touch with R7 as installed. With the bus divider set by a test module, chip IDs, burst reads and two taps were right in one start (docs/TOUCHSCREEN.md section 10). R8 has the permanent fix and passed in four starts.
- GPU sessions longer than 60 s, and heat under longer load. Do not leave it unattended.
- All audio on the phone. PipeWire and WirePlumber are installed as in R6; the internal speaker and microphone are unsupported.

## Building it again

R7 was built from a copy of the workspace whose `pipeline.conf` has `remote_root = ~/nord2-work/denniz-pipeline-r7`. The workspace's own `pipeline.conf` still points to R6. Set your own directory before building, or R6's `latest-verified` link moves.
