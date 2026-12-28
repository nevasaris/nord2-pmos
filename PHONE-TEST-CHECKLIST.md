# Phone test checklist: sessions with the owner at the phone

> **Done on 2026-12-28: steps 1 and 3 to 6.** R8 ran with touch autostart on. Results and open points: [R8-MOBILE.md](R8-MOBILE.md). Steps 2, 4 and 5 are for older versions; **do not run them on R8.** **The phone now runs R9: step 7.**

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

**Cause confirmed for this start.** Not tested: more starts, a recorded drag, corners, two fingers, the lower part. Details and limits: TOUCHSCREEN.md section 10, "Supervised R7 result".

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
python3 ./verify-recovery-image.py r8-boot.img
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
python3 ./verify-recovery-image.py r9-boot.img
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

## Known gaps

- **The login name is not in the repo.**
- **The bus speed on R8 cannot be measured with the present bundle.** `try.sh` accepts only `7.3.3-r7`, and the timing module refuses unless the device tree says `clock-div = 5`. TOUCHSCREEN.md asks for a new timing check on R8, so a changed module is needed.
- **No rollback has run on the phone:** the package rollbacks passed in QEMU only, and `recovery` was not flashed back.
- **Not tested on R8:** Phosh on the GPU, and sessions longer than about 3 minutes.
- **No way back to stock Android is verified, and there is no backup of the present `userdata`.**

## Last resort: the phone does not start any more

**OWNER OK. Flashing `userdata` erases everything on the phone.** Try the rollback of 7d first, or of 6c before R9. After that, the choices are the R6 pair in `~/nord2-work/denniz-r6-flash-7TCIUvfL` (its `SHA256SUMS` lists both files) or the r3 pair in `build-host.example.invalid:~/nord2-work/rollback-r3-on-phone`. Follow [FIRST-BOOT.md](FIRST-BOOT.md) sections 2 and 3 with the chosen pair and its own checksums, not the hashes printed there. The r3 pair also needs the r5 thermal module (R6-MOBILE.md section 4).
