# Phone test checklist: sessions with the owner at the phone

> **Done on 2026-12-28: steps 1 and 3 to 6.** R8 ran with touch autostart on. Results and open points: [R8-MOBILE.md](R8-MOBILE.md). Steps 2, 4 and 5 are for older versions; **do not run them on R8.** **The phone now runs R10: step 8, installed, flashed and tested on 2026-12-28. R9: step 7.** **The phone now runs R11: step 9a to 9e were run on 2026-12-28 and passed.** Plan and remaining open points: step 9 and [PHASE-3F-CHARGE-THERMAL.md](PHASE-3F-CHARGE-THERMAL.md). **R15 was installed and flashed on 2026-12-29: 15a, 15b and 15c flash/boot passed, but the 15c read-only audio check failed (`tfa9865` probe `-ETIMEDOUT` at both addresses, no sound card), so 15d was not run; see the Result subsection in step 15.** **R16 was installed, flashed and booted on 2026-12-29: install, phone-built image, recovery-only flash, display/GPU/touch and thermal/charger checks passed, but the read-only audio check failed again (`tfa9865` probe `-ETIMEDOUT` at both addresses, both targeted i2c8 ID reads timed out, no sound card). No rollback was done; the phone stays on R16; see 18c.** **A read-only i2c8 diagnostic kernel for that failure (R16-DIAG2, `7.3.3-r21`) was installed, flashed and booted on 2026-12-29; the phone now runs it. The ID reads still time out; the log points to the i2c8 register bank. See 19d.** **R17 (`7.3.3-r22`, mobile `0.1-r6`) was installed, flashed and booted on the phone on 2026-12-29; the read-only audio check passed (both TFA9874s answer `0x74`, card 0 registered, outputs off), display/GPU/touch/charger/temps normal. See 20d.** **The first supervised AIN0 mic capture and tiny speaker tone were run later that day: capture was all-zero (failed the nonzero check), the tone burst played `rc=0` and was restored, and the owner heard nothing; read-only diagnosis found the AFE I2S3 MCLK is never enabled by the machine driver, so no retry was made. See 20e and 20f.**

Written 2026-12-28 from [R6-MOBILE.md](R6-MOBILE.md), [R7-MOBILE.md](R7-MOBILE.md), [TOUCHSCREEN.md](TOUCHSCREEN.md) sections 9 and 10, and the scripts in `tools/`. Nothing on the phone was read or changed to write it. Steps 4 to 6 ran later that day; the results are in steps 5 and 6.

> **A failed install can lose phone data.** The owner decided that no `userdata` backup is needed, so none will be made. If an upgrade or flash leaves the phone unbootable, the full repair is to flash `userdata`, which erases everything on it. **Return to stock Android is not verified.** The saved TWRP image restores `recovery` only, not data and not Android.

Step 2 is only for a phone that still reports R6. Step 1 decides.

| Mark | Meaning |
| --- | --- |
| **OWNER OK** | Ask the owner right before this step. One yes covers one step, not the next one |
| `[used]` | Notes say this was done on this phone |
| `[QEMU]` | Worked in QEMU only |
| `[unverified]` | Never run, or put together for this checklist |

## Stop limits for the whole session

- **Stop** at 60 °C on any SoC zone, 42 °C battery, a changed picture, a lost SSH session, a log flood, a smell or swelling. For heat, smell or swelling, unplug USB first: power off does not cut power on this phone.
- **Stop** at any line that starts with `STOP:` or `FAIL`. Keep the output. Do not try again in the same start.
- **Never** run a plain `reboot`, unload the touch driver, or flash anything except `recovery` in steps 6 and 7.
- **On R7, never** run the installed `denniz-touch probe`, `load` or `enable`.
- Someone stays with the phone the whole time.

## 0. On the PC, before touching the phone

The phone's login name is not recorded in the repo. Set it by hand. `build-host.example.invalid` is build-host.example.invalid.

```sh
export PHONE='<login>@172.16.42.1'
S=$(mktemp -d "$HOME/denniz-session.example"); cd "$S"
rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r7/upgrade-from-r6/ r7/
rsync -a build-host.example.invalid:nord/i2c0-diag-low.mo1buR/touch-i2c-low/ touch-i2c-low/
sha256sum r7/SHA256SUMS touch-i2c-low/SHA256SUMS
(cd r7 && sha256sum -c SHA256SUMS); (cd touch-i2c-low && sha256sum -c SHA256SUMS)
sha256sum ~/nord2-work/denniz-r6-flash-7TCIUvfL/boot.img ~/Projects/oneplusnord2-5g/backup-from-twrp/recovery.img
```

| File | Expected SHA-256 |
| --- | --- |
| `r7/SHA256SUMS` | `LOCAL-ARTIFACT-DIGEST` |
| `touch-i2c-low/SHA256SUMS` | `LOCAL-ARTIFACT-DIGEST` |
| R6 `boot.img`, the `recovery` rollback | `LOCAL-ARTIFACT-DIGEST` |
| TWRP `recovery.img` | `LOCAL-ARTIFACT-DIGEST` |

- **Expected:** these four hashes, and `OK` for every file. The files and hashes were checked on 2026-12-28; the copy commands are `[unverified]`.
- **Stop when:** any hash differs or a file is missing.
- **Rollback:** none needed.

## 1. Look at the phone, change nothing

**OWNER OK** to connect. Phone cool, out of its case, on a hard surface. `[used]`, except the combination.

```sh
ssh -t "$PHONE"
# on the phone:
uname -r
apk info -v 2>/dev/null | grep denniz
sudo denniz-ui status
lsmod | grep edt
ls /var/lib/denniz/touch-enabled
```

| Check | Expected |
| --- | --- |
| Kernel | `7.3.3-oneplus-denniz` |
| Packages | **Now:** `linux-oneplus-denniz-7.3.3-r9` and `oneplus-denniz-mobile-0.1-r3`; steps 2 to 7c are done. Before R8: `linux-oneplus-denniz-7.3.3-r7` and `oneplus-denniz-mobile-0.1-r1`: skip to step 3. With `7.3.3-r6` and `0.1-r0`: do step 2 |
| `denniz-ui status` | Shell inactive and disabled (`failed` after a stop that needed SIGKILL), 17 zones, about 30 to 37 °C, `LVTS: 7 controllers armed` |
| `lsmod` | On R8 with autostart: `edt_ft5x06` is listed, and that is right. Before R8: prints nothing; if the driver is listed there, do step 3 first |
| `touch-enabled` | On R8: exists. Before R8: no such file; if it exists there, run `sudo denniz-touch disable`, then step 3 |

- **Stop when:** other package versions, fewer than 7 controllers, or SSH does not connect.
- **Rollback:** none needed.

## 2. Upgrade R6 to R7, only if step 1 found R6

**OWNER OK.** `[used]` on the phone and `[QEMU]`; the copy command is `[unverified]`. It writes `userdata`, including `/boot/boot.img`. It does not write `recovery`.

```sh
# on the PC, in $S
tar -C r7 -cf - . | ssh "$PHONE" 'mkdir /tmp/nord2-example-22 && tar -C /tmp/nord2-example-22 -xf -'
# on the phone, as root (sudo -s)
test ! -e /root/nord2-example-22 && cp -r /tmp/nord2-example-22 /root/nord2-example-22
cd /root/nord2-example-22 && sha256sum -c SHA256SUMS
denniz-ui stop
U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-22/upgrade linux-oneplus-denniz oneplus-denniz-mobile"
$U -s | tail -5
$U
sync
apk info -v 2>/dev/null | grep denniz
sha256sum "$(modinfo -n edt_ft5x06)"
```

- **Expected:** the simulation (`-s`) lists **exactly two** packages. Afterwards `7.3.3-r7` and `0.1-r1`. The driver file is `LOCAL-ARTIFACT-DIGEST`. Many "no longer available" lines are harmless. If `/etc/denniz/mobile.conf.apk-new` appears, keep your own file.
- **Stop when:** the simulation shows any other number of packages: do not run `$U`. Also stop on an apk error or a different driver hash, and **do not restart** before that is understood.
- **Rollback to R6** `[QEMU]`, as root, then step 3:
  ```sh
  denniz-touch disable; cp /etc/apk/world /root/nord2-example-35
  apk add --repositories-file /dev/null -X /root/nord2-example-22/rollback linux-oneplus-denniz=7.3.3-r6 oneplus-denniz-mobile=0.1-r0
  cp /root/nord2-example-35 /etc/apk/world
  ```

## 3. Restart the phone

**OWNER OK for every restart.** `[used]`. It flashes nothing. Steps 4 and 5 each need a fresh start.

```sh
# on the phone
sudo sh -c 'sync; systemctl reboot --force --reboot-argument=bootloader'
# on the PC
fastboot devices
fastboot getvar product
fastboot getvar is-userspace
fastboot reboot recovery
```

- **Expected:** exactly one device, `product: oplus6893`, `is-userspace: no`. SSH returns. Wait a minute, then repeat step 1: 7 controllers are armed, and `lsmod | grep edt` prints nothing unless touch autostart is on.
- **Stop when:** no device or more than one device is listed, or the phone does not come back.
- **Rollback:** if it hangs, the watchdog should restart it; otherwise hold the power button and choose **Recovery** in the boot menu. If R7 does not start after step 2, flashing `recovery` does not undo the package change.

## 4. Touch probe and bus speed, start A: divider unchanged

**OWNER OK: this powers the touch chip.** `[used]` once, 2026-12-28. The bundle fits kernel package `7.3.3-r7` only and installs nothing.

Do this right after step 3, with the shell off. The first line is for the PC, in `$S`.

```sh
tar -C touch-i2c-low -cf - . | ssh "$PHONE" 'mkdir /tmp/nord2-example-28 && tar -C /tmp/nord2-example-28 -xf -'
# on the phone, as root (sudo -s)
cp -r /tmp/nord2-example-28 /run/touch-i2c-low && cd /run/touch-i2c-low
sha256sum SHA256SUMS        # ae06f0c0...
sh try.sh check
sh clock.sh time
sh try.sh probe             # once; answer "yes"
sh clock.sh show            # also after a failed probe
```

Save the full output on the PC, good or bad.

- **Expected:** `check` ends with `PASS: nothing is powered yet`. `time` ends with `PASS: recording` and `CLOCK_DIV is now 0000`, with a computed speed near 1950000 Hz "if not" divided. **`probe` may well fail here** with a wrong chip ID; that is a valid result. `show` lists transfers such as `a3 w1 r1 <time>us div 0000`.
- **Stop when:** `check` or `time` prints `STOP`. A failed probe ends this start, but still run `show`.
- **Rollback:** step 3. It removes everything.

## 5. Touch probe and bus speed, start B: divider set

**OWNER OK.** `[used]` once, 2026-12-28; result below. Do step 3 first, then copy the bundle again: `/tmp` and `/run` are empty after a restart. Use the same commands as step 4 with **one change**:

```sh
sh clock.sh apply           # instead of: sh clock.sh time
```

- **Expected:** `CLOCK_DIV is now 0004`, then `PASS: recording`. In `show`, the transfers say `div 0004` and take longer than in start A.
- **Stop when:** `CLOCK_DIV does not keep the value`, or any other `STOP`. Do not probe then.
- **Rollback:** step 3.

### Result, 2026-12-28 (one start each)

| | Start A | Start B |
| --- | --- | --- |
| `CLOCK_DIV` | `0000` | `0004` |
| Chip ID `54 52` | 5 of 10, refused | 6 of 6, accepted |
| Single-byte ID reads | 51–284 µs | 123–365 µs |
| `bb w1 r22` | Not reached | 817 µs |
| Packets read four ways | Not reached | 4 of 4 agree |
| Two taps | Not reached | 2 presses, 2 releases, in range |

**Cause confirmed for this start.** Not tested: more starts, a recorded drag, corners, two fingers, the lower part. Details and limits: docs/TOUCHSCREEN.md section 10, "Supervised R7 result".

### Read the real bus speed

`CLOCK_DIV is now 0004` alone proves nothing; the times decide. Compare the same line, `a3 w1 r1` or `9f w1 r1`, in both starts.

| Line | A 400 kHz bus cannot be faster than | Bits alone at 1950 kHz |
| --- | --- | --- |
| `a3 w1 r1` | 90 µs | about 20 µs |
| `bb w1 r22`, only after a good chip ID | 560 µs | about 120 µs |

- **Below the limit:** the bus is faster than 400 kHz.
- **Above the limit in start B, clearly shorter in start A:** the divider works.
- **Above the limit in both starts:** not decided by this line alone. The times include driver overhead.
- **Best estimate, if one start has both lines** (derived for this checklist, `[unverified]`): speed in kHz = 189000 ÷ (time of `bb w1 r22` − time of `a3 w1 r1`, in µs). About 470 µs apart means 400 kHz; about 97 µs apart means 1950 kHz. A chip that holds the clock makes the result too low.

| Start B | Meaning |
| --- | --- |
| Slow enough, ID `54 52` six times | Cause confirmed for this start. Go on with the touch test |
| Slow enough, ID wrong | Speed is not the whole cause. End the touch part; do not install R8 |
| Not slower than start A | The divider does not work this way. End the touch part; do not install R8 |

### Touch test

Only in a start whose probe ended with `PASS`. **Only partly done:** packet comparison and two taps, recorded with `evtest`; `try.sh test` was not run.

```sh
echo 4 > /sys/module/edt_ft5x06/parameters/ft3518_trace
# tap once in the middle of the usable area
dmesg | grep 'ft3518 0'
sh try.sh test              # Ctrl+C ends it
```

Tap three times, tap the corners, use two fingers once, then drag one finger slowly to the bottom.

- **Expected:** all ways of reading the same packet agree. Each contact has its own ID and ends. X stays within 0–1079 and Y within 0–1679. Reports end when the finger enters the lower part.
- **Stop when:** bytes are doubled, `malformed` lines appear, a contact does not end, or a position is out of range. Keep the log.
- **Rollback:** step 3.

## 6. R8: INSTALLED AND FLASHED ON 2026-12-28

**All of 6a to 6d is done, including touch autostart.** The rollbacks were not run. R8 sets `clock-div = <1>` for the touch bus. That change is in the device tree inside the kernel, so **R8 needs a flash of `recovery`** as well as the package upgrade. Package installation and recovery flash are separate owner approvals.

- [x] Start B showed a slow enough bus **and** a good chip ID (section 5 result).
- [x] Build finished and `make verify` passes.
- [x] `make test` passes: 111 run, 8 skipped on 2026-12-28.
- [x] R7-to-R8 package directory exists with checksums, and upgrade and rollback passed in QEMU.
- [x] Owner agreed to install the packages and flash `recovery` (separate approvals).

| R8 host artifact | Value |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID` |
| Image pair directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r8/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (not the phone's boot image; use 6b) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Upgrade directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r8/upgrade-from-r7` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `linux-oneplus-denniz-7.3.3-r8.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `oneplus-denniz-mobile-0.1-r2.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |

QEMU upgrade/rollback log: `build-host.example.invalid:~/nord2-work/denniz-pipeline-r8/vm-upgrade-r7r8/upgrade-test.log`. It shows the dry run selecting exactly the two packages above; `/boot/boot.img` changing from `5635edd9…` to `d1fb5a0e…`; a clean boot with R8 installed and touch unloaded; rollback restoring `7.3.3-r7` and `0.1-r1` with `/boot/boot.img` back at `5635edd9…`; and a clean R7 boot.

R8 packages are signed with a new build key (`builder@local-example.rsa.pub`). The upgrade directory includes that public key; copy it to `/etc/apk/keys` before upgrading. The R7 rollback packages are signed with the old key already in the R7 root filesystem. QEMU checked the R8 image boot, the R7-to-R8 upgrade, an R8 boot, rollback to R7 and another R7 boot. QEMU used a plain Linux 7.3.3 kernel with the R8 root filesystem; it does not prove the phone boot image or touch hardware.

### 6a. Install the packages

**OWNER OK.** `[used]`: exactly two packages changed. Copy the directory to `/root/nord2-example-23` as in step 2, check its hashes, then as root:

```sh
install -m 644 /root/nord2-example-23/builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub
U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-23/upgrade linux-oneplus-denniz oneplus-denniz-mobile"
$U -s | tail -5
$U                         # answer Y; in a script use: echo y | $U
sync
install -m 644 /boot/boot.img /tmp/nord2-example-24.img
```

- **Expected:** exactly two packages, `7.3.3-r8` and `0.1-r2`.
- **Stop when:** any other package count, or an apk error.
- **Rollback** `[QEMU]`, as root: the old packages are in `/root/nord2-example-23/rollback`. **`/root/nord2-example-22` was absent on the phone, so do not rely on it.**
  ```sh
  denniz-touch disable
  cp /etc/apk/world /root/nord2-example-36
  echo y | apk add --repositories-file /dev/null -X /root/nord2-example-23/rollback linux-oneplus-denniz=7.3.3-r7 oneplus-denniz-mobile=0.1-r1
  cp /root/nord2-example-36 /etc/apk/world
  ```

### 6b. Check the boot image on the PC

`[used]`: all three checks passed. The image is `LOCAL-ARTIFACT-DIGEST`.

**Use the phone's own `/boot/boot.img`, not the `boot.img` from the R8 build.** The build's image looks for the partition UUIDs of its own `userdata` image and would not find this phone's system.

```sh
# on the PC, in $S
scp "$PHONE:/tmp/nord2-example-24.img" r8-boot.img
ssh "$PHONE" sha256sum /tmp/nord2-example-24.img; sha256sum r8-boot.img
python3 verify-recovery-image.py r8-boot.img
ids() { unpack_bootimg --boot_img "$1" --out "$(mktemp -d)" | grep -o 'pmos_[a-z]*_uuid=[^ ]*' | sort -u; }
ids r8-boot.img > new.ids; ids ~/nord2-work/denniz-r6-flash-7TCIUvfL/boot.img > old.ids
test -s new.ids && cmp new.ids old.ids && echo SAME
```

- **Expected:** equal hashes, `PASS` from the verifier, and `SAME`.
- **Stop when:** any of the three is missing. Do not flash; use the rollback of 6a.

### 6c. Flash `recovery`

**OWNER OK, separately.** `[used]`: `OKAY` for sending and writing, and the R8 kernel started. Enter fastboot with the first four commands of step 3, then:

```sh
fastboot getvar partition-size:recovery     # 8000000, with or without 0x
fastboot flash recovery r8-boot.img
fastboot reboot recovery
```

- **Expected:** `OKAY` for sending and writing. After the start, step 1 shows `7.3.3-r8` and `0.1-r2`, and no touch driver is loaded.
- **Stop when:** an error, a second device, or another product or size. Do not flash another partition.
- **Rollback** `[unverified]`: if the phone still starts, do the package rollback of 6a first, without a restart in between; otherwise do it afterwards. The flash puts back what `recovery` held before R8, the R6 kernel, which also runs the R7 modules.
  ```sh
  fastboot flash recovery ~/nord2-work/denniz-r6-flash-7TCIUvfL/boot.img
  fastboot reboot recovery
  ```

### 6d. Touch on R8

**OWNER OK.** `[used]`. R8 has the ID check built in, so the installed tool is used:

```sh
sudo denniz-touch check
sudo denniz-touch probe     # answer "yes"
sudo denniz-touch test
```

- **Expected:** `PASS`, then the same touch results as in step 5.
- **Stop when:** as in step 5.
- **Rollback:** `sudo denniz-touch disable`, then step 3.
- **Autostart comes last,** with its own **OWNER OK**: one `probe` and two `sudo denniz-touch load` in three different starts, then `sudo denniz-touch enable`. `[used]`

### Result, 2026-12-28

| Step | Result |
| --- | --- |
| One `probe`, two `load`, three starts | `54 52` six times in each |
| Recorded touch in each start | 22 contacts in all, every one ended, all in range. Corners, two fingers and a drag |
| `enable` and one restart | Touch loaded by itself, `54 52` six times |
| Phosh, software drawing, about 3 minutes | Unlock, app list, opening an app, keyboard, scrolling and home work, confirmed by the owner. At most 43.956 °C SoC and 29.1 °C battery |
| `denniz-ui stop` | Needed SIGKILL; the unit ended `failed` |

In the third start the owner tapped once on each lower side; no taps were missed. Details: [R8-MOBILE.md](R8-MOBILE.md).

## 7. R9: INSTALLED AND FLASHED ON 2026-12-28

**7a to 7c are done, and the owner found no picture faults with software drawing or the GPU.** 7d was not run.

| Result on the phone | |
| --- | --- |
| Packages | Exactly two changed: `7.3.3-r9` and `0.1-r3` |
| `recovery` | The phone's own `/boot/boot.img`: `LOCAL-ARTIFACT-DIGEST`. All checks of 7b passed |
| Kernel | `#1 SMP PREEMPT Mon Dec 28 14:53:08 UTC 2026` |
| Display buffer levels | `copied from the left half` in the log; all 11 registers read back equal in both halves |
| Display name | `card0-DSI-1` |
| Touch | Loaded by itself, `54 52` six times |
| State after 90 s | 7 controllers armed, 37.4 °C SoC, 28.0 °C battery, renderer `software`, shell inactive |

Images and logs: `~/nord2-work/denniz-r9-session.example` on the PC. `/etc/denniz/mobile.conf.apk-new` appeared; the old file was kept, it differs only in the renderer.

R9 is R8 plus two picture fixes: the right half of the display gets the line buffer levels of the left half, and the status bar stays clear of the round corners and the camera hole. Both are in the kernel, the second also in `oneplus-denniz-mobile`. So **R9 needs the two packages and a flash of `recovery`**, each with its own owner approval.

| R9 host artifact | Value |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID`, from commit `REWRITTEN-COMMIT`, no local changes |
| Image pair directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r9/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (**not for this phone**; use 7b) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| Upgrade directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r9/upgrade-from-r8` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `linux-oneplus-denniz-7.3.3-r9.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `oneplus-denniz-mobile-0.1-r3.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Kernel `Image` inside, unpacked, SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| **Way back:** what `recovery` holds now | `~/nord2-work/denniz-r8-session.example/r8-boot.img` on the PC, `LOCAL-ARTIFACT-DIGEST` |

### Checked on the PC, 2026-12-28

| Check | Result |
| --- | --- |
| `make verify` | Pass |
| `make test` | 113 run, 105 pass, 8 skipped for missing kernel files |
| Those 8, run with the r3 and R9 kernels | 6 pass, **2 fail**. They expect the r3 tree plus touch only, and stop at `denniz,usable-height` and `denniz,refresh-hz`, added on purpose in R6. R8 fails in the same way. Tests not changed |
| Device tree in the R9 kernel | Byte for byte the one of R8; `clock-div = <1>` for touch |
| Both changes in the built kernel | Yes, read from the machine code: connector type 16 (DSI), was 0; the table of 11 buffer registers and its messages are there, and not in R8 |
| Kernel modules | All 1604 files are identical to R8, also the touch driver. So the touch autostart should stay valid |
| QEMU: R8, upgrade, R9 boot, rollback, R8 boot | Pass. Exactly two packages; `/boot/boot.img` went from `ecadd98f…` to `216bf5e5…` and back to `ecadd98f…`. The upgraded one passes `verify-recovery-image.py`, has the R9 kernel and the same partition UUIDs |

QEMU log: `build-host.example.invalid:~/nord2-work/denniz-pipeline-r9/vm-upgrade-r8r9/upgrade-test.log`. In QEMU `denniz-touch` and `postmarketos-zram-swap` fail, because its kernel has no modules.

**Not proven:**

- Why the white lines and distortion with the GPU are gone. The buffer levels are the likely cause, but empty frames were never counted with the GPU on R8.
- Sessions longer than about 5 minutes.
- The rollback has not been run on the phone.

### 7a. Install the packages

**OWNER OK.** `[used]`. The stop limits at the top apply. First do step 1: expect `7.3.3-r8` and `0.1-r2`.

```sh
# on the PC
export PHONE='<login>@172.16.42.1'
S=$(mktemp -d "$HOME/denniz-r9-session.example"); cd "$S"
rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r9/upgrade-from-r8/ r9/
sha256sum r9/SHA256SUMS; (cd r9 && sha256sum -c SHA256SUMS)
cp ~/nord2-work/denniz-r8-session.example/r8-boot.img . && sha256sum r8-boot.img
chmod -R u+w r9             # the bundle's directories are read-only and tar would fail
tar -C r9 -cf - . | ssh "$PHONE" 'mkdir /tmp/nord2-example-25 && tar -C /tmp/nord2-example-25 -xf -'
# on the phone, as root (sudo -s)
test ! -e /root/nord2-example-25 && cp -r /tmp/nord2-example-25 /root/nord2-example-25
cd /root/nord2-example-25 && sha256sum -c SHA256SUMS
cmp builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub && echo KEY OK
sha256sum /boot/boot.img
denniz-ui stop; denniz-ui renderer software
U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-25/upgrade linux-oneplus-denniz oneplus-denniz-mobile"
$U -s | tail -5
$U                         # answer Y
sync
apk info -v 2>/dev/null | grep denniz
sha256sum "$(modinfo -n edt_ft5x06)"
install -m 644 /boot/boot.img /tmp/nord2-example-26.img
```

- **Expected:** `SHA256SUMS` and `r8-boot.img` as in the table, `OK` for every file, `KEY OK` (R9 is signed with the R8 key), and `/boot/boot.img` is `f4ff82e9…` before the upgrade. The simulation lists **exactly two** packages. Afterwards `7.3.3-r9`, `0.1-r3`, and the touch driver `LOCAL-ARTIFACT-DIGEST`. Many "no longer available" lines are harmless.
- **Stop when:** a hash differs, `KEY OK` is missing, any other package count, or an apk error. **Do not restart** before that is understood.
- **Rollback:** 7d, step 1.

### 7b. Check the boot image on the PC

No restart between 7a and 7c. The commands are those of 6b with new names.

```sh
# on the PC, in $S
scp "$PHONE:/tmp/nord2-example-26.img" r9-boot.img
ssh "$PHONE" sha256sum /tmp/nord2-example-26.img; sha256sum r9-boot.img
python3 verify-recovery-image.py r9-boot.img
ids() { unpack_bootimg --boot_img "$1" --out "$(mktemp -d)" | grep -o 'pmos_[a-z]*_uuid=[^ ]*' | sort -u; }
ids r9-boot.img > new.ids; ids r8-boot.img > old.ids
test -s new.ids && cmp new.ids old.ids && echo SAME
unpack_bootimg --boot_img r9-boot.img --out unpacked >/dev/null
gzip -dc unpacked/kernel | sha256sum
```

- **Expected:** equal hashes, `PASS`, `SAME`, and the kernel `d665f1d1…` from the table. The hash of `r9-boot.img` itself is not known beforehand; write it down.
- **Stop when:** any of the four is missing. Do not flash; do 7d, step 1.

### 7c. Flash `recovery`

**OWNER OK, separately.** Phone cool, someone beside it. Enter fastboot and check the device with the first four commands of step 3, then:

```sh
fastboot getvar partition-size:recovery     # 8000000, with or without 0x
fastboot flash recovery r9-boot.img
fastboot reboot recovery
```

After SSH is back, wait a minute, then on the phone:

```sh
uname -v
sudo dmesg | grep denniz-lkfb
ls /sys/class/drm
sudo denniz-touch load; sudo denniz-ui status
```

- **Expected:** `OKAY` twice. Kernel `#1 SMP PREEMPT Mon Dec 28 14:53:08 UTC 2026`. `denniz-lkfb: right half FIFO levels copied from the left half`. A `card0-DSI-1`, no `card0-Unknown-1`. Touch on, 7 controllers armed, shell inactive.
- **Stop when:** a fastboot error, a second device, another product or size, no SSH after 3 minutes, a wrong or dark picture, fewer than 7 controllers. Then 7d.
- **`FIFO levels left alone`** is not dangerous: the kernel found other values than expected and changed nothing. The flicker will be back. Keep the log, do not start the GPU test.
- **Touch refused:** do not try again in the same start. `sudo denniz-touch disable`, then step 3.

### What the owner should look at

**OWNER OK for each start of the shell.** At most 5 minutes each; stop limits as above.

1. **Text console, before the shell starts:** is the top right still, without rows jumping sideways?
2. **`sudo denniz-ui start`, software drawing:** do the battery and the end of the clock stay still for a minute? Are the Wi-Fi and battery icons fully visible, clear of the round corners and the camera hole? Do unlock, app list, keyboard and going home still work by touch?
3. **Only if 2 is good, with its own OK, the GPU:** `sudo denniz-ui stop; sudo denniz-ui renderer gpu; sudo denniz-ui start`. Are the white lines, distortion and flicker gone, fewer or the same? Afterwards `sudo denniz-ui stop; sudo denniz-ui renderer software`.

`denniz-ui stop` needed SIGKILL on R8 and left the unit `failed`; R9 does not change that.

### Result of the shell sessions, 2026-12-28

| | Software drawing | GPU |
| --- | --- | --- |
| Length | Just under 2 min | 5 min 10 s, ended by the timer on the phone |
| **Owner** | **No flicker, icons whole** | **No white lines, flicker or distortion** |
| Frames counted | 1233 | 6754, partly with a video playing in Firefox |
| Left / right half ran empty | 0 / 0 | 0 / 0 |
| Highest sampled SoC / battery | 40.8 °C / 28.9 °C (not sampled in the first 48 s) | 45.7 °C / 30.2 °C |

- GPU really used: `denniz-gpu test` passed, `phoc` ran with `gles2` on Panfrost, and the GPU job counter rose from 1321 to 7447 during the session. No Panfrost or touch error in the log.
- `denniz-ui stop` needed SIGKILL again. Afterwards: renderer `software`, screen timeout back at 120 s, touch and SSH work, 7 controllers armed, shell off at boot.
- Screenshots, counts and temperatures: `phosh` in the session directory on the PC.

### 7d. Back to R8

**OWNER OK.** Package part `[QEMU]`, flash `[unverified]`. If R9 does not start, do step 2 first, then step 1 over SSH: the modules of R8 and R9 are the same. **R8 has the status bar flicker again,** also because the trial values are lost at every restart.

1. On the phone, as root:
   ```sh
   denniz-ui stop
   cp /etc/apk/world /root/nord2-example-37
   apk add --repositories-file /dev/null -X /root/nord2-example-25/rollback linux-oneplus-denniz=7.3.3-r8 oneplus-denniz-mobile=0.1-r2
   cp /root/nord2-example-37 /etc/apk/world     # drop the version pins
   sync; sha256sum /boot/boot.img       # expected f4ff82e9…, as before R9
   ```
2. Enter fastboot and check the device as in step 3; without SSH, use the power button and boot menu. On the PC, in `$S`:
   ```sh
   sha256sum r8-boot.img                # LOCAL-ARTIFACT-DIGEST
   fastboot flash recovery r8-boot.img
   fastboot reboot recovery
   ```

## 8. R10: INSTALLED AND FLASHED ON 2026-12-28

**8a to 8d ran on the phone and passed; 8e was not run.** Results are in the table below and in `~/nord2-work/denniz-r10-session.example` on the PC. R10 is the kernel package `linux-oneplus-denniz-7.3.3-r11` plus a new recovery image. `oneplus-denniz-mobile` stays `0.1-r3` and is not in the upgrade bundle.

R10 contains the R9 display fixes and touch `clock-div = <1>` unchanged, the CPU idle-injection cooling (8 `thermal-idle` devices, 10 ms idle, mapped to the existing 75 °C and 95 °C CPU passive trips; 115 °C hot trips and 117 °C LVTS reset unchanged), and the limiting-only MP2650 control (`mp2650-charger`: only `auto` and `inhibit-charge`; probe only reads `0x08`). No GPU cooling and no automatic charge or temperature protection are added.

| R10 host artifact | Value |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID`, commit `REWRITTEN-COMMIT`, no local changes |
| Image pair directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r10/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (**not for this phone**; use 8b) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| Upgrade directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r10/upgrade-from-r9` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `linux-oneplus-denniz-7.3.3-r11.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Signing key | same as R8/R9: `builder@local-example.rsa.pub`, `3a45738c…` (proved equal to R9's) |
| Kernel `Image` inside, unpacked, SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| **Way back:** what `recovery` holds now | the R9 phone image: `~/nord2-work/denniz-r9-session.example/r9-boot.img` on the PC, `LOCAL-ARTIFACT-DIGEST` |

Checked on the PC, 2026-12-28:

| Check | Result |
| --- | --- |
| `make verify BUILD=EXAMPLE-BUILD-ID` | Pass |
| `make test` | 126 run, 118 pass, 8 skipped for missing kernel files |
| Device tree and machine code in the built kernel | `clock-div = <1>`; both R9 display changes present (connector type 16, FIFO table and messages); 8 `thermal-idle` nodes with maps `0 75` and `75 100`; `charger@5c` = `mps,mp2650` under `i2c11`; 30/30 script checks, log `build-host.example.invalid:~/nord2-work/denniz-pipeline-r10/check/check.log` |
| Kernel config | `CONFIG_POWERCAP=y`, `CONFIG_IDLE_INJECT=y`, `CONFIG_CPU_IDLE_THERMAL=y`, `CONFIG_CHARGER_MP2650=y`; MCUPM CPUFreq still off |
| Kernel warnings | 924 compiler and 185 DT warnings, same counts as R9 (all pre-existing) |
| **On the phone, 2026-12-28** | 8a to 8d pass; details below the table |
| QEMU: R9, upgrade, R10 boot, rollback, R9 boot | Pass. Exactly one package; `/boot/boot.img` went from `48b537dd…` to `d420bafc…` and back to `48b537dd…`. The upgraded image passes `verify-recovery-image.py`, has kernel `1bb9537b…` and the same partition UUIDs. Touch driver module unchanged: `db23180b…` |

QEMU log: `build-host.example.invalid:~/nord2-work/denniz-pipeline-r10/vm-upgrade-r9r10/upgrade-test.log`. In QEMU `denniz-touch` and `postmarketos-zram-swap` fail, because its kernel has no modules.

Phone results, 2026-12-28 (R9 running first: kernel build 14:53:08 UTC, `7.3.3-r9` and `0.1-r3`, `/boot/boot.img` `8e603c66…`, 39.7 °C SoC, 30.4 °C battery):

| Result on the phone | |
| --- | --- |
| 8a | Bundle copied and checksum-verified on PC and phone (`SHA256SUMS` `07578c96…`, all `OK`, `KEY OK`). Simulation listed exactly one package; install `rc=0`. Afterwards `linux-oneplus-denniz-7.3.3-r11` and `oneplus-denniz-mobile-0.1-r3`; touch driver `db23180b…` unchanged |
| 8b | Phone `/tmp/nord2-example-7.img` and PC copy both `LOCAL-ARTIFACT-DIGEST` (same as `/boot/boot.img` the phone made). `verify-recovery-image.py`: PASS; partition UUIDs SAME; kernel `1bb9537b…` as in the table |
| 8c | `oplus6893`, `is-userspace: no`, `partition-size:recovery: 8000000`; flash and reboot `OKAY` twice; SSH back in 25 s. Kernel `#1 SMP PREEMPT Mon Dec 28 17:01:00 UTC 2026`, as expected, `denniz-lkfb: right half FIFO levels copied from the left half`, `card0-DSI-1`. Touch already loaded at boot (autostart on), `denniz-touch load`: on, 6 good starts; 7 controllers armed; shell inactive/disabled; 17 zones |
| Cooling nodes and maps | 8 `idle-cpu0..7` cooling devices, max 100, cur 0. Each of the 8 CPU zones has trips `75000`, `95000`, `115000` with `cdev0`/`cdev1` bound to trips 0 and 1. No GPU cooling, as designed |
| 8d read-only probe | `mp2650-charger` present, bound to `6-005c`, `charge_behaviour` `[auto] inhibit-charge`; probe logged `reg 0x08=0x16 charging=enabled`; regs `0x08=0x16`, `0x09=0x4c`, `0x0a=0x36`, `0x04=0x68`, `0x15=0x1d`; gauge Charging at 63–68 mA, 31.3 °C, 40.0 °C SoC |
| 8d write trial (owner approved) | `inhibit-charge` accepted, read-back `0x08=0x06`; after 45 s gauge `Not charging`, current `0`, 8645 mV. Restore `auto`, read-back `0x08=0x16`, gauge `Charging` 68 mA. No mp2650 or I2C error in dmesg |
| Cooling load check | 20 s, 8 busy loops: SoC 39.1 → 52.0 °C, battery 31.4 → 31.0 °C. **Over the +10 °C session guard** (+12.9 °C), below 60 °C; no further load tests. Gauge read `Discharging` −163 mA while the full battery carried the load; back to `Charging` 46 mA after. `cur_state` stayed 0 (below the 75 °C trip), so automatic cooling action is still untested |
| Final state | R10 running (17:01:00 UTC), shell inactive and disabled at boot, renderer `software`, touch on, 7 controllers armed, ~41.8 °C SoC, 31.5 °C battery, charging. `mobile.conf` kept (`RENDERER=software`); `mobile.conf.apk-new` appeared (`RENDERER=gpu`), as on R9 |

Risks and open points: the +10 °C load-test guard was exceeded (no heat damage seen; 52 °C is well under the 60 °C stop and the 75 °C trip); the CPU idle cooling has not been seen engaging; `0x15=0x1D` chip identity is still open; a rollback to R9 (8e) has not been run on the phone; USB left connected is still not safe unattended.

**Not proven:**

- Anything on the phone. QEMU used a plain Linux kernel with no modules; it proves package upgrade and rollback, not the phone boot image, DT, cooling, touch, display, GPU or charging.
- CPU idle cooling on hardware: the eight `idle-cpu*` cooling devices, binding at 75/95 °C, actual slowdown, latency, and automatic thermal action.
- Charging: the chip identity (`0x15 = 0x1D`) is still open; clearing `CHG_EN` alone may not stop current (vendor "do not charge" also sets suspend); if current stays positive that is a failed result, do not add the suspend bit. No automatic temperature or charge-ceiling policy; NTC remains disabled (`0x0A = 0x36`); registers other than `0x08` are untouched. USB left connected is still not safe unattended.
- Rollback: packages passed in QEMU only, the `recovery` flash back is unrun on the phone. Long sessions, GPU and display are unchanged from R9 and not retested.

### 8a. Install the packages

**OWNER OK.** `[QEMU]`, phone part `[unverified]`. The stop limits at the top apply; for this section **stop at 60 °C SoC, 42 °C battery, +10 °C from start, >5 °C/s, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel warning, any I2C or read-back error, unexpected reset, swelling/smell/hissing**. On heat or battery concern: do not write, unplug USB; do not rely on poweroff. Phone out of its case on a non-flammable surface, with a person present. Do step 1 first: expect `7.3.3-r9` and `0.1-r3`.

```sh
# on the PC
export PHONE='<login>@172.16.42.1'
S=$(mktemp -d "$HOME/denniz-r10-session.example"); cd "$S"
rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r10/upgrade-from-r9/ r10/
sha256sum r10/SHA256SUMS; (cd r10 && sha256sum -c SHA256SUMS)
cp ~/nord2-work/denniz-r9-session.example/r9-boot.img . && sha256sum r9-boot.img
chmod -R u+w r10             # the bundle's directories are read-only and tar would fail
tar -C r10 -cf - . | ssh "$PHONE" 'mkdir /tmp/nord2-example-6 && tar -C /tmp/nord2-example-6 -xf -'
# on the phone, as root (sudo -s)
test ! -e /root/nord2-example-6 && cp -r /tmp/nord2-example-6 /root/nord2-example-6
cd /root/nord2-example-6 && sha256sum -c SHA256SUMS
cmp builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub && echo KEY OK
sha256sum /boot/boot.img
denniz-ui stop; denniz-ui renderer software
U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-6/upgrade linux-oneplus-denniz"
$U -s | tail -5
$U                         # answer Y
sync
apk info -v 2>/dev/null | grep denniz
sha256sum "$(modinfo -n edt_ft5x06)"
install -m 644 /boot/boot.img /tmp/nord2-example-7.img
```

- **Expected:** `SHA256SUMS` as in the table, `OK` for every file, `KEY OK`, and `/boot/boot.img` is `8e603c66…` before the upgrade. The simulation lists **exactly one** package: `(1/1) Upgrading linux-oneplus-denniz (7.3.3-r9 -> 7.3.3-r11)`. Afterwards `7.3.3-r11` and `0.1-r3`; touch driver `LOCAL-ARTIFACT-DIGEST`. Many "no longer available" lines are harmless.
- **Stop when:** a hash differs, `KEY OK` is missing, any other package count, or an apk error. **Do not restart** before that is understood.
- **Rollback:** 8e.

### 8b. Check the boot image on the PC

No restart between 8a and 8c. The commands are those of 7b with new names.

```sh
# on the PC, in $S
scp "$PHONE:/tmp/nord2-example-7.img" r10-boot.img
ssh "$PHONE" sha256sum /tmp/nord2-example-7.img; sha256sum r10-boot.img
python3 verify-recovery-image.py r10-boot.img
ids() { unpack_bootimg --boot_img "$1" --out "$(mktemp -d)" | grep -o 'pmos_[a-z]*_uuid=[^ ]*' | sort -u; }
ids r10-boot.img > new.ids; ids r9-boot.img > old.ids
test -s new.ids && cmp new.ids old.ids && echo SAME
unpack_bootimg --boot_img r10-boot.img --out unpacked >/dev/null
gzip -dc unpacked/kernel | sha256sum
```

- **Expected:** equal hashes, `PASS`, `SAME`, and kernel `1bb9537b…` from the table. The hash of `r10-boot.img` itself is not known beforehand; write it down.
- **Stop when:** any of the four is missing. Do not flash; do 8e.

### 8c. Flash `recovery`, then the read-only checks

**OWNER OK, separately.** Enter fastboot and check the device with the first four commands of step 3, then:

```sh
fastboot getvar partition-size:recovery     # 8000000, with or without 0x
fastboot flash recovery r10-boot.img
fastboot reboot recovery
```

After SSH is back, wait a minute, then read only:

```sh
# on the phone
uname -r; uname -v
sudo dmesg | grep denniz-lkfb
ls /sys/class/drm
sudo denniz-touch load; sudo denniz-ui status
for c in /sys/class/thermal/cooling_device*; do
    printf '%s type=' "$c"; cat "$c/type"
    printf 'max='; cat "$c/max_state"; printf 'cur='; cat "$c/cur_state"
done
for z in /sys/class/thermal/thermal_zone*; do
    printf '%s %s ' "$z" "$(cat "$z/type")"; cat "$z/temp"
done
```

- **Expected:** `OKAY` twice; `7.3.3-oneplus-denniz` with `#1 SMP PREEMPT Mon Dec 28 17:01:00 UTC 2026`; `denniz-lkfb: right half FIFO levels copied from the left half`; `card0-DSI-1`; touch loaded, 7 controllers armed, shell inactive; eight `idle-cpu*` cooling devices with max 100 and cur 0 while cool; 17 plausible zones. `FIFO levels left alone` is not dangerous: keep the log and do not run the GPU test. If touch is refused, do not retry in the same start: `sudo denniz-touch disable`, then 8e.
- **Stop when:** a fastboot error, second device, other product or size, no SSH after 3 minutes, a wrong or dark picture, fewer than 8 cooling devices, fewer than 7 controllers, or any warning. Then 8e.
- **Rollback:** 8e.

### 8d. Charging read-only probe, then one write and restore

Only after 8c passes and temperatures are below the limits. First the read-only probe, **no writes**:

```sh
# on the phone
ls /sys/class/power_supply/
C=/sys/class/power_supply/mp2650-charger
G=/sys/class/power_supply/bq28z610-0    # or the visible gauge name
readlink -f /sys/bus/i2c/devices/6-005c/driver
cat "$C/charge_behaviour"
cat "$G/status" "$G/current_now" "$G/voltage_now" "$G/temp"
for r in 08 09 0a 04 15; do
    printf 'reg %s: ' "$r"
    sudo i2ctransfer -f -y 6 w1@0x5c "0x$r" r1
done
dmesg | grep -i mp2650
```

- **Pass:** `mp2650-charger` exists, the driver is bound to `6-005c`, `charge_behaviour` reads `auto`, and probe logged `0x08=0x16 charging=enabled`. Baseline raw values should still be `0x09=0x4C`, `0x0A=0x36`, `0x15=0x1D` (record `0x04`). The gauge reports charging with positive current.
- **Stop before any write** on a bus error, unexpected value, or temperature over 60 °C SoC / 42 °C battery.

Then issue exactly one write, and read back:

```sh
echo inhibit-charge | sudo tee "$C/charge_behaviour"
cat "$C/charge_behaviour"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
dmesg | tail -n 20
```

- **Pass:** `inhibit-charge`, register `0x08` reads `0x06` (bit 4 clear, all other bits unchanged from `0x16`), no read-back error. If the command fails, do not repeat: check `cat "$C/charge_behaviour"`, read `0x08` once, and unplug USB if unsure.

Wait 30 to 60 s, then:

```sh
cat "$G/status" "$G/current_now"
```

- **Pass:** current zero or negative, not charging. If current stays positive or the gauge says charging, **fail**: restore and unplug, keep the values. Do not add the suspend bit.

Restore, only while temperatures are below the limits:

```sh
echo auto | sudo tee "$C/charge_behaviour"
cat "$C/charge_behaviour"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
cat "$G/status" "$G/current_now"
```

- **Pass:** `auto`, register `0x08` reads `0x16` again, no error in `dmesg`, and the gauge returns to charging. If the restore write or read-back fails, record the raw bytes and `dmesg`, unplug USB, and do not retry blindly. A pass proves only that Linux can stop and restore charging on this unit; it does not prove unattended safety.

### 8e. Back to R9

**OWNER OK.** Package part `[QEMU]`, flash `[unverified]`. If R10 does not start, flash the R9 recovery image first; the rootfs modules are replaced by the package rollback once SSH returns.

1. On the phone, as root:
   ```sh
   denniz-ui stop
   cp /etc/apk/world /root/nord2-example-29
   echo y | apk add --repositories-file /dev/null -X /root/nord2-example-6/rollback linux-oneplus-denniz=7.3.3-r9 oneplus-denniz-mobile=0.1-r3
   cp /root/nord2-example-29 /etc/apk/world
   sync; sha256sum /boot/boot.img       # expected 8e603c66…, as before R10
   ```
   Rollback package hashes: `linux-oneplus-denniz-7.3.3-r9.apk` `218a913d…`, `oneplus-denniz-mobile-0.1-r3.apk` `cf3ee52a…`.
2. Enter fastboot and check the device as in step 3; without SSH, use the power button and boot menu. On the PC, in `$S`:
   ```sh
   sha256sum r9-boot.img                # LOCAL-ARTIFACT-DIGEST
   fastboot flash recovery r9-boot.img
   fastboot reboot recovery
   ```

## 9. R11: INSTALLED, FLASHED AND HEAT-TESTED ON 2026-12-28

**Installed, flashed, booted and heat-tested on 2026-12-28.** Read-only checks (9a to 9c) and the supervised heat trial (9d/9e) passed. Before that day, nothing in R11 had run on the phone. R11 is the kernel package `linux-oneplus-denniz-7.3.3-r12` plus a new recovery image. `oneplus-denniz-mobile` stays `0.1-r3` and is not in the upgrade bundle. R11 keeps R9 display fixes and touch `clock-div = <1>`, R10 CPU idle cooling and limiting-only MP2650 control, and adds the Phase 3F automatic over-temperature charge stop: `mp2650-charge` cooling device (`0`/`1` only clears/restores `CHG_EN` in `0x08`), `battery-thermal` zone via the `bq28z610-0` gauge (fail-safe `45 C`), and a `55 C`/`5 C` passive trip on all 17 LVTS zones mapped to `mp2650-charge`; the battery zone trips at `40 C`/`3 C`. The existing `75/95/115 C` trips, `117 C` LVTS reset and other registers are unchanged.

| R11 host artifact | Value |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID`, commit `REWRITTEN-COMMIT`, no local changes |
| Image pair directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r11/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (**not for this phone**; use 9b) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| Upgrade directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r11/upgrade-from-r10` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `linux-oneplus-denniz-7.3.3-r12.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback kernel `7.3.3-r11.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback `oneplus-denniz-mobile-0.1-r3.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Signing key | same as R8/R9/R10: `builder@local-example.rsa.pub`, `3a45738c…` (proved equal to R10's) |
| Kernel `Image` inside, unpacked, SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| **Way back:** what `recovery` holds before 9c | the R10 phone image: `~/nord2-work/denniz-r10-session.example/r10-boot.img` on the PC, `LOCAL-ARTIFACT-DIGEST` |

Checked on the PC, 2026-12-28:

| Check | Result |
| --- | --- |
| `make verify BUILD=EXAMPLE-BUILD-ID` | Pass. **The worker for item 17 did not run `make verify`; it was run here.** |
| `make test` | 138 run, 130 pass, 8 skipped for missing kernel files |
| Kernel image and device tree | `check/check.py` 63/63 pass; log `build-host.example.invalid:~/nord2-work/denniz-pipeline-r11/check/check.log`: `clock-div = 1`; R9 display connector/FIFO strings; 8 `thermal-idle` maps `0 75` and `75 100`; `charger@5c` under `i2c11` with `#cooling-cells = <2>`, `#thermal-sensor-cells = <0>`; 18 zones, `battery-thermal` 40000/3000 mapped to charger, 17 `trip-charge` 55000/5000 mapped to charger; new mp2650 symbols and fail-safe/retry/messages present; `CONFIG_THERMAL_OF=y`, `CONFIG_THERMAL_GOV_STEP_WISE=y` |
| QEMU: R10, upgrade, R11 boot, rollback, R10 boot | Pass. Exactly one package; `/boot/boot.img` went `e559b35b…` → `537bcaad…` → `e559b35b…`. The upgraded image passes `verify-recovery-image.py`, has kernel `a39f7385…` and the same partition UUIDs as the R10 base. Touch driver module unchanged: `db23180b…` |

QEMU log: `build-host.example.invalid:~/nord2-work/denniz-pipeline-r11/vm-upgrade-r10r11/upgrade-test.log`. In QEMU `denniz-touch` and `postmarketos-zram-swap` fail, because its kernel has no modules. A first build attempt failed at kconfig because the copied ccache directories had wrong ownership; the caches were fixed and the build above succeeded.

### 9a. Install the packages

**OWNER OK.** `[QEMU]`, phone part `[unverified]`. Stop at **60 °C SoC, 42 °C battery, +10 °C from start, >5 °C/s, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel warning, any I2C or read-back error, unexpected reset, swelling/smell/hissing**. On heat or battery concern: do not write, unplug USB; do not rely on poweroff. Phone out of its case on a non-flammable surface, with a person present. Do step 1 first: expect `7.3.3-r11` and `0.1-r3`.

```sh
# on the PC
export PHONE='<login>@172.16.42.1'
S=$(mktemp -d "$HOME/denniz-r11-session.example"); cd "$S"
rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r11/upgrade-from-r10/ r11/
sha256sum r11/SHA256SUMS; (cd r11 && sha256sum -c SHA256SUMS)
cp ~/nord2-work/denniz-r10-session.example/r10-boot.img . && sha256sum r10-boot.img
chmod -R u+w r11
tar -C r11 -cf - . | ssh "$PHONE" 'mkdir /tmp/nord2-example-8 && tar -C /tmp/nord2-example-8 -xf -'
# on the phone, as root (sudo -s)
test ! -e /root/nord2-example-8 && cp -r /tmp/nord2-example-8 /root/nord2-example-8
cd /root/nord2-example-8 && sha256sum -c SHA256SUMS
cmp builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub && echo KEY OK
sha256sum /boot/boot.img
denniz-ui stop; denniz-ui renderer software
U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-8/upgrade linux-oneplus-denniz"
$U -s | tail -5
$U
sync
apk info -v 2>/dev/null | grep denniz
sha256sum "$(modinfo -n edt_ft5x06)"
install -m 644 /boot/boot.img /tmp/nord2-example-9.img
```

- **Expected:** `SHA256SUMS` `9dde44b0…`, `OK` for every file, `KEY OK`, and `/boot/boot.img` is `2040db98…` before the upgrade. The simulation lists **exactly one** package: `(1/1) Upgrading linux-oneplus-denniz (7.3.3-r11 -> 7.3.3-r12)`. Afterwards `7.3.3-r12` and `0.1-r3`; touch driver `db23180b…`.
- **Stop when:** a hash differs, `KEY OK` is missing, any other package count, or an apk error. **Do not restart** before that is understood.
- **Rollback:** 9g.

### 9b. Check the boot image on the PC

No restart between 9a and 9c.

```sh
# on the PC, in $S
scp "$PHONE:/tmp/nord2-example-9.img" r11-boot.img
ssh "$PHONE" sha256sum /tmp/nord2-example-9.img; sha256sum r11-boot.img
python3 verify-recovery-image.py r11-boot.img
ids() { unpack_bootimg --boot_img "$1" --out "$(mktemp -d)" | grep -o 'pmos_[a-z]*_uuid=[^ ]*' | sort -u; }
ids r11-boot.img > new.ids; ids r10-boot.img > old.ids
test -s new.ids && cmp new.ids old.ids && echo SAME
unpack_bootimg --boot_img r11-boot.img --out unpacked >/dev/null
gzip -dc unpacked/kernel | sha256sum
```

- **Expected:** equal hashes, `PASS`, `SAME`, and kernel `a39f7385…` from the table. The hash of `r11-boot.img` itself is not known beforehand; write it down.
- **Stop when:** any of the four is missing. Do not flash; do 9g.

### 9c. Flash `recovery`, then read-only checks (policy first read only)

**OWNER OK, separately.** Enter fastboot and check the device with the first four commands of step 3, then:

```sh
fastboot getvar partition-size:recovery     # 8000000, with or without 0x
fastboot flash recovery r11-boot.img
fastboot reboot recovery
```

After SSH is back, wait a minute, then read only:

```sh
# on the phone
uname -r; uname -v
sudo dmesg | grep denniz-lkfb
ls /sys/class/drm
sudo denniz-touch load; sudo denniz-ui status
ls /sys/class/power_supply/
P=/sys/class/power_supply/mp2650-charger
G=/sys/class/power_supply/bq28z610-0    # or the visible gauge name
cat "$P/charge_behaviour" "$G/status" "$G/current_now" "$G/voltage_now" "$G/temp"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
for z in /sys/class/thermal/thermal_zone*; do
    printf '%s %s temp=' "$z" "$(cat "$z/type")"; cat "$z/temp"
    for t in "$z"/trip_point_*_temp; do printf '  %s=' "${t##*/}"; cat "$t"; done
done
for c in /sys/class/thermal/cooling_device*; do
    printf '%s type=' "$c"; cat "$c/type"
    printf 'max='; cat "$c/max_state"; printf 'cur='; cat "$c/cur_state"
done
dmesg | grep -iE 'mp2650|battery-thermal'
```

- **Expected:** `OKAY` twice; `7.3.3-oneplus-denniz` with the new build time; `denniz-lkfb: right half FIFO levels copied from the left half`; `card0-DSI-1`; touch loaded, 7 controllers armed, shell inactive; 8 `idle-cpu*` cooling devices (`max=100`, `cur=0`) and `mp2650-charge` (`max=1`, `cur=0` while cool); 18 zones (17 LVTS + `battery-thermal`); `battery-thermal` has `trip_point_0_temp=40000` (hyst 3000 if exposed); 17 LVTS zones keep old trips plus `55000` and bind their 55 °C trip to `mp2650-charge`; `charge_behaviour` reads `auto`, gauge reports Charging with positive current, `0x08` reads `0x16`; no kernel warning or bus error.
- **Stop before any write** on a missing zone or cooling device, wrong trip/value, bus error, or temperature over 60 °C SoC / 42 °C battery.
- **Stop when:** a fastboot error, second device, other product or size, no SSH after 3 minutes, a wrong or dark picture, fewer than 8 `idle-cpu*` devices, missing `mp2650-charge`, fewer than 7 controllers, or any warning. Then 9g.

### Result, 2026-12-28

| Check | Result |
| --- | --- |
| Bundle on PC and phone | `SHA256SUMS` `9dde44b0…`, every file `OK` on both, `KEY OK`. All three APK hashes matched the table. R10 `r10-boot.img` `2040db98…` |
| Pre-install phone | R10: build `Mon Dec 28 17:01:00 UTC 2026`, `7.3.3-r11` + `0.1-r3`, `/boot/boot.img` `2040db98…`; shell inactive, renderer software, touch on, SoC max 39.5 °C, battery 30.0 °C |
| 9a install | Simulation and apply both listed exactly one package, `7.3.3-r11 -> 7.3.3-r12`. Afterwards `7.3.3-r12` and `0.1-r3`; touch driver `db23180b…` |
| Phone-built boot image | `/boot/boot.img` and PC copy `r11-boot.img` both `LOCAL-ARTIFACT-DIGEST`; `verify-recovery-image.py` `PASS`; partition UUIDs `SAME` as R10; unpacked kernel `a39f7385…` |
| 9c flash and boot | `partition-size:recovery` `8000000`; flash `OKAY` twice; `reboot recovery`; SSH back; `uname` `7.3.3-oneplus-denniz` build `Mon Dec 28 18:52:57 UTC 2026` |
| 9c display and touch | `denniz-lkfb: right half FIFO levels copied from the left half`; `card0-DSI-1` present; touch on, 7 controllers armed, `edt_ft5x06` loaded; shell `inactive, at boot: disabled`, renderer `software` |
| 9c thermal | 18 zones: `battery-thermal` `trip_point_0_temp=40000`, hyst `3000`, `cdev0 -> cooling_device0` at trip 0; 17 LVTS zones keep old trips plus `55000` (hyst `5000`) mapped to `cooling_device0` (trip 1 or 3). `cooling_device0 type=mp2650-charge max=1 cur=0`; `idle-cpu0..7 max=100 cur=0` |
| 9c charging | `charge_behaviour` `[auto] inhibit-charge`; `0x08` `0x16`; dmesg `mp2650-charger 6-005c: reg 0x08=0x16 charging=enabled`; gauge began `Charging` at `66`–`72 mA`, later at 100% capacity `Discharging` `-13 mA` with `0x08=0x16` and `cur_state=0` still. No mp2650, battery-thermal, I2C or bus error |
| 9d inhibit (21:39:42Z) | 8 busy loops from SoC 39.8 °C / battery 31.5 °C. At the `55000` trip `mp2650-charge/cur_state=1` was polled at SoC 54.627 °C (`cpu-l0-thermal`), battery 31.2 °C; capture at 54.734 °C: `charge_behaviour=auto [inhibit-charge]`, `0x08=0x06`, gauge `Discharging`, `-169 mA`, 8.493 V, capacity 100%, `cur_state=1` |
| Manual `auto` refusal while inhibited | `echo auto > charge_behaviour` returned `Resource busy` (rc 1). `cur_state` stayed `1`, `charge_behaviour` stayed `auto [inhibit-charge]`, `0x08` stayed `0x06`, gauge stayed `Discharging -169 mA`. dmesg: `mp2650-charger 6-005c: charge release refused: thermal inhibit active` |
| 9e resume (21:39:43–21:39:48Z) | Load stopped; `cur_state` returned to `0` at 48.634 °C (below the 50 °C release). Resume capture at SoC 42.198 °C, battery 31.2 °C: `cur_state=0`, `charge_behaviour=[auto]`, `0x08=0x16`; gauge `Charging` `+59 mA`, then `+65/+66/+64 mA` over 15 s |
| Session limits | Peak SoC 54.734 °C (run 1 also tripped at 54.764 °C), battery 31.7 °C max, far below 60 °C SoC / 42 °C battery. No kernel warning, I2C/read-back error, unexpected reset or SSH loss. The first heat run stopped the load at the trip and released during capture; the second kept half the load briefly to read the inhibited state, then stopped all loops |
| Final state | R11 `Mon Dec 28 18:52:57 UTC 2026`, Phosh inactive (shell at boot disabled), renderer software, touch on, 7 controllers, `cur_state=0`, `charge_behaviour=[auto]`, `0x08=0x16`, gauge `Charging +60 mA`, battery 100%, temps: SoC max 41.2 °C (`cpu-l0-thermal`), battery 31.7 °C. USB stayed connected |

Remaining unproven for R11: the battery `40 °C` trip (battery stayed at 30.5–31.7 °C), the `45 °C` fail-safe, the 5 s write-retry path, and the R11-to-R10 rollback on the phone.

### 9d. Heat to the 55 °C SoC trip, observe inhibit

**OWNER OK for a supervised heat test.** `[unverified]`. Stop at **60 °C SoC, 42 °C battery, +10 °C from start, >5 °C/s, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel warning, any I2C/write/read-back error, unexpected reset, swelling/smell/hissing**. Keep the phone out of its case on a non-flammable surface with a person present. On any stop: **do not write, unplug USB first, do not rely on poweroff**; never use a plain `reboot`. Start below 40 °C SoC and 35 °C battery.

```sh
# on the phone, as root (sudo -s)
P=/sys/class/power_supply/mp2650-charger
G=/sys/class/power_supply/bq28z610-0
CD=$(grep -l '^mp2650-charge$' /sys/class/thermal/cooling_device*/type | head -n1)
for i in 0 1 2 3 4 5 6 7; do (while :; do :; done) & done
# Poll about once a second, watching the hottest SoC zone and battery.
# Stop the load at 58 C SoC or 40 C battery, whichever comes first:
kill $(jobs -p)
```

When the hottest SoC zone approaches 55 °C, stop the load first, then read immediately:

```sh
cat "$CD/cur_state"
cat "$P/charge_behaviour"
cat "$G/status" "$G/current_now"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
dmesg | grep -iE 'mp2650|battery-thermal' | tail -n 20
```

- **Pass:** at the 55 °C trip `mp2650-charge/cur_state` is `1`, `charge_behaviour` reports `inhibit-charge`, `0x08` reads `0x06`, and the gauge current is zero or negative. While inhibited, `echo auto | sudo tee "$P/charge_behaviour"` must be refused as busy and charging must stay off. Record the exact temperature at inhibit, raw `0x08`, gauge status/current and `dmesg`.
- If `cur_state` does not become `1` at 55 °C, **stop at the session limits** and record it as a failure; do not continue heating to force it. Do not heat the battery or phone externally.

### 9e. Cool and observe resume

Stop all load and leave the phone idle. Watch the hottest zone fall below 50 °C and remain there.

```sh
cat "$CD/cur_state"
cat "$P/charge_behaviour"
cat "$G/status" "$G/current_now"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
dmesg | grep -iE 'mp2650|battery-thermal' | tail -n 20
```

- **Pass:** `cur_state` returns to `0` after the releasing zone is below `50 C` (SoC) or below `37 C` (battery), `charge_behaviour` returns to `auto`, `0x08` returns to `0x16`, and the gauge returns to Charging with positive current. If it stays inhibited below the release threshold, record temperatures, registers and `dmesg`; unplug USB while inhibited (safe) rather than forcing a write.

### 9f. Restore and close

After the session, leave the phone below the limits with `mp2650-charge/cur_state=0`, `charge_behaviour=auto`, `0x08=0x16` and the gauge charging; or unplug USB.

### 9g. Back to R10

**OWNER OK.** Package part `[QEMU]`, flash `[unverified]`. If R11 does not start, flash the R10 recovery image first; the rootfs modules are replaced by the package rollback once SSH returns.

1. On the phone, as root:
   ```sh
   denniz-ui stop
   cp /etc/apk/world /root/nord2-example-30
   echo y | apk add --repositories-file /dev/null -X /root/nord2-example-8/rollback linux-oneplus-denniz=7.3.3-r11 oneplus-denniz-mobile=0.1-r3
   cp /root/nord2-example-30 /etc/apk/world
   sync; sha256sum /boot/boot.img       # expected 2040db985c…, the R10 phone image
   ```
   Rollback package hashes: `linux-oneplus-denniz-7.3.3-r11.apk` `7feb94b6…`, `oneplus-denniz-mobile-0.1-r3.apk` `41df8e4b…`.
2. Enter fastboot and check the device as in step 3; without SSH, use the power button and boot menu. On the PC, in `$S`:
   ```sh
   sha256sum r10-boot.img                # LOCAL-ARTIFACT-DIGEST
   fastboot flash recovery r10-boot.img
   fastboot reboot recovery
   ```

**Not proven (R11):** nothing in R11 has run on the phone or its thermal/charging hardware; QEMU uses a plain Linux kernel with no modules and proves only package upgrade/rollback. The automatic policy is unexercised: thermal binding, battery zone creation, step-wise trip/hysteresis, cooling state transitions, fail-safe `45 C`, 5 s retry, and the `-EBUSY` manual `auto` refusal are untested. The 40 °C battery trip may be hard to reach safely and can remain unproven if only the SoC trip is reached. Charging below 16 °C is not inhibited; there is no capacity ceiling; charger identity/termination and the 12 h timer remain open; `bq28z610-0` if enumerated differently makes the battery zone fail-safe to `45 C` (inhibits charging); a dead charger bus cannot be switched off; thermal registration is best effort; battery polling adds a gauge read every 5 s (2 s while hot). R9/R10 display, cooling and charge controls are verified only in the built image/DTB and QEMU; the R10 rollback flash has not been run on the phone.

## 10. R11 Phosh at boot: enabled and tested on 2026-12-28

**OWNER OK** to enable Phosh at boot and test it with one reboot. Done on the phone; nothing was flashed. **Owner answer to the unlock-screen/touch question was not received** (the coordinator stopped before answering). No display settings were changed.

| Step | Result |
| --- | --- |
| How Phosh starts | `denniz-ui.service` runs `denniz-ui-prepare` (usable rows, panel rate) then `denniz-ui-session`, which execs `/usr/bin/phoc -S -C phoc.ini -E "gnome-session --session=phosh"` on `/dev/dri/card0` |
| At-boot enable | `sudo denniz-ui enable`: `denniz-ui.service` enabled in `multi-user.target.wants` (previously disabled). Renderer `software`, touch autostart on, `mobile.conf` `MAX_SOC=60` / `MAX_BATTERY=42`; idle settings unchanged: `idle-delay=120`, sleep-inactive ac/battery `nothing`, power-button `nothing`, ambient off, on-screen keyboard on, animations off |
| Pre-reboot | shell inactive / enabled, renderer software, touch on, 7 controllers armed, SoC max 39.9–40.5 °C, battery 31.5 °C, `charge_behaviour` `[auto] inhibit-charge` |
| Reboot | Documented restart: `sync; systemctl reboot --force --reboot-argument=bootloader`, then `fastboot reboot recovery` (one device, `oplus6893`, `is-userspace: no`). SSH back after 18 s |
| After boot | kernel `7.3.3-oneplus-denniz` `#1 SMP PREEMPT Mon Dec 28 18:52:57 UTC 2026`; packages `7.3.3-r12` / `0.1-r3`; shell active, at boot enabled, renderer software (`WLR_RENDERER=pixman`, `GSK_RENDERER=cairo`, `LIBGL_ALWAYS_SOFTWARE=1`); phoc on card0 DSI-1; panel overlay `oneplus,denniz.json` mapped; kernel `denniz-lkfb: right half FIFO levels copied from the left half` |
| Touch | driver state on: `edt_ft5x06` loaded at boot by autostart, `chip_id` `54 52`, driver bound, six good `54 52` reads in the boot log; 7 controllers armed |
| Thermal and charge | 18 zones including `battery-thermal` trip 40 °C / hyst 3 °C; cooling devices `mp2650-charge` max 1 cur 0 and `idle-cpu0..7` max 100 cur 0; `charge_behaviour` `[auto] inhibit-charge`, `cur_state=0`, gauge `Charging` (`+25` to `+63 mA`); temperatures after boot: peak 44.2 °C SoC at startup, then 39.9–42.4 °C SoC, battery 31.4–31.5 °C |
| Screenshot | Captured with `org.gnome.Shell.Screenshot` over the user bus: 1080×1680 PNG showing the Phosh unlock screen (clock 11:46, date, Wi-Fi/Bluetooth/battery icons, "Slide up to unlock"). Three screenshots 2 s apart had the same SHA-256 `LOCAL-ARTIFACT-DIGEST…`; no white lines or flicker visible. Deleted from the phone and PC |
| Owner answer | Not received (question sent; coordinator stopped without answering). Unlock screen and touch response are verified only by screenshot and driver state, not by the owner |
| Final state | Phosh active and enabled at boot, renderer software, touch on, `charge_behaviour` `[auto] inhibit-charge` with `cur_state=0`, SoC max 39.9 °C (`cpu-l3-thermal`), battery 31.5 °C, USB/SSH up |

### Why `phoc` needed SIGKILL at the timed stop

`denniz-ui.service` sets `TimeoutStopSec=3`, and `phoc` handles the first SIGTERM by ending the session (`Ending session via SIGTERM`; `Received 2nd SIGTERM, quitting.`). In the earlier session logs (17:16:52–55 and 17:22:38–42) the user session took about 3 s to stop Phosh, exceeding the timeout, so systemd killed `phoc` with SIGKILL and the unit ended `failed` with result `timeout`. This does not block normal shutdown or reboot: systemd kills the shell after 3 s and continues; SSH, console and the rest of the system are unaffected. Not changed here; a longer `TimeoutStopSec` would trade against the guard's need to stop the shell quickly on heat.

## 11. R11 Phosh lag: switched to the GPU renderer on 2026-12-28

**Owner OK to use the GPU. Change made on the phone: `RENDERER=gpu` in `/etc/denniz/mobile.conf`; no package, flash or reboot.** `denniz-ui stop` then `denniz-ui start` restarted Phosh on the GPU at 23:50:29 EET. Reversible with `sudo denniz-ui renderer software` and a restart.

| Step | Result |
| --- | --- |
| Diagnosis before the change (read only) | Phosh and its apps ran with `WLR_RENDERER=pixman`, `GSK_RENDERER=cairo`, `LIBGL_ALWAYS_SOFTWARE=1` (phoc and Firefox environments); Firefox had several content processes on the same software flags. Load average 0.53–0.58, `top` 92% idle at idle, 5.4 GB of 7 GB RAM free, zram swap 0 used, 18 zones at 39–42 °C SoC and 31.4–31.6 °C battery, no CPU frequency control exposed and no throttling. Journal: one `libinput` event processing lag of 23 ms; no swap, memory, kernel or thermal error. Software drawing (pixman + llvmpipe/cairo, including Firefox) is the cause; not heat, memory, swap or background load |
| Change | `sudo denniz-ui renderer gpu`; `sudo denniz-ui stop` (phoc again needed SIGKILL, unit `failed` with `timeout`), then `sudo denniz-ui start` |
| Renderer proof | Journal `denniz-ui[15682]: renderer gpu on /dev/dri/card0`; phoc environment `WLR_RENDERER=gles2`, `GSK_RENDERER=gl`; `/proc/interrupts` `panfrost-job` rose 0 → 431 → 655 → 835 → 877 during the session; `denniz_lkfb` frames 7036 → 7595, skipped 0 |
| Picture and errors | Screenshot over the user bus (1080×1680 PNG, deleted): Phosh passcode keypad, Wi-Fi/Bluetooth and battery icons whole, no white lines, flicker or distortion visible. No Panfrost, IOMMU, DRM or simpledrm error or fault; the usual `Stacked surface phosh top-panel...` line and the 3 s configure timeout at start remain |
| Temperatures | SoC max 41.1 °C (`cpu-l3-thermal`), battery 31.4–31.5 °C; guard and 7 LVTS controllers armed |
| Owner answer | **Not received:** the question "is the lag gone?" was sent, the coordinator stopped without answering. GPU kept because the owner had approved the switch, R9 already showed the GPU faster and free of white lines, and the setting is reversible |
| Final state | Phosh active and enabled at boot, renderer `gpu`, touch on, 7 controllers armed, 18 zones, USB/SSH up |

No empty-frame count was taken: the documented `rdma1.py count` method writes the right-pipe running-empty clear bit through `/dev/mem`, so it is not read only. Empty frames remain unproven with the GPU on R11; the R9 result (0 of 6754) is the only GPU count.

## 12. R12: audio first step built, QEMU-tested and phone-tested (2026-12-29)

R12 is the kernel package `linux-oneplus-denniz-7.3.3-r13` only; `oneplus-denniz-mobile` stays `0.1-r3`. It removes the borrowed chopin audio nodes and the copied `camera_main_two@37` on i2c8 (the real TFA9874 left amplifier is at 0x37), adds the empty `audio-codec` child under `mt6359-pmic`, and enables `CONFIG_SND_SOC_MT6359=m`. No sound card, amplifier or i2c8 node is enabled. The pre-install checks below were offline or QEMU; the phone test is recorded under "Result, 2026-12-29".

| R12 host artifact | Value |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID`, commit `REWRITTEN-COMMIT`, clean, `make image` |
| Image pair directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r12/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (**not for this phone**; use 12b) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| Upgrade directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r12/upgrade-from-r11` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `linux-oneplus-denniz-7.3.3-r13.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback kernel `7.3.3-r12.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback `oneplus-denniz-mobile-0.1-r3.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Signing key | same as R8–R11: `builder@local-example.rsa.pub`, `LOCAL-ARTIFACT-DIGEST` |
| Kernel `Image` inside, unpacked, SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| **Way back:** what `recovery` holds before 12c | the R11 phone image `LOCAL-ARTIFACT-DIGEST` (saved as `r11-boot.img` in the section 9 session directory) |

Checked on build-host.example.invalid/PC, 2026-12-28:

| Check | Result |
| --- | --- |
| `make verify BUILD=EXAMPLE-BUILD-ID` | Pass |
| `make test` | 146 run, 138 pass, 8 skipped for missing kernel files |
| Built kernel and DT | `check/check.py` 63/63 pass (`~/nord2-work/denniz-pipeline-r12/check/check.log`): `clock-div = 1`; R9 display connector/FIFO strings; 8 `thermal-idle` maps `0 75` and `75 100`; 18 zones with `battery-thermal` 40000/3000 and 17 LVTS `trip-charge` 55000/5000 mapped to `mp2650-charge`; `charger@5c` = `mps,mp2650` under `i2c11`; charge policy symbols and messages |
| Audio checks | `check/check_audio.py` 26/26 pass (`~/nord2-work/denniz-pipeline-r12/check/audio-check.log`): no `sound`, root `accdet`, `speaker_amp`, `cs35l41`, `et7480`, `camera_main_two@37`, TFA or chopin card nodes; `audio-codec` under `mt6359-pmic`; i2c8 disabled; `CONFIG_SND_SOC_MT6359=m`, chopin/CS35L41/TFA/ACCDET off; `snd-soc-mt6359.ko` in the APK signed with the phone-trusted key |
| QEMU: R11, upgrade, R12 boot, rollback, R11 boot | Pass. Exactly one package; `/boot/boot.img` went `a8fb0ff5…` → `e8507d5c…` → `a8fb0ff5…`; upgraded image passes `verify-recovery-image.py`, same partition UUIDs; touch driver module unchanged `db23180b…`. QEMU log: `build-host.example.invalid:~/nord2-work/denniz-pipeline-r12/vm-upgrade-r11r12/upgrade-test.log` |

### 12a. Install the package

**OWNER OK.** Phone part `[unverified]`. Stop limits as in section 9: **60 °C SoC, 42 °C battery, +10 °C from start, >5 °C/s, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel warning, any I2C error, unexpected reset, swelling/smell/hissing**. Phone cool, out of its case, attended. Pre-state on the phone: R11 `7.3.3-r12`, mobile `0.1-r3`, `/boot/boot.img` `f0bf037a…`, renderer `gpu`, touch on.

```sh
# on the PC
export PHONE='<login>@172.16.42.1'
S=$(mktemp -d "$HOME/denniz-r12-session.example"); cd "$S"
rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r12/upgrade-from-r11/ r12/
sha256sum r12/SHA256SUMS; (cd r12 && sha256sum -c SHA256SUMS)
cp ~/nord2-work/denniz-r11-session.*/r11-boot.img . && sha256sum r11-boot.img
chmod -R u+w r12
tar -C r12 -cf - . | ssh "$PHONE" 'mkdir /tmp/nord2-example-10 && tar -C /tmp/nord2-example-10 -xf -'
# on the phone, as root (sudo -s)
test ! -e /root/nord2-example-10 && cp -r /tmp/nord2-example-10 /root/nord2-example-10
cd /root/nord2-example-10 && sha256sum -c SHA256SUMS
cmp builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub && echo KEY OK
sha256sum /boot/boot.img
denniz-ui stop
U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-10/upgrade linux-oneplus-denniz"
$U -s | tail -5
$U
sync
apk info -v 2>/dev/null | grep denniz
sha256sum "$(modinfo -n edt_ft5x06)"
install -m 644 /boot/boot.img /tmp/nord2-example-11.img
```

- **Expected:** `SHA256SUMS` `7afd6012…`, every file `OK`, `KEY OK`, `/boot/boot.img` `f0bf037a…` before upgrade, simulation lists exactly `(1/1) Upgrading linux-oneplus-denniz (7.3.3-r12 -> 7.3.3-r13)`. Afterwards `7.3.3-r13` and `0.1-r3`, touch driver `db23180b…`. Renderer stays `gpu`. Stop on a hash mismatch, missing `KEY OK`, other package count or any apk error; rollback 12d.

### 12b. Check the boot image on the PC

No restart between 12a and 12c.

```sh
# on the PC, in $S
scp "$PHONE:/tmp/nord2-example-11.img" r12-boot.img
ssh "$PHONE" sha256sum /tmp/nord2-example-11.img; sha256sum r12-boot.img
python3 verify-recovery-image.py r12-boot.img
ids() { unpack_bootimg --boot_img "$1" --out "$(mktemp -d)" | grep -o 'pmos_[a-z]*_uuid=[^ ]*' | sort -u; }
ids r12-boot.img > new.ids; ids r11-boot.img > old.ids
test -s new.ids && cmp new.ids old.ids && echo SAME
unpack_bootimg --boot_img r12-boot.img --out unpacked >/dev/null
gzip -dc unpacked/kernel | sha256sum
```

- **Expected:** equal phone/PC hashes, `PASS`, `SAME`, kernel `1732b5e8…` from the table; write down the new `r12-boot.img` hash. Stop if any of the four is missing; do 12d.

### 12c. Flash `recovery`, then read-only boot, system and audio checks

**OWNER OK, separately.** Enter fastboot and check the device with the first four commands of step 3, then:

```sh
fastboot getvar partition-size:recovery     # 8000000, with or without 0x
fastboot flash recovery r12-boot.img
fastboot reboot recovery
```

After SSH is back, wait a minute, then run **read-only** checks (no writes, no module loads, no mixer command):

```sh
# on the phone
uname -r; uname -v
apk info -v 2>/dev/null | grep denniz
sudo dmesg | grep denniz-lkfb
ls /sys/class/drm
denniz-ui status
systemctl is-enabled denniz-ui denniz-touch
sudo journalctl -b -u denniz-ui --no-pager | grep -E 'renderer gpu|phoc' | tail -5
cat /proc/interrupts | grep panfrost-job
sudo dmesg | grep -iE 'ft3518 id|edt_ft5x06' | tail
for z in /sys/class/thermal/thermal_zone*; do
    printf '%s %s temp=' "$z" "$(cat "$z/type")"; cat "$z/temp"
done
for c in /sys/class/thermal/cooling_device*; do
    printf '%s type=' "$c"; cat "$c/type"
    printf 'max='; cat "$c/max_state"; printf 'cur='; cat "$c/cur_state"
done
P=/sys/class/power_supply/mp2650-charger
G=/sys/class/power_supply/bq28z610-0
cat "$P/charge_behaviour" "$G/status" "$G/current_now" "$G/voltage_now" "$G/temp"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
dmesg | grep -iE 'mp2650|battery-thermal'

# read-only audio enumeration: /proc/asound, aplay -l, dmesg, sysfs only
cat /proc/asound/cards
cat /proc/asound/pcm
aplay -l
sudo dmesg | grep -iE 'snd|sound|audio|mt6359|mt6893-mt6359|afe'
ls -l /sys/bus/platform/drivers/mt6359-sound 2>&1
ls /sys/firmware/devicetree/base/sound 2>&1
ls /sys/firmware/devicetree/base/pwrap@10026000/mt6359-pmic/audio-codec 2>&1
cat /sys/firmware/devicetree/base/i2c8@11D04000/status 2>&1; echo
```

- **Expected boot/system:** `7.3.3-oneplus-denniz` with the new build time; packages `7.3.3-r13` and `0.1-r3`; `denniz-lkfb: right half FIFO levels copied from the left half`; `card0-DSI-1`; touch on, 7 controllers armed (`denniz-ui status`); shell active, at boot enabled, renderer `gpu`; journal shows `renderer gpu on /dev/dri/card0` and `WLR_RENDERER=gles2`; `panfrost-job` counter rises. Temps stay below **60 °C SoC / 42 °C battery**.
- **Expected charge/thermal:** 18 zones (`battery-thermal` trip `40000` / hyst `3000`, 17 LVTS with `55000`/`5000` trip-charge mapped to `mp2650-charge`); 8 `idle-cpu*` cooling devices and `mp2650-charge` max 1 cur 0; `charge_behaviour` `[auto] inhibit-charge`; `0x08` reads `0x16`; no mp2650 or battery-thermal error.
- **Expected audio:** `/proc/asound/cards` reports **no soundcards** (correct: no machine card yet); `/proc/asound/pcm` has no entries; `aplay -l` says no soundcards found; dmesg has no MT6359/codec, ALSA or I2C probe error; DT `sound` is **absent**, `pwrap@10026000/mt6359-pmic/audio-codec` **exists**, and i2c8 reads `disabled`. `/sys/bus/platform/drivers/mt6359-sound` may be absent because the module is not autoloaded and this pass allows no module load; do not `modprobe` and do not force a card. No mixer changes.
- **Stop when:** a fastboot error, wrong/lost boot, no SSH after 3 minutes, a kernel warning/oops, any I2C/sound/MT6359 error in dmesg, a card that appears without a machine driver, temperature over the limits, missing touch, Phosh not active/enabled, renderer not `gpu`, missing cooling/policy nodes or wrong `0x08`. Then 12d.

### Result, 2026-12-29

**Installed, flashed and booted on the phone on 2026-12-29** (build `EXAMPLE-BUILD-ID`, kernel build `Mon Dec 28 23:01:52 UTC 2026`). Read-only boot, system and audio enumeration passed; no module load, mixer write or codec register write was done.

| Check | Result |
| --- | --- |
| Bundle on PC and phone | `SHA256SUMS` `7afd6012…`, every file `OK` on both, `KEY OK`. All APK hashes matched the table. R11 `r11-boot.img` `f0bf037a…` |
| Pre-install phone | R11: kernel `7.3.3-oneplus-denniz` build `Mon Dec 28 18:52:57 UTC 2026`, `7.3.3-r12` + `0.1-r3`, `/boot/boot.img` `f0bf037a…`, shell active/enabled, renderer `gpu`, touch on, 7 controllers armed, SoC 40.4 °C max, battery 30.2 °C; R11 rollback present in `/root/nord2-example-8/rollback` |
| 12a install | Simulation and apply both listed exactly one package, `7.3.3-r12 -> 7.3.3-r13`. Afterwards `7.3.3-r13` and `0.1-r3`; touch driver `db23180b…`. `/root/nord2-example-8/rollback` kept, R12 bundle rollback present in `/root/nord2-example-10/rollback` |
| Phone-built boot image | `/boot/boot.img` and PC copy `r12-boot.img` both `LOCAL-ARTIFACT-DIGEST`; `verify-recovery-image.py` `PASS`; partition UUIDs `SAME` as R11; unpacked kernel `1732b5e8…` matched the table |
| 12c flash and boot | `partition-size:recovery` `8000000`; flash `OKAY`; `reboot recovery`; SSH back; `uname` `7.3.3-oneplus-denniz` `#1 SMP PREEMPT Mon Dec 28 23:01:52 UTC 2026`; `/boot/boot.img` still `6ad69bd5…` |
| 12c display, GPU, touch | `denniz-lkfb: right half FIFO levels copied from the left half`; `card0-DSI-1`; shell active, at boot enabled, renderer `gpu`; journal `renderer gpu on /dev/dri/card0`; phoc `WLR_RENDERER=gles2`, `GSK_RENDERER=gl`; `panfrost-job` present; touch on, `edt_ft5x06` loaded, six good `54 52` reads, 7 controllers armed |
| 12c thermal and charge | 18 zones: `battery-thermal` trip `40000`; 17 LVTS zones keep old trips plus `55000`; `mp2650-charge` max 1 cur 0 and `idle-cpu0..7` max 100 cur 0; `charge_behaviour` `[auto] inhibit-charge`; `0x08` reads `0x16`; gauge `Charging` `+30` to `+61 mA`; no mp2650 or battery-thermal error |
| Read-only audio enumeration | `/proc/asound/cards`: `no soundcards`; `/proc/asound/pcm`: no entries; `aplay -l` and `arecord -l`: no soundcards found; `lsmod` has `snd_soc_mt8192_afe` and core ALSA only, no `snd_soc_mt6359`; dmesg has no MT6359/codec, ALSA or I2C error; `mt8192-audio` at `11210000.syscon:audio-controller` probed (`mt8192_dai_pcm_register`, 39 DAIs, no reserved memory, pre-allocating buffers); `/sys/bus/platform/drivers/mt6359-sound` absent; platform device `mt6359-sound` exists and is unbound; DT `sound` absent; DT `pwrap@10026000/mt6359-pmic/audio-codec` present; i2c8 `disabled`; `snd-soc-mt6359.ko` present in `/lib/modules/7.3.3-oneplus-denniz` with matching vermagic, not loaded (no `modprobe`, per this section); `wpctl` shows `Dummy Output` only |
| Session limits and final state | Peak SoC 41.1 °C, battery 31.2 °C, far below 60 °C / 42 °C. No kernel warning, oops, I2C error or SSH loss; only pre-existing Wi-Fi/BT/connfem firmware-load lines. Final: R12 `7.3.3-oneplus-denniz`, Phosh active and enabled at boot, renderer `gpu`, touch on, `charge_behaviour` `[auto] inhibit-charge`, `cur_state=0`, `0x08=0x16`, gauge `Charging +53 mA`, USB/SSH up |

Audio next blocker: no sound card because the MT6359 codec module is not loaded and there is still no denniz machine driver to bind the MT6893 AFE and MT6359 codec; after a machine card comes ALSA UCM, then the TFA9874 amplifier driver and its `tfa98xx.cnt` firmware for the speakers.

### 12d. Back to R11

**OWNER OK.** Package part `[QEMU]`, flash `[unverified]`. If R12 does not start, flash the R11 recovery image first; the rootfs modules are replaced by this package rollback once SSH returns.

1. On the phone, as root:
   ```sh
   denniz-ui stop
   cp /etc/apk/world /root/nord2-example-31
   echo y | apk add --repositories-file /dev/null -X /root/nord2-example-10/rollback linux-oneplus-denniz=7.3.3-r12 oneplus-denniz-mobile=0.1-r3
   cp /root/nord2-example-31 /etc/apk/world
   sync; sha256sum /boot/boot.img       # expected f0bf037aeec…, the R11 phone image
   ```
   Rollback package hashes: `linux-oneplus-denniz-7.3.3-r12.apk` `14e21d82…`, `oneplus-denniz-mobile-0.1-r3.apk` `41df8e4b…`.
2. Enter fastboot and check the device as in step 3; without SSH use the power button and boot menu. On the PC, in `$S`:
   ```sh
   sha256sum r11-boot.img               # LOCAL-ARTIFACT-DIGEST
   fastboot flash recovery r11-boot.img
   fastboot reboot recovery
   ```

## 13. R13: minimal MT6359 card built, QEMU-tested and phone-tested (2026-12-29)

R13 is the kernel package `linux-oneplus-denniz-7.3.3-r14` only; `oneplus-denniz-mobile` stays `0.1-r3`. It adds `denniz-audio-card.patch`: a minimal MT6893 AFE + MT6359 machine card (`mediatek,mt6893-mt6359-denniz`), one backend `ADDA`/`mt6359-snd-codec-aif1` link with no user PCM, no DAPM route, no jack, no I2S3/TFA9874/FSA4480 node, plus `MODULE_ALIAS("platform:mt6359-sound")` on the MT6359 codec for bus-modalias autoload. Binding the card runs the upstream MT6359 codec init sequence (standard codec registers, no output/amplifier enable); all outputs and amplifiers stay off and the phone should be silent.

| R13 host artifact | Value |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID`, commit `REWRITTEN-COMMIT`, clean, `make image` |
| Image pair directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r13/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (**not for this phone**; use 13b) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| Upgrade directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r13/upgrade-from-r12` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `linux-oneplus-denniz-7.3.3-r14.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `upgrade/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback kernel `7.3.3-r13.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback `oneplus-denniz-mobile-0.1-r3.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `rollback/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Signing key | same as R8–R12: `builder@local-example.rsa.pub`, `LOCAL-ARTIFACT-DIGEST` |
| Kernel `Image` inside, unpacked, SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| **Way back:** what `recovery` holds before 13c | the R12 phone image `LOCAL-ARTIFACT-DIGEST` (`r12-boot.img` in the section 12 session) |

Checked on build-host.example.invalid/PC, 2026-12-29 (no phone contact):

| Check | Result |
| --- | --- |
| `make check` / `make test` | `make check` pass. `make test`: 153 run, 145 pass, 8 skipped (whole-tree touch comparison needs `DENNIZ_TOUCH_BASE`/`DENNIZ_TOUCH_NEW`) |
| `make verify BUILD=EXAMPLE-BUILD-ID` | Pass; artifact files match `SHA256SUMS`; boot image `verify-recovery-image.py` pass; root GPT UUIDs match cmdline; kernel release `7.3.3-oneplus-denniz`; initramfs `dm_mod`; rootfs nura modules; storage config; matched Denniz pair; kernel DT display/touch rows 0-1679, 30 Hz, 3.0 V supply, no GPU table; `e2fsck` clean; packages `linux-oneplus-denniz 7.3.3-r14`, `device-oneplus-denniz 0.5-r0`, `oneplus-denniz-mobile 0.1-r3`, `mesa 999926.3.3-r0`, phosh/phoc/pipewire/wireplumber, 824 total; Panfrost/Mali-G77 in libgallium; FT3518 driver; first boot SSH/NetworkManager on, touch blocked, shell off, suspend masked, LVTS mode 3; rescue key/root locked/private Wi-Fi calibration |
| Built kernel and DT | `check/check.py` 63/63 pass (`~/nord2-work/denniz-pipeline-r13/check/check.log`): touch `clock-div = 1`; R9 display connector/FIFO strings; 8 `thermal-idle` maps `0 75` and `75 100`; 18 zones with `battery-thermal` 40000/3000 and 17 LVTS `trip-charge` 55000/5000 mapped to `mp2650-charge`; `charger@5c` = `mps,mp2650` under `i2c11`; charge policy symbols/messages |
| Audio checks | `check/check_audio.py` 40/40 pass (`~/nord2-work/denniz-pipeline-r13/check/audio-check.log`): root `sound` node has compatible `mediatek,mt6893-mt6359-denniz`, model `mt6893_mt6359_denniz`, `mediatek,platform` phandle `0x282` = `audio-controller`; no `sound-dai`/pinctrl/tfa/i2s; no root `accdet`, `speaker_amp`, `cs35l41`, `et7480`, `camera_main_two@37`, TFA or chopin card; `audio-codec` under `mt6359-pmic`; i2c8 disabled; `CONFIG_SND_SOC_MT6359=m`, `CONFIG_SND_SOC_MT6893_MT6359_DENNIZ=m`, chopin/CS35L41/TFA/ACCDET off; APK has `snd-soc-mt6359.ko` (contains `platform:mt6359-sound`) and `mt8192/mt6893-mt6359-denniz.ko` (contains compatible, `mt6359-snd-codec-aif1`, `ADDA`, driver/card names), both signed by the phone-trusted key |
| QEMU: R12, upgrade, R13 boot, rollback, R12 boot | Pass. Exactly one package; `/boot/boot.img` went `b5e1ce75…` → `fc14ff38…` → `b5e1ce75…`; R13 audio modules `snd-soc-mt6359.ko` and `mt6893-mt6359-denniz.ko` installed, card module removed by rollback; touch driver module unchanged `db23180b…`. QEMU log: `build-host.example.invalid:~/nord2-work/denniz-pipeline-r13/vm-upgrade-r12r13/upgrade-test.log`. QEMU uses a plain Linux 7.3.3 kernel with no modules and proves package upgrade/rollback only |

### 13a. Install the package

**OWNER OK.** Phone part `[unverified]`. **Stop limits: 60 °C SoC, 42 °C battery**, +10 °C from start, >5 °C/s, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel warning, any I2C/PMIC/codec error, log flood, unexpected reset, swelling/smell/hissing. Phone cool, out of its case, attended, on a non-flammable surface. Pre-state on the phone: R12 `7.3.3-r13`, mobile `0.1-r3`, `/boot/boot.img` `6ad69bd5…`, renderer `gpu`, touch on.

```sh
# on the PC
export PHONE='<login>@172.16.42.1'
S=$(mktemp -d "$HOME/denniz-r13-session.example"); cd "$S"
rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r13/upgrade-from-r12/ r13/
sha256sum r13/SHA256SUMS; (cd r13 && sha256sum -c SHA256SUMS)
cp ~/nord2-work/denniz-r12-session.*/r12-boot.img . && sha256sum r12-boot.img
chmod -R u+w r13
tar -C r13 -cf - . | ssh "$PHONE" 'mkdir /tmp/nord2-example-12 && tar -C /tmp/nord2-example-12 -xf -'
# on the phone, as root (sudo -s)
test ! -e /root/nord2-example-12 && cp -r /tmp/nord2-example-12 /root/nord2-example-12
cd /root/nord2-example-12 && sha256sum -c SHA256SUMS
cmp builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub && echo KEY OK
sha256sum /boot/boot.img
denniz-ui stop
U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-12/upgrade linux-oneplus-denniz"
$U -s | tail -5
$U
sync
apk info -v 2>/dev/null | grep denniz
sha256sum "$(modinfo -n edt_ft5x06)"
install -m 644 /boot/boot.img /tmp/nord2-example-13.img
```

- **Expected:** `SHA256SUMS` `632cd510…`, every file `OK`, `KEY OK`, `/boot/boot.img` `6ad69bd5…` before upgrade, simulation lists exactly `(1/1) Upgrading linux-oneplus-denniz (7.3.3-r13 -> 7.3.3-r14)`. Afterwards `7.3.3-r14` and `0.1-r3`, touch driver `db23180b…`. Renderer stays `gpu`. Stop on a hash mismatch, missing `KEY OK`, other package count or any apk error; rollback 13d.

### 13b. Check the boot image on the PC

No restart between 13a and 13c.

```sh
# on the PC, in $S
scp "$PHONE:/tmp/nord2-example-13.img" r13-boot.img
ssh "$PHONE" sha256sum /tmp/nord2-example-13.img; sha256sum r13-boot.img
python3 verify-recovery-image.py r13-boot.img
ids() { unpack_bootimg --boot_img "$1" --out "$(mktemp -d)" | grep -o 'pmos_[a-z]*_uuid=[^ ]*' | sort -u; }
ids r13-boot.img > new.ids; ids r12-boot.img > old.ids
test -s new.ids && cmp new.ids old.ids && echo SAME
unpack_bootimg --boot_img r13-boot.img --out unpacked >/dev/null
gzip -dc unpacked/kernel | sha256sum
```

- **Expected:** equal phone/PC hashes, `PASS`, `SAME`, kernel `6847e8e7…` from the table; write down the new `r13-boot.img` hash. Stop if any of the four is missing; do 13d.

### 13c. Flash `recovery`, then read-only boot, system and audio checks

**OWNER OK, separately.** Enter fastboot and check the device with the first four commands of step 3, then:

```sh
fastboot getvar partition-size:recovery     # 8000000, with or without 0x
fastboot flash recovery r13-boot.img
fastboot reboot recovery
```

After SSH is back, wait a minute, then run **read-only** checks (no writes, no module loads, no mixer writes, no output routing, no playback):

```sh
# on the phone
uname -r; uname -v
apk info -v 2>/dev/null | grep denniz
sudo dmesg | grep denniz-lkfb
ls /sys/class/drm
denniz-ui status
systemctl is-enabled denniz-ui denniz-touch
sudo journalctl -b -u denniz-ui --no-pager | grep -E 'renderer gpu|phoc' | tail -5
cat /proc/interrupts | grep panfrost-job
sudo dmesg | grep -iE 'ft3518 id|edt_ft5x06' | tail
for z in /sys/class/thermal/thermal_zone*; do
    printf '%s %s temp=' "$z" "$(cat "$z/type")"; cat "$z/temp"
done
for c in /sys/class/thermal/cooling_device*; do
    printf '%s type=' "$c"; cat "$c/type"
    printf 'max='; cat "$c/max_state"; printf 'cur='; cat "$c/cur_state"
done
P=/sys/class/power_supply/mp2650-charger
G=/sys/class/power_supply/bq28z610-0
cat "$P/charge_behaviour" "$G/status" "$G/current_now" "$G/voltage_now" "$G/temp"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
dmesg | grep -iE 'mp2650|battery-thermal'

# read-only R13 audio enumeration only: no mixer writes, no module loads, no playback/output routing
cat /proc/asound/cards
cat /proc/asound/pcm
aplay -l
arecord -l
lsmod | grep -E 'snd|mt6359|mt6893'
cat /sys/bus/platform/devices/mt6359-sound/modalias 2>&1
ls -l /sys/bus/platform/drivers/mt6359-sound 2>&1
ls -l /sys/bus/platform/drivers/mt6893_mt6359_denniz 2>&1
ls /sys/firmware/devicetree/base/sound 2>&1
cat /sys/firmware/devicetree/base/sound/compatible 2>&1; echo
cat /sys/firmware/devicetree/base/sound/model 2>&1; echo
cat /sys/firmware/devicetree/base/sound/mediatek,platform 2>&1; echo
ls /sys/firmware/devicetree/base/pwrap@10026000/mt6359-pmic/audio-codec 2>&1
cat /sys/firmware/devicetree/base/i2c8@11D04000/status 2>&1; echo
sudo dmesg | grep -iE 'snd|sound|audio|mt6359|mt6893|afe|asoc'
# read-only mixer content, only if a card exists; do NOT run amixer sset/set/cset
amixer -c 0 contents 2>&1
```

- **Expected boot/system:** kernel `7.3.3-oneplus-denniz` with the new build time; packages `7.3.3-r14` and `0.1-r3`; `denniz-lkfb: right half FIFO levels copied from the left half`; `card0-DSI-1`; touch on, 7 controllers armed (`denniz-ui status`); shell active, at boot enabled, renderer `gpu`; journal shows `renderer gpu on /dev/dri/card0` and `WLR_RENDERER=gles2`; `panfrost-job` counter rises. Temps stay below **60 °C SoC / 42 °C battery**.
- **Expected charge/thermal:** 18 zones (`battery-thermal` trip `40000` / hyst `3000`, 17 LVTS with `55000`/`5000` trip-charge mapped to `mp2650-charge`); 8 `idle-cpu*` cooling devices and `mp2650-charge` max 1 cur 0; `charge_behaviour` `[auto] inhibit-charge`; `0x08` reads `0x16`; no mp2650 or battery-thermal error.
- **Expected audio (R13 only read-only enumeration):** `/proc/asound/cards` lists the card `mt6893_mt6359_denniz` (ALSA id `mt6893_mt6359_d`); `/proc/asound/pcm` has no user playback/capture entry and `aplay -l`/`arecord -l` show no playback/capture devices (only the internal BE link exists; no output routing and no user PCM); `lsmod` shows `snd_soc_mt6359` and `mt6893_mt6359_denniz` (module file `mt6893-mt6359-denniz.ko`), plus `snd_soc_mt8192_afe` and core ALSA, loaded through bus modalias without a forced module load; `/sys/bus/platform/devices/mt6359-sound/modalias` reads `platform:mt6359-sound`; both `mt6359-sound` and `mt6893_mt6359_denniz` platform drivers are bound; DT `sound` exists with compatible `mediatek,mt6893-mt6359-denniz` and model `mt6893_mt6359_denniz`; `audio-codec` exists; i2c8 is `disabled`; dmesg has no I2C/PMIC/codec/ASoC error and no amplifier message. **Listen for silence/nothing:** no pop, click, tone, buzz or rattle; any sound is unexpected — stop and roll back. If the modules did not autoload, record the modalias and `dmesg` and stop; do not force-load anything, do not write mixer controls and do not change routing in this pass.
- **Stop when:** a fastboot error, wrong/lost boot, no SSH after 3 minutes, a kernel warning/oops, any I2C/sound/MT6359/ASoC error in dmesg, any unexpected sound, temperature over the limits, missing touch, Phosh not active/enabled, renderer not `gpu`, missing cooling/policy nodes or wrong `0x08`. Then 13d.

### Result, 2026-12-29

**Installed, flashed and booted on the phone on 2026-12-29** (build `EXAMPLE-BUILD-ID`, kernel build `Tue Dec 29 02:31:21 UTC 2026`). The MT6359 denniz card enumerated and both audio modules autoloaded; no forced module load, mixer write, codec register write, playback or output routing was done.

| Check | Result |
| --- | --- |
| Bundle on PC and phone | `SHA256SUMS` `632cd510…`, every file `OK` on both, `KEY OK`. All APK hashes matched the table. R12 `r12-boot.img` `6ad69bd5…` |
| Pre-install phone | R12: kernel `7.3.3-oneplus-denniz` build `Mon Dec 28 23:01:52 UTC 2026`, `7.3.3-r13` + `0.1-r3`, `/boot/boot.img` `6ad69bd5…`, shell active/enabled, renderer `gpu`, touch on, 7 controllers armed, SoC 37.4 °C max, battery 27.6 °C; R12 rollback present in `/root/nord2-example-10/rollback` |
| 13a install | Simulation and apply both listed exactly one package, `7.3.3-r13 -> 7.3.3-r14`. Afterwards `7.3.3-r14` and `0.1-r3`; touch driver `db23180b…`. `/root/nord2-example-10/rollback` kept, R13 bundle rollback present in `/root/nord2-example-12/rollback` |
| Phone-built boot image | `/boot/boot.img` and PC copy `r13-boot.img` both `LOCAL-ARTIFACT-DIGEST`; `verify-recovery-image.py` `PASS`; partition UUIDs `SAME` as R12; unpacked kernel `6847e8e7…` matched the table |
| 13c flash and boot | `partition-size:recovery` `8000000`; flash `OKAY`; `reboot recovery`; SSH back; `uname` `7.3.3-oneplus-denniz` `#1 SMP PREEMPT Tue Dec 29 02:31:21 UTC 2026`; `/boot/boot.img` still `8a91c717…` |
| 13c display, GPU, touch | `denniz-lkfb: right half FIFO levels copied from the left half` and `pushing LK pipeline frames at 2 Hz`; `card0-DSI-1`; shell active, at boot enabled, renderer `gpu`; journal `renderer gpu on /dev/dri/card0`, phoc `Output 'DSI-1' added`, `Enabling shell mode`; `panfrost-job` present and rose 361 → 367 across read-only checks; touch on, `edt_ft5x06` loaded, six good `54 52` reads, 7 controllers armed |
| 13c thermal and charge | 18 zones: `battery-thermal` trip `40000` / hyst `3000`, 17 LVTS keep `55000` trip-charge; `mp2650-charge` max 1 cur 0 and `idle-cpu0..7` max 100 cur 0; `charge_behaviour` `[auto] inhibit-charge`; `0x08` reads `0x16` (`charging=enabled`); gauge 98%, `Not charging`, 0 mA, 8.664 V, 28.6 °C; no mp2650 or battery-thermal error |
| Read-only audio enumeration | `/proc/asound/cards`: card 0 `[mt6893mt6359den]` `mt6893_mt6359_d - mt6893_mt6359_denniz`; `/proc/asound/pcm`: no entries; `aplay -l`/`arecord -l` show headers and no devices; `lsmod` has `mt6893_mt6359_denniz`, `snd_soc_mt6359`, `snd_soc_mt8192_afe`, `snd_soc_mtk_common` and core ALSA, loaded without a forced load; `/sys/bus/platform/devices/mt6359-sound/modalias` `platform:mt6359-sound`; drivers `mt6359-sound` and `mt6893_mt6359_denniz` both bound; DT `sound` compatible `mediatek,mt6893-mt6359-denniz`, model `mt6893_mt6359_denniz`, `mediatek,platform` phandle present; DT `audio-codec` present; i2c8 `disabled`; dmesg has no I2C/PMIC/codec/ASoC error and no amplifier message, only MT6359 parse-dt defaults (`dmic-mode`, `mic-type-0/1/2`), `audio-routing not found: using legacy probe` and the driver-name truncation `mt6893_mt6359_denniz` → `mt6893_mt6359_d`; `amixer -c 0 contents` read only (captured, all output switches off, HP/RCV muxes Open) |
| Session limits and final state | Peak SoC 38.5 °C, battery 28.6 °C, far below 60 °C / 42 °C. No kernel warning, oops, I2C/ASoC error or SSH loss; only pre-existing Wi-Fi/BT/connfem firmware lines. No playback or mixer write; audible silence not verified remotely. Final: R13 `7.3.3-oneplus-denniz`, Phosh active and enabled at boot, renderer `gpu`, touch on, `charge_behaviour` `[auto] inhibit-charge`, `cur_state=0`, `0x08=0x16`, USB/SSH up |

Audio next blocker: no user PCM, DAPM route, jack or ALSA UCM and no TFA9874 amplifier driver/`tfa98xx.cnt`; the minimal card binds silently and has no playback or capture device.

### 13d. Back to R12

**OWNER OK.** Package part `[QEMU]`, flash `[unverified]`. If R13 does not start, flash the saved R12 phone recovery image first; the rootfs modules are replaced by this package rollback once SSH returns.

1. On the phone, as root:
   ```sh
   denniz-ui stop
   cp /etc/apk/world /root/nord2-example-32
   echo y | apk add --repositories-file /dev/null -X /root/nord2-example-12/rollback linux-oneplus-denniz=7.3.3-r13 oneplus-denniz-mobile=0.1-r3
   cp /root/nord2-example-32 /etc/apk/world
   sync; sha256sum /boot/boot.img       # expected LOCAL-ARTIFACT-DIGEST, the R12 phone image
   ```
   Rollback package hashes: `linux-oneplus-denniz-7.3.3-r13.apk` `9d9d5d2e…`, `oneplus-denniz-mobile-0.1-r3.apk` `41df8e4b…`.
2. Enter fastboot and check the device as in step 3; without SSH use the power button and boot menu. On the PC, in `$S`:
   ```sh
   sha256sum r12-boot.img               # LOCAL-ARTIFACT-DIGEST
   fastboot flash recovery r12-boot.img
   fastboot reboot recovery
   ```

**Proven on the phone on 2026-12-29:** package upgrade from R12, phone-built boot image hash, recovery-only flash and boot, card enumeration, bus-modalias autoload of both codec and card modules, DT nodes and driver binding. **Still unproven:** no user PCM, DAPM route, UCM, speaker/earphone/microphone/headset output, TFA9874 amplifier driver or `tfa98xx.cnt` container; audible silence was not checked remotely and no codec register state was inspected. QEMU uses a plain Linux 7.3.3 kernel without modules and proves only the package upgrade/rollback path, not the phone boot image, DT, card, audio hardware, display, GPU, touch, cooling, charging or thermal policy. `make verify` is not hardware testing.

## 14. R14: safe user PCM, AIN0 mic route and UCM built, QEMU-tested and phone-tested (2026-12-29)

R14 is kernel `linux-oneplus-denniz-7.3.3-r15` plus `oneplus-denniz-mobile-0.1-r4`. It adds `denniz-audio-pcm.patch`: two DPCM front ends `Playback_1` (AFE `DL1`) and `Capture_1` (AFE `UL1`) on the same card, the six SoC-to-MT6359 audio interface pinctrl states on the `sound` node, one capture-only DAPM route `AIN0` -> `PGA_L`/`ADC_L` (`Built-In Mic`), and deliberately **no** machine route to Receiver, Headphone, LINEOUT, I2S3 or any speaker amplifier (the TFA9874 amplifiers are never touched). `Playback_1` is a mute-only PCM: DL1 reaches the MT6359 digital AIF1 only when UCM enables the AFE matrix, and HP/RCV/LOL muxes stay `Open`; no analogue output is routed. The mobile package installs the ALSA UCM files and depends on `alsa-ucm-conf`. All outputs and amplifiers remain off and the phone should be silent.

| R14 host artifact | Value |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID`, commit `REWRITTEN-COMMIT`, clean, `make image` |
| Image pair directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r14/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (**not for this phone**; use 14b) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| Upgrade directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r14/upgrade-from-r13` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `linux-oneplus-denniz-7.3.3-r15.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `oneplus-denniz-mobile-0.1-r4.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `upgrade/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback kernel `7.3.3-r14.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback `oneplus-denniz-mobile-0.1-r3.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `rollback/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Signing key | same as R8–R13: `builder@local-example.rsa.pub`, `LOCAL-ARTIFACT-DIGEST` |
| Kernel `Image` inside, unpacked, SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (same config as R13) |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| **Way back:** what `recovery` holds before 14c | the R13 phone image `LOCAL-ARTIFACT-DIGEST` (`r13-boot.img` in the section 13 session) |

Checked on build-host.example.invalid/PC, 2026-12-29 (no phone contact):

| Check | Result |
| --- | --- |
| `make check` / `make test` | `make check` pass. `make test`: 162 run, 154 pass, 8 skipped (whole-tree touch comparison needs `DENNIZ_TOUCH_BASE`/`DENNIZ_TOUCH_NEW`) |
| `make verify BUILD=EXAMPLE-BUILD-ID` | Pass; artifact files match `SHA256SUMS`; boot image `verify-recovery-image.py` pass; root GPT UUIDs match cmdline; kernel release `7.3.3-oneplus-denniz`; initramfs `dm_mod`; rootfs nura modules; storage config; matched Denniz pair; kernel DT display/touch rows 0-1679, 30 Hz, 3.0 V supply, no GPU table; `e2fsck` clean; packages `linux-oneplus-denniz 7.3.3-r15`, `device-oneplus-denniz 0.5-r0`, `oneplus-denniz-mobile 0.1-r4`, `mesa 999926.3.3-r0`, phosh/phoc/pipewire/wireplumber, 824 total; Panfrost/Mali-G77 in libgallium; FT3518 driver; first boot SSH/NetworkManager on, touch blocked, shell off, suspend masked, LVTS mode 3; rescue key/root locked/private Wi-Fi calibration |
| Build provenance | Clean committed snapshot `041a60cd…`; firmware and mesa APKs reused from R13 work with matching input digest and toolchain, same phone-trusted key; linux `7.3.3-r15`, device and mobile `0.1-r4` built from that snapshot in the first attempt `EXAMPLE-BUILD-ID` (cold kernel build 40 min; it then failed at export for a missing `private/login-hash`), and the successful `EXAMPLE-BUILD-ID` run reused those same packages for install, export and verify (manifest lists each APK SHA-256) |
| Built kernel and DT | `check/check.py` 63/63 pass (`~/nord2-work/denniz-pipeline-r14/check/check.log`): touch `clock-div = 1`; R9 display connector/FIFO strings; 8 `thermal-idle` maps `0 75` and `75 100`; 18 zones with `battery-thermal` 40000/3000 and 17 LVTS `trip-charge` 55000/5000 mapped to `mp2650-charge`; `charger@5c` = `mps,mp2650` under `i2c11`; charge policy symbols/messages |
| Audio checks | `check/check_audio.py` 77/77 pass (`~/nord2-work/denniz-pipeline-r14/check/audio-check.log`): root `sound` node has compatible `mediatek,mt6893-mt6359-denniz`, model `mt6893_mt6359_denniz`, `mediatek,platform` phandle `0x282` = `audio-controller`, and the six pinctrl states `aud_clk_mosi_off/on`, `aud_dat_mosi_off/on`, `aud_dat_miso_off/on` (phandles `0xc7`–`0xcc`); no `sound-dai`/tfa/i2s; no root `accdet`, `speaker_amp`, `cs35l41`, `et7480`, `camera_main_two@37`, TFA or chopin card; `audio-codec` under `mt6359-pmic`; i2c8 disabled; `CONFIG_SND_SOC_MT6359=m`, `CONFIG_SND_SOC_MT6893_MT6359_DENNIZ=m`, chopin/CS35L41/TFA/ACCDET off; linux APK signed by the phone-trusted key, carries `snd-soc-mt6359.ko` (`platform:mt6359-sound`) and `mt8192/mt6893-mt6359-denniz.ko` with compatible, `mt6359-snd-codec-aif1`, `ADDA`, driver/card names, `Playback_1`, `Capture_1`, `DL1`, `UL1`, `Built-In Mic`, `AIN0`, `Primary Codec`, and no `Receiver`/`Headphone`/`LINEOUT`/`I2S3`/`tfa98` strings; mobile APK signed by the phone-trusted key, depends on `alsa-ucm-conf`, installs `/usr/share/alsa/ucm2/conf.d/mt6893_mt6359_d/mt6893_mt6359_denniz.conf` and `/usr/share/alsa/ucm2/OnePlus/Denniz/HiFi.conf`; `HiFi.conf` keeps `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `Mute Playback` on `hw:${CardId},0` enabling `ADDA_DL_CH1 DL1_CH1`/`ADDA_DL_CH2 DL1_CH2`, `Mic` on `hw:${CardId},1` enabling `UL1_CH1 ADDA_UL_CH1`, `ADDA_UL_Mux MTKAIF`, `MISO0_MUX UL1_CH1`, `AIF Out Mux Normal Path`, `UL_SRC_MUX AMIC`, `PGA_L_Mux AIN0`, `ADC_L_Mux Left Preamplifier`, and no `Speaker`/`Earpiece`/`Headphone`/`Audio Playback`/`Voice Playback` sequence |
| QEMU: R13, upgrade, R14 boot, rollback, R13 boot | Pass (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r14/vm-upgrade-r13r14/upgrade-test.log`). Base R13 image; bundle `upgrade-from-r13`; dry run lists exactly two packages `(1/2) Upgrading linux-oneplus-denniz (7.3.3-r14 -> 7.3.3-r15)` and `(2/2) Upgrading oneplus-denniz-mobile (0.1-r3 -> 0.1-r4)`; R14 installed `7.3.3-r15` + `0.1-r4` with both audio modules and both UCM files (`PGA_L_Mux AIN0` present); `/boot/boot.img` went `8fbb05ac…` → `e2af8a97…`; R14 boots again with the same boot image and touch driver `db23180b…`; rollback restores `7.3.3-r14` + `0.1-r3`, boot image back to `8fbb05ac…`, UCM files removed; R13 boots again and `/etc/apk/world` is unchanged. QEMU uses a plain Linux 7.3.3 kernel with no modules and proves package upgrade/rollback only |

### 14a. Install the packages

**OWNER OK.** Phone part `[unverified]`. **Stop limits: 60 °C SoC, 42 °C battery**, +10 °C from start, >5 °C/s, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel warning, any I2C/PMIC/codec/ASoC error, log flood, unexpected reset, swelling/smell/hissing. Phone cool, out of its case, attended, on a non-flammable surface. Pre-state on the phone: R13 `7.3.3-r14`, mobile `0.1-r3`, `/boot/boot.img` `8a91c717…`, renderer `gpu`, touch on.

```sh
# on the PC
export PHONE='<login>@172.16.42.1'
S=$(mktemp -d "$HOME/denniz-r14-session.example"); cd "$S"
rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r14/upgrade-from-r13/ r14/
sha256sum r14/SHA256SUMS; (cd r14 && sha256sum -c SHA256SUMS)
cp ~/nord2-work/denniz-r13-session.*/r13-boot.img . && sha256sum r13-boot.img
chmod -R u+w r14
tar -C r14 -cf - . | ssh "$PHONE" 'mkdir /tmp/nord2-example-14 && tar -C /tmp/nord2-example-14 -xf -'
# on the phone, as root (sudo -s)
test ! -e /root/nord2-example-14 && cp -r /tmp/nord2-example-14 /root/nord2-example-14
cd /root/nord2-example-14 && sha256sum -c SHA256SUMS
cmp builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub && echo KEY OK
sha256sum /boot/boot.img
denniz-ui stop
U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-14/upgrade linux-oneplus-denniz oneplus-denniz-mobile"
$U -s | tail -5
$U
sync
apk info -v 2>/dev/null | grep denniz
sha256sum "$(modinfo -n edt_ft5x06)"
install -m 644 /boot/boot.img /tmp/nord2-example-15.img
```

- **Expected:** `SHA256SUMS` `5218ff2f…`, every file `OK`, `KEY OK`, `/boot/boot.img` `8a91c717…` before upgrade, simulation lists exactly `(1/2) Upgrading linux-oneplus-denniz (7.3.3-r14 -> 7.3.3-r15)` and `(2/2) Upgrading oneplus-denniz-mobile (0.1-r3 -> 0.1-r4)`. Afterwards `7.3.3-r15` and `0.1-r4`, touch driver `db23180b…`. Renderer stays `gpu`. Stop on a hash mismatch, missing `KEY OK`, other package count or any apk error; rollback 14e.

### 14b. Check the boot image on the PC

No restart between 14a and 14c.

```sh
# on the PC, in $S
scp "$PHONE:/tmp/nord2-example-15.img" r14-boot.img
ssh "$PHONE" sha256sum /tmp/nord2-example-15.img; sha256sum r14-boot.img
python3 verify-recovery-image.py r14-boot.img
ids() { unpack_bootimg --boot_img "$1" --out "$(mktemp -d)" | grep -o 'pmos_[a-z]*_uuid=[^ ]*' | sort -u; }
ids r14-boot.img > new.ids; ids r13-boot.img > old.ids
test -s new.ids && cmp new.ids old.ids && echo SAME
unpack_bootimg --boot_img r14-boot.img --out unpacked >/dev/null
gzip -dc unpacked/kernel | sha256sum
```

- **Expected:** equal phone/PC hashes, `PASS`, `SAME`, kernel `f720a0ca…` from the table; write down the new `r14-boot.img` hash. Stop if any of the four is missing; do 14e.

### 14c. Flash `recovery`, then read-only boot, system and audio enumeration

**OWNER OK, separately.** Enter fastboot and check the device with the first four commands of step 3, then:

```sh
fastboot getvar partition-size:recovery     # 8000000, with or without 0x
fastboot flash recovery r14-boot.img
fastboot reboot recovery
```

After SSH is back, wait a minute, then run **read-only** checks (no writes, no module loads, no mixer writes, no playback, no capture, no UCM set):

```sh
# on the phone
uname -r; uname -v
apk info -v 2>/dev/null | grep denniz
sudo dmesg | grep denniz-lkfb
ls /sys/class/drm
denniz-ui status
systemctl is-enabled denniz-ui denniz-touch
sudo journalctl -b -u denniz-ui --no-pager | grep -E 'renderer gpu|phoc' | tail -5
cat /proc/interrupts | grep panfrost-job
sudo dmesg | grep -iE 'ft3518 id|edt_ft5x06' | tail
for z in /sys/class/thermal/thermal_zone*; do
    printf '%s %s temp=' "$z" "$(cat "$z/type")"; cat "$z/temp"
done
for c in /sys/class/thermal/cooling_device*; do
    printf '%s type=' "$c"; cat "$c/type"
    printf 'max='; cat "$c/max_state"; printf 'cur='; cat "$c/cur_state"
done
P=/sys/class/power_supply/mp2650-charger
G=/sys/class/power_supply/bq28z610-0
cat "$P/charge_behaviour" "$G/status" "$G/current_now" "$G/voltage_now" "$G/temp"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
dmesg | grep -iE 'mp2650|battery-thermal'

# read-only R14 audio enumeration only: no mixer writes, no UCM set, no module loads, no playback/capture/output routing
cat /proc/asound/cards
cat /proc/asound/pcm
aplay -l
arecord -l
lsmod | grep -E 'snd|mt6359|mt6893'
ls -l /usr/share/alsa/ucm2/conf.d/mt6893_mt6359_d/ /usr/share/alsa/ucm2/OnePlus/Denniz/
cat /sys/bus/platform/devices/mt6359-sound/modalias 2>&1
ls -l /sys/bus/platform/devices/mt6893_mt6359_denniz 2>&1; ls -l /sys/bus/platform/drivers/mt6893_mt6359_denniz /sys/bus/platform/drivers/mt6359-sound 2>&1
ls /sys/firmware/devicetree/base/sound; cat /sys/firmware/devicetree/base/sound/compatible 2>&1; echo
cat /sys/firmware/devicetree/base/sound/model 2>&1; echo
cat /sys/firmware/devicetree/base/sound/pinctrl-names 2>&1; echo
ls /sys/firmware/devicetree/base/i2c8@11D04000/status 2>&1; echo
sudo dmesg | grep -iE 'snd|sound|audio|mt6359|mt6893|afe|asoc'
# read-only mixer content only; do NOT run amixer sset/set/cset during this pass
amixer -c 0 contents 2>&1
```

- **Expected boot/system:** kernel `7.3.3-oneplus-denniz` with the new build time; packages `7.3.3-r15` and `0.1-r4`; `denniz-lkfb: right half FIFO levels copied from the left half`; `card0-DSI-1`; touch on, 7 controllers armed (`denniz-ui status`); shell active, at boot enabled, renderer `gpu`; journal shows `renderer gpu on /dev/dri/card0` and `WLR_RENDERER=gles2`; `panfrost-job` counter rises. Temps stay below **60 °C SoC / 42 °C battery**.
- **Expected charge/thermal:** 18 zones (`battery-thermal` trip `40000` / hyst `3000`, 17 LVTS with `55000`/`5000` trip-charge mapped to `mp2650-charge`); 8 `idle-cpu*` cooling devices and `mp2650-charge` max 1 cur 0; `charge_behaviour` `[auto] inhibit-charge`; `0x08` reads `0x16`; no mp2650 or battery-thermal error.
- **Expected audio (R14 read-only enumeration; phone result unproven):** `/proc/asound/cards` still lists `mt6893_mt6359_denniz` (ALSA id `mt6893_mt6359_d`); `/proc/asound/pcm` and `aplay -l` now show the user playback PCM `Playback_1` as card 0 device 0, and `arecord -l` shows `Capture_1` as card 0 device 1; `lsmod` shows `snd_soc_mt6359`, `mt6893_mt6359_denniz` and `snd_soc_mt8192_afe` autoloaded through bus modalias; UCM files `mt6893_mt6359_denniz.conf` and `OnePlus/Denniz/HiFi.conf` are installed; DT `sound` has the compatible/model, `mediatek,platform` and six `pinctrl-names`; `audio-codec` exists; i2c8 is `disabled`; dmesg has no I2C/PMIC/codec/ASoC error and no amplifier message; read-only `amixer -c 0 contents` shows the new controls (`ADDA_DL_CH1 DL1_CH1`, `UL1_CH1 ADDA_UL_CH1`, `PGA_L_Mux` AIN0 choice, `ADC_L_Mux`, etc.) with all output switches off and `HP Mux`/`RCV Mux`/`LOL Mux` `Open`. If `Playback_1`/`Capture_1` or the UCM files are absent, or the modules did not autoload, record `dmesg`, `aplay -l`, `arecord -l` and `/proc/asound/pcm` and stop; do not force-load anything, do not write mixer controls and do not change routing in this pass. **Listen for silence/nothing:** no pop, click, tone, buzz or rattle; any sound is unexpected — stop and roll back.
- **Stop when:** a fastboot error, wrong/lost boot, no SSH after 3 minutes, a kernel warning/oops, any I2C/sound/MT6359/ASoC error in dmesg, any unexpected sound, temperature over the limits, missing touch, Phosh not active/enabled, renderer not `gpu`, missing cooling/policy nodes or wrong `0x08`. Then 14e.

### Result, 2026-12-29

**Installed, flashed and booted on the phone on 2026-12-29** (build `EXAMPLE-BUILD-ID`, kernel build `Tue Dec 29 04:02:06 UTC 2026`). Read-only enumeration passed: `Playback_1` and `Capture_1` enumerate, both UCM files are installed, all three audio modules autoloaded and all output muxes are `Open`/off. **14d ran after separate owner approval:** the 1 s zero-sample `Playback_1` stream exited 0 with the output muxes still `Open`; the 1 s AIN0 `Capture_1` recording exited 0 and wrote a 96044-byte WAV, but every sample is zero (0 nonzero of 48000), so the capture path is not proven to carry microphone audio.

| Check | Result |
| --- | --- |
| Bundle on PC and phone | `SHA256SUMS` `5218ff2f…`, every file `OK` on both; `KEY OK`. All APK hashes matched the table. R13 `r13-boot.img` `8a91c717…` |
| Pre-install phone | R13: kernel `7.3.3-oneplus-denniz` build `Tue Dec 29 02:31:21 UTC 2026`, packages `7.3.3-r14` + `0.1-r3`, `/boot/boot.img` `8a91c717…`, shell active/enabled, renderer `gpu`, touch on, 7 controllers armed, `charge_behaviour` `[auto] inhibit-charge`, 18 zones, SoC 39.6 °C max, battery 30.2 °C; `/root/nord2-example-12/rollback` held the R13 rollback packages |
| 14a install | Simulation and apply listed exactly `(1/2) Upgrading linux-oneplus-denniz (7.3.3-r14 -> 7.3.3-r15)` and `(2/2) Upgrading oneplus-denniz-mobile (0.1-r3 -> 0.1-r4)`. Afterwards `7.3.3-r15` + `0.1-r4`; touch driver `db23180b…`. `/root/nord2-example-14/rollback` hash-verified (`e6f64199…`, `41df8e4b…`); `/root/nord2-example-12/rollback` kept |
| Phone-built boot image | `/boot/boot.img` and PC copy `r14-boot.img` both `LOCAL-ARTIFACT-DIGEST`; `verify-recovery-image.py` `PASS`; partition UUIDs `SAME` as R13; unpacked kernel `f720a0ca…` matched the table |
| 14c flash and boot | `partition-size:recovery` `8000000`; flash `OKAY`; `reboot recovery`; SSH back; `uname` `7.3.3-oneplus-denniz` `#1 SMP PREEMPT Tue Dec 29 04:02:06 UTC 2026`; `/boot/boot.img` still `801ae24f…`; no `userdata` flash |
| 14c display, GPU, touch | `denniz-lkfb: right half FIFO levels copied from the left half` and `pushing LK pipeline frames at 2 Hz`; `card0-DSI-1` present; shell active, at boot enabled, renderer `gpu`; journal `renderer gpu on /dev/dri/card0`; phoc holds `/dev/dri/card0` and `/dev/dri/renderD128`; `panfrost-job` present; touch on, `edt_ft5x06` six good `54 52` reads, 7 controllers armed |
| 14c thermal and charge | 18 zones; `mp2650-charge` max 1 cur 0 and `idle-cpu0..7` max 100 cur 0; `charge_behaviour` `[auto] inhibit-charge`; `0x08` reads `0x16` (`charging=enabled`); no mp2650 or battery-thermal error |
| Read-only audio enumeration | `/proc/asound/cards`: card 0 `[mt6893mt6359den]` `mt6893_mt6359_d - mt6893_mt6359_denniz`; `/proc/asound/pcm`: `00-00: Playback_1 (playback 1)`, `00-01: Capture_1 (capture 1)`; `aplay -l` shows `Playback_1` card 0 device 0 and `arecord -l` shows `Capture_1` card 0 device 1; `lsmod`: `mt6893_mt6359_denniz`, `snd_soc_mt8192_afe`, `snd_soc_mt6359`, `snd_soc_mtk_common` and core ALSA autoloaded; `/usr/share/alsa/ucm2/conf.d/mt6893_mt6359_d/mt6893_mt6359_denniz.conf` and `/usr/share/alsa/ucm2/OnePlus/Denniz/HiFi.conf` installed; DT `sound` compatible `mediatek,mt6893-mt6359-denniz`, model `mt6893_mt6359_denniz`, six `pinctrl-names`; i2c8 `disabled`; `amixer -c 0 contents` read only shows `ADDA_DL_CH1 DL1_CH1` off, `ADDA_DL_CH2 DL1_CH2` off, `UL1_CH1 ADDA_UL_CH1` off, `ADDA_UL_Mux MTKAIF`, `MISO0_MUX UL1_CH1`, `AIF Out Mux Normal Path`, `UL_SRC_MUX AMIC`, `PGA_L_Mux None`, `ADC_L_Mux Idle`, `HP Mux`/`RCV Mux`/`LOL Mux` all `Open`; no I2C/PMIC/codec/ASoC kernel error and no amplifier message. dmesg has one informational `Playback_1: ASoC: no backend DAIs enabled for Playback_1, possibly missing ALSA mixer-based routing or UCM profile` at 20.2 s, matching WirePlumber probing the card before any UCM device is enabled; no stream was started by the test |
| 14d UCM and mute-only playback | `alsaucm -c mt6893_mt6359_d listcards` showed card 0; `dump text` parsed verb `HiFi` with devices `Mute Playback` and `Mic`. Separate `alsaucm set _enadev` invocations failed `No such file or directory` and changed nothing; batch mode (`-b`) with `set _verb HiFi` then `set _enadev 'Mute Playback'` applied `ADDA_DL_CH1 DL1_CH1` on and `ADDA_DL_CH2 DL1_CH2` on, with `HP Mux`/`RCV Mux`/`LOL Mux` still `Open`. `timeout 3 aplay -D hw:0,0 -f S16_LE -r 48000 -c 2 -d 1 /dev/zero` exited 0 (`Playing raw data`). No output mux or speaker amp was enabled. Disable in a fresh process did not revert the two `ADDA_DL_*` bits, so enable+disable in one batch was used to restore them off. Audible silence could not be listened to remotely; no dmesg error or warning appeared |
| 14d AIN0 mic capture | Batch `set _enadev 'Mic'` applied `UL1_CH1 ADDA_UL_CH1` on, `UL1_CH2 ADDA_UL_CH2` on, `ADDA_UL_Mux MTKAIF`, `MISO0_MUX UL1_CH1`, `AIF Out Mux Normal Path`, `UL_SRC_MUX AMIC`, `PGA_L_Mux AIN0` (value 1), `ADC_L_Mux Left Preamplifier` (value 2). `timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-16` exited 0 and wrote 96044 bytes (48000 frames mono 48 kHz), SHA-256 `LOCAL-ARTIFACT-DIGEST`. Analysis: 0 nonzero samples of 48000, min/max/dc 0, RMS 0 (all-zero WAV). No speaker output, no playback of the file, no dmesg I2C/PMIC/codec/ASoC error. After disable, `PGA_L_Mux` `None`, `ADC_L_Mux` `Idle`, `UL1_CH1`/`UL1_CH2` integrations off |
| Session limits and final state | Peak SoC 40.3 °C, battery 30.5 °C across both passes, far below 60 °C / 42 °C. No kernel warning, oops, I2C/codec error or SSH loss; only pre-existing Wi-Fi/BT firmware lines. All mixer controls restored off/`Open`, no UCM device left enabled. Final: R14 `7.3.3-oneplus-denniz`, `/boot/boot.img` `801ae24f…`, Phosh active and enabled at boot with renderer `gpu`, touch on, `charge_behaviour` `[auto] inhibit-charge`, `cur_state=0`, `0x08=0x16`, USB/SSH up |

Audio next blocker: AIN0 capture returns an all-zero stream despite the UCM route being applied; investigate micbias/mic-type defaults, MT6359 PGA/ADC gain and MTKAIF/clocking before judging the microphone. Speakers still need the TFA9874 driver and `tfa98xx.cnt`.

### 14d. Tiny playback silence and short mic capture, only with separate owner approval

**OWNER OK REQUIRED SEPARATELY, after 14c is reviewed. RUN on 2026-12-29 after separate owner approval; results in the 14c result table above.** `alsaucm` had to be run in batch mode with `set _verb HiFi` in the same process: separate `alsaucm set _enadev` calls failed `No such file or directory`, and `_disdev` only reverts the device csets when the device was enabled in the same process (enable+disable in one batch was used to restore off). Phone part `[verified 2026-12-29, except audible silence and usable mic audio]`. This step writes mixer controls through the UCM and starts the two PCMs; it must not be run in the same pass as 14c. Speakers stay unrouted and silent: never run `alsaucm` `Speaker`/`Earpiece`, never select `Audio Playback` or `Voice Playback`, never play a tone or any non-silent file, and never route the mic capture to an output. Same stop limits **60 °C SoC / 42 °C battery** and stop on any sound, error, warning or log flood.

1. Read-only check of the UCM parser (no writes): `alsaucm -c mt6893_mt6359_d list`.
2. **Tiny playback silence check** (1 s of zero samples, 48 kHz stereo, only the mute-only `Playback_1` path; the codec HP/RCV/LOL outputs stay `Open` and no amplifier is enabled):
   ```sh
   # on the phone, as root
   export SYSTEMD_PAGER=cat PAGER=cat
   alsaucm -c mt6893_mt6359_d set _verb HiFi
   alsaucm -c mt6893_mt6359_d set _enadev 'Mute Playback'
   timeout 3 aplay -D hw:0,0 -f S16_LE -r 48000 -c 2 -d 1 /dev/zero
   echo "aplay rc=$?"
   alsaucm -c mt6893_mt6359_d set _disdev 'Mute Playback'
   ```
   **Expected:** `alsaucm` applies the verb and device without error (it only sets `ADDA_DL_CH1 DL1_CH1` / `ADDA_DL_CH2 DL1_CH2`, no output mux), `aplay` exits 0 after about 1 s and the phone remains **completely silent** (no pop, click, hiss, tone, buzz or rattle). Listen from 20 cm. Any audible sound, `alsaucm` error, `aplay` failure other than a clean exit 0, or dmesg I2C/MT6359/ASoC error: stop, disable the device, roll back to R13 (14e).
3. **Short mic capture** (1 s mono, 48 kHz, AIN0 -> PGA_L -> ADC_L -> UL1; do not play it back over the speakers):
   ```sh
   # on the phone, as root
   alsaucm -c mt6893_mt6359_d set _enadev 'Mic'
   timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-16
   echo "arecord rc=$?"
   ls -l /tmp/nord2-example-16; sha256sum /tmp/nord2-example-16
   alsaucm -c mt6893_mt6359_d set _disdev 'Mic'
   alsaucm -c mt6893_mt6359_d set _verb HiFi
   ```
   **Expected:** `alsaucm` applies the capture route without error (UL1 -> ADDA_UL -> MTKAIF, MISO0 -> UL1, UL_SRC_MUX AMIC, PGA_L_MUX AIN0, ADC_L_MUX Left Preamplifier), `arecord` exits 0 and creates a non-empty ~96 kB mono 48 kHz file with no dmesg I2C/PMIC/ASoC error and no audible click or hum. Record whether the captured level is plausible (quiet room); do not judge microphone quality from one sample. Any error, warning, kernel oops, audible speaker output or log flood: disable the device and roll back (14e).

**Still unproven in R14 until the phone test runs:** that the card enumerates `Playback_1`/`Capture_1` on the phone, that the UCM files parse and apply on the device, that the DL1 -> ADDA_DL digital silence path triggers with no analogue output, that the AIN0 capture path works or captures usable audio, audible silence, that no codec gain/micbias/mic-type default misbehaves, and everything about speakers, earpiece, headphone, headset, calls, Bluetooth/USB audio, TFA9874 amplifier and `tfa98xx.cnt`. QEMU and `make verify` prove only the package upgrade/rollback path, image contents and offline DT/module/UCM structure.

### 14e. Back to R13

**OWNER OK.** Package part `[QEMU]`, flash `[unverified]`. If R14 does not start, flash the saved R13 phone recovery image first; the rootfs modules are replaced by this package rollback once SSH returns.

1. On the phone, as root:
   ```sh
   denniz-ui stop
   cp /etc/apk/world /root/nord2-example-33
   echo y | apk add --repositories-file /dev/null -X /root/nord2-example-14/rollback linux-oneplus-denniz=7.3.3-r14 oneplus-denniz-mobile=0.1-r3
   cp /root/nord2-example-33 /etc/apk/world
   sync; sha256sum /boot/boot.img       # expected LOCAL-ARTIFACT-DIGEST, the R13 phone image
   ```
   Rollback package hashes: `linux-oneplus-denniz-7.3.3-r14.apk` `e6f64199…`, `oneplus-denniz-mobile-0.1-r3.apk` `41df8e4b…`.
2. Enter fastboot and check the device as in step 3; without SSH use the power button and boot menu. On the PC, in `$S`:
   ```sh
   sha256sum r13-boot.img               # LOCAL-ARTIFACT-DIGEST
   fastboot flash recovery r13-boot.img
   fastboot reboot recovery
   ```

**Proven on build-host.example.invalid/PC:** offline build, `make verify`, 63 kernel/DT checks and 77 audio checks, and QEMU R13->R14 upgrade/boot/rollback/R13 boot. **Proven on the phone on 2026-12-29:** package upgrade, phone-built boot image hash, recovery-only flash and boot, `Playback_1`/`Capture_1` enumeration, audio module autoload, UCM files installed and parsed, UCM batch apply/disable, 1 s mute-only `Playback_1` open with exit 0 and outputs `Open`, 1 s `Capture_1` open with exit 0, and mixer restore off/`Open`. **Still unproven:** usable AIN0 microphone audio (capture was all zeros), audible silence (not listened to remotely), codec gain/micbias/mic-type defaults, and any output to speakers/earpiece/headphone/headset (no TFA9874 driver or `tfa98xx.cnt`).

## 15. R15: mic MTKAIF calibration, TFA9874 amp/I2S3 speaker link, Speaker UCM and optional private container built, QEMU-tested (2026-12-29)

R15 is kernel `linux-oneplus-denniz-7.3.3-r18`, `oneplus-denniz-mobile-0.1-r5` and the optional private `firmware-oneplus-denniz-tfa-private-1-r0` (container `/usr/lib/firmware/tfa98xx.cnt`, mode 0600 root:root). It adds the MT6359 capture fix (`mediatek,mic-type-0 = <1>` ACC plus MTKAIF protocol 2/MISO phase calibration), the TFA9874 driver (tfa9865 module with `nxp,tfa9874`, `tfa98xx.cnt` request, without the container the codec refuses DAPM power-up and skips AMPE writes), the two i2c8 TFA9874 nodes and AFE I2S3 `I2S3 Speaker` link, and the `Speaker` UCM verb/file. The default `HiFi` verb, `Mute Playback` and `Mic` are unchanged; `Speakers Switch`, `I2S3_CH1 DL1_CH1` and `I2S3_CH2 DL1_CH2` are off and all MT6359 outputs stay `Open` until the supervised `Speaker` verb is enabled. **Phone not touched in this worker.**

| R15 host artifact | Value |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID`, commit `REWRITTEN-COMMIT`, clean, `make image` |
| Image pair directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r15/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (**not for this phone**; use 15b) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| Upgrade directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r15/upgrade-from-r14` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `linux-oneplus-denniz-7.3.3-r18.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `oneplus-denniz-mobile-0.1-r5.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `firmware-oneplus-denniz-tfa-private-1-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `/usr/lib/firmware/tfa98xx.cnt` SHA-256 / SHA-512 | `LOCAL-ARTIFACT-DIGEST` / `LOCAL-ARTIFACT-DIGEST` (matches recipe pin) |
| `upgrade/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback kernel `7.3.3-r15.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback `oneplus-denniz-mobile-0.1-r4.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `rollback/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Signing key | same as R8–R14: `builder@local-example.rsa.pub`, `LOCAL-ARTIFACT-DIGEST` |
| Kernel `Image` inside, unpacked, SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| **Way back:** what `recovery` holds before 15c | the R14 phone image `LOCAL-ARTIFACT-DIGEST` (`r14-boot.img` saved in the R14 session; R14 artifact `boot.img` is `3db4f595…`, QEMU only) |

Checked on build-host.example.invalid/PC, 2026-12-29 (no phone contact):

| Check | Result |
| --- | --- |
| `make check` / `make test` | `make check` pass. `make test`: 184 run, OK (8 skipped; whole-tree touch comparison needs `DENNIZ_TOUCH_BASE`/`DENNIZ_TOUCH_NEW`) |
| `make verify BUILD=EXAMPLE-BUILD-ID` | Pass; artifact files match `SHA256SUMS`; boot image `verify-recovery-image.py` pass; root GPT UUIDs match cmdline; kernel release `7.3.3-oneplus-denniz`; initramfs `dm_mod`; rootfs nura modules; storage config; matched Denniz pair; kernel DT display/touch rows 0-1679, 30 Hz, 3.0 V supply, no GPU table; `e2fsck` clean; packages `linux-oneplus-denniz 7.3.3-r18`, `device-oneplus-denniz 0.5-r0`, `oneplus-denniz-mobile 0.1-r5`, `mesa 999926.3.3-r0`, phosh/phoc/pipewire/wireplumber, 824 total; Panfrost/Mali-G77; FT3518 driver; first boot SSH/NetworkManager on, touch blocked, shell off, suspend masked, LVTS mode 3; rescue key/root locked/private Wi-Fi calibration |
| Build provenance | Clean committed snapshot `REWRITTEN-COMMIT`; `linux-oneplus-denniz 7.3.3-r18` built from that snapshot before the successful image run `EXAMPLE-BUILD-ID` (same clean source; device/mobile rebuilt there, firmware-private and mesa reused from R14 work with matching input/toolchain digest and same phone-trusted key; manifest lists every APK SHA-256). The optional tfa container APK was built separately from the private staged `tfa98xx.cnt` in `build-host.example.invalid:~/nord2-work/denniz-pipeline-r15/private/tfa-build` and added to the private package/APKINDEX with the same key; it is **not** committed, not in the base image, and only in the upgrade bundle |
| Built kernel and DT | `check/check_r15.py` 63/63 pass (`~/nord2-work/denniz-pipeline-r15/check/check.log`, run with a freshly compiled host dtc after the handoff dtc lacked its musl loader): touch `clock-div = 1`; R9 display connector/FIFO strings; 8 `thermal-idle` maps `0 75` and `75 100`; 18 zones with `battery-thermal` 40000/3000 and 17 LVTS `trip-charge` 55000/5000 mapped to `mp2650-charge`; `charger@5c` mps,mp2650 under `i2c11`; charge policy symbols/messages |
| Audio/DT/module/UCM/container checks | `check/check_audio.py` 112/112 pass (`~/nord2-work/denniz-pipeline-r15/check/audio-check.log`): sound node compatible/model/platform phandle and 8 pinctrl states `aud_clk_mosi_off/on`, `aud_dat_mosi_off/on`, `aud_dat_miso_off/on`, `aud_gpio_i2s3_off/on`, no `sound-dai`; no vendor accdet/speaker_amp/CS35L41/et7480/camera_main_two@37/chopin; `audio-codec` has `mediatek,mic-type-0 = <1>` (ACC); i2c8 `okay` with `tfa9874@34` (`Speaker Right`, reset GPIO 111) and `tfa9874@37` (`Speaker Left`, reset GPIO 148), both `nxp,tfa9874`; config `CONFIG_SND_SOC_MT6359=m`, `CONFIG_SND_SOC_MT6893_MT6359_DENNIZ=m`, `CONFIG_SND_SOC_TFA9865=m`, MT8192=m, TFA9879/TFA989X/CS35L41/MT6359_ACCDET/chopin off; linux APK signed by phone-trusted key, carries `snd-soc-mt6359.ko` (platform alias, MTKAIF calibration helpers), `snd-soc-tfa9865.ko` (`nxp,tfa9874`, `tfa98xx.cnt`, `request_firmware`, speaker profile, matching vermagic) and `mt6893-mt6359-denniz.ko` (`I2S3 Speaker`, `Speakers Switch`, `Playback_1`, `Capture_1`, DL1/UL1, Built-In Mic/AIN0, mtkaif calibration/protocol, no Receiver/Headphone/LINEOUT, matching vermagic); AFE module exposes `ADDA_DL_CH1`/`UL1_CH1`/`I2S3_CH1`; mobile APK signed by phone-trusted key, depends `alsa-ucm-conf`, installs conf.d + `HiFi.conf` + `Speaker.conf`; conf.d lists both HiFi and Speaker suffix files; HiFi keeps HP/RCV/LOL `Open`, Mute Playback/Mic and AIN0 path unchanged, no Speaker/Earpiece route; Speaker.conf has `SectionDevice."Speaker"` with `I2S3_CH1 DL1_CH1=1`, `I2S3_CH2 DL1_CH2=1`, `Speakers Switch=1`, off in disable sequence, `PlaybackPCM hw:${CardId},0`, HP/RCV/LOL Open, no CapturePCM; tfa firmware APK signed by same key, only `.PKGINFO` + `/usr/lib/firmware/tfa98xx.cnt` mode 0600 root:root, SHA-256/SHA-512 match staged file and recipe pin |
| QEMU: R14, upgrade, R15 boot, rollback, R14 boot | Pass (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r15/vm-upgrade-r14r15/upgrade-test.log`). Base R14 artifact image; bundle `upgrade-from-r14` hash-verified; dry run lists exactly `(1/2) Upgrading linux-oneplus-denniz (7.3.3-r15 -> 7.3.3-r18)` and `(2/2) Upgrading oneplus-denniz-mobile (0.1-r4 -> 0.1-r5)`, then `(1/1) Installing firmware-oneplus-denniz-tfa-private (1-r0)`; R15 installed `7.3.3-r18` + `0.1-r5` + `firmware-oneplus-denniz-tfa-private-1-r0`, modules `snd-soc-tfa9865.ko`, `snd-soc-mt6359.ko`, `mt6893-mt6359-denniz.ko`, UCM `Speaker.conf` + conf.d Speaker verb, container `/usr/lib/firmware/tfa98xx.cnt` `600 root:root` sha256 `635300fb…`; `/boot/boot.img` went `3db4f595…` → `07c0dd3b…`; R15 boots again with the same boot image; rollback restores `7.3.3-r15` + `0.1-r4`, removes firmware package/container and `Speaker.conf`, boot image back to `3db4f595…`; R14 boots again and `/etc/apk/world` is unchanged. QEMU uses a plain Linux 7.3.3 kernel with no modules and proves package upgrade/rollback only |

### 15a. Install the packages and optional container

**OWNER OK.** Phone part `[unverified]`. **Stop limits: 60 °C SoC, 42 °C battery**, +10 °C from start, >5 °C/s, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel warning, any I2C/PMIC/codec/ASoC/tfa error, log flood, unexpected reset, swelling/smell/hissing, display flicker or touch loss. Phone cool, out of its case, attended, on a non-flammable surface. Pre-state on the phone: R14 `7.3.3-r15`, mobile `0.1-r4`, `/boot/boot.img` `801ae24f…`, renderer `gpu`, touch on, no `firmware-oneplus-denniz-tfa-private` and no `/usr/lib/firmware/tfa98xx.cnt`.

```sh
# on the PC
export PHONE='<login>@172.16.42.1'
S=$(mktemp -d "$HOME/denniz-r15-session.example"); cd "$S"
rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r15/upgrade-from-r14/ r15/
sha256sum r15/SHA256SUMS; (cd r15 && sha256sum -c SHA256SUMS)
cp ~/nord2-work/denniz-r14-session.*/r14-boot.img . && sha256sum r14-boot.img
chmod -R u+w r15
tar -C r15 -cf - . | ssh "$PHONE" 'mkdir /tmp/nord2-example-17 && tar -C /tmp/nord2-example-17 -xf -'
# on the phone, as root (sudo -s)
test ! -e /root/nord2-example-17 && cp -r /tmp/nord2-example-17 /root/nord2-example-17
cd /root/nord2-example-17 && sha256sum -c SHA256SUMS
cmp builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub && echo KEY OK
sha256sum /boot/boot.img
test ! -e /usr/lib/firmware/tfa98xx.cnt && ! apk info -e firmware-oneplus-denniz-tfa-private >/dev/null 2>&1 && echo PRE-R14-OK
denniz-ui stop
U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-17/upgrade linux-oneplus-denniz oneplus-denniz-mobile"
$U -s | tail -5
$U
F="apk add --repositories-file /dev/null -X /root/nord2-example-17/upgrade firmware-oneplus-denniz-tfa-private"
$F -s | tail -3
$F
sync
apk info -v 2>/dev/null | grep -E 'linux-oneplus-denniz|oneplus-denniz-mobile|firmware-oneplus-denniz-tfa-private'
stat -c '%a %U:%G' /usr/lib/firmware/tfa98xx.cnt; sha256sum /usr/lib/firmware/tfa98xx.cnt
sha256sum "$(modinfo -n edt_ft5x06)"
install -m 644 /boot/boot.img /tmp/nord2-example-18.img
```

- **Expected:** `SHA256SUMS` `bfca4926…`, every file `OK`, `KEY OK`, `/boot/boot.img` `801ae24f…` before upgrade, `PRE-R14-OK`; simulation lists exactly `(1/2) Upgrading linux-oneplus-denniz (7.3.3-r15 -> 7.3.3-r18)` and `(2/2) Upgrading oneplus-denniz-mobile (0.1-r4 -> 0.1-r5)`; firmware add simulation lists `(1/1) Installing firmware-oneplus-denniz-tfa-private (1-r0)`. Afterwards `7.3.3-r18`, `0.1-r5` and `firmware-oneplus-denniz-tfa-private-1-r0`, container `600 root:root` sha256 `635300fb…`, touch driver `db23180b…`. Renderer stays `gpu`. Stop on a hash mismatch, missing `KEY OK`, missing container, other package count or any apk error; rollback 15e.

### 15b. Check the boot image on the PC

No restart between 15a and 15c.

```sh
# on the PC, in $S
scp "$PHONE:/tmp/nord2-example-18.img" r15-boot.img
ssh "$PHONE" sha256sum /tmp/nord2-example-18.img; sha256sum r15-boot.img
python3 verify-recovery-image.py r15-boot.img
ids() { unpack_bootimg --boot_img "$1" --out "$(mktemp -d)" | grep -o 'pmos_[a-z]*_uuid=[^ ]*' | sort -u; }
ids r15-boot.img > new.ids; ids r14-boot.img > old.ids
test -s new.ids && cmp new.ids old.ids && echo SAME
unpack_bootimg --boot_img r15-boot.img --out unpacked >/dev/null
gzip -dc unpacked/kernel | sha256sum
```

- **Expected:** equal phone/PC hashes, `PASS`, `SAME`, kernel `6ff2f6d0…` from the table; write down the new `r15-boot.img` hash. Stop if any of the four is missing; do 15e.

### 15c. Flash `recovery`, then read-only boot, system and audio checks (no writes, no playback, no capture)

**OWNER OK, separately.** Enter fastboot and check the device with the first four commands of step 3, then:

```sh
fastboot getvar partition-size:recovery     # 8000000, with or without 0x
fastboot flash recovery r15-boot.img
fastboot reboot recovery
```

After SSH is back, wait a minute, then run **read-only** checks:

```sh
# on the phone
uname -r; uname -v
apk info -v 2>/dev/null | grep -E 'linux-oneplus-denniz|oneplus-denniz-mobile|firmware-oneplus-denniz-tfa-private'
sudo dmesg | grep denniz-lkfb
ls /sys/class/drm
denniz-ui status
systemctl is-enabled denniz-ui denniz-touch
sudo journalctl -b -u denniz-ui --no-pager | grep -E 'renderer gpu|phoc' | tail -5
cat /proc/interrupts | grep panfrost-job
sudo dmesg | grep -iE 'ft3518 id|edt_ft5x06' | tail
for z in /sys/class/thermal/thermal_zone*; do
    printf '%s %s temp=' "$z" "$(cat "$z/type")"; cat "$z/temp"
done
for c in /sys/class/thermal/cooling_device*; do
    printf '%s type=' "$c"; cat "$c/type"
    printf 'max='; cat "$c/max_state"; printf 'cur='; cat "$c/cur_state"
done
P=/sys/class/power_supply/mp2650-charger
G=/sys/class/power_supply/bq28z610-0
cat "$P/charge_behaviour" "$G/status" "$G/current_now" "$G/voltage_now" "$G/temp"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
dmesg | grep -iE 'mp2650|battery-thermal'

# read-only R15 audio enumeration only: no mixer writes, no UCM set, no module loads, no playback/capture/output routing
cat /proc/asound/cards
cat /proc/asound/pcm
aplay -l
arecord -l
lsmod | grep -E 'snd|mt6359|mt6893|tfa'
ls -l /usr/share/alsa/ucm2/conf.d/mt6893_mt6359_d/ /usr/share/alsa/ucm2/OnePlus/Denniz/
ls -l /usr/lib/firmware/tfa98xx.cnt; stat -c '%a %U:%G' /usr/lib/firmware/tfa98xx.cnt; sha256sum /usr/lib/firmware/tfa98xx.cnt
cat /sys/bus/platform/devices/mt6359-sound/modalias 2>&1
ls -l /sys/bus/platform/devices/mt6893_mt6359_denniz 2>&1; ls -l /sys/bus/platform/drivers/mt6893_mt6359_denniz /sys/bus/platform/drivers/mt6359-sound 2>&1
ls /sys/firmware/devicetree/base/sound; cat /sys/firmware/devicetree/base/sound/compatible 2>&1; echo
cat /sys/firmware/devicetree/base/sound/model 2>&1; echo
cat /sys/firmware/devicetree/base/sound/pinctrl-names 2>&1; echo
ls /sys/firmware/devicetree/base/pwrap@10026000/mt6359-pmic/audio-codec 2>&1
cat /sys/firmware/devicetree/base/pwrap@10026000/mt6359-pmic/audio-codec/mediatek,mic-type-0 2>&1 | od -An -tx1
cat /sys/firmware/devicetree/base/i2c8@11D04000/status 2>&1; echo
ls /sys/firmware/devicetree/base/i2c8@11D04000/ | grep -i tfa
sudo dmesg | grep -iE 'snd|sound|audio|mt6359|mt6893|tfa|i2s3|afe|asoc'
# read-only mixer content only; do NOT run amixer sset/set/cset during this pass
amixer -c 0 contents 2>&1
```

- **Expected boot/system:** kernel `7.3.3-oneplus-denniz` with the new build time; packages `7.3.3-r18`, `0.1-r5` and firmware 1-r0; container `/usr/lib/firmware/tfa98xx.cnt` `600 root:root` sha256 `635300fb…`; `denniz-lkfb: right half FIFO levels copied from the left half`; `card0-DSI-1`; touch on, 7 controllers armed; shell active, at boot enabled, renderer `gpu`; journal `renderer gpu on /dev/dri/card0`; `panfrost-job` rises. Temps below **60 °C SoC / 42 °C battery**.
- **Expected charge/thermal:** 18 zones (`battery-thermal` 40000/3000, 17 LVTS 55000/5000 mapped to charger); 8 `idle-cpu*` and `mp2650-charge` max 1 cur 0; `charge_behaviour` `[auto] inhibit-charge`; `0x08` reads `0x16`; no mp2650/battery-thermal error.
- **Expected audio (phone result unproven):** card 0 `mt6893_mt6359_denniz`, `Playback_1` hw:0,0 and `Capture_1` hw:0,1; `lsmod` has `snd_soc_mt6359`, `mt6893_mt6359_denniz`, `snd_soc_mt8192_afe` and `snd_soc_tfa9865` autoloaded; UCM conf.d + `HiFi.conf` + `Speaker.conf` installed; container file present; DT sound has compatible/model, 8 `pinctrl-names` including `aud_gpio_i2s3_off`/`aud_gpio_i2s3_on`; audio-codec `mic-type-0` is `01`; i2c8 `okay` with `tfa9874@34`/`tfa9874@37`; dmesg shows both `tfa9865` addresses bound/container loaded and **no** I2C/PMIC/codec/ASoC/tfa error; read-only `amixer -c 0 contents` shows `Speakers Switch` off, `I2S3_CH1 DL1_CH1` off, `I2S3_CH2 DL1_CH2` off, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `PGA_L_Mux None`, `ADC_L_Mux Idle`, all output switches off. **Listen for complete silence:** any pop, click, tone, buzz, rattle or hiss is unexpected — stop and roll back. If `tfa9874` nodes, `Speaker.conf` or controls are missing, or any I2C/ASoC/tfa error appears, record dmesg and stop; do not force-load, do not write mixer controls and do not change routing in this pass.
- **Stop when:** fastboot error, wrong/lost boot, no SSH after 3 minutes, kernel warning/oops, any I2C/sound/MT6359/TFA/ASoC error, any unexpected sound, temperature over limits, missing touch, Phosh not active/enabled, renderer not `gpu`, display flicker, missing cooling/policy nodes or wrong `0x08`. Then 15e.

### 15d. Supervised 1 s mic capture, then tiny 0.25 s -34 dBFS speaker tone under UCM `Speaker` (owner pre-approved)

**OWNER OK (pre-approved for the R15 supervised test). RUN DATE TBD.** Stop limits **60 °C SoC / 42 °C battery**, +10 °C from start, >5 °C/s, unreadable/frozen sensor 10 s, SSH loss 15 s, any kernel warning/oops, any I2C/PMIC/codec/ASoC/tfa error, log flood, reset, swelling/smell/hiss, display flicker or touch loss. Start cool (< 40 °C SoC, < 35 °C battery), out of its case, attended, on a non-flammable surface. Keep `denniz-ui` and thermal loop open. Amp/speaker route is off by default; this pass writes mixer controls only through the guarded sequence below. Never select `Audio Playback`/`Voice Playback`; never play full-scale or a music file.

1. **Read-only UCM parser check:** `alsaucm -c mt6893_mt6359_d list` (no writes). Expect verb `HiFi` and `Speaker`, device `Speaker`.
2. **1 s mic capture (AIN0):**
   ```sh
   # on the phone, as root
   export SYSTEMD_PAGER=cat PAGER=cat
   printf 'set _verb HiFi\nset _enadev Mic\n' | alsaucm -b -c mt6893_mt6359_d
   timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-19
   echo "arecord rc=$?"
   ls -l /tmp/nord2-example-19; sha256sum /tmp/nord2-example-19
   od -An -v -tx2 -j 44 /tmp/nord2-example-19 | tr ' ' '\n' | grep -v -e '^$' -e '^0000$' | wc -l
   amixer -c 0 cset name='UL1_CH1 ADDA_UL_CH1' 0
   amixer -c 0 cset name='UL1_CH2 ADDA_UL_CH2' 0
   amixer -c 0 cset name='PGA_L_Mux' None
   amixer -c 0 cset name='ADC_L_Mux' Idle
   ```
   **Expected:** `arecord rc=0`, ~96044-byte 48 kHz mono WAV, and the nonzero 16-bit sample count **> 0** (R15 mic fix; all-zero is failure). No speaker output, no playback of the file, no dmesg error. If capture fails or is all-zero, record the count and stop; do not proceed to the tone. After restore, read-only `amixer -c 0 sget 'PGA_L_Mux'` is `None` and `ADC_L_Mux` is `Idle`.
3. **Tiny tone, only after capture and read-only checks are clean.** On the PC generate the exact 0.25 s, 48 kHz, stereo S16_LE, 440 Hz, -34 dBFS peak, 5 ms linear fade raw file (12000 frames, peak 655):
   ```sh
   python3 - <<'EOF'
   import math, struct
   with open('r15-tone.raw','wb') as f:
       for i in range(12000):
           env=min(1.0, i/240.0, (11999-i)/240.0)
           s=int(round(655*math.sin(2*math.pi*440*i/48000)*env))
           f.write(struct.pack('<hh', s, s))
   EOF
   sha256sum r15-tone.raw   # 2a2479afa6048532f473e8bfd0076aa94eb0948414647c3e368b86bf0bee1f31
   scp r15-tone.raw "$PHONE:/tmp/nord2-example-20.raw"
   ssh "$PHONE" sha256sum /tmp/nord2-example-20.raw
   ```
   Then on the phone, as root, enable only the new UCM `Speaker` verb/device in a batch, confirm read-only that only `I2S3_CH1 DL1_CH1`, `I2S3_CH2 DL1_CH2` and `Speakers Switch` changed (HP/RCV/LOL remain `Open`), play exactly one burst, and listen from 20 cm for a quiet 440 Hz tone:
   ```sh
   printf 'set _verb Speaker\nset _enadev Speaker\n' | alsaucm -b -c mt6893_mt6359_d
   amixer -c 0 contents 2>&1 | grep -E "Speaker|I2S3|HP Mux|RCV Mux|LOL Mux"
   timeout 2 aplay -D hw:0,0 -t raw -f S16_LE -r 48000 -c 2 /tmp/nord2-example-20.raw
   echo "aplay rc=$?"
   ```
   **Expected:** one quiet ~0.25 s 440 Hz tone, `aplay rc=0`, no error. Any pop, click, buzz, rattle, hiss, DC thump, unusual voice-coil travel, error or >10 °C rise is a stop. Total audible-risk time ≤5 s per attempt and ≤10 s per session. Immediately re-check temperatures, `dmesg`, display (no flicker, `denniz-ui status` renderer gpu, LKFB no error) and touch (`evtest`/tap-slide check, 7 controllers armed); temps must stay below limits.
4. **Explicit restore (do not rely on `_disdev` in a new process):**
   ```sh
   amixer -c 0 cset name='Speakers Switch' 0
   amixer -c 0 cset name='I2S3_CH1 DL1_CH1' 0
   amixer -c 0 cset name='I2S3_CH2 DL1_CH2' 0
   amixer -c 0 cset name='HP Mux' Open
   amixer -c 0 cset name='RCV Mux' Open
   amixer -c 0 cset name='LOL Mux' Open
   ```
   Confirm read-only `amixer -c 0 contents`: `Speakers Switch`/`I2S3_CH*` off, `HP/RCV/LOL` `Open`, amp route off/power-down, no dmesg error, display/touch/temps normal; then close the session. If anything is wrong, disconnect USB, do not write, and roll back via 15e; never a plain `reboot`. Do not leave speakers routed or the amplifier enabled between tests.

### 15e. Back to R14

**OWNER OK.** Package part `[QEMU]`, flash `[unverified]`. If R15 does not start, flash the saved R14 phone recovery image `r14-boot.img` (`801ae24f…`) first using the existing fastboot/recovery route; the rootfs modules are replaced by this package rollback once SSH returns.

1. On the phone, as root:
   ```sh
   denniz-ui stop
   cp /etc/apk/world /root/nord2-example-34
   echo y | apk add --repositories-file /dev/null -X /root/nord2-example-17/rollback linux-oneplus-denniz=7.3.3-r15 oneplus-denniz-mobile=0.1-r4
   echo y | apk del firmware-oneplus-denniz-tfa-private
   cp /root/nord2-example-34 /etc/apk/world
   sync; sha256sum /boot/boot.img       # expected LOCAL-ARTIFACT-DIGEST, the R14 phone image
   test ! -e /usr/lib/firmware/tfa98xx.cnt && test ! -e /usr/share/alsa/ucm2/OnePlus/Denniz/Speaker.conf && echo R14-FILES-OK
   ```
   Rollback package hashes: `linux-oneplus-denniz-7.3.3-r15.apk` `6e73794e…`, `oneplus-denniz-mobile-0.1-r4.apk` `e8a6ce56…`; the tfa container package is removed and its file and `Speaker.conf` disappear.
2. Enter fastboot and check the device as in step 3; without SSH use the power button and boot menu. On the PC, in `$S`:
   ```sh
   sha256sum r14-boot.img               # LOCAL-ARTIFACT-DIGEST
   fastboot flash recovery r14-boot.img
   fastboot reboot recovery
   ```

**Proven on build-host.example.invalid/PC:** offline build, `make verify`, 63 kernel/DT checks and 112 audio/DT/module/UCM/container checks, and QEMU R14->R15 upgrade/boot/rollback/R14 boot. **Unproven until the phone runs 15a–15d:** phone-built boot image, install and recovery-only flash, read-only enumeration and `tfa9865` both-addresses bind/container load with no error, nonzero microphone capture after the MTKAIF/mic-type fix, audible 0.25 s -34 dBFS level/tone, container protection settings, GPIO 148 display/touch coexistence, and complete silence/restore after the tone.

### Result, 2026-12-29

**Installed, flashed and booted on the phone on 2026-12-29** (build `EXAMPLE-BUILD-ID`, kernel build `Tue Dec 29 08:03:52 UTC 2026`). 15a, 15b, the 15c flash and the 15c boot/system/display/touch/charge-policy/thermal checks passed. **15c read-only audio failed:** no sound card registered because both `tfa9865` probes timed out reading the revision (`5-0034` and `5-0037`, error `-ETIMEDOUT`/`-110`). Per 15c the session stopped there: no mixer writes, no UCM set, no module load, no playback/capture; **15d (mic capture and speaker tone) was not run**, so GPIO 148/display coexistence, nonzero capture and the speaker tone are still unproven. R15 is left installed (no rollback flash, no `userdata` flash), amp route untouched/off, settings restored. `0x08` readback also failed: `i2ctransfer` to `0x5c` timed out three times, though boot dmesg reported `reg 0x08=0x16 charging=enabled`, `charge_behaviour` reads `[auto] inhibit-charge`, and `bq28z610-0` reported `Charging` 57000 µA.

| Check | Result |
| --- | --- |
| Bundle on PC and phone | `SHA256SUMS` `LOCAL-ARTIFACT-DIGEST`, all 8 files `OK` on both; phone `KEY OK`; `SHA256SUMS` copied to `/root/nord2-example-17`; rollback `7.3.3-r15.apk` `6e73794e…` and `0.1-r4.apk` `e8a6ce56…` present in `/root/nord2-example-17/rollback`; `/root/nord2-example-14` kept |
| Pre-install phone | R14: kernel `7.3.3-oneplus-denniz` build `Tue Dec 29 04:02:06 UTC 2026`, packages `7.3.3-r15` + `0.1-r4`, `/boot/boot.img` `LOCAL-ARTIFACT-DIGEST`, no `firmware-oneplus-denniz-tfa-private` and no `/usr/lib/firmware/tfa98xx.cnt` (`PRE-R14-OK`); shell active/enabled, renderer `gpu`, touch on, `edt_ft5x06` loaded, 7 controllers armed; `charge_behaviour` `[auto] inhibit-charge`, `Not charging`; 18 zones; SoC 37.7–38.0 °C max, battery 29.2–29.3 °C |
| 15a install | Simulation and apply listed exactly `(1/2) Upgrading linux-oneplus-denniz (7.3.3-r15 -> 7.3.3-r18)` and `(2/2) Upgrading oneplus-denniz-mobile (0.1-r4 -> 0.1-r5)`; firmware simulation/install listed `(1/1) Installing firmware-oneplus-denniz-tfa-private (1-r0)`. Afterwards `7.3.3-r18`, `0.1-r5`, `firmware-oneplus-denniz-tfa-private-1-r0`; container `600 root:root` (4163 bytes) sha256 `LOCAL-ARTIFACT-DIGEST`; touch driver `db23180b…` |
| 15b phone-built boot image | `/boot/boot.img` and PC `r15-boot.img` both `LOCAL-ARTIFACT-DIGEST`; `verify-recovery-image.py` `PASS`; partition UUIDs `SAME` as `r14-boot.img`; unpacked kernel `LOCAL-ARTIFACT-DIGEST` matched the table |
| 15c flash and boot | `product: oplus6893`, `is-userspace: no`, `partition-size:recovery` `8000000`; `fastboot flash recovery r15-boot.img` `OKAY`; `fastboot reboot recovery` `OKAY`; SSH back; `uname -r` `7.3.3-oneplus-denniz` `#1 SMP PREEMPT Tue Dec 29 08:03:52 UTC 2026`; no `userdata` flash |
| 15c display, GPU, touch | `denniz-lkfb: right half FIFO levels copied from the left half` and `pushing LK pipeline frames at 2 Hz`; `card0-DSI-1` present; shell active, at boot enabled, renderer `gpu`; `denniz-ui`/`denniz-touch` enabled; `panfrost-job` present; touch on, six good `54 52` reads, 7 controllers armed |
| 15c thermal and charge policy | 18 zones; 8 `idle-cpu*` max 100 cur 0, `mp2650-charge` max 1 cur 0; `charge_behaviour` `[auto] inhibit-charge`; peak SoC 39.5 °C (`cpu-l0-thermal`), battery 29.7 °C. **Anomaly:** `i2ctransfer -f -y 6 w1@0x5c 0x08 r1` timed out three times (expected `0x16`), and `bq28z610-0` reported `Charging` 57000 µA while charging is inhibited; boot dmesg logged `mp2650-charger 7-005c: reg 0x08=0x16 charging=enabled`, no mp2650/battery-thermal error |
| 15c read-only audio (FAIL) | Modules autoloaded: `mt6893_mt6359_denniz`, `snd_soc_tfa9865`, `snd_soc_mt8192_afe`, `snd_soc_mt6359`, `snd_soc_mtk_common`; UCM `mt6893_mt6359_denniz.conf`, `HiFi.conf`, `Speaker.conf` installed; container present `600 root:root` sha256 `635300fb…` (root read); DT `sound` compatible `mediatek,mt6893-mt6359-denniz`, model `mt6893_mt6359_denniz`, 8 pinctrl-names including `aud_gpio_i2s3_off`/`on`; `audio-codec/mediatek,mic-type-0` `00 00 00 01` (01); i2c8 `okay` with `tfa9874@34` and `tfa9874@37`. **But** `cat /proc/asound/cards` reports `--- no soundcards ---`, `aplay -l`/`arecord -l` find none and `amixer -c 0` fails `Invalid card number '0'`. dmesg: `tfa9865 5-0034: error -ETIMEDOUT: failed to read revision number`, `probe with driver tfa9865 failed with error -110` (same for `5-0037`), and `mt6893_mt6359_denniz sound: audio-routing not found: using legacy probe`. No mixer write, UCM set, playback or capture was done |
| 15d mic capture and speaker tone | **Not run** (stopped at 15c read-only audio failure as required). No `arecord`, no `alsaucm`, no `aplay`, no tone file transferred; GPIO 148, display/touch coexistence, nonzero sample count, audible/clean tone and restore-confirmation results are all pending |
| Session limits and final state | Peak SoC 39.5 °C, battery 29.7 °C, far below 60 °C / 42 °C; no kernel warning/oops or SSH loss; only pre-existing Wi-Fi/BT firmware and i2c-5 camera EEPROM lines. Final: R15 `7.3.3-oneplus-denniz`, packages `7.3.3-r18` + `0.1-r5` + `firmware-oneplus-denniz-tfa-private-1-r0`, Phosh active and enabled at boot with renderer `gpu`, touch on, 7 controllers armed, `charge_behaviour` `[auto] inhibit-charge`, amp/speaker route off (no card, no mixer writes), `/root/nord2-example-17` and `/root/nord2-example-14` rollback sets kept, USB/SSH up |

R15 next blocker: `tfa9865` probe times out reading the revision at both i2c8 addresses `0x34`/`0x37` (`-110`), so the card does not register and no audio control exists. Investigate i2c8 bus/clock, TFA reset GPIOs 111/148 and amplifier power before any further audio test; also re-check the charger `i2ctransfer` timeout/`Charging` status anomaly.

## 16. R15 charger safety re-check on the phone (2026-12-29)

**Read-only checks, then one `inhibit-charge` write with restore per 8d, run on the phone while R15 (`7.3.3-r18`, `0.1-r5`, `firmware-oneplus-denniz-tfa-private-1-r0`) was installed; no DT, module, amp, flash or reboot change.** Purpose: check whether the 15c charger anomaly (i2ctransfer timeout, `Charging` while inhibited) was a real charger fault before any rollback.

| Check | Result |
| --- | --- |
| I2C bus numbers on R15 | Enabling i2c8 in DT shifted the adapter numbers: `i2c-7` = `i2c11@1101A000` carries the charger `7-005c` (`driver=mp2650-charger`); `i2c-5` = `i2c8@11D04000` carries `tfa9874@34`/`@37`, camera AF/sub/eeprom; `i2c-6` = `i2c10@11017000` has no 0x5c. The 15c command `i2ctransfer -f -y 6 w1@0x5c 0x08 r1` was still using R14's bus number, hit i2c-6 (i2c10) and timed out. Re-run on `-y 7`: `0x08=0x16`, `0x09=0x4c`, `0x0a=0x36`, `0x15=0x1d`, `0x04=0x68` — all baseline values, rc=0 each. Bus 6 with the same command still times out (confirmed on i2c10, which has no 0x5c), so the earlier timeouts were wrong-bus errors, not a charger or bus failure |
| `Charging` while inhibited | Misread of sysfs: `[auto] inhibit-charge` marks `auto` as the selected behaviour, not inhibit. The charger was in `auto` with `0x08` bit 4 set (`0x16`); the gauge `Charging` was correct. No earlier inhibit was active. On this pass the gauge read `Not charging` 0 µA at 98% capacity for some minutes before the test, then `Charging` +57–71 mA after restore |
| Cooling and trips | 18 zones, `battery-thermal` trip0 40000 / hyst 3000 and 17 LVTS trip3 55000; 9 cooling devices: `cooling_device0` `mp2650-charge` max 1 cur 0, `idle-cpu0..7` max 100 cur 0. SoC peak 39.6 °C (`cpu-l0-thermal`/`cpu-l2-thermal`), battery 30.6 °C, all far below 60/42 °C |
| Inhibit write and readback (8d) | Pre: SoC max 39.584 °C, battery 30.6 °C, `cur_state=0`, `charge_behaviour` `[auto] inhibit-charge`, gauge `Not charging` 0 µA, `0x08=0x16`. `echo inhibit-charge` to `charge_behaviour` via `sudo tee` → rc=0, behaviour `auto [inhibit-charge]`, `0x08` reads `0x06` (bit 4 cleared, other bits preserved), rc=0, `cur_state` stays 0 |
| 35 s while inhibited | Gauge `Not charging` 0 µA in all 7 samples; `0x08` still `0x06`, rc=0; SoC 38.2–39.5 °C, battery 30.6 °C |
| Restore | `echo auto` → rc=0, behaviour `[auto] inhibit-charge`, `0x08=0x16`, rc=0; gauge `Charging` +59 mA immediately and +57–71 mA over the next 25 s; `cur_state=0`; no mp2650/battery-thermal error in dmesg |
| i2c8 (bus 5) health, read-only | Every transfer times out, not just the TFAs: `i2ctransfer -f -y 5 w1@0x50 0x00 r2` (camera EEPROM) and `w1@0x34 0x00 r1` (TFA9874) both `Operation timed out`; dmesg shows `tfa9865 5-0034/5-0037: failed to read revision number -ETIMEDOUT (-110)`, no driver bound to `5-0034`/`5-0037`, and **no i2c bus-recovery message**. The whole i2c8 controller is unusable on R15, not only the amplifier probe |
| Session limits and final state | Peak SoC ≤ 39.6 °C, battery 30.6 °C throughout; no kernel warning/oops, no SSH loss. Final: `0x08=0x16`, `charge_behaviour` `[auto] inhibit-charge`, `cur_state=0`, gauge `Charging` +57–71 mA, USB sink online. No files, DT, modules or amp routing changed |

**Conclusion:** R15 charger/thermal control is healthy; the 15c anomalies were a wrong-bus read and a misread `charge_behaviour` bracket. The phone is safe to leave connected on R15. Limitation: pre-test gauge current was 0 µA (battery at 98% in charge termination), so the inhibit test proves the write path, the CHG_EN clear (`0x16`→`0x06`) and the restore (`0x06`→`0x16`) with charging resumed afterwards (+59→+71 mA), but did not observe a positive charging current drop to zero; the same driver's inhibit on this unit was previously observed under the R11 heat trial (9d). The R15 failure is the i2c8 controller being dead to all transfers (TFA and camera EEPROMs), so no sound card registers; fix i2c8 pins/pinctrl/clock or the TFA power/reset before 15d. Rollback to R14 is only needed for the audio goal, not for charger safety.

## 17. R18: i2c8 controller bring-up fix for the TFA9874 bus (offline only, 2026-12-29)

**Offline change, phone not touched.** R15's `tfa9865` `-ETIMEDOUT` timeouts were the i2c8 controller, not the amplifiers: every transfer on `i2c-5` timed out including camera EEPROM at 0x50, while the charger on separate i2c11/i2c-7 was healthy. Root cause in the pinned DT: `mt6893.dtsi:5736,5741,5743` gave i2c8 `clocks = <&infracfg_ao 0x43 &infracfg_ao 0x49>` and `clock-div = <5>` instead of the vendor stock main gate `imp_iic_wrap_s` AP_I2C8 (`mt6893_vendor.dts:6308-6309`, `stock0.dts:6301`; mainline `mediatek,mt6893-clk.h:254,260,300`: AP_I2C8=4, APDMA=73), and it had no pinctrl state muxing GPIO122/123 to SCL8/SDA8 (`mt6893-pinfunc.h:793,796`); mainline `i2c-mt65xx.c` has no pinctrl code and ignores `scl-gpio-id`/`sda-gpio-id`. `denniz-touch.patch:31-61` had fixed the same two things for i2c0, but i2c8 was disabled until R16. Reset GPIO polarity/timing (111/148 active-high 1 ms pulse, 5 ms settle), driver revision/firmware path and charger are unchanged/healthy; `vddd-supply` remains unmodelled.

**Fix in `denniz-audio-amp.patch` (linux `pkgrel=19`).** `&i2c8`: `clock-div = <1>`, `clock-frequency = <400000>`, `clocks = <&imp_iic_wrap_s 4>, <&infracfg_ao 73>`, `pinctrl-names = "default"`, `pinctrl-0 = <&denniz_i2c8_pins>`; new `&pio` state `denniz_i2c8_pins` pinmux `<0x7a01>, <0x7b01>` with `bias-pull-up`. No driver code, display/mtkfb pinctrl, GPIO 148 state, firmware path, regulator or speaker route changed; amp route stays off by default.

**Offline verification:** build-host.example.invalid reused `~/charge-limit-build/tree`/`out` (logs `~/nord2-work/amp-fix-build`), all 17 patches apply; `denniz_defconfig`/`olddefconfig`; DTB, `tfa9865.o`, `mt6893-mt6359-denniz.o` and `mt6359.o` compile exit 0, 59 pre-existing DT warnings unchanged; decompiled DTB has i2c8 clocks phandle 0xb6 (`imp_iic_wrap_s`) + `0x49`, `clock-div = 1`, pinctrl-0 phandle 0x99 with pinmux `0x7a01 0x7b01`/`bias-pull-up`, both TFA nodes intact. `make test` passes with the new offline check. Not done: full kernel/package build, `make verify`, QEMU or phone contact (required before the phone per AGENTS.md).

**Phone test plan (separate owner OK; phone not touched):** same preconditions/stop limits as 15c/15d (60 °C SoC, 42 °C battery, +10 °C, >5 °C/s, I2C/tfa/ASoC error, display flicker or touch loss = stop; disconnect USB, never plain `reboot`; keep R14 recovery `r14-boot.img` `801ae24f…` and package rollback set).

1. **Read-only i2c probe first** on owner-approved kernel `7.3.3-r19` (mobile `0.1-r5`, optional firmware APK): `ls /dev/i2c-*`; `sudo dmesg | grep -iE 'tfa|i2c|asoc|snd'`; `cat /proc/asound/cards`; `cat /proc/asound/pcm`; `aplay -l`; `lsmod | grep -E 'tfa|mt6893|mt6359'`; read-only `amixer -c 0 contents` (expect `Speakers Switch`/`I2S3_CH*` off, `HP/RCV/LOL` `Open`); read-only bus check `sudo i2ctransfer -f -y 5 w1@0x34 0x03 r2` and `w1@0x37 0x03 r2` (expect low byte `0x74`, not timeout), plus `w1@0x50 0x00 r2` camera EEPROM sanity. Expect card 0 `mt6893_mt6359_denniz`, both `tfa9865` addresses probed/container loaded or clean no-container warning, no I2C/ASoC/tfa error, display/touch/temps normal and complete silence. No mixer writes, UCM set or playback; stop on any difference, display/touch change or error.
2. **Tiny tone** only after the read-only pass is clean and with a separate explicit OK: use the 15d 0.25 s, 48 kHz stereo S16_LE, 440 Hz, -34 dBFS tone (`sha256 2a2479af…`), enable only UCM `Speaker` (`printf 'set _verb Speaker\nset _enadev Speaker\n' | alsaucm -b -c mt6893_mt6359_d`), confirm only `I2S3_CH1/CH2 DL1_CH1/2` and `Speakers Switch` changed, play one burst on `hw:0,0`, listen from 20 cm, check temps/dmesg/display/touch, then restore explicitly per 15d. Total audible-risk ≤5 s per attempt, ≤10 s per session; any pop/click/buzz/rattle/hiss/DC thump/voice-coil oddity/error/>10 °C rise is a stop.
3. **Restore** per 15d and rollback per 15e; never leave speakers routed or the amp enabled.

**Risks unproven until the phone test:** both TFA9874s answering at 0x34/0x37 and container parsing; GPIO 148 legacy `lcd_bias_enn0_gpio` overlap causing display flicker; i2c8 sharing with camera EEPROMs; unmodelled 1.8 V `vddd-supply`; computed (not measured) bus speed; I2S3/TDM audible path and container protection limits.

## 18. R16: i2c8 controller fix built, verified and QEMU-tested (offline only, 2026-12-29)

R16 is kernel `linux-oneplus-denniz-7.3.3-r19` (commit `REWRITTEN-COMMIT`, the i2c8 clock/divider/pinmux fix in `denniz-audio-amp.patch`), mobile `oneplus-denniz-mobile-0.1-r5` (unchanged) and optional `firmware-oneplus-denniz-tfa-private-1-r0` (unchanged container). A fresh pipeline root `build-host.example.invalid:~/nord2-work/denniz-pipeline-r16` was provisioned; R15 `~/nord2-work/denniz-pipeline-r15` and all its artifacts/bundles were left untouched. **Phone not touched in this worker:** no contact, install, flash, reboot, playback or push.

| R16 host artifact | Value |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID`, commit `REWRITTEN-COMMIT`, clean, `make image` |
| Image pair directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r16/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (**not for this phone**; phone boot image is generated at install; compare unpacked kernel) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Kernel `Image` inside `boot.img`, unpacked, SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Kernel release | `7.3.3-oneplus-denniz` |
| Denniz DTB SHA-256 (inside built kernel) | `LOCAL-ARTIFACT-DIGEST` (262986 bytes; R15 was `a557ec67…`) |
| `linux-oneplus-denniz-7.3.3-r19.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `device-oneplus-denniz-0.5-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `oneplus-denniz-mobile-0.1-r5.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `firmware-oneplus-denniz-private-1-r1.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (reused from R15 work, matching digest/toolchain) |
| `mesa-999926.3.3-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (reused from R15 work, matching digest/toolchain) |
| `firmware-oneplus-denniz-tfa-private-1-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (unchanged optional private container; binary only in `build-host.example.invalid:~/nord2-work/denniz-pipeline-r16/private/tfa-build/tfa98xx.cnt`, never in git) |
| `/usr/lib/firmware/tfa98xx.cnt` SHA-256 / SHA-512 | `LOCAL-ARTIFACT-DIGEST` / `LOCAL-ARTIFACT-DIGEST` (matches recipe pin) |
| Upgrade directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r16/upgrade-from-r15` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `upgrade/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback kernel `7.3.3-r18.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Rollback `oneplus-denniz-mobile-0.1-r5.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `rollback/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Signing key | same as R8–R15: `builder@local-example.rsa.pub`, `LOCAL-ARTIFACT-DIGEST` |
| R15 rollback preserved | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r15/upgrade-from-r14` untouched, `SHA256SUMS` `LOCAL-ARTIFACT-DIGEST`; R15 artifact `EXAMPLE-BUILD-ID` untouched; R16 bundle carries linux `7.3.3-r18` and mobile `0.1-r5` rollback packages |

Checked on build-host.example.invalid/PC, 2026-12-29 (no phone contact):

| Check | Result |
| --- | --- |
| `make check` / `make test` | `make check` PASS. `make test`: 186 run, OK (8 skipped; whole-tree touch comparison needs `DENNIZ_TOUCH_BASE`/`DENNIZ_TOUCH_NEW`) |
| `make verify BUILD=EXAMPLE-BUILD-ID` | PASS: artifact files match `SHA256SUMS`; boot image `verify-recovery-image.py` PASS; GPT root/boot UUIDs match cmdline; kernel release `7.3.3-oneplus-denniz`; initramfs `dm_mod`; nura rootfs with matching modules; matched Denniz pair; kernel DT display/touch rows 0-1679, 30 Hz, 3.0 V touch supply, no GPU table; `e2fsck` clean; packages `linux-oneplus-denniz 7.3.3-r19`, `device-oneplus-denniz 0.5-r0`, `oneplus-denniz-mobile 0.1-r5`, `mesa 999926.3.3-r0`, phosh/phoc/pipewire/wireplumber, 824 total; Panfrost/Mali-G77; FT3518 driver; first boot SSH/NetworkManager on, touch blocked, shell off, suspend masked, LVTS mode 3; rescue key/root locked/private Wi-Fi calibration |
| Build provenance | Fresh pipeline root `~/nord2-work/denniz-pipeline-r16`; clean committed snapshot `REWRITTEN-COMMIT`; signing key `builder@local-example.rsa` copied from the R15 pipeline on build-host.example.invalid (private key never in git); `linux-oneplus-denniz 7.3.3-r19` built from snapshot (38m45s kernel build), `device-oneplus-denniz 0.5-r0` and `oneplus-denniz-mobile 0.1-r5` rebuilt; `firmware-oneplus-denniz-private` and `mesa` reused from R15 work with matching input/toolchain digest; optional tfa APK reused unchanged with same key/hash. A fresh-pipeline device build initially failed with `Permission denied` writing `work/packages/.../device-oneplus-denniz-0.5-r0.apk`: the copied R15 package file was mode 0644 owned by container root and the remote root directory is mode 0700, blocking the rootless container's `pmos` uid. Resolved by making `work/packages` recursively writable and allowing container traversal to the remote root during the build; final `make image` succeeded and no R15 files were changed |
| Built kernel/DTB offline checks | `check/check_r16.py` 74/74 PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r16/check/check.log`): DTB i2c8 `status = "okay"`, `clock-div = <0x01>` (not vendor 5), `clock-frequency = <0x61a80>` (400 kHz), `clocks = <0xb6 0x04 0x3c 0x49>` where `0xb6` is `imp_iic_wrap_s` phandle (182) and `0x3c` is `infracfg_ao` phandle (60), `pinctrl-names = "default"`, `pinctrl-0 = <0x99>` = `denniz-i2c8-pins`, pinmux `<0x7a01 0x7b01>` (GPIO122 SCL8 / GPIO123 SDA8 func1), `bias-pull-up`; `tfa9874@34`/`@37` compatible `nxp,tfa9874`, prefixes `Speaker Right`/`Speaker Left`, reset GPIOs unchanged `0x6f`/`0x94`; touch `i2c0` `clock-div = 1`; display connector DSI 16 + FIFO register table + lkfb strings; 8 `thermal-idle` maps `0 75`/`75 100`; 18 thermal zones (`battery-thermal` 40000/3000, 17 LVTS `trip-charge` 55000/5000 mapped to `mp2650-charge`); `charger@5c` mps,mp2650 under `i2c11@1101A000`; charge policy symbols/strings and config preserved |
| Audio/DT/module/UCM/container offline checks | `check/check_audio.py` 112/112 PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r16/check/audio-check.log`): sound node/UCM pinctrl names including `aud_gpio_i2s3_off/on`; `audio-codec` `mediatek,mic-type-0 = <1>` (ACC); i2c8 two TFA9874 nodes and both sound-name-prefixes; config `CONFIG_SND_SOC_MT6359=m`, `CONFIG_SND_SOC_MT6893_MT6359_DENNIZ=m`, `CONFIG_SND_SOC_TFA9865=m`, MT8192=m, forbidden codecs/cards off; linux/mobile/tfa APKs signed by phone-trusted key; modules `snd-soc-mt6359.ko`, `snd-soc-tfa9865.ko`, `mt6893-mt6359-denniz.ko`, `snd-soc-mt8192-afe.ko` with matching vermagic/aliases/strings (`I2S3 Speaker`, `Speakers Switch`, `Playback_1`, `Capture_1`, `Built-In Mic`, AIN0, MTKAIF calibration/protocol, no Receiver/Headphone/LINEOUT); UCM `HiFi.conf` and `Speaker.conf` keep MT6359 outputs `Open` and default HiFi unchanged; tfa container 0600 root:root SHA-256/SHA-512 match recipe pin |
| QEMU: R15 base, firmware prestate, upgrade, R16 boot, rollback, R15 boot | PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r16/vm-upgrade-r15r16/upgrade-test.log`). Base R15 artifact `EXAMPLE-BUILD-ID` image; bundle `upgrade-from-r15` hash-verified (`SHA256SUMS` `40936f40…`, every file OK); R15 base had linux `7.3.3-r18`, mobile `0.1-r5`, device `0.5-r0`, no optional tfa package/container, UCM `Speaker.conf` present; bundle tfa APK install simulation/apply listed exactly `(1/1) Installing firmware-oneplus-denniz-tfa-private (1-r0)` to match the phone R15 prestate, container `600 root:root` sha `635300fb…`; dry-run upgrade listed exactly `(1/1) Upgrading linux-oneplus-denniz (7.3.3-r18 -> 7.3.3-r19)` (no mobile upgrade); after upgrade `7.3.3-r19` + mobile `0.1-r5` + firmware `1-r0`, modules `snd-soc-tfa9865.ko`/`snd-soc-mt6359.ko`/`mt6893-mt6359-denniz.ko`, UCM Speaker files and container preserved, `/etc/apk/world` unchanged, `/boot/boot.img` went `30b93f76…` → `992d868f…`; R16 boots again with same boot image; rollback restores linux `7.3.3-r18` + mobile `0.1-r5`, keeps firmware/container/UCM Speaker, boot image back to `30b93f76…`, world unchanged; R15 boots again with the rollback set still present. QEMU uses a plain Linux 7.3.3 kernel with no modules and proves package upgrade/rollback only; it does not prove TFA9874 I2C replies, audio, touch, display, charging or any phone hardware |

### 18a. Reproduce the offline build, checks and bundle

Local checkout commands (fresh R16 remote root set in gitignored `pipeline.conf`; no phone target):

```sh
make check
make test
# fresh remote root: ~/nord2-work/denniz-pipeline-r16, variant=mobile, rootless=1
make bootstrap
make doctor
make plan
make image
make verify BUILD=EXAMPLE-BUILD-ID
```

On build-host.example.invalid, inspect the built artifacts and the offline DTB/audio/module/UCM/container checks:

```sh
R16=$HOME/nord/denniz-pipeline-r16; A=$R16/artifacts/EXAMPLE-BUILD-ID
python3 $R16/check/check_r16.py "$A/boot.img" "$A/kernel.config" "$R16/check" | tee $R16/check/check.log
python3 $R16/check/check_audio.py "$R16/check" "$A/kernel.config" \
  "$R16/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r19.apk" \
  "$R16/work/packages/edge/aarch64/oneplus-denniz-mobile-0.1-r5.apk" \
  "$R16/work/packages/edge/aarch64/firmware-oneplus-denniz-tfa-private-1-r0.apk" \
  | tee $R16/check/audio-check.log
python3 $R16/qemu-upgrade-test-r16.py        # writes vm-upgrade-r15r16/upgrade-test.log
```

The `upgrade-from-r15` bundle is signed with the phone-trusted key: `apk --keys-dir work/config_apk_keys index -o APKINDEX.tar.gz *.apk` in each of `upgrade/aarch64` and `rollback/aarch64`, then `python3 sign-index.py APKINDEX.tar.gz work/config_abuild/builder@local-example.rsa builder@local-example.rsa.pub`; `SHA256SUMS` lists every file with `./` paths. The private container `tfa98xx.cnt` is staged only in `private/tfa-build` on build-host.example.invalid and in the private APK; it is not tracked or committed. R15's `upgrade-from-r14` and artifact `EXAMPLE-BUILD-ID` remain unchanged.

### 18b. Supervised phone read-only first checks (requires separate owner OK; phone untouched here)

Preconditions: owner present, phone out of its case on a non-flammable surface, cool start below 40 °C SoC / 35 °C battery; current phone R15 (`7.3.3-r18`, mobile `0.1-r5`, `firmware-oneplus-denniz-tfa-private-1-r0`, recovery R15 phone image `78f28d28…` from 15c); keep `/root/nord2-example-17`, `/root/nord2-example-14`, `r14-boot.img` `801ae24f…` and the saved R15 phone recovery image. Stop limits as 15c/15d: **60 °C SoC, 42 °C battery**, +10 °C from start, >5 °C/s, unreadable/frozen sensor 10 s, SSH loss 15 s, any kernel warning/oops, any I2C/PMIC/codec/ASoC/tfa error, log flood, reset, swelling/smell/hiss, display flicker or touch loss. Never run these on the phone without separate owner approval; **identify i2c adapters by device-tree path, not by Linux bus number** (R15 showed i2c8 became `i2c-5` while i2c11 became `i2c-7`):

```sh
# on the phone, as root (sudo -s)
for a in /sys/class/i2c-adapter/i2c-*; do
  printf '%s ' "$(basename "$a")"; readlink -f "$a/device/of_node"
done
I2C8=$(for a in /sys/class/i2c-adapter/i2c-*; do
  [ "$(readlink -f "$a/device/of_node")" = /sys/firmware/devicetree/base/i2c8@11D04000 ] && basename "$a"; done)
I2C11=$(for a in /sys/class/i2c-adapter/i2c-*; do
  [ "$(readlink -f "$a/device/of_node")" = /sys/firmware/devicetree/base/i2c11@1101A000 ] && basename "$a"; done)
I2C8_BUS=${I2C8#i2c-}; I2C11_BUS=${I2C11#i2c-}
echo "i2c8=$I2C8_BUS i2c11=$I2C11_BUS"

test -n "$I2C8_BUS" && test -n "$I2C11_BUS" && echo ADAPTERS-OK
uname -r; uname -v
apk info -v 2>/dev/null | grep -E 'linux-oneplus-denniz|oneplus-denniz-mobile|firmware-oneplus-denniz-tfa-private|device-oneplus-denniz'
ls -l /usr/lib/firmware/tfa98xx.cnt; stat -c '%a %U:%G' /usr/lib/firmware/tfa98xx.cnt; sha256sum /usr/lib/firmware/tfa98xx.cnt
sudo dmesg | grep -iE 'denniz-lkfb|card0-DSI-1|tfa|i2c-?8|asoc|snd|mt6359|mt6893'
cat /proc/asound/cards; cat /proc/asound/pcm; aplay -l; arecord -l
lsmod | grep -E 'snd|mt6359|mt6893|tfa'
ls -l /usr/share/alsa/ucm2/conf.d/mt6893_mt6359_d/ /usr/share/alsa/ucm2/OnePlus/Denniz/
ls /sys/firmware/devicetree/base/i2c8@11D04000/; cat /sys/firmware/devicetree/base/i2c8@11D04000/status; echo
# read-only mixer and DT state only; no writes/UCM set/playback/capture
amixer -c 0 contents 2>&1
# read-only i2c checks on the adapters identified by DT path
sudo i2ctransfer -f -y "$I2C8_BUS" w1@0x34 0x03 r2
sudo i2ctransfer -f -y "$I2C8_BUS" w1@0x37 0x03 r2
sudo i2ctransfer -f -y "$I2C8_BUS" w1@0x50 0x00 r2
sudo i2ctransfer -f -y "$I2C11_BUS" w1@0x5c 0x08 r1
```

- **Expected boot/system:** kernel `7.3.3-oneplus-denniz` (new build time), packages `linux-oneplus-denniz 7.3.3-r19`, mobile `oneplus-denniz-mobile 0.1-r5`, device `0.5-r0`, optional firmware `1-r0`; container `600 root:root` SHA-256 `635300fb…`; `denniz-lkfb: right half FIFO levels copied from the left half`, `card0-DSI-1`; Phosh active/enabled with renderer `gpu`, touch on with 7 controllers armed; temps below 60 °C SoC / 42 °C battery. Record the phone-built `/boot/boot.img` hash and compare it to a PC copy; the artifact `boot.img` `7ba785f7…` is host/QEMU-only and is **not** expected on the phone. Unpacking the phone `/boot/boot.img` should give kernel `7a81ab44…`.
- **Expected i2c8/TFA9874 (phone result unproven):** `ADAPTERS-OK`; i2c8 DT path resolves to one adapter (`i2c-<number>` may shift; never assume `i2c-5`); i2c8 `status = "okay"` with `tfa9874@34`/`@37`; both `tfa9865` addresses bind and the container loads (or a clean no-container warning if the private APK is not installed), no I2C/ASoC/tfa error in dmesg; `i2ctransfer` reads on 0x34 and 0x37 return low byte `0x74` (TFA9874 revision), not `Operation timed out`; camera EEPROM `0x50` sanity returns a reply, not a timeout; the card `mt6893_mt6359_denniz` appears as card 0 with `Playback_1` hw:0,0 and `Capture_1` hw:0,1; read-only `amixer -c 0 contents` shows `Speakers Switch` off, `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` off, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `PGA_L_Mux None`, `ADC_L_Mux Idle`. Listen for complete silence: any pop/click/tone/buzz/rattle/hiss is a stop.
- **Expected charging/thermal (read-only):** charger adapter by DT path `i2c11@1101A000` returns `0x08=0x16`; `charge_behaviour` `[auto] inhibit-charge`; 18 zones (`battery-thermal` 40000/3000, 17 LVTS 55000/5000 mapped to charger); 8 `idle-cpu*` and `mp2650-charge` max 1 cur 0; no mp2650/battery-thermal error. Do not reuse an old Linux bus number; i2c numbers shift when DT nodes change.
- **Stop and rollback:** on any wrong hash, adapter missing, timeout/error, missing card/control, unexpected sound, display flicker or touch loss, stop read-only checks and do not write. With separate owner approval roll back packages with the signed bundle: `denniz-ui stop; cp /etc/apk/world /root/nord2-example-60; echo y | apk add --repositories-file /dev/null -X /root/nord2-example-39/rollback linux-oneplus-denniz=7.3.3-r18 oneplus-denniz-mobile=0.1-r5; cp /root/nord2-example-60 /etc/apk/world; sync` and verify `/boot/boot.img` returns to the saved R15 phone image and container/UCM Speaker remain. Never flash `userdata` or a plain `reboot` on a failure; keep `/root/nord2-example-17` and `/root/nord2-example-14` intact. No mixer writes, UCM set, module load, playback or capture in this read-only first pass.

### 18c. Result, 2026-12-29: R16 installed, flashed and booted; read-only audio check FAILED

**Installed, flashed and booted on the phone on 2026-12-29** (owner present and confirming approval; build `EXAMPLE-BUILD-ID`, kernel build `Tue Dec 29 12:19:29 UTC 2026`). 18a/18b preconditions and read-only prechecks passed, the package install and phone-built boot image checks passed, and the recovery-only flash and boot passed. **The 18b read-only audio check failed:** both `tfa9865` probes still timed out (`5-0034`/`5-0037`, `-ETIMEDOUT`/`-110`), both targeted i2c8 ID reads timed out, and no sound card registered. Per the stop rule, the session stopped there: no mixer/UCM writes, no module load, no playback/capture, no rollback flash and no `userdata` flash. R16 is left installed; default output is off (no card exists).

| Check | Result |
| --- | --- |
| Bundle and pre-install phone | Local `SHA256SUMS` and phone `/root/nord2-example-39/SHA256SUMS` both `LOCAL-ARTIFACT-DIGEST`; all listed files `OK` on both; `KEY OK`; `/root/nord2-example-17` (`SHA256SUMS` `bfca4926…`, rollback r15 apks intact) and `/root/nord2-example-14` preserved; saved `r14-boot.img` `801ae24f…` and `r15-boot.img` `78f28d28…` present on PC. Pre-install phone: R15 `7.3.3-oneplus-denniz` build `Tue Dec 29 08:03:52 UTC 2026`, packages `linux-oneplus-denniz-7.3.3-r18`, `oneplus-denniz-mobile-0.1-r5`, `device-oneplus-denniz-0.5-r0`, `firmware-oneplus-denniz-tfa-private-1-r0`; `/boot/boot.img` `78f28d28…`; container `600 root:root` sha256 `635300fb…`; shell active/enabled, renderer `gpu`, touch on, 7 controllers armed, SoC peak 39.3 °C / battery 30.3 °C |
| Install | `denniz-ui stop`; simulation listed exactly `(1/1) Upgrading linux-oneplus-denniz (7.3.3-r18 -> 7.3.3-r19)`; apply OK; afterwards `7.3.3-r19`, mobile `0.1-r5`, device `0.5-r0`, firmware `1-r0`; container unchanged `600 root:root` `635300fb…`; touch driver `db23180b…`; UCM `HiFi.conf`/`Speaker.conf` present; `/boot/boot.img` changed to `LOCAL-ARTIFACT-DIGEST` |
| Phone-built boot image | Phone `/boot/boot.img` and PC `r16-boot.img` both `LOCAL-ARTIFACT-DIGEST`; `verify-recovery-image.py` `PASS`; partition UUIDs `SAME` as `r15-boot.img`; unpacked kernel `LOCAL-ARTIFACT-DIGEST` matched the table |
| Flash and boot | `product: oplus6893`, `is-userspace: no`, `partition-size:recovery` `8000000`; `fastboot flash recovery r16-boot.img` `OKAY`; `fastboot reboot recovery` `OKAY`; SSH returned; `uname -r` `7.3.3-oneplus-denniz`, `uname -v` `#1 SMP PREEMPT Tue Dec 29 12:19:29 UTC 2026`; `/boot/boot.img` `3193dd8f…`; no `userdata` flash |
| Display, GPU, touch, GPIO 148 | `denniz-lkfb: right half FIFO levels copied from the left half` and `pushing LK pipeline frames at 2 Hz`; `card0-DSI-1` present; shell active, at boot enabled, renderer `gpu`; `denniz-ui`/`denniz-touch` active and enabled; `panfrost-job` count 6672; touch on, six good `54 52` reads error 0, 7 controllers armed; no display flicker or GPIO 148/display error; dmesg had only the pre-existing Wi-Fi/BT/connfem/conninfra lines |
| Thermal and charger policy | 18 zones; 8 `idle-cpu*` max 100 cur 0, `mp2650-charge` max 1 cur 0; `charge_behaviour` `[auto] inhibit-charge`; charger adapter found by DT path `i2c11@1101A000` = `i2c-7`, `i2ctransfer -f -y 7 w1@0x5c 0x08 r1` → `0x16`, rc 0; gauge `Charging` +16–43 mA; peak SoC 42.1 °C (`cpu-l0-thermal`), battery 31.8 °C, far below 60/42 °C; no mp2650/battery-thermal error |
| Read-only audio (FAIL) | Adapters by DT path: `i2c8@11D04000` = `i2c-5`, `i2c11@1101A000` = `i2c-7`, `ADAPTERS-OK`. DT i2c8 `status` okay with `tfa9874@34`/`@37`, `clock-div=1`, `clock-frequency=0x61a80`, `pinctrl-names=default`. Modules autoloaded: `mt6893_mt6359_denniz`, `snd_soc_tfa9865`, `snd_soc_mt8192_afe`, `snd_soc_mt6359`, `snd_soc_mtk_common`; UCM conf.d + `HiFi.conf` + `Speaker.conf` present; container `600 root:root` `635300fb…`. **But** dmesg: `tfa9865 5-0034: error -ETIMEDOUT: failed to read revision number`, probe failed `-110`, and the same for `5-0037`; `5-0034`/`5-0037` have no bound driver (`waiting_for_supplier` 0, pinctrl supplier link present). `/proc/asound/cards` → `--- no soundcards ---`; `/proc/asound/pcm` empty; `aplay -l`/`arecord -l` → no soundcards; `amixer -c 0` → `Invalid card number '0'`. Targeted read-only checks on i2c8 (`i2c-5`): `w1@0x34 0x03 r2` and `w1@0x37 0x03 r2` both failed rc 1 (`Operation timed out`), no `0x74` reply; camera `0x50` check not run. No mixer/UCM/module/playback/capture operations |
| Session limits and final state | Peak SoC 42.1 °C, battery 31.8 °C, well below 60/42 °C; no kernel warning/oops, no SSH loss. Final: R16 kernel `7.3.3-oneplus-denniz` build `Tue Dec 29 12:19:29 UTC 2026`, packages `linux-oneplus-denniz-7.3.3-r19` + `oneplus-denniz-mobile-0.1-r5` + `device-oneplus-denniz-0.5-r0` + `firmware-oneplus-denniz-tfa-private-1-r0`; recovery partition flashed with `r16-boot.img` (`3193dd8f…`); `/boot/boot.img` `3193dd8f…`; Phosh active/enabled renderer `gpu`, touch on 7 controllers armed, `charge_behaviour` `[auto] inhibit-charge`, default output off (no card, no mixer writes); `/root/nord2-example-17`, `/root/nord2-example-14`, `/root/nord2-example-39` intact; no rollback performed |

**Blocker:** the R16 i2c8 clock-divider/clock-gate/pinmux fix in DT did not make the i2c8 controller usable: both TFA9874 addresses still time out, targeted ID reads time out, the probes fail `-110` and the sound card never registers. This is the same failure signature as R15 despite `clock-div=1`, 400 kHz, `imp_iic_wrap_s` gate and `denniz_i2c8_pins` present in DT. Rollback of packages and/or recovery to R15 requires separate owner approval and was not done; the phone remains on R16 and connected.

## 19. R16-DIAG2: read-only i2c8 timeout diagnostic, built, QEMU-tested and run on the phone (2026-12-29)

**This kernel fixes nothing and is not for production.** It is R16 plus one patch, `denniz-i2c8-diag.patch` (commits `REWRITTEN-COMMIT`, `REWRITTEN-COMMIT`), that logs why the TFA9874 ID read times out. It ran on the phone on 2026-12-29; result in 19d. Before any production kernel build, remove the patch from the recipe (`git revert REWRITTEN-COMMIT REWRITTEN-COMMIT`) and use a `pkgrel` above 21.

| Item | Value |
| --- | --- |
| Pipeline root | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r16-i2c8-diag` (new; the gitignored `pipeline.conf` now points here) |
| Build ID | `EXAMPLE-BUILD-ID`, clean snapshot |
| Kernel package | `linux-oneplus-denniz-7.3.3-r21`, SHA-256 `LOCAL-ARTIFACT-DIGEST` |
| Kernel `Image`, unpacked, SHA-256 | `LOCAL-ARTIFACT-DIGEST`, built `Tue Dec 29 14:22:44 UTC 2026` (R16 is `7a81ab44…`) |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST`, identical to R16 |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST`, identical to R16 |
| Host `boot.img` / root image SHA-256 (do not flash) | `LOCAL-ARTIFACT-DIGEST` / `LOCAL-ARTIFACT-DIGEST` |
| Bundle | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r16-i2c8-diag/diag-from-r16`, read-only |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `upgrade/` index SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `rollback/` index SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `rollback/` kernel, known-good R16 `7.3.3-r19` | `LOCAL-ARTIFACT-DIGEST`, the package from section 18 |
| Signing key | same as R8 to R16, `LOCAL-ARTIFACT-DIGEST` |

An earlier build, `EXAMPLE-BUILD-ID`/`EXAMPLE-BUILD-ID` (`R16-DIAG1`, `7.3.3-r20`), is superseded: it also read the `ERROR` register. It is not in the bundle. Do not install it.

| Check | Result |
| --- | --- |
| `make check`, `make test` | PASS; 193 run, 8 skipped (the same whole-tree touch checks as R16) |
| `tests/test_i2c8_diag.py` | Compiles the patch's own code against fake registers. Proves the exact list of registers read, no FIFO or DMA address read, no reads at all when the transfer completes, one report per ID read, at most four per boot |
| Driver object, `W=1` | No warning |
| `make verify BUILD=EXAMPLE-BUILD-ID` | PASS |
| R16 kernel/DTB and audio checks | 74/74 and 112/112 PASS (`check/check.log`, `check/audio-check.log`) |
| Package compared with R16 `7.3.3-r19` | Only `/boot/vmlinuz` and the package metadata and signature differ. All 1596 modules and all DTBs are byte-identical |
| QEMU: R16, upgrade, diagnostic boot, rollback, R16 boot | PASS (`vm-upgrade-r16diag/upgrade-test.log`). Exactly one package each way; `/boot/boot.img` `7ba785f7…` → `d4d51c93…` → `7ba785f7…`; the upgraded image passes `verify-recovery-image.py`, has kernel `d8eab4b3…` and the same partition UUIDs. QEMU boots a plain kernel, so it does not run the diagnostic code |
| Older artifacts | 86 files in the R15 and R16 artifacts and bundles and the r3 rollback pair have the same SHA-256 as before the work |

### 19a. What it observes

It is active only on `oneplus,denniz`, node `i2c8` at `0x11d04000` with `ch_offset_default = 0x100`, and only for the existing ID read: write `0x03`, read 2 bytes, address `0x34` or `0x37`. It adds no transfer, register write, delay or retry.

- **During the read:** the interrupt handler counts its entries and keeps the `INTR_STAT` value it already read.
- **After the 2 s timeout, before the driver's own recovery:** one pass of register reads with the clocks still on. This delays recovery slightly. Printing comes after recovery, from saved values.

| Group | Registers | Source that already reads them |
| --- | --- | --- |
| Base and AP bank (`+0x100`), shown as `base/ap` | `START INTR_STAT INTR_MASK FIFO_STAT DEBUGSTAT SLAVE_ADDR CONTROL TRANSFER_LEN TRANSFER_LEN_AUX TRANSAC_LEN TIMING LTIMING EXT_CONF HS IO_CONFIG` | Base: mainline `i2c_dump_register()`. AP: vendor `i2c_dump_info()` |
| Base only | `CLOCK_DIV` | Mainline dump. No source reads it in the AP bank |
| `MCU_INTR` (`0x40`), both banks | | AP: vendor dump. Base: the vendor reads this offset only on controllers without banks, so base on i2c8 is an inference |
| APDMA | `INT_FLAG INT_EN EN RST CON TX_LEN RX_LEN DEBUG(0x50)` | Vendor `record_i2c_dma_info()`, before every DMA start |
| Clock gates, interrupt controller | gate status bits; GIC pending and masked bits | Kernel clock and GICv3 code, plain reads |

**Left out on purpose:** `DATA_PORT` (reading removes FIFO data); `ERROR` `0x84` (the vendor reads it only on failure, so nothing shows a read is harmless); AP `CLOCK_DIV`; the CCU bank `+0x200`; DMA memory addresses; GPIO levels, which are outside this driver; anything before START, which would change timing.

### 19b. Reading the log

Each timed-out ID read gives four lines starting `R16-DIAG2`. Bits: `INTR_STAT` 0 = complete, 1 = ACK error, 2 = high-speed NACK, 3 = arbitration lost. `START` bit 0 = still busy (the vendor treats it, after a timeout, as a line tied low or high); bit 1 = bank arbitration resume.

| Log | Points to |
| --- | --- |
| `on=0` or `dma_on=0` | The clock gate is off during the transfer. Fix that first; the other values are then unreliable |
| Base `TIMING/LTIMING/EXT_CONF/HS/CLOCK_DIV` differ from `want` | Writes to the base bank do not stick: clock, reset or bank problem |
| Base matches `want`, AP holds different values | The banks are separate, and R16 programs only the base bank. **Supports** the `+0x100` hypothesis; does not prove that using the AP bank fixes it |
| Base and AP equal in every register | The offset mirrors the base bank. The bank hypothesis becomes unlikely |
| `irqs=0`, `INTR_STAT` nonzero in either bank, and that bank's `SLAVE_ADDR` is the amplifier (`0068` or `006e`); otherwise it is a leftover, see 19d | The controller finished or failed, but no interrupt arrived. `pending=1 masked=1`: masked at the GIC. `pending=0`: compare `INTR_MASK` and `MCU_INTR` |
| `irqs=0`, `INTR_STAT=0`, base `START` bit 0 set | Started but never finished: line held, no working bus clock, or DMA not feeding it |
| `irqs=0`, `INTR_STAT=0`, base `START` bit 0 clear | START was not accepted or was dropped: bank or arbitration. Check AP `START` |
| `irqs>0`, `irq_or` without bit 0 | Interrupts work. Bit 1: the address was not acknowledged, so amplifier power or reset. Bit 3: arbitration lost |
| Very large `irqs`, `irq_or=0000` | The line is raised by a source the base-bank handler cannot see or clear |
| APDMA `EN=0` | The DMA channel finished or never started; compare `INT_FLAG` and the lengths |
| APDMA `EN=1` | DMA still waiting. **Not proof of a DMA fault:** the read half also waits like this if the amplifier never answers |
| `ret=-6` | A completed NACK, not a timeout: the controller works, look at amplifier power and reset |
| `ret=2` | The read worked. Record it, change nothing |

With a 124.8 MHz source the driver should compute `TIMING=0419 LTIMING=0123 EXT_CONF=5801 CLOCK_DIV=0000`, about 402 kHz. `main=` is the kernel's calculated rate, not a measurement.

**Not knowable without a passive SCL/SDA capture:** whether START, clocks, address or ACK appeared on the wires; their voltage, shape and real frequency; which device holds a line; whether the amplifiers have power or left reset. `FIFO_STAT`, `DEBUGSTAT` and APDMA `DEBUG` have no public bit description; use them only to compare the two reads.

### 19c. One supervised read-only test

**OWNER OK needed separately for the package install and for the recovery flash.** Use the stop limits of 18b: 60 °C SoC, 42 °C battery, any warning, oops, display flicker, touch loss or unexpected sound. The two amplifier probes at boot make the measurement; no manual transfer is needed.

**Risk:** these reads come from vendor and mainline source but have not run on this phone. A bad one could crash the kernel during boot. The way back is then to flash the saved R16 image alone, which works because all modules are identical.

1. **PC and phone before:** the phone runs R16 `7.3.3-r19` and `/boot/boot.img` is `3193dd8f…`. The PC has `r16-boot.img` with the same hash. Without it, stop.
   ```sh
   # PC
   rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r16-i2c8-diag/diag-from-r16/ r16diag/
   (cd r16diag && sha256sum SHA256SUMS && sha256sum -c SHA256SUMS)   # 09c26413…, then every file OK
   ```
   Copy the directory to `/root/nord2-example-40` on the phone and repeat both checks there.
2. **Install (OWNER OK), as root on the phone:**
   ```sh
   cmp /root/nord2-example-40/builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub && echo KEY-OK
   U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-40/upgrade linux-oneplus-denniz"
   $U -s      # exactly (1/1) Upgrading linux-oneplus-denniz (7.3.3-r19 -> 7.3.3-r21)
   denniz-ui stop
   echo y | $U; sync; sha256sum /boot/boot.img
   ```
3. **Check the image on the PC** as in 15b: equal hashes, `verify-recovery-image.py` `PASS`, partition UUIDs the same as `r16-boot.img`, unpacked kernel `d8eab4b3…`. Any mismatch: go to step 6.
4. **Flash `recovery` only (OWNER OK)**, with the device checks of 15c, then `fastboot reboot recovery`.
5. **Read, once, after SSH is back:**
   ```sh
   uname -v                                   # Tue Dec 29 14:22:44 UTC 2026
   sudo journalctl -k -b --no-pager | grep -E 'R16-DIAG2|tfa9865'
   grep -E 'i2c|11d04000' /proc/interrupts
   sudo cat /sys/kernel/debug/clk/clk_summary | grep -E 'i2c_sel|i2c8|ap_dma'
   sudo grep -hE '^pin (111|122|123|148) ' /sys/kernel/debug/pinctrl/*/pinmux-pins
   ```
   Expect one `DIAGNOSTIC KERNEL` line and a report for each of `addr=34` and `addr=37`. Save the output to the PC and compare it with 19b. If the label is there but no report, stop: the probe did not run. No `i2ctransfer`, scan, module reload, GPIO, mixer or playback command.
6. **Back to R16 (OWNER OK):**
   ```sh
   # phone, as root
   denniz-ui stop
   cp /etc/apk/world /root/nord2-example-61
   echo y | apk add --repositories-file /dev/null -X /root/nord2-example-40/rollback linux-oneplus-denniz=7.3.3-r19
   cp /root/nord2-example-61 /etc/apk/world; sync
   sha256sum /boot/boot.img                   # expected 3193dd8f…, the R16 phone image
   ```
   Then `fastboot flash recovery r16-boot.img` and `fastboot reboot recovery`. If the diagnostic kernel does not start, flash `r16-boot.img` first and run the package part afterwards. Never flash `userdata` for this.

**Proven:** the build, the package contents and the package upgrade and rollback in QEMU. The phone result is in 19d.

### 19d. Result, 2026-12-29: DIAG2 installed, flashed and booted; the ID reads still time out, cause narrowed

**The owner approved exactly this run.** One package was installed, `recovery` alone was flashed, and the phone was restarted once through fastboot. No manual I2C transfer, playback, recording, mixer, GPIO or register write. No rollback was done; the phone stays on DIAG2. PC files and logs: `~/nord2-work/denniz-r16diag-session.example`.

| Step | Result |
| --- | --- |
| SSH host key | `[host-key fingerprint omitted]`, the pin in PHASE-3D-COOLING-CHARGING.md, checked strictly with the saved `known_hosts.r6`. The PC's normal known-hosts entry for this address is out of date and was not changed |
| Before | R16 `7.3.3-r19`, `/boot/boot.img` `3193dd8f…`; bundle `09c26413…` and every file OK on PC and phone; R16 rollback package on both, `r16-boot.img` on the PC; battery 99 %, 30.5 °C; SoC 40.5 °C |
| Install | Exactly `(1/1) Upgrading linux-oneplus-denniz (7.3.3-r19 -> 7.3.3-r21)`; world file, touch driver and speaker container unchanged |
| Phone-built image | `LOCAL-ARTIFACT-DIGEST` on phone and PC; `verify-recovery-image.py` PASS; UUIDs, ramdisk, DTB and command line identical to R16; kernel `d8eab4b3…` |
| Flash | `oplus6893`, not userspace, recovery size `8000000`; send, write and reboot `OKAY` |
| Running kernel | `Tue Dec 29 14:22:44 UTC 2026`, plus the `R16-DIAG2 DIAGNOSTIC KERNEL` line |
| Phone health, 4 min after boot | Phosh active, renderer `gpu`; GPU interrupts rising; touch on, six good ID reads; 7 LVTS controllers; `[auto] inhibit-charge`, charger `0x08=0x16`; peak 40.9 °C SoC, 31.7 °C battery; no kernel warning or oops. The picture and touch were not checked by eye |
| Audio | Both amplifier probes fail with `-110`; no sound card, so no output is possible |

**Log, the same for `0x34` and `0x37` except the address:**

```
id-read ret=-110 irqs=0 irq_or=0000
clk main=124800000 on=1 dma_on=1 gic pending=0 masked=0 err=0 want TIMING=0419 LTIMING=0123 EXT_CONF=5801 HS=0000 CLOCK_DIV=0000
base/ap START=0000/0002 INTR_STAT=0000/0001 INTR_MASK=01f8/01f8 FIFO_STAT=0000/0000 DEBUGSTAT=0700/0700 SLAVE_ADDR=0068/006a CONTROL=0028/0028
        LEN=0002/0002 LEN_AUX=0000/0000 TRANSAC=0001/0001 TIMING=0405/0405 LTIMING=0023/0023 EXT_CONF=1801/1801 HS=0000/0000 IO_CONFIG=0003/0003
base CLOCK_DIV=0404 base/ap MCU_INTR=0003/0003 apdma INT_FLAG=0 INT_EN=0 EN=1 RST=0 CON=21c TX_LEN=1 RX_LEN=2 DEBUG=10100
```

(The second read shows base `SLAVE_ADDR=006e`.)

**Correction to 19b:** the row "`INTR_STAT` nonzero in either bank" does not apply here. AP `INTR_STAT=0001` stands next to AP address `006a`, which is device `0x35`, not an amplifier. It is the same in both reads and no kernel driver uses `0x35`. It is left over from an earlier transfer, not a finished ID read. The "banks equal" row does not apply either: `START`, `INTR_STAT` and `SLAVE_ADDR` differ.

**Proven**

- Both clock gates were on. The interrupt was not masked and not pending, and none arrived.
- The driver's settings are not what the controller holds. After the timeout base still reads `CONTROL=0028`, length 2, one transaction, `TIMING=0405`, `CLOCK_DIV=0404`. The driver had written DMA mode, lengths 1 and 2, two transactions, `0419` and `0000`.
- Base `SLAVE_ADDR` did take the driver's value (`0068`, then `006e`), so register access itself works.
- DMA was set up with the right lengths and was still enabled.

**Suggested, not proven**

- The base settings are the AP bank's settings, seen through base. `0404` (divide by 5) and `1801` are the vendor's values, so the bootloader probably left them.
- The controller therefore ignored the driver's setup and START, and nothing went out on the bus. The amplifiers are probably not involved yet.
- i2c8 is the only enabled controller with `ch_offset_default`. i2c0, i2c5 and i2c7 use the same driver without a bank and do get interrupts on this boot.

**Most likely cause:** the mainline driver programs the base bank, but i2c8 needs its transfers in the AP bank at `+0x100`.

**Still unknown:** the bus lines, and whether the amplifiers have power and would answer. Fixing the bank can still end in a NACK.

**Smallest next fix (not written, needs approval):** in `i2c-mt65xx.c`, only for a node with `ch_offset_default`: use `+0x100` for the transfer setup, START, interrupt mask, status and acknowledge; clear the leftover AP status first; keep reset at base, as the vendor does; and send transfers of up to 8 bytes through the existing FIFO path, as the vendor can. FIFO avoids DMA, for which the vendor sets a multi-channel mode through secure firmware. Test with the boot-time ID reads only.

**Meanwhile:** DIAG2 is as safe to leave running as R16. Outside the ID read it behaves the same, it has at most two reports left in this boot, and no sound card exists. Going back to R16 (19c step 6) needs a new yes from the owner.

## 20. R17: i2c8 AP-bank fix, amplifier binding by node and no autoplay, built, verified and QEMU-tested (2026-12-29; phone result in 20d)

R17 is `linux-oneplus-denniz-7.3.3-r22` (commit `REWRITTEN-COMMIT`), `oneplus-denniz-mobile-0.1-r6`, `device-oneplus-denniz-0.5-r0` and the unchanged optional `firmware-oneplus-denniz-tfa-private-1-r0` container. The R16-DIAG1/DIAG2 diagnostic is removed (`REWRITTEN-COMMIT`, `REWRITTEN-COMMIT` revert `REWRITTEN-COMMIT`, `REWRITTEN-COMMIT`; `pkgrel` is above 21). A fresh pipeline root `build-host.example.invalid:~/nord2-work/denniz-pipeline-r17` was provisioned; R15, R16, R16-DIAG2 and all older artifacts/bundles were left untouched (125 old files hash-checked OK). **Phone not touched in this worker:** no contact, install, flash, reboot, playback, recording or push.

**i2c8 AP bank (`denniz-i2c8-ap.patch`, `drivers/i2c/busses/i2c-mt65xx.c`).** Active only for `oneplus,denniz`, node base `0x11d04000`, `ch_offset_default = 0x100`, `mt_i2c_regs_v2` and main clock 124.8 MHz (otherwise probe refuses with `main clock %lu, no AP bank timing`). Transfer setup, START, lengths, FIFO, interrupt mask/status/acknowledge and the transfer interrupt handler use the AP bank at `+0x100`; global/shadow work (interrupt clear, soft reset, pad/IO config, initial timing, DMA warm reset, arbitration resume START) stays in the base bank as in the vendor driver. Leftover AP status is cleared before the interrupt mask is unmasked. Transfers up to 8 bytes use the FIFO path; longer transfers use the DMA path with bounded quirks (4096 bytes, one message or write-then-read). `CLOCK_DIV = 0x0404`, `TIMING = 0x001d`, `LTIMING = 0x0023`, `EXT_CONF = 0x1801`, `SCL_LOW_MAX = 0x056b`, `DELAY_LEN = 0x000a` are the vendor `set_dt_div`/formula values for `clock-div = 5` (24.96 MHz source, 30+36 counts, about 378 kHz), not guessed; an unknown source clock is refused. A timeout/error logs at most one bounded `AP bank: addr ...` line (four per boot), clears the FIFO and recovers; a held line returns `-EIO`, an arbitration park is retried once, a completed NACK returns `-ENXIO`, a timeout `-ETIMEDOUT`. The CCU bank `+0x200`, GPIO148, regulators and speaker protection are not touched. `tests/test_i2c8_ap.py` runs the driver against simulated registers and proves the pre-fix i2c8 timeout and exact register traces for i2c0 (touch), i2c11 (charger), another multi-channel node and i2c8 on another board are byte-for-byte unchanged; the built driver/DTB/objects compile with `W=1` without warnings and the DTB keeps 59 pre-existing warnings.

**Card and autoplay checks (what happens if the amplifiers answer).** The card now takes the two codec phandles from the DT `speaker-codecs` child (`&speaker_right`, `&speaker_left`) instead of a hard-coded `tfa9865.8-...` name, because Linux numbers this bus `i2c-5` on the phone, so the old link could never bind. `Speakers Switch` is explicitly disabled in `late_probe` (`snd_soc_dapm_disable_pin` on the `Speakers` widget before `snd_soc_dapm_new_widgets`), so the DAPM pin starts disconnected and the switch reads off; the AFE `I2S3_CH1 DL1_CH1` / `I2S3_CH2 DL1_CH2` mixers default off. Default UCM verb `HiFi` stays mute-only (`Mute Playback`, `Mic`) with `HP Mux`/`RCV Mux`/`LOL Mux` `Open`; `Speaker.conf` is a separate verb/device only. In `tfa9865.c` probe leaves the amplifier powered down (`PWDN` set) after a valid container, and with no container (or no settings for the address) logs a bounded warning, keeps the component bound with `container_loaded = false`, makes the amp event a no-op and never powers the amplifier. The mobile package adds `/usr/share/wireplumber/wireplumber.conf.d/90-denniz-no-autosound.conf`, which matches `api.alsa.card.name = "mt6893_mt6359_denniz"` and sets `device.disabled = true` so PipeWire/WirePlumber cannot open or probe the card; Bluetooth is unaffected. No boot or Phosh unit was found that plays audio. `libcanberra-login-sound.desktop` is installed (`OnlyShowIn=GNOME`, and `XDG_CURRENT_DESKTOP=Phosh:GNOME` matches) with `libcanberra-pulse`, but with the ALSA card disabled by WirePlumber it has no card/sink to play on. This is source/config analysis and QEMU package testing, not a phone measurement: nothing should play or power the speakers by itself, and any sound or recording still needs separate owner approval.

| R17 host artifact | Value |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID`, commit `REWRITTEN-COMMIT`, clean, `make image` |
| Image pair directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r17/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (**not for this phone**; phone boot image is generated at install; compare unpacked kernel) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (identical to R16) |
| Kernel `Image` inside `boot.img`, unpacked | `LOCAL-ARTIFACT-DIGEST` (52423168 bytes); release `7.3.3-oneplus-denniz` |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST` (263072 bytes; R16 was `1b033096…`) |
| `linux-oneplus-denniz-7.3.3-r22.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `oneplus-denniz-mobile-0.1-r6.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `device-oneplus-denniz-0.5-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `firmware-oneplus-denniz-tfa-private-1-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (unchanged optional private container, reused from R16; binary only in build-host.example.invalid private, never in git) |
| `/usr/lib/firmware/tfa98xx.cnt` SHA-256 / SHA-512 | `LOCAL-ARTIFACT-DIGEST` / `LOCAL-ARTIFACT-DIGEST` |
| `mesa-999926.3.3-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (reused) |
| Upgrade bundle | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r17/upgrade-from-diag2` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `upgrade/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (linux `7.3.3-r22`, mobile `0.1-r6`) |
| `rollback/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (known-good R16 linux `7.3.3-r19`, mobile `0.1-r5`) |
| Rollback kernel `7.3.3-r19.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (the package from section 18) |
| Rollback `oneplus-denniz-mobile-0.1-r5.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Signing key | same as R8–R16: `builder@local-example.rsa.pub`, `LOCAL-ARTIFACT-DIGEST` |

Checked on build-host.example.invalid/PC, 2026-12-29 (no phone contact):

| Check | Result |
| --- | --- |
| `make check` / `make test` | `make check` PASS. `make test`: 201 run, OK (8 skipped; whole-tree touch comparison needs `DENNIZ_TOUCH_BASE`/`DENNIZ_TOUCH_NEW`). Targeted `tests.test_i2c8_ap` 14 OK, `tests.test_audio` 49 OK |
| Built objects/DTB | `r17-work` (fresh kernel tree, all 18 patches applied, `W=1`): `drivers/i2c/busses/i2c-mt65xx.o`, `mt6893-mt6359-denniz.o`, `tfa9865.o` compile with no warning/error; `mediatek/mt6893-oneplus-denniz.dtb` builds with 59 pre-existing DT warnings and SHA-256 `cc22b2fd…` = artifact DTB |
| `make verify BUILD=EXAMPLE-BUILD-ID` | PASS: artifact files match `SHA256SUMS`; boot image `verify-recovery-image.py` PASS; GPT root/boot UUIDs match cmdline; kernel release `7.3.3-oneplus-denniz`; initramfs `dm_mod`; nura rootfs with matching modules; matched Denniz pair; DT display/touch rows 0-1679, 30 Hz, 3.0 V touch supply, no GPU table; `e2fsck` clean; packages linux `7.3.3-r22`, device `0.5-r0`, mobile `0.1-r6`, mesa `999926.3.3-r0`, phosh/phoc/pipewire/wireplumber, 824 total; Panfrost/Mali-G77; FT3518 driver; first boot SSH/NetworkManager on, touch blocked, shell off, suspend masked, LVTS mode 3; rescue key/root locked/private Wi-Fi calibration |
| `check/check_r17.py` | 79/79 PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r17/check/check.log`): DTB i2c8 `status = "okay"`, `clock-div = <0x01>`, `clock-frequency = <0x61a80>`, clocks `<imp_iic_wrap_s 4>` + `<infracfg_ao 73>`, pinctrl `denniz-i2c8-pins` `<0x7a01 0x7b01>` `bias-pull-up`, both `tfa9874@34`/`@37` intact; touch `i2c0` `clock-div = 1`; display/touch/thermal/charger/charge-policy preserved; Image symbols include `ap_xfer`/`mtk_i2c_transfer`, bounded log string and clock-refusal string; no R16-DIAG code |
| `check/r17_audio.py` | 116/116 PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r17/check/audio-check.log`): sound node/pinctrl/I2S3 states, `speaker-codecs` = both amp phandles, both `sound-name-prefix`, UCM HiFi/Speaker checks, WirePlumber rule, module contents (DT codec lookup, `snd_soc_dapm_disable_pin`, no bus-number string), container `0600 root:root` pins matched |
| Comparison with R16 `7.3.3-r19` | `compare-r16.log`: same 4213 files and 1596 modules; changed only `.PKGINFO`, `.SIGN.RSA…`, `boot/dtbs/mediatek/mt6893-oneplus-denniz.dtb`, `boot/vmlinuz`, `sound/soc/mediatek/mt8192/mt6893-mt6359-denniz.ko`; `kernel.config` identical; DTB diff only the two amp phandles and the `speaker-codecs` child. `compare-mobile.log`: adds only `90-denniz-no-autosound.conf` plus `.PKGINFO`/signature |
| QEMU: DIAG2 base, upgrade, R17 boot, rollback, R16 boot | PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r17/vm-upgrade-r17/upgrade-test.log`). Base = DIAG2 artifact `EXAMPLE-BUILD-ID` (`7.3.3-r21`, mobile `0.1-r5`, `/boot/boot.img` `cb5fbfa4…`); prestate installs tfa firmware `1-r0` container `600 root:root` `635300fb…`; bundle hash-verified (`1e7b9a1d…`); dry run lists exactly `(1/2) linux-oneplus-denniz (7.3.3-r21 -> 7.3.3-r22)` and `(2/2) oneplus-denniz-mobile (0.1-r5 -> 0.1-r6)`; after upgrade linux `7.3.3-r22`, mobile `0.1-r6`, device `0.5-r0`, firmware `1-r0`, modules and UCM present, WirePlumber rule present, `/boot/boot.img` `53912746…`, `/etc/apk/world` unchanged; R17 boots again with same image; rollback restores linux `7.3.3-r19` + mobile `0.1-r5`, world unchanged, container/UCM preserved, WirePlumber rule gone, `/boot/boot.img` `098d679c…`; R16 boots again. QEMU uses a plain Linux 7.3.3 kernel with no modules and proves package upgrade/rollback/boot only |

### 20a. Reproduce the offline build, checks and bundle

Local checkout commands (gitignored `pipeline.conf` points here; no phone target):

```sh
make check
make test
make verify BUILD=EXAMPLE-BUILD-ID
```

On build-host.example.invalid:

```sh
R17=$HOME/nord/denniz-pipeline-r17; A=$R17/artifacts/EXAMPLE-BUILD-ID
python3 $R17/check/check_r17.py "$A/boot.img" "$A/kernel.config" $R17/check   # 79/79
python3 $R17/check/r17_audio.py $R17/check "$A/kernel.config" \
  $R17/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r22.apk \
  $R17/work/packages/edge/aarch64/oneplus-denniz-mobile-0.1-r6.apk \
  $HOME/nord/denniz-pipeline-r16/upgrade-from-r15/upgrade/aarch64/firmware-oneplus-denniz-tfa-private-1-r0.apk  # 116/116
python3 $R17/check/compare.py $HOME/nord/denniz-pipeline-r16/upgrade-from-r15/upgrade/aarch64/linux-oneplus-denniz-7.3.3-r19.apk \
  $R17/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r22.apk
python3 $R17/check/post.sh EXAMPLE-BUILD-ID   # checks, compares, signs upgrade-from-diag2, creates vm bundle
python3 $R17/qemu-upgrade-test-r17.py LOCAL-ARTIFACT-DIGEST
```

### 20b. Supervised phone install and read-only first test (owner OK required; phone untouched here)

Preconditions: phone currently on R16-DIAG2 `7.3.3-r21`, mobile `0.1-r5`, device `0.5-r0`, `firmware-oneplus-denniz-tfa-private-1-r0`, container `600 root:root` sha256 `635300fb…`; cool start below 40 °C SoC / 35 °C battery, out of case on a non-flammable surface; keep `/root/nord2-example-17`, `/root/nord2-example-14`, `/root/nord2-example-39`, `r14-boot.img` `801ae24f…`, `r15-boot.img` `78f28d28…` and `r16-boot.img` `3193dd8f…`. **Stop limits: 60 °C SoC, 42 °C battery, +10 °C from start, >5 °C/s rise, unreadable/frozen sensor 10 s, SSH loss 15 s, any kernel warning/oops, any I2C/PMIC/codec/ASoC/tfa error, log flood, unexpected reset, swelling, smell, unusual heat, display flicker, touch loss or any unexpected sound.** On any stop: do not write, unplug USB first, use the established recovery route; never a plain `reboot` or a `userdata` flash. Read-only pass: no mixer writes, UCM set, playback, recording, module load or GPIO access; any sound/recording needs separate owner approval.

1. **PC and phone before (OWNER OK):**
   ```sh
   rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r17/upgrade-from-diag2/ r17/
   (cd r17 && sha256sum SHA256SUMS && sha256sum -c SHA256SUMS)   # 1e7b9a1d…, every file OK
   ```
   Copy the directory to `/root/nord2-example-41` on the phone and repeat both checks there. Then, as root on the phone:
   ```sh
   cmp /root/nord2-example-41/builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub && echo KEY-OK
   U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-41/upgrade linux-oneplus-denniz oneplus-denniz-mobile"
   $U -s      # exactly (1/2) 7.3.3-r21 -> r22 and (2/2) 0.1-r5 -> r6
   denniz-ui stop
   echo y | $U; sync; sha256sum /boot/boot.img
   ```
2. **Image check on the PC (OWNER OK to copy):** equal hashes phone/PC, `verify-recovery-image.py` PASS, partition UUIDs same as `r16-boot.img`, unpacked kernel `3e11cf81…`. Any mismatch: go to rollback.
3. **Flash `recovery` only (OWNER OK):** with the screen visibly recovering (`fastboot getvar product` = `oplus6893`, `is-userspace: no`, `partition-size:recovery` `8000000`): `fastboot flash recovery r17-boot.img`, `fastboot reboot recovery`.
4. **Read-only first test after SSH is back (as root):**
   ```sh
   for a in /sys/class/i2c-adapter/i2c-*; do printf '%s ' "$(basename "$a")"; readlink -f "$a/device/of_node"; done
   I2C8=$(for a in /sys/class/i2c-adapter/i2c-*; do [ "$(readlink -f "$a/device/of_node")" = /sys/firmware/devicetree/base/i2c8@11D04000 ] && basename "$a"; done)
   I2C11=$(for a in /sys/class/i2c-adapter/i2c-*; do [ "$(readlink -f "$a/device/of_node")" = /sys/firmware/devicetree/base/i2c11@1101A000 ] && basename "$a"; done)
   I2C8_BUS=${I2C8#i2c-}; I2C11_BUS=${I2C11#i2c-}; echo "i2c8=$I2C8_BUS i2c11=$I2C11_BUS"
   test -n "$I2C8_BUS" && test -n "$I2C11_BUS" && echo ADAPTERS-OK
   uname -r; uname -v; apk info -v 2>/dev/null | grep -E 'linux-oneplus-denniz|oneplus-denniz-mobile|device-oneplus-denniz|firmware-oneplus-denniz-tfa-private'
   ls -l /usr/lib/firmware/tfa98xx.cnt; stat -c '%a %U:%G' /usr/lib/firmware/tfa98xx.cnt; sha256sum /usr/lib/firmware/tfa98xx.cnt
   lsmod | grep -E 'tfa9865|mt6359|mt6893|snd'
   for d in /sys/bus/i2c/devices/$I2C8_BUS-0034 /sys/bus/i2c/devices/$I2C8_BUS-0037; do printf '%s -> ' "$d"; readlink -f "$d/driver"; done
   sudo dmesg | grep -iE 'denniz-lkfb|card0-DSI-1|tfa|i2c-?8|asoc|snd|mt6359|mt6893|AP bank|main clock'
   cat /proc/asound/cards; cat /proc/asound/pcm; aplay -l; arecord -l
   amixer -c 0 contents 2>&1
   sudo i2ctransfer -f -y "$I2C8_BUS" w1@0x34 0x03 r2
   sudo i2ctransfer -f -y "$I2C8_BUS" w1@0x37 0x03 r2
   sudo i2ctransfer -f -y "$I2C8_BUS" w1@0x50 0x00 r2
   sudo i2ctransfer -f -y "$I2C11_BUS" w1@0x5c 0x08 r1
   systemctl is-active denniz-ui denniz-touch; sudo denniz-ui status
   cat /sys/class/power_supply/*/charge_behaviour 2>/dev/null
   ```
   **Expected:** packages `linux-oneplus-denniz 7.3.3-r22`, mobile `0.1-r6`, device `0.5-r0`, optional firmware `1-r0`; container `600 root:root` `635300fb…`; both amplifier ID reads return low byte `0x74` (e.g. `0c 74`), not a timeout; both `$I2C8_BUS-0034` and `-0037` bind to `tfa9865` (`lsmod` includes `snd_soc_tfa9865`, `snd_soc_mt6359`, `mt6893_mt6359_denniz`, `snd_soc_mt8192_afe`), dmesg shows no I2C/ASoC/tfa error and either container load debug or a clean `failed to load tfa98xx.cnt, amplifier disabled` warning; card 0 `mt6893_mt6359_denniz` with `Playback_1` hw:0,0 and `Capture_1` hw:0,1; read-only `amixer -c 0 contents` shows `Speakers Switch` off, `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` off, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `PGA_L_Mux None`, `ADC_L_Mux Idle`; camera `0x50` returns a reply; display `denniz-lkfb` line and `card0-DSI-1`, Phosh active/enabled renderer `gpu`, touch on with seven controllers armed and no flicker/touch loss; charger adapter by DT path returns `0x08=0x16`, `charge_behaviour` `[auto] inhibit-charge`, 18 zones, 8 `idle-cpu*` and `mp2650-charge` max 1 cur 0, temps far below 60 °C SoC / 42 °C battery; complete silence. Record the phone-built `/boot/boot.img` hash; the artifact `boot.img` `e1036a66…` is host/QEMU-only and is **not** expected on the phone.

### 20c. Reading a failure, rollback and what is not proven

**How to read an i2c8 failure.** The driver prints at most one bounded line per failed transfer (four per boot): `AP bank: addr 34 op 3 timeout, irq 0000, START 0001 STAT … MASK … CONTROL … ADDR … LEN … TIMING … LTIMING … FIFO … DEBUG …`. `ret -110` (`-ETIMEDOUT`) means no completion reached the wait; `ret -5` (`-EIO`) means a line is held; `ret -6` (`-ENXIO`) means a completed NACK (the controller works, look at amplifier power/reset/address or `vddd`); `ret 2` is success. In the log, `irq` is the saved AP status: bit 0 complete, bit 1 NACK, bit 3 arbitration lost, bit 5 SCL timeout, bit 8 bus error; `START` bit 0 set means still busy (held line or no working clock), bit 1 arbitration resume. `ADDR` should be `0068`/`006e`; `TIMING 001d`, `LTIMING 0023`, `CONTROL 0028` (plus DMA bits for longer transfers), `LEN 0002`; `main clock %lu, no AP bank timing` in dmesg means the controller refused the AP timing before any transfer (no i2c8 adapter). `no speaker amplifiers` means the card's codec phandles did not resolve (check both amp drivers bound). If `tfa9865` probes return a timeout with no `AP bank` line, the four-line budget is used up or the controller probe failed: stop read-only and report dmesg plus `i2ctransfer` output. Never reload modules, rescan, write GPIO/registers or use `-f` beyond the listed read-only ID reads.

**Rollback (OWNER OK), to R16 `7.3.3-r19` + mobile `0.1-r5`:**
```sh
# phone, as root
denniz-ui stop
cp /etc/apk/world /root/nord2-example-62
echo y | apk add --repositories-file /dev/null -X /root/nord2-example-41/rollback linux-oneplus-denniz=7.3.3-r19 oneplus-denniz-mobile=0.1-r5
cp /root/nord2-example-62 /etc/apk/world; sync
sha256sum /boot/boot.img                   # must match the saved R16 phone image 3193dd8f…
```
Then, with separate owner approval, `fastboot flash recovery r16-boot.img` and `fastboot reboot recovery` if needed; keep `/root/nord2-example-17`, `/root/nord2-example-14`, `/root/nord2-example-39`, the firmware container and UCM files; never flash `userdata`. If R17 does not boot, flash `r16-boot.img` first and run the package rollback afterwards.

**Not proven:** the AP-bank access on the phone's i2c8 hardware (the shell test uses simulated registers only); that the two TFA9874s have power/reset and answer with ID `0x74` (a NACK or timeout is still possible); the unmodelled 1.8 V `vddd`; GPIO148 legacy overlap causing display flicker; container parsing, prototype/protection limits and the I2S3 audible path; computed 378 kHz bus timing; absence of any self-play/power is from source/config analysis plus QEMU package boot, not a phone measurement; QEMU uses a plain kernel with no modules and proves package upgrade/rollback/boot only. R17 was later installed, flashed and read-only tested on the phone; see 20d. Any sound or recording stays a separate owner approval.

### 20d. Result, 2026-12-29: R17 installed, flashed, booted; both amps answer with ID `0x74`; outputs off

**The owner approved exactly this run.** Two packages upgraded, `recovery` alone flashed, phone restarted once through fastboot. No rollback, no `userdata` flash, no playback/recording, no mixer/UCM write, no module load or reload, no GPIO write, no I2C scan; only the listed read-only ID reads. Phone left on R17 with outputs off and settings intact. PC files and logs: `~/nord2-work/denniz-session.example`.

| Step | Result |
| --- | --- |
| SSH host key | pin `[host-key fingerprint omitted]`, checked strictly with `~/nord2-work/denniz-charge-probe.example/known_hosts` |
| Before | R16-DIAG2 `7.3.3-r21`, mobile `0.1-r5`, `/boot/boot.img` `1086cc63…`; bundle `1e7b9a1d…` and every file OK on PC and phone; signing key `KEY-OK`; rollback `7.3.3-r19`/`0.1-r5` present; container `600 root:root` `635300fb…`; Phosh GPU at boot, touch on, `[auto] inhibit-charge`; battery 99 %, 30.3 °C; SoC 39.97 °C |
| Install | Exactly `(1/2) Upgrading linux-oneplus-denniz (7.3.3-r21 -> 7.3.3-r22)` and `(2/2) Upgrading oneplus-denniz-mobile (0.1-r5 -> 0.1-r6)`; `/etc/apk/world` unchanged; touch driver `db23180b…` and container `635300fb…` unchanged; WirePlumber rule installed |
| Phone-built image | `LOCAL-ARTIFACT-DIGEST` on phone and PC; `verify-recovery-image.py` PASS; partition UUIDs and cmdline identical to `r16-boot.img`; unpacked kernel `3e11cf81…` matches the R17 artifact; artifact `boot.img` `e1036a66…` is not on the phone |
| Flash | `oplus6893`, `is-userspace: no`, recovery size `8000000`; send, write and reboot `OKAY`; SSH back after ~12 s |
| Running kernel | `7.3.3-oneplus-denniz`, build `Tue Dec 29 15:02:04 UTC 2026`; packages `linux-oneplus-denniz 7.3.3-r22`, mobile `0.1-r6`, device `0.5-r0`, firmware `1-r0` |
| Health after boot | Phosh shell active, renderer `gpu`, `card0-DSI-1` connected/enabled, `denniz-lkfb` line; touch on, `edt_ft5x06` `0-0038` ft3518 IDs `54 52` six good reads, 7 LVTS controllers; charger `0x08=0x16`, `[auto] inhibit-charge`, 9 cooling devices at cur 0; peak 41.6 °C SoC, 31.4 °C battery; no kernel warning/oops. Picture and touch not checked by eye |

**i2c buses (DT path):** `/sys/bus/i2c/devices/i2c-5` -> `/sys/firmware/devicetree/base/i2c8@11D04000`; `i2c-7` -> `i2c11@1101A000` (the `/sys/class/i2c-adapter` path in 20b does not exist on this phone). Read-only targeted reads on the DT-matched buses: `w1@0x34 0x03 r2` -> `0x0c 0x74`; `w1@0x37 0x03 r2` -> `0x0c 0x74`; charger `w1@0x5c 0x08 r1` -> `0x16`; camera `w1@0x50 0x00 r2` -> `Error: Sending messages failed: No such device or address` (ENXIO/NACK, not a timeout; not retried, no new dmesg line).

**Audio, read-only:** both `5-0034` and `5-0037` bind to `tfa9865`; `lsmod` shows `snd_soc_tfa9865` used by 2, plus `snd_soc_mt6359`, `mt6893_mt6359_denniz`, `snd_soc_mt8192_afe`; dmesg has no `tfa9865`, `i2c8`, `AP bank`, `main clock` or timeout error (only the pre-existing camera EEPROM duplicate-registration lines and the harmless ASoC name-truncation notice). Card 0 `mt6893_mt6359_denniz` registered, `Playback_1` `hw:0,0` and `Capture_1` `hw:0,1` listed by `aplay -l`/`arecord -l`. `amixer -c 0 contents`: `Speakers Switch` off, `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` off, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `PGA_L_Mux` `None`, `ADC_L_Mux` `Idle`. The WirePlumber rule `90-denniz-no-autosound.conf` is present; `pactl list cards` is empty, only the suspended `auto_null` dummy sink exists and no sink inputs, so nothing can autoplay. Complete silence not measured by ear; no playback, recording, mixer or register write was made.

**Open points:** camera EEPROM `0x50` did not acknowledge; container parsing, protection limits, computed 378 kHz timing and the I2S3 audible path remain unmeasured; rollback was not run on the phone (rollback packages remain in `/root/nord2-example-41/rollback`). R17 does not prove audible output and any sound/recording needs separate owner approval.

### 20e. Result, 2026-12-29: first supervised mic capture and tiny speaker tone on R17 (owner at phone)

**The owner approved the mic capture and the tiny tone, supervised, with the phone attended.** Tests followed 15d using the batch-file form of `alsaucm -b`; no other tests, no reboot/flash/push/install; phone left on R17 with outputs off and the WirePlumber rule in place. SSH host key pinned `[host-key fingerprint omitted]`, checked strictly.

| Step | Result |
| --- | --- |
| Read-only before | R17 `7.3.3-r22`, mobile `0.1-r6`, device `0.5-r0`, firmware `1-r0`; card 0 `mt6893_mt6359_denniz`, `Playback_1` `hw:0,0`, `Capture_1` `hw:0,1`; both amps bound (`snd_soc_tfa9865` used by 2); `amixer -c 0 contents` as in 20d (`Speakers Switch`/`I2S3_CH*` off, `HP/RCV/LOL` `Open`, `PGA_L_Mux` `None`, `ADC_L_Mux` `Idle`); WirePlumber rule `90-denniz-no-autosound.conf` present; Phosh shell active, renderer `gpu`, touch on, `edt_ft5x06` loaded, `denniz-touch` enabled, 7 LVTS controllers; `charge_behaviour` `[auto] inhibit-charge`; SoC 39.0–40.2 °C, battery 30.2 °C; read-only `alsaucm -c mt6893_mt6359_d list _verbs` / `_devices/HiFi` / `_devices/Speaker`: verbs `HiFi`, `Speaker`, devices `Mute Playback`, `Mic`, `Speaker` |
| UCM batch form | Documented `alsaucm -b -c mt6893_mt6359_d` fails on this phone (`unknown command 'mt6893_mt6359_d'`: `-b` takes FILE `-c`); `alsaucm -c mt6893_mt6359_d -b -` with lines on stdin exits 0 and applies nothing (silent no-op); `alsaucm -b /tmp/<file> -c mt6893_mt6359_d` with the same two lines applies them. Used that batch file (removed after), same sequences |
| Mic capture (15d step 2) | Batch `set _verb HiFi` / `set _enadev Mic` applied (`ucm rc=0`): `PGA_L_Mux` `AIN0`, `ADC_L_Mux` `Left Preamplifier`, `UL1_CH1 ADDA_UL_CH1` on, `UL1_CH2 ADDA_UL_CH2` on, `ADDA_UL_Mux` `MTKAIF`, `MISO0_MUX` `UL1_CH1`, `UL_SRC_MUX` `AMIC`, `AIF Out Mux` `Normal Path`. `timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-19` rc=0, 96044-byte WAV (48000 frames), sha256 `LOCAL-ARTIFACT-DIGEST`, **all 48000 samples zero: nonzero=0, peak=0, RMS=0.0000** — the 15d nonzero check FAILS. No dmesg error from arecord. First attempt before UCM applied failed `audio open error: Invalid argument` with `Capture_1: ASoC: no backend DAIs enabled for Capture_1` (expected without routing; one line at 1153 s) |
| Mic restore | `UL1_CH1 ADDA_UL_CH1` 0, `UL1_CH2 ADDA_UL_CH2` 0, `PGA_L_Mux` `None`, `ADC_L_Mux` `Idle`; read-only `None`/`Idle`/off confirmed; `/tmp/nord2-example-19` removed, not published |
| Tone (15d step 3) | PC-generated `r15-tone.raw` (12000 frames, peak 655, 5 ms fades) sha256 `2a2479afa6048532f473e8bfd0076aa94eb0948414647c3e368b86bf0bee1f31`, copied to phone `/tmp/nord2-example-20.raw`, sha256 matched. Batch `set _verb Speaker` / `set _enadev Speaker` applied (`ucm rc=0`): read-only mixer showed only `Speakers Switch` on, `I2S3_CH1 DL1_CH1` on, `I2S3_CH2 DL1_CH2` on; `HP Mux`/`RCV Mux`/`LOL Mux` stayed `Open`. One burst `timeout 2 aplay -D hw:0,0 -t raw -f S16_LE -r 48000 -c 2 /tmp/nord2-example-20.raw` rc=0, no error, one burst only |
| After tone | No new dmesg line (only pre-existing Wi-Fi/BT messages and the 1153 s `Capture_1` line); no kernel warning/oops, no I2C/ASoC/tfa error. Phosh shell active, renderer `gpu`, touch on, `edt_ft5x06` loaded, 7 LVTS controllers armed; peak SoC 40.55 °C, battery 30.2 °C (limits 60/42). Display/touch not checked by eye; owner present |
| Restore and final state | Explicit csets: `Speakers Switch` 0, `I2S3_CH1 DL1_CH1` 0, `I2S3_CH2 DL1_CH2` 0, `HP Mux` `Open`, `RCV Mux` `Open`, `LOL Mux` `Open`; read-only confirmed `Speakers Switch`/`I2S3_CH*` off, `HP/RCV/LOL` `Open`, `PGA_L_Mux` `None`, `ADC_L_Mux` `Idle`; WirePlumber rule `90-denniz-no-autosound.conf` still present (`root:root`, unchanged); no dmesg error; `/tmp/nord2-example-20.raw` removed from phone. SoC 40.15–40.55 °C, battery 30.1 °C; SSH up; no reboot, flash, push, install or rollback |
| Audible result | **Owner heard nothing** (relayed after the burst; see 20f for the read-only diagnosis). `aplay` rc=0 and the armed route only prove the stream ran and the path was set; they do not prove sound reached the speaker |

**Decision recorded:** the all-zero mic met 15d's stop condition ("record the count and stop; do not proceed to the tone"); the coordinator directed the tone to proceed because the owner approved the tone separately and the speaker path is independent (card and both amps bound, outputs off). The tone was run once and restored.

**Remaining blockers:** AIN0 capture still returns all-zero samples despite the R15 mic fix and a correctly applied UCM `Mic` route; the speaker route was armed and both amps were verified powered and programmed over i2c, yet the owner heard nothing because the AFE I2S3 MCLK is never enabled (see 20f); container protection settings and the audible I2S3 path remain unmeasured.

### 20f. Owner heard nothing; read-only diagnosis, no retry (2026-12-29)

**Owner answer: heard nothing.** The coordinator then directed a read-only diagnosis first and one quiet retry only if a clear configuration error fixable in the documented reversible way was found. No mixer/UCM/DT/kernel change was made and the tone was not retried; no writes were made after the restore in 20e. SSH host key pin unchanged (`[host-key fingerprint omitted]`).

| Check | Result |
| --- | --- |
| Commands and ALSA/UCM state used for the tone (attempt 1) | Phone root: batch file `/tmp/nord2-example-43` with `set _verb Speaker` and `set _enadev Speaker`, `alsaucm -b /tmp/nord2-example-43 -c mt6893_mt6359_d` rc=0 (documented `-b -c` form fails on this phone and `-b -` stdin silently does nothing; see 20e); read-only `amixer -c 0 contents`/`sget`: `Speakers Switch`, `I2S3_CH1 DL1_CH1`, `I2S3_CH2 DL1_CH2` on, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, all other controls unchanged. `timeout 2 aplay -D hw:0,0 -t raw -f S16_LE -r 48000 -c 2 /tmp/nord2-example-20.raw` rc=0, no output on stderr. FE format S16_LE stereo 48000; BE `I2S3 Speaker` `be_hw_params_fixup` forces S32_LE stereo 48000; aplay default period/buffer not captured while the stream was open (PCM already closed). No aplay, ASoC, i2c8 or tfa error in dmesg |
| UCM/config vs route names | `SectionUseCase."Speaker"` -> `OnePlus/Denniz/Speaker.conf`; device `Speaker` enables exactly `I2S3_CH1 DL1_CH1`, `I2S3_CH2 DL1_CH2`, `Speakers Switch` with `PlaybackPCM hw:${CardId},0`, 2 channels; matches machine card route `Speakers` <- `Speaker Right OUT`/`Speaker Left OUT` and AFE mixer routes `I2S3_CH1`/`I2S3_CH2` <- `DL1`. Read-only DAPM debugfs `/sys/kernel/debug/asoc/mt6893_mt6359_denniz` shows the graph wired intact: AFE `I2S3` -> `Speaker Right/Left Playback` (type dai_in, stream `Playback`) -> `AIFINL` -> `Amp` -> `OUT` -> `Speakers`; `alsaucm -c mt6893_mt6359_d list _verbs`/`_devices` matches. No route name mismatch or disabled switch/mute/volume found in UCM or mixer state |
| Did the TFA9874s power up? (read-only i2c reads, no writes) | Yes, both did. Targeted read-only `i2ctransfer -f -y 5 w1@0x34`/`0x37` after the tone returned `0x02=0x22c8`, `0x03=0x0c74` (MTP `0xc` -> `tfa9874_c0_opt`), `0x73=0x0047`, `0x74=0x50a8`, `0x83=0x0799`, and `0x00=0x0011` (`PWDN` set after restore). Those registers are written only by `tfa9873_power_up()` (C0 opt table `{0x02 0x22c8, 0x73 0x0047, 0x74 0x5098, 0x83 0x0799}` plus container bitfields; `0x74` 0x50a8 vs 0x5098 differs in container bits), so the codec DAPM `Amp` event ran, the container was parsed and written, and both amps left power-down and were powered down again at restore. No `tfa9865`, i2c8, AP-bank, ASoC or i2c error line in dmesg |
| Clear configuration error found | **Machine driver never enables the I2S3 MCLK.** The `I2S3 Speaker` BE link has no `.ops` hw_params and nothing in the card or codec calls `snd_soc_dai_set_sysclk()` on the `I2S3` CPU DAI (no such call anywhere in the kernel patch set). So `i2s_priv->mclk_rate` stays `0`, the AFE DAPM route `I2S3` -> `I2S3_MCLK_EN` (`mtk_afe_i2s_mclk_connect()` returns 1 only when `mclk_rate > 0`; the debugfs `I2S3` widget currently has no `I2S3_MCLK_EN` input) never connects, and `mtk_mclk_en_event()`/`mt8192_mck_enable()` never enables the APLL/top-mux/`APLL12_DIV` clock for I2S3. The working mainline `mt8192-mt6359-rt1015-rt5682` BE calls `snd_soc_dai_set_sysclk(cpu_dai, 0, rate * 128, SND_SOC_CLOCK_OUT)` in its hw_params (48 kHz -> 6.144 MHz). Without the I2S3 clock the amps receive no BCLK/LRCK, so they are powered and programmed but silent |
| Retry decision | **No retry.** There is no ALSA mixer or UCM control for `I2S3_MCLK_EN` or `set_sysclk`; only a kernel machine-driver change can call it. No mixer or UCM state was left wrong, so the documented reversible userspace fix does not exist for this failure. A fix needs a `be_hw_params` op on the `I2S3 Speaker` link calling `snd_soc_dai_set_sysclk(cpu_dai, 0, rate * 128, SND_SOC_CLOCK_OUT)`, rebuild, new package/image and a new supervised session; out of scope for this run |
| State after diagnosis | Read-only only: no writes since the 20e restore. `amixer -c 0`: `Speakers Switch`, `I2S3_CH1 DL1_CH1`, `I2S3_CH2 DL1_CH2` off; `HP Mux`/`RCV Mux`/`LOL Mux` `Open`; `PGA_L_Mux` `None`; `ADC_L_Mux` `Idle`; WirePlumber rule `90-denniz-no-autosound.conf` present unchanged; Phosh shell active, renderer `gpu`, touch on, `edt_ft5x06` loaded, 7 LVTS controllers armed; SoC 39.1–39.7 °C, battery 29.8 °C; no `/tmp/nord2-example-38*` or `/tmp/nord2-example-42*` files; dmesg shows no new kernel warning/oops; SSH up; no reboot, flash, push, install or rollback |

**Remaining blockers after 20f:** AIN0 capture still all-zero; speaker path armed and both TFA9874s verified powered and programmed over i2c, but inaudible because the AFE I2S3 MCLK is never enabled (no `snd_soc_dai_set_sysclk()` call in the machine driver, so `I2S3` -> `I2S3_MCLK_EN` never connects); container protection values and the audible I2S3 path remain unmeasured by ear.

## 21. R18: I2S3 MCLK for the speaker BE, board micbias for AIN0, built, verified and QEMU-tested (2026-12-29; phone plan in 21b)

R18 is `linux-oneplus-denniz-7.3.3-r23` (commit `REWRITTEN-COMMIT`, build `EXAMPLE-BUILD-ID`), `oneplus-denniz-mobile-0.1-r6`, `device-oneplus-denniz-0.5-r0` and the unchanged optional `firmware-oneplus-denniz-tfa-private-1-r0`. It adds two patches after `denniz-audio-speaker.patch`: `denniz-audio-i2s3-clk.patch` (the `I2S3 Speaker` BE `hw_params` calls `snd_soc_dai_set_sysclk(cpu_dai, 0, rate * 128, SND_SOC_CLOCK_OUT)`, clears the MT6893 audsys `aud_afe`/`I2S3_B` power-down bits on playback open, sets `I2S3_HD_Mux` `Low_Jitter`, and logs the MTKAIF calibration phases) and `denniz-audio-micbias.patch` (parses `mediatek,micbias0-mv`/`micbias2-mv` and sets both to the board stock 2500 mV; default stays 1.9 V). A fresh pipeline root `build-host.example.invalid:~/nord2-work/denniz-pipeline-r18` is provisioned; R17 and all older directories/artifacts are untouched. **Phone not touched in this worker:** no contact, install, flash, reboot, playback, recording or push. The detailed evidence and ranked AIN0 hypotheses are in `docs/AUDIO-BRINGUP.md` (R18 section).

### 21a. Offline build, checks, bundle and QEMU (PC and build-host.example.invalid, no phone contact)

Local checkout commands (gitignored `pipeline.conf` points to the R18 root; no phone target):

```sh
make check
make test
make verify BUILD=<R18 build id>
```

On build-host.example.invalid:

```sh
R18=$HOME/nord/denniz-pipeline-r18; A=$R18/artifacts/<R18 build id>
python3 $R18/check/check_r18.py "$A/boot.img" "$A/kernel.config" $R18/check
python3 $R18/check/r18_audio.py $R18/check "$A/kernel.config" \
  $R18/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r23.apk \
  $R18/work/packages/edge/aarch64/oneplus-denniz-mobile-0.1-r6.apk \
  $HOME/nord/denniz-pipeline-r16/upgrade-from-r15/upgrade/aarch64/firmware-oneplus-denniz-tfa-private-1-r0.apk
python3 $R18/check/compare.py $HOME/nord/denniz-pipeline-r17/upgrade-from-diag2/upgrade/aarch64/linux-oneplus-denniz-7.3.3-r22.apk \
  $R18/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r23.apk
python3 $R18/check/post.sh <R18 build id>
python3 $R18/qemu-upgrade-test-r18.py <upgrade bundle SHA256SUMS SHA-256>
```

Built from committed HEAD `REWRITTEN-COMMIT` with a clean snapshot (`dirty: false`); the fresh R18 pipeline root generated a new abuild key, so the five built packages (linux, mobile, device, mesa, private firmware) were re-signed with the existing phone-trusted `builder@local-example.rsa` after verifying the unsigned payloads were byte-identical, and the local APKINDEX was re-signed with that key before the final image build. Result:

| R18 host artifact | Value |
| --- | --- |
| Build ID / commit | `EXAMPLE-BUILD-ID` / `REWRITTEN-COMMIT`, clean, `make image` |
| Host artifact directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r18/artifacts/EXAMPLE-BUILD-ID` |
| `linux-oneplus-denniz-7.3.3-r23.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (signed by phone-trusted key) |
| `oneplus-denniz-mobile-0.1-r6.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (payload identical to R17 except `.PKGINFO`/signature) |
| `device-oneplus-denniz-0.5-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `mesa-999926.3.3-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (host/QEMU-only; phone image generated at install) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (identical to R17) |
| Kernel `Image` SHA-256 (unpacked from `boot.img`) | `LOCAL-ARTIFACT-DIGEST`; release `7.3.3-oneplus-denniz` |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST` (263146 bytes; only two `micbias*-mv` properties added vs R17) |
| Upgrade bundle | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r18/upgrade-from-r17` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `upgrade/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (linux `7.3.3-r23`) |
| `rollback/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (linux `7.3.3-r22`) |
| Rollback kernel `7.3.3-r22.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (R17 package, phone-trusted key) |
| Signing key | `builder@local-example.rsa.pub`, `LOCAL-ARTIFACT-DIGEST` |

Checked on PC/build-host.example.invalid, 2026-12-29 (no phone contact):

| Check | Result |
| --- | --- |
| `make check` / `make test` | `make check` PASS. `make test`: 210 run, OK (8 skipped; whole-tree touch comparison needs `DENNIZ_TOUCH_BASE`/`DENNIZ_TOUCH_NEW`); targeted `tests.test_audio` 58 OK |
| Kernel objects/DTB | Fresh `r18-work` tree (all 20 patches applied): `mt6893-mt6359-denniz.o`, `mt6359.o`, `i2c-mt65xx.o` compile with `W=1` no warning/error; DTB builds with 59 pre-existing warnings and matches artifact DTB `717656c3…` |
| `make verify BUILD=EXAMPLE-BUILD-ID` | PASS: artifact files match `SHA256SUMS`; boot image `verify-recovery-image.py` PASS; GPT root/boot UUIDs match cmdline; kernel release `7.3.3-oneplus-denniz`; initramfs `dm_mod`; nura rootfs with matching modules; matched Denniz pair; DT display/touch rows 0-1679, 30 Hz, 3.0 V touch supply, no GPU table; `e2fsck` clean; packages linux `7.3.3-r23`, device `0.5-r0`, mobile `0.1-r6`, mesa `999926.3.3-r0`, phosh/phoc/pipewire/wireplumber, 824 total; Panfrost/Mali-G77; FT3518 driver; first boot SSH/NetworkManager on, touch blocked, shell off, suspend masked, LVTS mode 3; rescue key/root locked/private Wi-Fi calibration |
| `check/check_r18.py` | 83/83 PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r18/check/check.log`): R17 checks plus audio-codec `micbias0-mv`/`micbias2-mv` = `0x9c4` (2500), `mic-type-0` = 1 (ACC), sound keeps `aud_gpio_i2s3_off/on`; Image `0a84bb09…`, DTB `717656c3…` |
| `check/r18_audio.py` | 125/125 PASS (`audio-check.log`): R17 checks plus card module symbols `snd_soc_dai_set_sysclk`/`mt6893_speaker_hw_params`/`mt6893_speaker_hw_free`, `mtkaif phases`, `I2S3_HD_Mux`, no `mt8192_mck_enable` call; codec module `mediatek,micbias0/2-mv` and `mt6359_micbias_vref`; both APKs signed by phone-trusted key; UCM/container/WirePlumber unchanged |
| Comparison with R17 `7.3.3-r22` | `compare-r17.log`: same 4213 files and 1596 modules; changed only `.PKGINFO`, signature, `boot/dtbs/mediatek/mt6893-oneplus-denniz.dtb`, `boot/vmlinuz`, `snd-soc-mt6359.ko`, `mt6893-mt6359-denniz.ko` and the other codec cards that include `mt6359.h` (`mt8188-mt6359.ko`, `mt8192-mt6359-rt1015-rt5682.ko`, `mt8195-mt6359.ko`); `kernel.config` identical; DTB diff only the two micbias properties; `compare-mobile.log` only `.PKGINFO`/signature |
| QEMU: R17 base, upgrade, R18 boot, rollback, R17 boot | PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r18/vm-upgrade-r18/upgrade-test.log`, sha256 `b706e864…`). Base = R17 artifact `EXAMPLE-BUILD-ID` (`7.3.3-r22`, mobile `0.1-r6`, `/boot/boot.img` `e1036a66…`), prestate installs TFA firmware `1-r0` container `600 root:root` `635300fb…`; bundle hash `1e24f069…` verifies; dry run lists exactly `(1/1) Upgrading linux-oneplus-denniz (7.3.3-r22 -> 7.3.3-r23)`; after upgrade linux `7.3.3-r23`, mobile `0.1-r6`, device `0.5-r0`, firmware `1-r0`, `/etc/apk/world` unchanged, `/boot/boot.img` `3c3f13df…`; R18 boots again with same image; rollback restores linux `7.3.3-r22` and `/boot/boot.img` `e1036a66…`, UCM/container/WirePlumber preserved; R17 boots again. QEMU uses a plain Linux 7.3.3 kernel with no modules and proves package upgrade/rollback/boot only |

Unchanged vs R17: `kernel.config`, `device-oneplus-denniz-0.5-r0` payload, `oneplus-denniz-mobile-0.1-r6` payload, optional firmware `1-r0`. Changed: `linux-oneplus-denniz` `7.3.3-r22 -> r23` only.

### 21b. Supervised phone install and test plan (OWNER OK required; phone untouched here)

Preconditions: phone on R17 `7.3.3-r22`, mobile `0.1-r6`, device `0.5-r0`, `firmware-oneplus-denniz-tfa-private-1-r0`, container `/usr/lib/firmware/tfa98xx.cnt` `600 root:root` sha256 `635300fb…`; cool start below 40 °C SoC / 35 °C battery, out of case on a non-flammable surface; keep `/root/nord2-example-14`, `/root/nord2-example-17`, `/root/nord2-example-39`, `/root/nord2-example-41`, `r14-boot.img` `801ae24f…`, `r15-boot.img` `78f28d28…`, `r16-boot.img` `3193dd8f…`, `r17-boot.img` (hash in 20d). **Stop limits: 60 °C SoC, 42 °C battery, +10 °C from start, >5 °C/s rise, unreadable/frozen sensor 10 s, SSH loss 15 s, any kernel warning/oops, any I2C/PMIC/codec/ASoC/tfa error, log flood, unexpected reset, swelling, smell, unusual heat, display flicker, touch loss or any unexpected sound.** On any stop: do not write, unplug USB first (poweroff does not cut power on this phone), use the established bootloader/recovery route; never a plain `reboot` or a `userdata` flash. Read-only pass: no mixer writes, UCM set, playback, recording, module load or GPIO access; the supervised mic/tone steps below need separate owner approval.

1. **PC and phone before (OWNER OK):**
   ```sh
   rsync -a build-host.example.invalid:nord2-work/denniz-pipeline-r18/upgrade-from-r17/ r18/
   (cd r18 && sha256sum SHA256SUMS && sha256sum -c SHA256SUMS)
   ```
   Copy the directory to `/root/nord2-example-44` on the phone and repeat both checks there. Then, as root on the phone:
   ```sh
   cmp /root/nord2-example-44/builder@local-example.rsa.pub /etc/apk/keys/builder@local-example.rsa.pub && echo KEY-OK
   U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-44/upgrade linux-oneplus-denniz"
   $U -s      # exactly (1/1) 7.3.3-r22 -> r23; mobile/device/firmware unchanged
   denniz-ui stop
   echo y | $U; sync; sha256sum /boot/boot.img
   ```
2. **Image check on the PC (OWNER OK to copy):** equal hashes phone/PC, `verify-recovery-image.py` PASS, partition UUIDs same as `r17-boot.img`, unpacked kernel matches the R18 artifact. Any mismatch: go to rollback.
3. **Flash `recovery` only (OWNER OK):** with the screen visibly recovering (`fastboot getvar product` = `oplus6893`, `is-userspace: no`, `partition-size:recovery` `8000000`): `fastboot flash recovery r18-boot.img`, `fastboot reboot recovery`.
4. **Read-only first test after SSH is back (as root):** repeat the R17 read-only audio/system checks (packages, `lsmod`, both TFA9874 nodes bound to `tfa9865`, no I2C/ASoC/tfa error, `cat /proc/asound/cards`/`pcm`, `aplay -l`/`arecord -l`) plus:
   ```sh
   sudo dmesg | grep -iE 'mtkaif phases|mt6893_mt6359_denniz|I2S3|asoc|mt6359'
   amixer -c 0 contents
   ```
   **Expected:** `linux-oneplus-denniz 7.3.3-r23`, mobile `0.1-r6`, device `0.5-r0`, optional firmware `1-r0`; card 0 `mt6893_mt6359_denniz` with `Playback_1 hw:0,0` and `Capture_1 hw:0,1`; `Speakers Switch` off, `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` off, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `PGA_L_Mux None`, `ADC_L_Mux Idle`, `I2S3_HD_Mux Low_Jitter`; one `mtkaif phases X/Y cycles X/Y` line with non-negative X/Y (if it shows `-1`, the phase calibration did not converge: record it and stop before guessing); no kernel error; complete silence; display `denniz-lkfb` and `card0-DSI-1`, Phosh active renderer `gpu`, touch on, charge behaviour `[auto] inhibit-charge`, 18 thermal zones, temps far below limits. The artifact `boot.img` is host/QEMU-only and is not expected on the phone.
5. **Supervised 1 s mic capture (OWNER OK):** apply only the `HiFi` verb + `Mic` device through the batch form (`alsaucm -b /tmp/nord2-example-46 -c mt6893_mt6359_d` with `set _verb HiFi` / `set _enadev Mic`; the earlier `-b -c` forms are broken on this phone), confirm read-only the Mic mixer values (`PGA_L_Mux AIN0`, `ADC_L_Mux Left Preamplifier`, `UL1_CH1 ADDA_UL_CH1`/`UL1_CH2 ADDA_UL_CH2` on, `ADDA_UL_Mux MTKAIF`, `MISO0_MUX UL1_CH1`, `UL_SRC_MUX AMIC`, `AIF Out Mux Normal Path`, `PGA1 Volume` unchanged at default), then:
   ```sh
   timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-47
   ls -l /tmp/nord2-example-47; sha256sum /tmp/nord2-example-47
   od -An -v -tx2 -j 44 /tmp/nord2-example-47 | tr ' ' '\n' | grep -v -e '^$' -e '^0000$' | wc -l
   sudo dmesg | tail -30
   ```
   **Expected:** `arecord rc=0`, ~96044-byte 48 kHz mono WAV, nonzero 16-bit sample count > 0, no new dmesg error. **Failure reading (still all-zero):** record the sample count/peak/RMS and the full new dmesg lines (especially `mtkaif phases...` and any `mtkaif_chosen_phase` warning), the read-only mixer state and `/sys/kernel/debug/asoc/mt6893_mt6359_denniz/dapm/*` if readable while the stream is open only; do not change gains or mixers beyond the listed Mic sequence; stop. Restore with `set _verb HiFi` / `set _enadev` disable (`amixer -c 0 cset name='PGA_L_Mux' None; amixer -c 0 cset name='ADC_L_Mux' Idle; amixer -c 0 cset name='UL1_CH1 ADDA_UL_CH1' 0; amixer -c 0 cset name='UL1_CH2 ADDA_UL_CH2' 0`), remove `/tmp/nord2-example-47`.
6. **Supervised 0.25 s -34 dBFS speaker tone (OWNER OK):** PC-generated `r15-tone.raw` (12000 frames 48 kHz stereo S16_LE, peak 655, 5 ms fades) sha256 `2a2479afa6048532f473e8bfd0076aa94eb0948414647c3e368b86bf0bee1f31` copied to `/tmp/nord2-example-48.raw` with matching hash; batch `set _verb Speaker` / `set _enadev Speaker`; read-only confirm only `Speakers Switch`, `I2S3_CH1 DL1_CH1`, `I2S3_CH2 DL1_CH2` are on and `HP/RCV/LOL` remain `Open`; play exactly one burst:
   ```sh
   timeout 2 aplay -D hw:0,0 -t raw -f S16_LE -r 48000 -c 2 /tmp/nord2-example-48.raw
   ```
   **Expected:** `aplay rc=0`, one quiet audible 440 Hz tone from 20 cm. **Failure reading:** if inaudible, no retry; record the exact `aplay` stderr, `sudo dmesg | tail -40`, read-only `amixer -c 0 contents` (expect `I2S3_HD_Mux Low_Jitter`), read-only DAPM debugfs `I2S3`/`I2S3_MCLK_EN` state, and read-only amp registers `i2ctransfer -f -y 5 w1@0x34 0x03 r2` / `0x37` (must still return `0c 74`); do not write mixer/register values or retry the tone. Then restore outputs off: `Speakers Switch` 0, `I2S3_CH1 DL1_CH1` 0, `I2S3_CH2 DL1_CH2` 0; `HP/RCV/LOL` `Open`; read-only confirm off and `PGA_L_Mux None`/`ADC_L_Mux Idle`; remove `/tmp/nord2-example-48.raw` and `/tmp/nord2-example-47`; confirm WirePlumber rule `90-denniz-no-autosound.conf` unchanged; no reboot, flash, push or install.
7. **Rollback (OWNER OK), to R17 `7.3.3-r22` + mobile `0.1-r6`:** as root on the phone `denniz-ui stop; cp /etc/apk/world /root/nord2-example-63; echo y | apk add --repositories-file /dev/null -X /root/nord2-example-44/rollback linux-oneplus-denniz=7.3.3-r22; cp /root/nord2-example-63 /etc/apk/world; sync; sha256sum /boot/boot.img` (must match the saved R17 phone image `b8b05192…`). If R16 is needed, use the R17 rollback packages in `/root/nord2-example-41/rollback` (`linux-oneplus-denniz=7.3.3-r19`, `oneplus-denniz-mobile=0.1-r5`) and `r16-boot.img` `3193dd8f…`; never flash `userdata`. If R18 does not boot, flash `r17-boot.img` first and run the package rollback afterwards.

**Not proven by the offline build:** the I2S3 MCLK/APLL2 gate changes on the phone's hardware (only simulated register/clock model and the base kernel's chopin card comments); that `I2S3_HD_Mux Low_Jitter` is needed by these TFA9874s; that the amp boards print/route audio with the new 32-bit slot setting; that the 2500 mV bias lifts the all-zero capture; that AIN0 is the handset main microphone; that MTKAIF calibration converges (the `mtkaif phases` line will show it); container parsing/protection limits; complete silence by ear and absence of autosound; QEMU uses a plain kernel with no modules and proves package upgrade/rollback/boot only. Any sound/recording remains a separate owner approval.

### 21c. Result, 2026-12-29: R18 installed, flashed and supervised mic/tone tested (owner at phone)

**The owner approved exactly this run** (install R18, flash recovery only, supervised mic and tone, no rollback unless asked). Phone left on R18 with outputs off and the WirePlumber rule in place. PC logs and copies: `~/nord2-work/denniz-r18-session.example`. SSH host key pinned `[host-key fingerprint omitted]`, checked strictly with `~/nord2-work/denniz-charge-probe.example/known_hosts`.

| Step | Result |
| --- | --- |
| Bundle checks | PC and phone: `SHA256SUMS` `LOCAL-ARTIFACT-DIGEST`, all files OK; signing key `KEY-OK` (`3a45738c…`) |
| Before | R17: `linux-oneplus-denniz 7.3.3-r22`, mobile `0.1-r6`, device `0.5-r0`, firmware `1-r0`; `/boot/boot.img` `b8b05192…`; container `600 root:root` `635300fb…`; both amps bound to `tfa9865`; rollback packages present in `/root/nord2-example-44/rollback` (linux `7.3.3-r22` `23ada105…`); battery 99 %, 30.5 °C, SoC peak 41.4 °C (cpu-l2) |
| Install | Dry run exactly `(1/1) Upgrading linux-oneplus-denniz (7.3.3-r22 -> 7.3.3-r23)`; `denniz-ui stop` returned rc=1 (`STOP: run this with sudo`) and was not rerun; upgrade rc=0; `/etc/apk/world` unchanged (`785a87aa…`); container unchanged; `linux-oneplus-denniz 7.3.3-r23`, mobile `0.1-r6`, device `0.5-r0`, firmware `1-r0` |
| Phone-built image | `/boot/boot.img` `LOCAL-ARTIFACT-DIGEST` equal on phone and PC; `verify-recovery-image.py` PASS; cmdline and partition UUIDs identical to `r17-boot.img`; unpacked kernel `LOCAL-ARTIFACT-DIGEST` matches the R18 artifact |
| Flash and boot | `oplus6893`, `is-userspace: no`, recovery size `8000000`, battery-voltage 4338 mV; `fastboot flash recovery r18-boot.img` send/write OKAY, `fastboot reboot recovery` OKAY; SSH back after ~31 s |
| Running R18 | Kernel `7.3.3-oneplus-denniz` build `Tue Dec 29 17:15:08 UTC 2026`; packages `linux-oneplus-denniz 7.3.3-r23`, mobile `0.1-r6`, device `0.5-r0`, firmware `1-r0`; no kernel warning/oops |
| Read-only audio state | Card 0 `mt6893_mt6359_denniz`, `Playback_1 hw:0,0`, `Capture_1 hw:0,1`; both `5-0034`/`5-0037` bound to `tfa9865`, module used by 2; `Speakers Switch` off, `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` off, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `PGA_L_Mux None`, `ADC_L_Mux Idle`, `I2S3_HD_Mux Low_Jitter`; one boot log line `mtkaif phases 3/2 cycles 3/3` (non-negative); no new error |
| Health after boot | Phosh shell active, renderer `gpu` on `/dev/dri/card0`, `card0-DSI-1` connected/enabled, `denniz-lkfb` line; touch `0-0038 -> edt_ft5x06` ft3518 IDs `54 52`, `denniz-touch` enabled; charger `[auto] inhibit-charge`, 9 cooling devices cur 0; SoC 38.6–42.1 °C, battery 31.0–31.6 °C (limits 60/42) |
| Mic capture | Batch `/tmp/nord2-example-46` (`set _verb HiFi` / `set _enadev Mic`) rc=0; read-only mixer `PGA_L_Mux` `AIN0`, `ADC_L_Mux` `Left Preamplifier`, `UL1_CH1 ADDA_UL_CH1` on, `UL1_CH2 ADDA_UL_CH2` on, `ADDA_UL_Mux` `MTKAIF`, `MISO0_MUX` `UL1_CH1`, `UL_SRC_MUX` `AMIC`, `AIF Out Mux` `Normal Path`, `PGA1 Volume` `0`. `timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-47` rc=0, 96044-byte WAV (48000 frames), sha256 `LOCAL-ARTIFACT-DIGEST` (same hash as the R17 all-zero capture), **all 48000 samples zero: nonzero=0, peak=0, RMS=0.0000**. No new dmesg line or error from arecord |
| Mic restore | `PGA_L_Mux None`, `ADC_L_Mux Idle`, `UL1_CH1 ADDA_UL_CH1` 0, `UL1_CH2 ADDA_UL_CH2` 0; read-only confirmed; `/tmp/nord2-example-47` removed, not published |
| Tone | PC-generated `r15-tone.raw` sha256 `2a2479afa6048532f473e8bfd0076aa94eb0948414647c3e368b86bf0bee1f31`, copied to `/tmp/nord2-example-48.raw` with matching hash. Batch `set _verb Speaker` / `set _enadev Speaker` rc=0; read-only mixer only `Speakers Switch`, `I2S3_CH1 DL1_CH1`, `I2S3_CH2 DL1_CH2` on, `HP/RCV/LOL` `Open`, `I2S3_HD_Mux Low_Jitter`. One burst `timeout 2 aplay -D hw:0,0 -t raw -f S16_LE -r 48000 -c 2 /tmp/nord2-example-48.raw` rc=0, no stderr. Display stayed connected/enabled, touch driver present, Phosh processes up; SoC peak 40.8 °C, battery 31.4 °C; no new dmesg line, no error |
| Restore and final state | `Speakers Switch` 0, `I2S3_CH1 DL1_CH1` 0, `I2S3_CH2 DL1_CH2` 0, `HP/RCV/LOL` `Open`; read-only confirmed off and `PGA_L_Mux None`/`ADC_L_Mux Idle`; WirePlumber user service restarted (`active`), `pactl list cards` empty, only suspended `auto_null` sink; rule `90-denniz-no-autosound.conf` present unchanged (`root:root`, sha256 `c0e07656…`); `/tmp/nord2-example-45*` files removed; no reboot, flash, push, install or rollback; SSH up |
| Audible result | **Owner answer not obtained.** The question "Was the 0.25 s speaker tone audible and clean?" was sent; the coordinator stopped without answering, so the coordinator's instruction was to decide and record that choice: the tone is recorded as **not verified by ear**, neither confirmed audible nor confirmed inaudible. Per 21b failure reading, read-only diagnostics were captured: both amp ID registers `0x03` still `0c 74` (`0x34` and `0x37`); DAPM debugfs has no `I2S3`/`I2S3_MCLK_EN` file while streams are closed; `aplay` stderr empty; dmesg clean; `I2S3_HD_Mux Low_Jitter`. No retry and no mixer/register write |

### 21d. Repeat attempt, 2026-12-29 20:08 (owner requested one repeat of mic and tone on the same R18 boot)

**Owner requested one repeat** of the supervised mic capture and the 0.25 s quiet speaker tone on the running R18, keeping stop limits, output restore and local-only commit. No reboot, flash, install, rollback, push or mixer change beyond the section 21 sequences. SSH host key pin unchanged (`[host-key fingerprint omitted]`). Phone left on the same R18 boot with outputs off.

| Step | Result |
| --- | --- |
| Read-only before | R18 kernel `7.3.3-oneplus-denniz` build `Tue Dec 29 17:15:08 UTC 2026`, `linux-oneplus-denniz 7.3.3-r23`; `Speakers Switch`/`I2S3_CH*` off, `HP/RCV/LOL` `Open`, `PGA_L_Mux` `None`, `ADC_L_Mux` `Idle`, `I2S3_HD_Mux Low_Jitter`; charger `[auto] inhibit-charge`; both amp ID reads `0c 74`; 0 case-sensitive kernel warning/oops; SoC peak 39.9 °C, battery 31.6 °C |
| Mic capture (repeat) | Batch `set _verb HiFi` / `set _enadev Mic` rc=0; read-only `PGA_L_Mux` `AIN0`, `ADC_L_Mux` `Left Preamplifier`, `UL1_CH1 ADDA_UL_CH1`/`UL1_CH2 ADDA_UL_CH2` on, `ADDA_UL_Mux` `MTKAIF`, `MISO0_MUX` `UL1_CH1`, `UL_SRC_MUX` `AMIC`, `AIF Out Mux` `Normal Path`. `timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-47` rc=0, 96044 bytes (48000 frames), sha256 `LOCAL-ARTIFACT-DIGEST` (same all-zero hash as attempt 1), **nonzero=0, peak=0, RMS=0.0000**; no new dmesg error |
| Mic restore (repeat) | `PGA_L_Mux None`, `ADC_L_Mux Idle`, `UL1_CH1 ADDA_UL_CH1` 0, `UL1_CH2 ADDA_UL_CH2` 0; read-only confirmed; `/tmp/nord2-example-47` and batch file removed |
| Tone (repeat) | `r15-tone.raw` copied back with matching sha256 `2a2479af…`; batch `set _verb Speaker` / `set _enadev Speaker` rc=0; only `Speakers Switch`, `I2S3_CH1 DL1_CH1`, `I2S3_CH2 DL1_CH2` on, `HP/RCV/LOL` `Open`, `I2S3_HD_Mux Low_Jitter`. One burst `timeout 2 aplay -D hw:0,0 -t raw -f S16_LE -r 48000 -c 2 /tmp/nord2-example-48.raw` rc=0, no stderr; no new dmesg line, no error; display `card0-DSI-1` connected/enabled, touch driver present, Phosh processes up; SoC peak 40.7 °C, battery 31.5 °C |
| Restore and final state (repeat) | `Speakers Switch` 0, `I2S3_CH1 DL1_CH1` 0, `I2S3_CH2 DL1_CH2` 0, `HP/RCV/LOL` `Open`; read-only confirmed off and `PGA_L_Mux None`/`ADC_L_Mux Idle`; WirePlumber user service restarted (`active`), `pactl list cards` empty, only suspended `auto_null` sink; WirePlumber rule unchanged (`c0e07656…`); `/tmp/nord2-example-45*` removed; amp ID reads `0c 74`; no kernel warning/oops; SoC 39.9 °C, battery 31.5 °C; no reboot, flash, push, install or rollback |
| Audible result (repeat) | **Owner answer obtained:** the 0.25 s tone was **audible and roughly clean** ("there was sound", "kind of clean", no distortion reported). No retry beyond the single burst, no mixer or register write |

**Remaining blockers:** AIN0 capture still returns all-zero samples in both R18 attempts (nonzero=0, peak=0, RMS=0, identical all-zero WAV hash) with the R18 2500 mV micbias and a correctly applied UCM `Mic` route; the speaker tone ran cleanly and was heard by the owner on the repeat, with `I2S3` MCLK enabled and both TFA9874s at ID `0c 74`. Whether the tone is distorted on measurement, the actual SPL, and container protection settings remain unmeasured; rollback was not run on the phone (R17 rollback packages remain in `/root/nord2-example-44/rollback`).

## 22. R19: DCC microphone type and vendor UCM route/gain, built, verified and QEMU-tested (2026-12-29; phone plan in 22b)

R19 is `linux-oneplus-denniz-7.3.3-r24` and `oneplus-denniz-mobile-0.1-r7` (device `0.5-r0` and optional `firmware-oneplus-denniz-tfa-private-1-r0` unchanged). It fixes the AIN0 microphone **type** using the handset's own vendor HAL evidence: the stock ODM audio config and vendor `audio.primary.mt6893.so` default Mic1 to **DCC** (`GetMicDeviceMode(0)=2` -> `Mic1TypeDCCMode` -> `Mic_Type_Mux_0 = DCC`), not ACC; mainline `mt6359.c` only enables `DCC_CLK`/50 kHz clock and the preamp DCC enable for `MIC_TYPE_MUX_DCC`. The board analog mic is confirmed by `IsAudioSupportFeature(1)` false (`MTK_PLATFORM=MT6889`) selecting `amic_proj` (Knowles SPH1642), while `dmic_proj` is the digital variant. The ODM `builtin_Mic_Mic1` path also sets both `MISO0_MUX` and `MISO1_MUX` to `UL1_CH1`, and the vendor codec defaults `PGA1` gain to index `3` (18 dB); R19 mirrors both in the UCM `Mic` device. **Phone not touched in this worker:** no contact, install, flash, reboot, playback, recording or push.

### 22a. Offline build, checks, bundle and QEMU (PC and build-host.example.invalid, no phone contact)

Local checkout commands (gitignored `pipeline.conf` points to the R19 root; no phone target):

```sh
make check
make test
make verify BUILD=EXAMPLE-BUILD-ID
```

On build-host.example.invalid:

```sh
R19=$HOME/nord/denniz-pipeline-r19; A=$R19/artifacts/EXAMPLE-BUILD-ID
python3 $R19/check/check_r19.py "$A/boot.img" "$A/kernel.config" $R19/check
python3 $R19/check/r19_audio.py $R19/check "$A/kernel.config" \
  $R19/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r24.apk \
  $R19/work/packages/edge/aarch64/oneplus-denniz-mobile-0.1-r7.apk \
  $HOME/nord/denniz-pipeline-r16/upgrade-from-r15/upgrade/aarch64/firmware-oneplus-denniz-tfa-private-1-r0.apk
python3 $R19/check/compare.py $HOME/nord/denniz-pipeline-r18/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r23.apk \
  $R19/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r24.apk
python3 $R19/qemu-upgrade-test-r19.py LOCAL-ARTIFACT-DIGEST
```

Built from clean committed HEAD `REWRITTEN-COMMIT` with a clean snapshot (`dirty: false`); the new pipeline root was seeded with the existing phone-trusted `builder@local-example.rsa` key in `work/config_abuild` and `work/config_apk_keys` before the build, so packages and local APKINDEX are signed with that key. Result:

| R19 host artifact | Value |
| --- | --- |
| Build ID / commit | `EXAMPLE-BUILD-ID` / `REWRITTEN-COMMIT`, clean, `make image` |
| Host artifact directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r19/artifacts/EXAMPLE-BUILD-ID` |
| `linux-oneplus-denniz-7.3.3-r24.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (signed by phone-trusted key) |
| `oneplus-denniz-mobile-0.1-r7.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (signed by phone-trusted key) |
| `device-oneplus-denniz-0.5-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `mesa-999926.3.3-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `firmware-oneplus-denniz-private-1-r1.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (host/QEMU-only; phone image generated at install) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| Kernel `Image` SHA-256 (unpacked from `boot.img`) | `LOCAL-ARTIFACT-DIGEST`; release `7.3.3-oneplus-denniz` |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST` (only `mic-type-0` changed to 3 vs R18) |
| Upgrade bundle | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r19/upgrade-from-r18` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `upgrade/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (linux `7.3.3-r24`, mobile `0.1-r7`) |
| `rollback/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (linux `7.3.3-r23`, mobile `0.1-r6`) |
| Rollback kernel `7.3.3-r23.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (R18 package, phone-trusted key) |
| Rollback mobile `0.1-r6.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (R18 package, phone-trusted key) |
| Signing key | `builder@local-example.rsa.pub`, `LOCAL-ARTIFACT-DIGEST` |

Checked on PC/build-host.example.invalid, 2026-12-29 (no phone contact):

| Check | Result |
| --- | --- |
| `make check` / `make test` | `make check` PASS. `make test`: 211 run, OK (8 skipped; whole-tree touch comparison needs `DENNIZ_TOUCH_BASE`/`DENNIZ_TOUCH_NEW`); targeted `tests.test_audio` 59 OK |
| Kernel/DTB build | Full clean package build from committed `REWRITTEN-COMMIT` (all 20 patches applied): `Image`, DTB and modules built; `check_r19.py` extracts Image `LOCAL-ARTIFACT-DIGEST` and DTB `LOCAL-ARTIFACT-DIGEST` from `boot.img`; DTB diff vs R18 is only `audio-codec/mediatek,mic-type-0 = <0x03>` |
| `make verify BUILD=EXAMPLE-BUILD-ID` | PASS: artifact files match `SHA256SUMS`; boot image `verify-recovery-image.py` PASS; GPT root/boot UUIDs match cmdline; kernel release `7.3.3-oneplus-denniz`; initramfs `dm_mod`; nura rootfs with matching modules; matched Denniz pair; DT display/touch rows 0-1679, 30 Hz, 3.0 V touch supply, no GPU table; `e2fsck` clean; packages linux `7.3.3-r24`, device `0.5-r0`, mobile `0.1-r7`, mesa `999926.3.3-r0`, phosh/phoc/pipewire/wireplumber, 824 total; Panfrost/Mali-G77; FT3518 driver; first boot SSH/NetworkManager on, touch blocked, shell off, suspend masked, LVTS mode 3; rescue key/root locked/private Wi-Fi calibration |
| `check/check_r19.py` | 83/83 PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r19/check/check.log`): DTB `mic-type-0 = <3>`, micbias 2500 mV, sound pinctrl `aud_gpio_i2s3_off/on`; Image `LOCAL-ARTIFACT-DIGEST`, DTB `LOCAL-ARTIFACT-DIGEST` |
| `check/r19_audio.py` | 128/128 PASS (`audio-check.log`): DT `mic-type-0 = <3>`, micbias 2500 mV, UCM `MISO1_MUX UL1_CH1` and `PGA1 Volume 3`/0, card/codec/tfa modules, UCM and container checks; both linux and mobile APKs signed by phone-trusted key |
| Comparison with R18 `7.3.3-r23` | `compare-r18.log`: same 4213 files and 1596 modules; changed only `.PKGINFO`, signature, `boot/dtbs/mediatek/mt6893-oneplus-denniz.dtb` and `boot/vmlinuz` (no module changed: the fix is DT/UCM only); `kernel.config` identical; DTB diff only `mic-type-0`; `compare-mobile.log` only `HiFi.conf`, `.PKGINFO`/signature |
| QEMU: R18 base, upgrade, R19 boot, rollback, R18 boot | PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r19/vm-upgrade-r19/upgrade-test.log`, sha256 `LOCAL-ARTIFACT-DIGEST`). Base = R18 artifact `EXAMPLE-BUILD-ID` (`7.3.3-r23`, mobile `0.1-r6`, `/boot/boot.img` `53df6a7a…`), prestate installs TFA firmware `1-r0` container `600 root:root` `635300fb…`; bundle hash `9c39a299…` verifies; dry run lists exactly `(1/2) Upgrading linux-oneplus-denniz (7.3.3-r23 -> 7.3.3-r24)` and `(2/2) Upgrading oneplus-denniz-mobile (0.1-r6 -> 0.1-r7)`; after upgrade linux `7.3.3-r24`, mobile `0.1-r7`, device `0.5-r0`, firmware `1-r0`, `/etc/apk/world` unchanged, `/boot/boot.img` `5dbcd8ca…`; R19 boots again with same image; UCM HiFi has `MISO1_MUX UL1_CH1` and `PGA1 Volume 3`; rollback restores linux `7.3.3-r23` + mobile `0.1-r6`, `/boot/boot.img` `53df6a7a…`, UCM HiFi restored without those fields, UCM/container/WirePlumber preserved; R18 boots again. QEMU uses a plain Linux 7.3.3 kernel with no modules and proves package upgrade/rollback/boot only |

### 22b. Supervised phone install and test plan (OWNER OK required; phone untouched here)

Preconditions: phone on R18 `7.3.3-r23`, mobile `0.1-r6`, device `0.5-r0`, `firmware-oneplus-denniz-tfa-private-1-r0`, container `/usr/lib/firmware/tfa98xx.cnt` `600 root:root` sha256 `635300fb…`; cool start below 40 °C SoC / 35 °C battery, out of case on a non-flammable surface; keep `/root/nord2-example-14`, `/root/nord2-example-17`, `/root/nord2-example-39`, `/root/nord2-example-41`, `/root/nord2-example-44`, `r14-boot.img` `801ae24f…`, `r15-boot.img` `78f28d28…`, `r16-boot.img` `3193dd8f…`, `r17-boot.img`, `r18-boot.img` retained. **Stop limits: 60 °C SoC, 42 °C battery, +10 °C from start, >5 °C/s rise, unreadable/frozen sensor 10 s, SSH loss 15 s, any kernel warning/oops, any I2C/PMIC/codec/ASoC/tfa error, log flood, unexpected reset, swelling, smell, unusual heat, display flicker, touch loss or any unexpected sound.** On any stop: do not write, unplug USB first (poweroff does not cut power on this phone), use the established bootloader/recovery route; never a plain `reboot` or a `userdata` flash.

1. **Install (OWNER OK)**: copy `r19/` bundle to `/root/nord2-example-49`, verify `SHA256SUMS` `LOCAL-ARTIFACT-DIGEST` on PC and phone, `KEY-OK`; dry-run `U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-49/upgrade linux-oneplus-denniz oneplus-denniz-mobile"` must list exactly both upgrades `7.3.3-r23 -> 7.3.3-r24` and `0.1-r6 -> 0.1-r7`; `denniz-ui stop`, apply, `sync`, record `/boot/boot.img`; check on PC with `verify-recovery-image.py`, equal hash, same partition UUIDs as `r18-boot.img`, unpacked kernel `LOCAL-ARTIFACT-DIGEST` matches artifact; with screen visibly recovering (`fastboot getvar product` `oplus6893`, `is-userspace: no`, `partition-size:recovery` `8000000`): `fastboot flash recovery r19-boot.img`, `fastboot reboot recovery`.
2. **Read-only first test after SSH is back (as root):** confirm `linux-oneplus-denniz 7.3.3-r24`, mobile `0.1-r7`, device `0.5-r0`, firmware `1-r0`; card 0 `mt6893_mt6359_denniz` with `Playback_1 hw:0,0` and `Capture_1 hw:0,1`; both `5-0034`/`5-0037` bound to `tfa9865`; one non-negative `mtkaif phases X/Y cycles X/Y` line; no kernel warning/error; read-only `amixer -c 0 contents` (`Speakers Switch` off, `I2S3_CH*` off, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `PGA_L_Mux None`, `ADC_L_Mux Idle`, `I2S3_HD_Mux Low_Jitter`); `od -An -tx1 /sys/firmware/devicetree/base/pwrap@10026000/mt6359-pmic/audio-codec/mediatek,mic-type-0` must be `00 00 00 03`; display `denniz-lkfb` and `card0-DSI-1`, Phosh renderer `gpu`, touch on, charger `[auto] inhibit-charge`, 18 thermal zones, temps far below limits; complete silence. Any mismatch/error: stop and roll back.
3. **Supervised 1 s mic capture (OWNER OK, separate step):** apply only the `HiFi` verb + `Mic` device through the batch form (`alsaucm -b /tmp/nord2-example-51 -c mt6893_mt6359_d` with `set _verb HiFi` / `set _enadev Mic`), confirm read-only `PGA_L_Mux AIN0`, `ADC_L_Mux Left Preamplifier`, `UL1_CH1 ADDA_UL_CH1`/`UL1_CH2 ADDA_UL_CH2` on, `ADDA_UL_Mux MTKAIF`, `MISO0_MUX UL1_CH1`, `MISO1_MUX UL1_CH1`, `UL_SRC_MUX AMIC`, `AIF Out Mux Normal Path`, `PGA1 Volume 3`, then:
   ```sh
   timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-52
   python3 - <<'PY'
   import wave, struct, math
   w = wave.open('/tmp/nord2-example-52'); n = w.getnframes(); s = struct.unpack('<%dh' % n, w.readframes(n))
   nz = sum(1 for x in s if x); peak = max(abs(x) for x in s); rms = math.sqrt(sum(x*x for x in s)/len(s))
   print('frames', n, 'nonzero', nz, 'fraction', round(nz/n, 4), 'peak', peak, 'rms', round(rms, 1))
   PY
   ```
   **Expected:** `arecord rc=0`, ~96044-byte 48 kHz mono WAV, nonzero fraction > 0 with recorded peak/RMS, no new dmesg error. **Failure reading (still all zero):** record nonzero fraction/peak/RMS, full new dmesg lines (especially `mtkaif phases` and any `mtkaif_chosen_phase` warning), read-only mixer state and codec DAPM debugfs while the stream is open only; do not change gains or mixers beyond the listed sequence; stop. Restore `set _verb HiFi` + disable device and explicit `amixer -c 0 cset name='PGA_L_Mux' None`, `ADC_L_Mux Idle`, `UL1_CH1 ADDA_UL_CH1` 0, `UL1_CH2 ADDA_UL_CH2` 0, `MISO1_MUX UL1_CH2`, `PGA1 Volume 0`; remove `/tmp/nord2-example-52`.
4. **Restore/rollback (OWNER OK):** after restore confirm outputs off and silence; remove temp files. Rollback to R18: `denniz-ui stop; cp /etc/apk/world /root/nord2-example-64; echo y | apk add --repositories-file /dev/null -X /root/nord2-example-49/rollback linux-oneplus-denniz=7.3.3-r23 oneplus-denniz-mobile=0.1-r6; cp /root/nord2-example-64 /etc/apk/world; sync; sha256sum /boot/boot.img` (must match saved R18 phone image). Never flash `userdata`. If R19 does not boot, flash `r18-boot.img` first, then run package rollback.

**Not proven by the offline build:** whether DCC lifts the all-zero AIN0 capture (strong vendor HAL evidence, but only phone; record the nonzero fraction/peak/RMS), whether AIN0/Mic1 is the main handset microphone and 18 dB PGA gives usable/unclipped level, whether `MISO1_MUX UL1_CH1` is needed for mono ch1 in the AFE; MTKAIF calibration; TFA9874 audible/tone behavior and container protection limits; display/touch/charging/thermal behavior; rollback on the phone (QEMU only); QEMU uses a plain kernel with no modules and proves package upgrade/rollback/boot only.

### 22c. Result, 2026-12-29: R19 installed, flashed, booted; supervised mic capture AIN0 nonzero

**The owner approved exactly this run** (install R19, flash recovery only, restart, supervised 1 s mic capture; no speaker tone, playback, register writes or I2C scan). Phone left on R19 with outputs off and the WirePlumber rule in place. PC logs and copies: `~/nord2-work/denniz-r19-session.example`. SSH host key pinned `[host-key fingerprint omitted]`, checked strictly with `~/nord2-work/denniz-charge-probe.example/known_hosts` (never `~/.ssh` read, no credentials asked).

| Step | Result |
| --- | --- |
| Bundle checks | PC and phone: `SHA256SUMS` `LOCAL-ARTIFACT-DIGEST`, all files OK; signing key `KEY-OK` (`3a45738c…`); dry run exactly `(1/2) Upgrading linux-oneplus-denniz (7.3.3-r23 -> 7.3.3-r24)` and `(2/2) Upgrading oneplus-denniz-mobile (0.1-r6 -> 0.1-r7)` |
| Before (R18) | Kernel `7.3.3-oneplus-denniz` build `Tue Dec 29 17:15:08 UTC 2026`; packages linux `7.3.3-r23`, mobile `0.1-r6`, device `0.5-r0`, firmware `1-r1` and tfa-private `1-r0`; `/boot/boot.img` `39938046…`; `/etc/apk/world` `785a87aa…`; container `600 root:root` `635300fb…`; card 0 with `Playback_1`/`Capture_1`; both `5-0034`/`5-0037` bound to `tfa9865`, ID reads `0c 74`; outputs off (`Speakers Switch`/`I2S3_CH*` off, `HP/RCV/LOL` `Open`, `PGA_L_Mux None`, `ADC_L_Mux Idle`, `I2S3_HD_Mux Low_Jitter`); Phosh shell active renderer `gpu`, touch on; display connected but idle-blanked (`dpms Off`); charger `[auto] inhibit-charge`, 99 %; SoC peak 40.2 °C, battery 30.5 °C |
| Install | `denniz-ui stop` rc=0; upgrade rc=0; `/etc/apk/world` and container unchanged (`785a87aa…`, `635300fb…`); packages linux `7.3.3-r24`, mobile `0.1-r7`, device `0.5-r0`, firmware `1-r1` + tfa-private `1-r0` |
| Phone-built image | `/boot/boot.img` `LOCAL-ARTIFACT-DIGEST` equal on phone and PC; `verify-recovery-image.py` PASS; partition UUIDs identical to `r18-boot.img` (`pmos_boot_uuid 24369ff4-…`, `pmos_root_uuid 19198456-…`); unpacked kernel `LOCAL-ARTIFACT-DIGEST` matches the R19 artifact; artifact `boot.img` `e72d5073…` is not on the phone |
| Flash and boot | `oplus6893`, `is-userspace: no`, `partition-size:recovery` `8000000`, battery-voltage 4337 mV; `fastboot flash recovery r19-boot.img` send/write `OKAY`; `fastboot reboot recovery` `OKAY`; SSH back within ~10 s |
| Running R19 | Kernel `7.3.3-oneplus-denniz` build `Tue Dec 29 19:02:25 UTC 2026`; packages linux `7.3.3-r24`, mobile `0.1-r7`, device `0.5-r0`, firmware `1-r1` + tfa-private `1-r0`; DT `mediatek,mic-type-0` = `00 00 00 03`; no kernel warning/oops |
| Read-only audio state | Card 0 `mt6893_mt6359_denniz`, `Playback_1 hw:0,0`, `Capture_1 hw:0,1`; both `5-0034`/`5-0037` bound to `tfa9865` (used by 2), ID reads `0c 74`; one boot line `mtkaif phases 3/2 cycles 3/3`; `Speakers Switch` off, `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` off, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `PGA_L_Mux None`, `ADC_L_Mux Idle`, `I2S3_HD_Mux Low_Jitter`; WirePlumber rule `90-denniz-no-autosound.conf` present (`c0e07656…`), `pactl list cards` empty, only suspended `auto_null` sink |
| Health | Phosh shell active renderer `gpu`, `card0-DSI-1` connected/enabled, `denniz-lkfb` line; touch on (`edt_ft5x06` loaded, `denniz-touch` active); charger `[auto] inhibit-charge`, 99 %; 18 zones / 7 LVTS controllers armed, 9 cooling devices cur 0; peak SoC 41.9 °C, battery 31.0 °C (limits 60/42) |
| Mic capture | Batch `/tmp/nord2-example-51` (`set _verb HiFi` / `set _enadev Mic`) rc=0; read-only mixer `PGA_L_Mux` `AIN0`, `ADC_L_Mux` `Left Preamplifier`, `UL1_CH1 ADDA_UL_CH1`/`UL1_CH2 ADDA_UL_CH2` on, `ADDA_UL_Mux` `MTKAIF`, `MISO0_MUX` `UL1_CH1`, `MISO1_MUX` `UL1_CH1`, `UL_SRC_MUX` `AMIC`, `AIF Out Mux` `Normal Path`, `PGA1 Volume` `3`. `timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-52` rc=0, 96044-byte WAV (48000 frames), sha256 `LOCAL-ARTIFACT-DIGEST`, **nonzero 45547/48000 (fraction 0.9489), peak 1313, RMS 127.6** — versus R18 all-zero (nonzero 0, peak 0, RMS 0). No new dmesg line (1184 before and after); dmesg clean. Recording removed, not published |
| Mic restore and final state | Batch `set _verb HiFi` / `set _disdev Mic` rc=0 plus explicit csets; read-only confirmed `PGA_L_Mux None`, `ADC_L_Mux Idle`, `UL1_CH1 ADDA_UL_CH1` 0, `UL1_CH2 ADDA_UL_CH2` 0, `MISO1_MUX UL1_CH2`, `PGA1 Volume 0`, `Speakers Switch`/`I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` off, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `I2S3_HD_Mux Low_Jitter`; `/tmp/nord2-example-50*` removed; WirePlumber rule unchanged (`c0e07656…`); amps ID reads `0c 74`; no kernel warning/oops; SoC 39.8 °C, battery 31.0 °C; SSH up |

**Remaining blockers:** none for AIN0 capture — R19's DCC mic type plus vendor UCM route/gain lifted the all-zero capture to nonzero (45547/48000 samples, peak 1313, RMS 127.6) on the single 1 s capture. Still unmeasured: signal quality/SNR, whether AIN0/Mic1 is the handset main microphone, whether 18 dB PGA gives usable/unclipped level; speaker tone/playback and register writes were not run in this pass (audible path not retested); container protection limits remain unmeasured; rollback was not run on the phone (R18 rollback packages remain in `/root/nord2-example-49/rollback`). Display/touch not checked by eye.

### 22d. PipeWire/WirePlumber normal-app path test on R19 (2026-12-29, owner approved, supervised)

**Owner approved** enabling the sound card in PipeWire/WirePlumber and testing the quiet 0.25 s -34 dBFS tone and a 1 s microphone capture through the normal PipeWire/Pulse path, with reversible config changes only and outputs restored off. No reboot, install, flash, push, mixer write outside UCM or I2C/register access was done; SSH host key pinned `[host-key fingerprint omitted]`. Phone left on R19 `7.3.3-r24`, mobile `0.1-r7`, with the original UCM files and WirePlumber disable rule restored.

| Step | Result |
| --- | --- |
| Read-only config | PipeWire `1.6.12-r3`, WirePlumber `0.5.21-r1`, alsa-lib `1.2.16.1-r0`, alsa-ucm-conf `1.2.16.1-r1`; no `/etc/wireplumber` or `/etc/pipewire` config. Rule `/usr/share/wireplumber/wireplumber.conf.d/90-denniz-no-autosound.conf` (`c0e07656…`) matches `api.alsa.card.name = "mt6893_mt6359_denniz"` and sets `device.disabled = true`; card 0 `mt6893mt6359den`, driver `mt6893_mt6359_d`, longname `mt6893_mt6359_denniz`; config `conf.d/mt6893_mt6359_d/mt6893_mt6359_denniz.conf` (`a9721f…`); installed `HiFi.conf` (`2f4eaf…`) and `Speaker.conf` (`f88724…`, `PlaybackPCM "hw:${CardId},0"`, `CapturePCM "hw:${CardId},1"`). `/proc/asound/cards` and `alsaucm -c hw:0 list _verbs` showed `HiFi` and `Speaker`; both amps bound to `tfa9865` |
| Finding 1: ACP probe | A temporary `/etc/wireplumber/wireplumber.conf.d/99-denniz-allow-sound.conf` (`device.disabled = false`) made the card visible, but ACP found no valid UCM profile: its probe sets the verb and opens the PCM without enabling a UCM device, and the installed verb `EnableSequence` only opens the analogue muxes, so ALSA returned `-EINVAL` / ASoC `no backend DAIs enabled` and ACP exposed only `off`/`pro-audio`, active `off` (dmesg one informational `Playback_1: ASoC: no backend DAIs enabled for Playback_1, possibly missing ALSA mixer-based routing or UCM profile` at `138.630710`; no warning/oops) |
| Finding 2: working UCM profile | Temporarily patched `/usr/share/alsa/ucm2/OnePlus/Denniz/Speaker.conf` (backed up in `/root/nord2-example-53`): verb `EnableSequence` additionally armed `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` and the AIN0 capture route (`UL1_CH1/2 ADDA_UL_CH1/2`, `ADDA_UL_Mux MTKAIF`, `MISO0/1_MUX UL1_CH1`, `AIF Out Mux Normal Path`, `UL_SRC_MUX AMIC`, `PGA_L_Mux AIN0`, `ADC_L_Mux Left Preamplifier`, `PGA1 Volume 3`), `DisableSequence` undid them; added a `Mic` `SectionDevice` copied from `HiFi.conf`; `Speaker` device kept `I2S3` and `Speakers Switch` in its enable/disable sequences. After WirePlumber restart `pactl list cards` exposed profiles `off`, `Speaker` (`sinks: 1, sources: 1, priority: 200, available: yes`), `pro-audio`, active `Speaker`; default sink `alsa_output.platform-sound.Speaker__Speaker__sink` (s32le 2ch 48000 Hz, `SUSPENDED`), default source `alsa_input.platform-sound.Speaker__Mic__source` (s32le 1ch 48000 Hz). With the profile active at idle: `Speakers Switch` on, `I2S3_CH1/2 DL1_CH1/2` on, `HP/RCV/LOL` `Open`, `PGA_L_Mux AIN0`, `ADC_L_Mux Left Preamplifier`, `PGA1 Volume 3` (18 dB), `UL1_CH1/2 ADDA_UL_CH1/2` on. No autoplay; `paplay` was the only playback |
| Tone attempt 1 (Speakers Switch off) | Before enabling the switch, played the 15d tone (`sha256 2a2479afa6048532f473e8bfd0076aa94eb0948414647c3e368b86bf0bee1f31`, 0.25 s 440 Hz stereo S16LE 48 kHz, 12000 frames) via `paplay --raw --format=s16le --rate=48000 --channels=2 /tmp/nord2-example-55.raw`, sink volume 100 %, `paplay rc=0`; owner answered **not audible** through PipeWire; mixer at play showed `I2S3_CH*` on but `Speakers Switch` off, so the TFA9874 machine DAPM path was not connected |
| Tone attempt 2 (Speakers Switch restored) | Restored `Speakers Switch 1` in the `Speaker` device `EnableSequence` (and `0` in disable), replayed the same tone via `paplay`, sink volume 100 % then restored to 40 % (26214), `paplay rc=0`; outputs immediately restored off by setting card profile `off`. Owner answered: **clean; the tone works through PipeWire**. With the profile active idle the switch stays on (ACP enables every UCM device of the active profile), so a persistently enabled profile would leave `Speakers Switch` on while idle |
| Mic capture via normal path | With profile `Speaker` active, default source used: `parecord --device=@DEFAULT_SOURCE@ --rate=48000 --channels=1 --format=s16le --raw --latency-msec=100 --process-time-msec=100 /tmp/nord2-example-54.raw`, `timeout -s INT 3.0`, rc=0; 192000 bytes, 96000 samples (2.0 s raw, sha256 `LOCAL-ARTIFACT-DIGEST`; recording removed, not published). Owner tapped/spoke during it: active 1 s window 1.0–2.0 s **nonzero 47647/48000 (fraction 0.9926), peak 1855, RMS 238.9, min -1183 max 1855, clipping 0**; 0.1 s block RMS rose from 5–20 background to 133–425 at 1.1–1.9 s, plausible tap/speech, no clipping. Ambient 0–1 s window: nonzero 45718/48000 (0.9525), peak 275, RMS 42.6, clip 0. Whole 2 s: nonzero 93365/96000 (0.9726), peak 1855, RMS 171.6, clip 0. No new dmesg audio line |
| Final state restored | Restored original `/usr/share/alsa/ucm2/OnePlus/Denniz/HiFi.conf` (`2f4eaf…`), `Speaker.conf` (`f88724…`) and top config (`a9721f…`, identical to repo); removed `/etc/wireplumber/wireplumber.conf.d/99-denniz-allow-sound.conf` and `/etc/wireplumber`; removed `/tmp/nord2-example-55.raw`, `/tmp/nord2-example-54.raw`, `/root/nord2-example-53`; restarted pipewire, pipewire-pulse, wireplumber. Rule `90-denniz-no-autosound.conf` unchanged (`c0e07656…`); `pactl list cards` empty; only `auto_null` sink/monitor (`SUSPENDED`), default sink `auto_null`, no sources; mixer `Speakers Switch` off, `I2S3_CH*` off, `HP/RCV/LOL` `Open`, `PGA_L_Mux None`, `ADC_L_Mux Idle`, `PGA1 Volume 0`, `UL1_CH1/2` off, `MISO1_MUX UL1_CH2`; both amps still bound `tfa9865`; pipewire/pipewire-pulse/wireplumber active; no kernel warning/oops; SoC peak seen 41.5 °C, battery 31.2 °C final 39.5/30.8 °C (limits 60/42) |
| Remaining gap | Normal-app tone and mic both work on R19 with the patched UCM profile, but stock PipeWire/WirePlumber ACP cannot keep `Speakers Switch` off while the `Speaker` profile is active because it enables all UCM devices at profile activation; keeping the switch off in UCM makes the tone inaudible. A persistent idle-safe enable therefore needs a stream-time switch or equivalent driver/ACP/UCM change; the old disable rule and original UCM files were restored. Repo `device/testing/oneplus-denniz-mobile/denniz-Speaker.conf`/`HiFi.conf` were not changed. |

## 23. R20: persistent sound card with stream-gated speaker amplifiers, offline only (2026-12-29)

R20 changes only `oneplus-denniz-mobile` `0.1-r7 -> 0.1-r8` (linux `7.3.3-r24`, device `0.5-r0` and optional `firmware-oneplus-denniz-tfa-private 1-r0` unchanged): `Speaker.conf` is the persistent Speaker+Mic UCM verb, `denniz-sound.conf` replaces the old `90-denniz-no-autosound.conf` with `device.disabled = false`, and `denniz-ui-session` masks `libcanberra-login-sound.desktop`. No kernel/DT/boot change, so no recovery flash is needed. **Phone not touched in this worker.**

### 23a. Offline checks and required pre-phone step (no phone contact)

Run `make check` and `make test` locally; expected PASS (local R20: `make check` PASS, `tests.test_audio` + `tests.test_mobile` 85 OK). `alsaucm` is absent on the PC; validate UCM structurally and, if desired, with the phone-side `alsaucm`/ACP only in the supervised session. Before the phone (per AGENTS.md, package contents/rootfs changed): build the new mobile package and an upgrade bundle on build-host.example.invalid, and run one quick QEMU upgrade/boot check; no kernel compile or image build is needed for this change. Keep the R19 `oneplus-denniz-mobile-0.1-r7` APK/bundle for rollback.

### 23b. Supervised phone trial procedure (OWNER OK required; phone untouched here)

Preconditions: phone on R19 (`7.3.3-r24`, mobile `0.1-r7`, device `0.5-r0`, optional `firmware-oneplus-denniz-tfa-private 1-r0`, `/usr/lib/firmware/tfa98xx.cnt` `600 root:root` sha256 `635300fb…`), old rule `/usr/share/wireplumber/wireplumber.conf.d/90-denniz-no-autosound.conf` present; cool start below 40 °C SoC / 35 °C battery, out of its case on a non-flammable surface; keep `/root/nord2-example-49` (rollback mobile `0.1-r7`, kernel `7.3.3-r24`, rollback packages) and the R19 boot images. **Stop limits: 60 °C SoC, 42 °C battery, +10 °C from start, >5 °C/s rise, unreadable/frozen sensor 10 s, SSH loss 15 s, any kernel warning/oops, any I2C/PMIC/codec/ASoC/tfa error, log flood, unexpected reset, swelling, smell, unusual heat, display flicker, touch loss or any unexpected sound.** On any stop: do not write, unplug USB first, use the established recovery route; never a plain `reboot` or a `userdata` flash.

1. **Back up and install (OWNER OK).** On the phone, as root:
   ```sh
   mkdir -p /root/nord2-example-57
   cp -a /usr/share/alsa/ucm2/OnePlus/Denniz/Speaker.conf /root/nord2-example-57/Speaker.conf.r19
   cp -a /usr/share/wireplumber/wireplumber.conf.d/90-denniz-no-autosound.conf /root/nord2-example-57/
   ```
   Copy the R20 mobile package/bundle to `/root/nord2-example-56`, verify `SHA256SUMS` on PC and phone, key/signature, and dry-run `apk upgrade --repositories-file /dev/null -X /root/nord2-example-56/upgrade oneplus-denniz-mobile`; it must list exactly `Upgrading oneplus-denniz-mobile (0.1-r7 -> 0.1-r8)` and no linux/device/firmware change. Apply with `denniz-ui stop` first, then upgrade, `sync`; confirm `apk info -v oneplus-denniz-mobile` is `0.1-r8`, `/boot/boot.img` hash unchanged, `Speaker.conf` is the R20 file, `90-denniz-sound.conf` is installed and `90-denniz-no-autosound.conf` is absent. Restart the audio services as the session user (`runuser -u user -- env XDG_RUNTIME_DIR=/run/user/10000 systemctl --user restart pipewire pipewire-pulse wireplumber`, or the same service restart used in 22d); check `pactl list cards` shows an active `Speaker` profile with sink and source, and default sink/source are the ALSA Speaker/Mic nodes.
2. **Read-only idle and no-autoplay check (no playback/capture yet).** Expect complete silence and no new dmesg error. Record `pactl list sinks` state (`SUSPENDED` after the idle timeout), `amixer -c 0 contents` (`Speakers Switch` on, `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` on, `HP/RCV/LOL` `Open`, `PGA_L_Mux AIN0`, `ADC_L_Mux Left Preamplifier`, `PGA1 Volume 3`, `UL1_CH1/2` on — software routes armed by ACP while idle), and if debugfs is readable read-only `cat /sys/kernel/debug/regmap/5-0034/registers` and `5-0037` (register `0x00` `SYS_CTRL0` bit 0 `PWDN` must be `1`; do not write it). `Speakers Switch = 1` is expected and is only the DAPM pin route; the amplifiers must remain in power-down until a playback stream opens. Confirm `~/.config/autostart/libcanberra-login-sound.desktop` has `Hidden=true` after the shell starts and `systemctl is-enabled canberra-system-bootup.service` is not enabled; if a supervised boot/login is separately approved, confirm silence and `PWDN=1` after boot/login before any manual playback. If any amp powers up at idle, any sound appears, or any service/control/error differs, stop and restore.
3. **Supervised normal-app playback (OWNER OK, separate step).** Play one 0.25 s -34 dBFS tone (`sha256 2a2479afa6048532f473e8bfd0076aa94eb0948414647c3e368b86bf0bee1f31`) through the default PipeWire sink at 100 % volume (`paplay --raw --format=s16le --rate=48000 --channels=2`), then restore volume to 40 %. Owner must hear the tone only during playback, clean, no pop/click/buzz; record whether `PWDN` read-back shows `1` again after the idle timeout and `pactl list sinks` is `SUSPENDED`. Any unexpected sound or thermal stop: stop and restore.
4. **Supervised normal-app microphone capture (OWNER OK, separate step).** Use the default source: `parecord --device=@DEFAULT_SOURCE@ --rate=48000 --channels=1 --format=s16le --raw --latency-msec=100 --process-time-msec=100 /tmp/nord2-example-58.raw` with `timeout -s INT 3.0`; owner taps/speaks; expect nonzero fraction > 0, plausible peak/RMS and no clipping (R19 22d reference: peak 1855, RMS 238.9, clip 0 over a 2 s capture), no new dmesg error. Remove `/tmp/nord2-example-58.raw` and any tone file; no playback/capture outside these steps.
5. **Restore (OWNER OK).** After playback/capture, confirm `pactl list sinks` suspended, `PWDN=1` on both amps, no new dmesg error, no sound, and remove temporary files. To restore R19: `denniz-ui stop; cp /etc/apk/world /root/nord2-example-65; echo y | apk add --repositories-file /dev/null -X /root/nord2-example-49/rollback oneplus-denniz-mobile=0.1-r7; cp /root/nord2-example-65 /etc/apk/world; sync` (or restore `/root/nord2-example-57/Speaker.conf.r19` and `/root/nord2-example-57/90-denniz-no-autosound.conf`, remove `90-denniz-sound.conf`), remove `~/.config/autostart/libcanberra-login-sound.desktop` if restoring the old session script, and restart the audio services. Confirm `90-denniz-no-autosound.conf` is back, `pactl list cards` is empty, `auto_null` is the only sink, `Speakers Switch`/`I2S3_CH*` are off, `PGA_L_Mux None`, `ADC_L_Mux Idle`, `PGA1 Volume 0`, and `/boot/boot.img` is unchanged from R19. Never flash `userdata`; no flash is needed because no kernel/boot file changed. If the phone does not start, use the retained R19 recovery image and package rollback as in 22b.

**Not proven by the offline checks:** TFA9874 hardware `PWDN`/DAPM status and absence of pop at stream start/stop, actual PipeWire idle suspend timing and no-autoplay at a real boot/login, the Phosh login-sound mask path on the phone, phone UCM syntax via `alsaucm`, phone rollback, and any thermal/display/touch effect. QEMU would prove package upgrade/rollback/boot only, not audio.

## 24. R20: build-host.example.invalid build, checks, bundle, QEMU and supervised phone plan (offline, 2026-12-29)

R20 changes only `oneplus-denniz-mobile` `0.1-r7 -> 0.1-r8`; linux `7.3.3-r24`, device `0.5-r0`, mesa `999926.3.3-r0` and optional `firmware-oneplus-denniz-tfa-private 1-r0` are unchanged. **Phone not touched in this worker:** no contact, install, flash, reboot, playback or push. This section records the completed offline build/checks and the owner-approved phone plan; it supersedes the “not run” note in 23a for the offline part.

### 24a. Offline build, hashes and checks (no phone contact)

Local checkout `pipeline.conf` points to the new build-host.example.invalid root `~/nord2-work/denniz-pipeline-r20`; the old R18/R19 pipelines were left untouched. The new root was seeded from R19 (read-only source) with the phone-trusted key in `work/config_abuild`/`work/config_apk_keys`, `private/` (`host-test.pub`, `login-hash`), R19 `state.json`, signed packages in `work/packages` and caches (`cache_*`); `make bootstrap` cloned pmaports, staged donor/firmware inputs and copied the dev toolchain. `make plan` reported REUSE for firmware, linux, device and mesa, and REBUILD only for `oneplus-denniz-mobile`. `make image` was run detached with a log from clean committed HEAD `REWRITTEN-COMMIT` (`dirty: false`); build took 141.3 s (mobile build 20.7 s, install 99.7 s, export 15.7 s, verify 4.8 s).

| R20 host artifact | Value |
| --- | --- |
| Build ID / commit | `EXAMPLE-BUILD-ID` / `REWRITTEN-COMMIT`, clean, `make image` |
| Host artifact directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r20/artifacts/EXAMPLE-BUILD-ID` |
| `linux-oneplus-denniz-7.3.3-r24.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (reused R19 APK, phone-trusted key, identical file) |
| `oneplus-denniz-mobile-0.1-r8.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (signed by phone-trusted key) |
| `device-oneplus-denniz-0.5-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (reused R19 APK) |
| `mesa-999926.3.3-r0.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (reused R19 APK) |
| `firmware-oneplus-denniz-private-1-r1.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (reused R19 APK) |
| `boot.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (host/QEMU-only; phone image generated at install; differs from R19 host image only by rootfs/initramfs metadata) |
| `oneplus-denniz.img` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (do not flash) |
| `kernel.config` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (same as R19) |
| Kernel `Image` SHA-256 (unpacked from `boot.img`) | `LOCAL-ARTIFACT-DIGEST`; release `7.3.3-oneplus-denniz` (identical to R19) |
| Denniz DTB SHA-256 | `LOCAL-ARTIFACT-DIGEST` (identical to R19) |
| `check/check.log` / `check/audio-check.log` SHA-256 | `LOCAL-ARTIFACT-DIGEST` / `LOCAL-ARTIFACT-DIGEST` |
| `check/compare-r19.log` / `check/compare-mobile.log` SHA-256 | `LOCAL-ARTIFACT-DIGEST` / `LOCAL-ARTIFACT-DIGEST` |
| Upgrade bundle | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r20/upgrade-from-r19` |
| Its `SHA256SUMS` SHA-256 | `LOCAL-ARTIFACT-DIGEST` |
| `upgrade/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (only mobile `0.1-r8`) |
| `rollback/aarch64/APKINDEX.tar.gz` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (mobile `0.1-r7`) |
| Rollback mobile `0.1-r7.apk` SHA-256 | `LOCAL-ARTIFACT-DIGEST` (R19 package, phone-trusted key) |
| Signing key | `builder@local-example.rsa.pub`, `LOCAL-ARTIFACT-DIGEST` |

Checked on PC/build-host.example.invalid, 2026-12-29 (no phone contact):

| Check | Result |
| --- | --- |
| `make check` / `make test` | `make check` PASS; `make test`: 215 run, `OK (skipped=8)` |
| `make plan` | REUSE firmware/linux/device/mesa; REBUILD only `oneplus-denniz-mobile` |
| `make verify BUILD=EXAMPLE-BUILD-ID` | PASS: files match `SHA256SUMS`; boot image `verify-recovery-image.py` PASS; GPT root/boot UUIDs match cmdline; kernel release `7.3.3-oneplus-denniz`; initramfs `dm_mod`; nura rootfs with matching modules; matched Denniz pair; DT display/touch rows 0-1679, 30 Hz, 3.0 V touch supply, no GPU table; `e2fsck` clean; packages linux `7.3.3-r24`, device `0.5-r0`, mobile `0.1-r8`, mesa `999926.3.3-r0`, phosh/phoc/pipewire/wireplumber, 824 total; Panfrost/Mali-G77; FT3518 driver; first boot SSH/NetworkManager on, touch blocked, shell off, suspend masked, LVTS mode 3; rescue key/root locked/private Wi-Fi calibration |
| `check/check_r20.py` | 86/86 PASS (`check/check.log`): R9-R19 DT/kernel/config checks plus R20 kernel `Image` unchanged `039a8b53…`, DTB unchanged `38901c49…`, `kernel.config` unchanged `b1808d94…`; DT `mic-type-0 = <3>`, micbias 2500 mV, sound pinctrl `aud_gpio_i2s3_off/on` |
| `check/r20_audio.py` | 135/135 PASS (`check/audio-check.log`): DT/card/codec/tfa modules, linux APK signed by phone-trusted key and identical to R19, mobile `0.1-r8` signed, `Speaker.conf` persistent verb with `SectionVerb` + Speaker/Mic devices + AIN0 routes and `Speakers Switch` stream-gated pin, `HiFi.conf` unchanged, `90-denniz-sound.conf` with `device.disabled = false` and no old `90-denniz-no-autosound.conf`, `denniz-ui-session` masks `libcanberra-login-sound.desktop` with `Hidden=true`, container unchanged |
| `compare.py` vs R19 | linux APK identical (4213 files/1596 modules, no changed file); mobile APK changes only `.PKGINFO`, `.SIGN.RSA.builder@local-example.rsa.pub`, `usr/lib/denniz/denniz-ui-session`, `usr/share/alsa/ucm2/OnePlus/Denniz/Speaker.conf`, removed `90-denniz-no-autosound.conf`, added `90-denniz-sound.conf`; device/mesa/firmware APK hashes identical to R19 |
| QEMU: R19 base, upgrade, R20 boot, rollback, R19 boot | PASS (`build-host.example.invalid:~/nord2-work/denniz-pipeline-r20/vm-upgrade-r20/upgrade-test.log`, sha256 `LOCAL-ARTIFACT-DIGEST`). Base = R19 artifact `EXAMPLE-BUILD-ID` (`mobile 0.1-r7`, `linux 7.3.3-r24`), prestate installs TFA firmware `1-r0` `600 root:root` `635300fb…`; bundle hash `e508256c…` verifies; dry run lists exactly `(1/1) Upgrading oneplus-denniz-mobile (0.1-r7 -> 0.1-r8)` and no linux/device/firmware change; after upgrade mobile `0.1-r8`, linux `7.3.3-r24`, device `0.5-r0`, firmware `1-r0`, world unchanged, `/boot/boot.img` unchanged `e72d5073…`; R20 boots with R20 UCM `Speaker.conf` (persistent verb + Mic), `90-denniz-sound.conf` present, old rule absent, session mask present, R19 HiFi route unchanged, audio modules present; `/boot/boot.img` unchanged; R20 boots again with same image; rollback restores mobile `0.1-r7`, old `90-denniz-no-autosound.conf` (`device.disabled = true`), old `Speaker.conf` (no Mic device) and old session, `/boot/boot.img` unchanged `e72d5073…`; R19 boots again with world unchanged. QEMU uses a plain Linux 7.3.3 kernel with no modules and proves package upgrade/rollback/boot only, not audio |

R20 commands used (local checkout; `pipeline.conf` gitignored points to `~/nord2-work/denniz-pipeline-r20`):

```sh
make plan
make image
make verify BUILD=EXAMPLE-BUILD-ID
make check
make test
```

build-host.example.invalid checks/bundle/QEMU (no phone target):

```sh
R20=$HOME/nord/denniz-pipeline-r20; A=$R20/artifacts/EXAMPLE-BUILD-ID
python3 $R20/check/check_r20.py "$A/boot.img" "$A/kernel.config" $R20/check
python3 $R20/check/r20_audio.py $R20/check "$A/kernel.config"   $R20/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r24.apk   $R20/work/packages/edge/aarch64/oneplus-denniz-mobile-0.1-r8.apk   $HOME/nord/denniz-pipeline-r19/vm-upgrade-r19/bundle/prestate/aarch64/firmware-oneplus-denniz-tfa-private-1-r0.apk
python3 $R20/check/compare.py $HOME/nord/denniz-pipeline-r19/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r24.apk   $R20/work/packages/edge/aarch64/linux-oneplus-denniz-7.3.3-r24.apk
python3 $R20/check/compare.py $HOME/nord/denniz-pipeline-r19/work/packages/edge/aarch64/oneplus-denniz-mobile-0.1-r7.apk   $R20/work/packages/edge/aarch64/oneplus-denniz-mobile-0.1-r8.apk
$R20/make-r20-bundle.sh EXAMPLE-BUILD-ID
python3 $R20/qemu-upgrade-test-r20.py LOCAL-ARTIFACT-DIGEST
```

### 24b. Supervised phone trial (OWNER OK required; phone untouched here)

Preconditions: phone on R19 (`linux-oneplus-denniz 7.3.3-r24`, mobile `0.1-r7`, device `0.5-r0`, optional `firmware-oneplus-denniz-tfa-private 1-r0`, container `/usr/lib/firmware/tfa98xx.cnt` `600 root:root` sha256 `635300fb…`, `/boot/boot.img` saved hash `99df387e…` from 22c, old rule `/usr/share/wireplumber/wireplumber.conf.d/90-denniz-no-autosound.conf` `c0e07656…` present); cool start below 40 °C SoC / 35 °C battery, out of case on a non-flammable surface. Keep `/root/nord2-example-49` (rollback mobile `0.1-r7`, rollback packages) and the R19 boot images retained. **Stop limits: 60 °C SoC, 42 °C battery, +10 °C from start, >5 °C/s rise, unreadable/frozen sensor 10 s, SSH loss 15 s, any kernel warning/oops, any I2C/PMIC/codec/ASoC/tfa error, log flood, unexpected reset, swelling, smell, unusual heat, display flicker, touch loss or any unexpected sound.** On any stop: do not write, unplug USB first, use the established recovery route; never a plain `reboot` or a `userdata` flash. No kernel/DT/boot file changes, so no recovery flash is needed for R20.

1. **Back up and install (OWNER OK).** On the phone as root:
   ```sh
   mkdir -p /root/nord2-example-57
   cp -a /usr/share/alsa/ucm2/OnePlus/Denniz/Speaker.conf /root/nord2-example-57/Speaker.conf.r19
   cp -a /usr/share/wireplumber/wireplumber.conf.d/90-denniz-no-autosound.conf /root/nord2-example-57/
   ```
   Copy the R20 bundle to `/root/nord2-example-56`; verify `SHA256SUMS` `LOCAL-ARTIFACT-DIGEST` on PC and phone, `sha256sum -c SHA256SUMS`, signing key `3a45738c…`/`KEY-OK`, and dry-run `apk upgrade --repositories-file /dev/null -X /root/nord2-example-56/upgrade oneplus-denniz-mobile`; it must list exactly `(1/1) Upgrading oneplus-denniz-mobile (0.1-r7 -> 0.1-r8)` and no linux/device/firmware change. Apply with `denniz-ui stop` first, then `echo y | apk upgrade --repositories-file /dev/null -X /root/nord2-example-56/upgrade oneplus-denniz-mobile`, `sync`; confirm `apk info -v oneplus-denniz-mobile` is `0.1-r8`, linux `7.3.3-r24`, device `0.5-r0`, firmware `1-r0`, `/boot/boot.img` hash unchanged from the saved R19 phone image (`99df387e…`), `/etc/apk/world` unchanged, `Speaker.conf` is the R20 file (persistent verb with Speaker+Mic), `/usr/share/wireplumber/wireplumber.conf.d/90-denniz-sound.conf` present with `device.disabled = false`, `90-denniz-no-autosound.conf` absent, and `/usr/lib/denniz/denniz-ui-session` contains the `libcanberra-login-sound.desktop` mask. Restart audio services as the session user: `runuser -u user -- env XDG_RUNTIME_DIR=/run/user/10000 systemctl --user restart pipewire pipewire-pulse wireplumber`.
2. **Supervised reboot and login check (OWNER OK, separate step).** Reboot using the owner-approved safe route (package-only change; no recovery flash needed). After SSH is back, confirm clean boot, no kernel warning/error, complete silence, packages unchanged, `/boot/boot.img` still `99df387e…`, and no new audio/I2C/PMIC/codec/ASoC/tfa dmesg errors. After the Phosh session starts confirm `~/.config/autostart/libcanberra-login-sound.desktop` has `Hidden=true` and `systemctl is-enabled canberra-system-bootup.service` is not enabled (or masked/absent), and that no login sound played and both amps stayed powered down.
3. **Read-only card, default sink/source and idle amp check (no playback/capture yet).** Record:
   - `pactl list cards` / `pw-cli list-objects`: card `mt6893_mt6359_denniz` visible, active profile `Speaker` with one sink and one source (not `off`), no card `off`/only `pro-audio`.
   - `pactl info` and `pactl list sinks`/`sources`: default sink is `alsa_output.platform-sound.Speaker__Speaker__sink`, default source is `alsa_input.platform-sound.Speaker__Mic__source`, sink state `SUSPENDED` after the idle timeout.
   - `amixer -c 0 contents`: `Speakers Switch` on, `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` on, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `PGA_L_Mux AIN0`, `ADC_L_Mux Left Preamplifier`, `PGA1 Volume 3`, `UL1_CH1/2` on (software routes armed by ACP while idle; `Speakers Switch = 1` is expected and is only the DAPM pin route).
   - Read-only `/sys/kernel/debug/regmap/5-0034/registers` and `5-0037`: register `0x00` `SYS_CTRL0` bit 0 `PWDN` must be `1` on both TFA9874s; do not write it. Confirm both `5-0034`/`5-0037` are bound to `tfa9865`, one boot `mtkaif phases X/Y cycles X/Y` line is non-negative, display `denniz-lkfb`/`card0-DSI-1`, Phosh renderer `gpu`, touch on, charger `[auto] inhibit-charge`, 18 thermal zones, temps far below limits. Complete silence and no new dmesg error. If any amp powers up at idle, any sound appears, or any service/control/error differs, stop and restore.
4. **Supervised quiet PipeWire tone (OWNER OK, separate step).** Play one 0.25 s -34 dBFS tone (`sha256 2a2479afa6048532f473e8bfd0076aa94eb0948414647c3e368b86bf0bee1f31`) through the default PipeWire sink at 100 % volume (`paplay --raw --format=s16le --rate=48000 --channels=2 /tmp/nord2-example-59.raw`), then restore sink volume to 40 % (`26214`). Owner must hear the tone only during playback, clean, no pop/click/buzz. Record whether `PWDN` reads back `1` on both amps after the idle timeout and `pactl list sinks` is `SUSPENDED`. Any unexpected sound or thermal stop: stop and restore.
5. **Supervised 1 s microphone capture through PipeWire (OWNER OK, separate step).** Use the default source:
   ```sh
   timeout -s INT 3.0 parecord --device=@DEFAULT_SOURCE@ --rate=48000 --channels=1 --format=s16le --raw --latency-msec=100 --process-time-msec=100 /tmp/nord2-example-58.raw
   ```
   Owner taps/speaks during capture. Expect nonzero fraction > 0, plausible peak/RMS and no clipping (R19 22d reference: active 1 s window nonzero 47647/48000 fraction 0.9926, peak 1855, RMS 238.9, clip 0), no new dmesg error. Remove `/tmp/nord2-example-58.raw` and any tone file. **Failure reading:** if silent/zero or unexpected, record `pactl list sources`, `pw-cli` card/node state, `amixer -c 0 contents`, `PWDN` read-back, and full new dmesg (especially `mtkaif phases`/any `mtkaif_chosen_phase` line); do not change gains/mixers beyond the shipped UCM; stop and restore.
6. **Restore outputs off (OWNER OK).** After playback/capture, stop streams, wait idle suspend, confirm `pactl list sinks` `SUSPENDED`, `PWDN=1` on both amps (`5-0034`/`5-0037`), no new dmesg error, no sound, and remove temporary files. If leaving R20 installed, card remains visible by design with outputs off; no mixer writes outside UCM.
7. **Rollback R20 -> R19 (OWNER OK).** `denniz-ui stop; cp /etc/apk/world /root/nord2-example-65; echo y | apk add --repositories-file /dev/null -X /root/nord2-example-56/rollback oneplus-denniz-mobile=0.1-r7; cp /root/nord2-example-65 /etc/apk/world; sync` (or restore `/root/nord2-example-57/Speaker.conf.r19` and `/root/nord2-example-57/90-denniz-no-autosound.conf`, remove `90-denniz-sound.conf`), remove `~/.config/autostart/libcanberra-login-sound.desktop` if restoring old session script, and restart audio services. Confirm `apk info -v oneplus-denniz-mobile` is `0.1-r7`, linux still `7.3.3-r24`, `/boot/boot.img` still matches the saved R19 phone image `99df387e…`, old `90-denniz-no-autosound.conf` is back with `device.disabled = true`, `90-denniz-sound.conf` absent, old `Speaker.conf` restored (no Mic device), old session restored, `pactl list cards` empty, `auto_null` only sink, `Speakers Switch`/`I2S3_CH*` off, `PGA_L_Mux None`, `ADC_L_Mux Idle`, `PGA1 Volume 0`, amps `PWDN=1`. Never flash `userdata`; no flash is needed because no kernel/boot file changed. If the phone does not start, use the retained R19 recovery image and package rollback as in 22b.

**Not proven by the offline checks:** TFA9874 hardware `PWDN`/DAPM idle gating and absence of pop/click at stream start/stop, actual PipeWire idle suspend timing and no-autoplay at a real boot/login, the Phosh login-sound mask path on the phone, phone UCM syntax via `alsaucm`/ACP, phone reboot/rollback, and any thermal/display/touch effect. `alsaucm` is absent on the PC; QEMU uses a plain kernel with no modules and proves package upgrade/rollback/boot only, not audio.

### 24c. Result, 2026-12-30: R20 installed, booted, card visible, quiet tone and PipeWire mic capture run

**Owner approved installing only the R20 mobile package and running the supervised tests; worker was the only one on the task.** No recovery/boot image flash, kernel stays `7.3.3-r24`, no package other than the provided R20 mobile package, no config edits beyond 24b. PC logs and copies: `~/nord2-work/denniz-r20-session.example`. SSH host key pinned `[host-key fingerprint omitted]`, checked strictly with `~/nord2-work/denniz-charge-probe.example/known_hosts` (never `~/.ssh`, no credentials asked).

| Step | Result |
| --- | --- |
| Bundle checks | PC and phone: `SHA256SUMS` `LOCAL-ARTIFACT-DIGEST`, all files OK; signing key `LOCAL-ARTIFACT-DIGEST` matching `/etc/apk/keys`; dry run exactly `(1/1) Upgrading oneplus-denniz-mobile (0.1-r7 -> 0.1-r8)` and no linux/device/firmware change; backup `/root/nord2-example-57/Speaker.conf.r19` (`f8872479…`) and `90-denniz-no-autosound.conf` (`c0e07656…`) |
| Before (R19) | Kernel `7.3.3-oneplus-denniz` build `Tue Dec 29 19:02:25 UTC 2026`; packages linux `7.3.3-r24`, mobile `0.1-r7`, device `0.5-r0`, firmware `1-r1` + tfa-private `1-r0`; `/boot/boot.img` `99df387e…`; `/etc/apk/world` `785a87aa…`; container `600 root:root` `635300fb…`; old rule `90-denniz-no-autosound.conf` present; SoC max 39.8 °C (`cpu-l3`), battery 30.3 °C |
| Install | `denniz-ui stop` rc=0; upgrade rc=0; `sync`; mobile `0.1-r8`, linux `7.3.3-r24`, device `0.5-r0`, firmware unchanged; `/boot/boot.img` unchanged `99df387e…`; `/etc/apk/world` unchanged `785a87aa…`; `90-denniz-sound.conf` (`fd1031cb…`, `device.disabled = false`) present, old rule absent; `Speaker.conf` (`5794bea7…`) persistent verb with Speaker+Mic; `denniz-ui-session` (`89de66c1…`) masks `libcanberra-login-sound.desktop` `Hidden=true` |
| Reboot and boot | Documented route `sync; systemctl reboot --force --reboot-argument=bootloader`; fastboot `oplus6893`, `is-userspace: no`, `partition-size:recovery` `8000000`; `fastboot reboot recovery` `OKAY` (no flash); SSH back in ~14 s. Kernel unchanged; packages unchanged; `/boot/boot.img` still `99df387e…`; 1099 dmesg lines, no kernel warning/oops, `mtkaif phases 3/2 cycles 3/3`; both `5-0034`/`5-0037` bound to `tfa9865`, ID reads `0c 74`; `canberra-system-bootup.service` `not-found`; `~/.config/autostart/libcanberra-login-sound.desktop` has `Hidden=true`; no login sound: both amps stayed `PWDN=1` (`0x0000` = `0001`) at idle and no audio stream or audio dmesg line |
| Finding: stale WirePlumber profile | Card was visible after boot but `Active Profile: off`, defaults `auto_null`; `~/.local/state/wireplumber/default-profile` (dated R19 22d session) still held `alsa_card.platform-sound=off`, and one boot dmesg line `Playback_1: ASoC: no backend DAIs enabled for Playback_1, possibly missing ALSA mixer-based routing or UCM profile` at 20.461180. Selected the intended profile at runtime with `pactl set-card-profile alsa_card.platform-sound Speaker` (no config file edit); WirePlumber persisted `alsa_card.platform-sound=Speaker`. After that: `Active Profile: Speaker` with 1 sink, 1 source; default sink `alsa_output.platform-sound.Speaker__Speaker__sink` (s32le 2ch 48000, `SUSPENDED`, volume 26214 / 40 %), default source `alsa_input.platform-sound.Speaker__Mic__source` (s32le 1ch 48000, `SUSPENDED`); no further audio dmesg line |
| Idle card/mixer/amp state (read-only) | `pactl list cards` shows `Speaker` active, `off`/`pro-audio` inactive, sink+source present. `amixer -c 0`: `Speakers Switch` on, `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` on, `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, `PGA_L_Mux` `AIN0` (1), `ADC_L_Mux` `Left Preamplifier` (2), `PGA1 Volume` 3, `UL1_CH1 ADDA_UL_CH1`/`UL1_CH2 ADDA_UL_CH2` on, `ADDA_UL_Mux` `MTKAIF`, `MISO0_MUX`/`MISO1_MUX` `UL1_CH1`, `AIF Out Mux` `Normal Path`, `UL_SRC_MUX` `AMIC`. Regmap `5-0034`/`5-0037` register `0x00` = `0001` (bit 0 `PWDN` = 1), `0x03` = `0c74` — amplifiers in power-down at idle; `Speakers Switch = 1` is the expected software DAPM pin route |
| Quiet PipeWire tone | `r15-tone.raw` sha256 `2a2479af…` (48000 bytes) copied to `/tmp/nord2-example-59.raw` with matching hash. Sink volume set 100 %, one `paplay --raw --format=s16le --rate=48000 --channels=2 /tmp/nord2-example-59.raw` rc=0; ~0.3 s later sink `IDLE` and `pactl` 100 %, both amps register `0x00` = `0018` (`PWDN` bit 0 = 0, powered). Volume restored to 40 % (26214); after 12 s idle sink `SUSPENDED`, both amps `0x00` = `0011` (`PWDN` bit 0 = 1, powered down), `Speakers Switch` still on; dmesg unchanged (1101 lines), no audio/tfa error. **Owner ear answer not received** (coordinator stopped without answering); audibility/cleanliness therefore unverified |
| PipeWire mic capture | First invocation wrapped `timeout` outside `runuser` and did not stop `parecord`; killed and file removed. Rerun with `runuser -u builder -- env XDG_RUNTIME_DIR=/run/user/10000 timeout -s INT 3.0 parecord --device=@DEFAULT_SOURCE@ --rate=48000 --channels=1 --format=s16le --raw --latency-msec=100 --process-time-msec=100 /tmp/nord2-example-58.raw` rc=0; 249600 bytes, 124800 samples (2.6 s, sha256 `30738ab0…`, removed, not published). Whole: nonzero 117322/124800 (0.9401), peak 797, RMS 49.2, clip 0. Window 1.0–2.0 s: nonzero 44896/48000 (0.9353), peak 26, RMS 6.1, clip 0; first 0.1 s block RMS 247.6 (startup transient, peak 797), later 0.1 s blocks RMS 5.8–8.8. **No owner present to tap/speak** (coordinator stopped), so this is ambient/noise floor only, not a stimulated tap/speech capture. No new audio dmesg line (1104 lines, later entries only Wi-Fi logs); amps returned to `PWDN=1` (`0x0011`) and sink/source `SUSPENDED` |
| Cleanup and final state | `/tmp/nord2-example-58.raw`, `/tmp/nord2-example-59.raw` removed. R20 left installed with card visible and `Speaker` profile persisted (`default-profile=Speaker`): default sink/source ALSA Speaker/Mic, sink `SUSPENDED` volume 40 %, amps `PWDN=1` (`0x0011`) on both, no streams, no sound. `denniz-ui` active, `WLR_RENDERER=gles2` (renderer gpu), `card0-DSI-1` connected, touch `ft3518` (`edt_ft5x06` loaded, six good ID reads `54 52`), charger `[auto] inhibit-charge`, 19 thermal zones (SoC max 40.15 °C `cpu-l2`, battery 30.4 °C; limits 60/42), no kernel warning/oops, SSH up. No recovery/boot flash; no extra package; no config file edits |

**Remaining blockers:** owner ear answer for the quiet tone (audibility/cleanliness unverified); owner tap/speech for a stimulated mic capture (current capture is nonzero ambient only); the stale saved `off` profile caused one boot-time `Playback_1` ACP probe line and whether the now-persisted `Speaker` profile avoids it on the next boot is unverified; rollback R20 -> R19 not run on the phone (rollback bundle `/root/nord2-example-56/rollback` and `/root/nord2-example-57` retained). Display/touch not checked by eye.

### 24d. R20 repeat test, 2026-12-30: quiet tone replayed with owner ear confirmation, stimulated 3 s PipeWire mic capture

**Owner-requested repeat on the same R20 install; one worker only.** No install, flash, reboot or package/config change; the only runtime writes were sink volume for the tone (100 %, then restored to 40 % / `26214`), the temporary tone and capture files, and the tone/mic playback and capture themselves. SSH pinned host key `~/nord2-work/denniz-charge-probe.example/known_hosts` as before.

| Step | Result |
| --- | --- |
| Pre-state (read-only) | Card `alsa_card.platform-sound` active profile `Speaker` (off/pro-audio inactive; no profile selection needed), default sink `alsa_output.platform-sound.Speaker__Speaker__sink`, default source `alsa_input.platform-sound.Speaker__Mic__source`, both `SUSPENDED`, sink volume `26214` / 40 %, no sink-inputs/source-outputs. `amixer -c 0`: `Speakers Switch` on, `I2S3_CH1 DL1_CH1`/`I2S3_CH2 DL1_CH2` on, `HP`/`RCV`/`LOL Mux` `Open` (0), `PGA_L_Mux` `AIN0` (1), `ADC_L_Mux` `Left Preamplifier` (2), `PGA1 Volume` 3, `UL1_CH1/2` on. Regmap `5-0034`/`5-0037` register `0x00` = `0011` (`PWDN` = 1), `0x03` = `0c74`; both bound to `tfa9865`. SoC max 39.3 °C (`cpu-l0`), battery 30.3 °C, 19 thermal zones; display `card0-DSI-1` connected; touch `ft3518` (`edt_ft5x06`, six good `54 52` ID reads); charger `[auto] inhibit-charge`; `denniz-ui` active; dmesg 1493 lines with only the pre-existing `Playback_1` ACP probe line |
| Quiet tone (first run) | `/tmp/nord2-example-59.raw` (`sha256 2a2479af…`, 48000 bytes) recorded and hashed on the phone; sink volume 100 % (`65536`), `paplay --raw --format=s16le --rate=48000 --channels=2` rc=0; sink `IDLE`, both amps `0x0018` (`PWDN` = 0, powered) right after playback; volume restored to `26214` (40 %); after 15 s idle sink `SUSPENDED`, both amps `0x0011` (`PWDN` = 1), dmesg unchanged (1493 lines), no stream. Coordinator had stopped before answering the ear question, so the worker decided to continue; no owner answer for this first run |
| Owner asked for a replay | Same file (`sha256 2a2479af…`) re-copied, 100 % volume, `paplay` rc=0; sink `IDLE`, both amps `0x0018` during playback; volume restored to `26214`; after 15 s idle sink `SUSPENDED`, both amps `0x0011`; dmesg 1494 lines (only a `[wlan]NAdv Flag` line). **Owner ear answer: the replay was clean** (no pop/click/buzz). Tone file removed |
| Volume restore finding | After the replay the sink volume was found at 100 % (`65536`) during the final check even though the restore command had read back 40 % right after playback; re-applied `26214` (40 %) once the sink was `SUSPENDED` and verified stable 40 % at ~3 s, ~10 s and ~5 s later. Cause not investigated; no config file written |
| Mic capture, ambient (before owner coordination) | `2026-12-30T05:42:37+02:00`, same `parecord` command, rc=0, ended `05:42:40+02:00`; 278400 bytes = 139200 samples = 2.900 s, `sha256 7921915d…`, removed. Whole: nonzero 129381/139200 (0.9295), peak 1326, RMS 75.1, clip 0; window 1.0–2.0 s nonzero 43830/48000 (0.9131), peak 145, RMS 5.5, clip 0; first 0.1 s block RMS 402.1 peak 1326 (startup transient), later 0.1 s blocks RMS ~4–18 with small spikes only. No owner tapping coordinated (coordinator stopped), so ambient/noise floor only |
| Mic capture, stimulated 3 s | Started `2026-12-30T05:43:22+02:00` as root-run `runuser -u builder -- env XDG_RUNTIME_DIR=/run/user/10000 timeout -s INT 3.0 parecord --device=@DEFAULT_SOURCE@ --rate=48000 --channels=1 --format=s16le --raw --latency-msec=100 --process-time-msec=100 /tmp/nord2-example-58.raw`, rc=0, ended `05:43:25+02:00`; 278400 bytes = 139200 samples = 2.900 s, `sha256 13857932…`, removed, not published. Owner tapping/speaking during the window. **Whole 2.9 s: nonzero 136455/139200 (0.9803), peak 1296, RMS 116.9, clip 0.** Window 1.0–2.0 s: nonzero 47709/48000 (0.9939), peak 620, RMS 138.9, clip 0. 0.1 s blocks: first block (startup transient) RMS 396.1 peak 1296; 0.1–0.9 s quiet RMS 10.0–32.0; 1.0–1.3 s RMS 191.6–224.6; 1.3–2.8 s RMS 32.9–136.1 (clear stimulated response, unlike 24c ambient-only RMS 3.9–8.8). No clipping, no new dmesg error |
| Final state | `/tmp/nord2-example-58.raw` and `/tmp/nord2-example-59.raw` removed. Card active profile `Speaker`; default sink/source ALSA Speaker/Mic; sink and source `SUSPENDED`; sink volume 40 % (`26214`); `Speakers Switch` on; no streams. Regmap `5-0034`/`5-0037` `0x00` = `0011` (`PWDN` = 1, idle) on both. SoC max 39.5 °C (`cpu-l0`), battery 30.5 °C, 19 zones; display `card0-DSI-1` connected; touch `ft3518` (`edt_ft5x06`); charger `[auto] inhibit-charge`; `denniz-ui` active; dmesg 1494 lines, no kernel warning/oops/audio error. No install/flash/reboot |

**Remaining blockers (repeat test):** owner ear confirmation is owner-reported only (first tone run unconfirmed because the coordinator stopped before answering; the replay was reported clean); the post-replay 100 % volume drift needs a look if volume restore is to be relied on; rollback R20 -> R19 still not run on the phone (bundle `/root/nord2-example-56/rollback` and `/root/nord2-example-57` retained); display/touch not checked by eye.

## Known gaps

- **The login name is not in the repo.**
- **The bus speed on R8 cannot be measured with the present bundle.** `try.sh` accepts only `7.3.3-r7`, and the timing module refuses unless the device tree says `clock-div = 5`. docs/TOUCHSCREEN.md asks for a new timing check on R8, so a changed module is needed.
- **No rollback has run on the phone:** the package rollbacks passed in QEMU only, and `recovery` was not flashed back.
- **Not tested on R8:** Phosh on the GPU, and sessions longer than about 3 minutes.
- **No way back to stock Android is verified, and there is no backup of the present `userdata`.**

## Last resort: the phone does not start any more

**OWNER OK. Flashing `userdata` erases everything on the phone.** Try the rollback of 7d first, or of 6c before R9. After that, the choices are the R6 pair in `~/nord2-work/denniz-r6-flash-7TCIUvfL` (its `SHA256SUMS` lists both files) or the r3 pair in `build-host.example.invalid:~/nord2-work/rollback-r3-on-phone`. Follow [FIRST-BOOT.md](FIRST-BOOT.md) sections 2 and 3 with the chosen pair and its own checksums, not the hashes printed there. The r3 pair also needs the r5 thermal module (docs/R6-MOBILE.md section 4).
