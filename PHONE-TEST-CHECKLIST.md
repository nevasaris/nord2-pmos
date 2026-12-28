# Phone test checklist: next session with the owner at the phone

Written 2026-12-28 from [R6-MOBILE.md](R6-MOBILE.md), [R7-MOBILE.md](R7-MOBILE.md), [TOUCHSCREEN.md](TOUCHSCREEN.md) sections 9 and 10, and the scripts in `tools/`. Nothing on the phone was read or changed to write it.

> **A failed install can lose phone data.** The owner decided that no `userdata` backup is needed, so none will be made. If an upgrade or flash leaves the phone unbootable, the full repair is to flash `userdata`, which erases everything on it. **Return to stock Android is not verified.** The saved TWRP image restores `recovery` only, not data and not Android.

**R7 is already on the phone according to R7-MOBILE.md.** Step 2 is therefore only for a phone that still reports R6. Step 1 decides.

| Mark | Meaning |
| --- | --- |
| **OWNER OK** | Ask the owner right before this step. One yes covers one step, not the next one |
| `[used]` | Notes say this was done on this phone |
| `[QEMU]` | Worked in QEMU only |
| `[unverified]` | Never run, or put together for this checklist |

## Stop limits for the whole session

- **Stop** at 60 °C on any SoC zone, 42 °C battery, a changed picture, a lost SSH session, a log flood, a smell or swelling. For heat, smell or swelling, unplug USB first: power off does not cut power on this phone.
- **Stop** at any line that starts with `STOP:` or `FAIL`. Keep the output. Do not try again in the same start.
- **Never** run a plain `reboot`, unload the touch driver, or flash anything except `recovery` in step 6.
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
| Packages | `linux-oneplus-denniz-7.3.3-r7` and `oneplus-denniz-mobile-0.1-r1`: skip to step 3. With `7.3.3-r6` and `0.1-r0`: do step 2 |
| `denniz-ui status` | Shell inactive and disabled, 17 zones, about 30 to 37 °C, `LVTS: 7 controllers armed` |
| `lsmod` | Prints nothing. If the driver is listed, do step 3 first |
| `touch-enabled` | No such file. If it exists, run `sudo denniz-touch disable`, then step 3 |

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

- **Expected:** exactly one device, `product: oplus6893`, `is-userspace: no`. SSH returns. Wait a minute, then repeat step 1: `lsmod | grep edt` prints nothing and 7 controllers are armed.
- **Stop when:** no device or more than one device is listed, or the phone does not come back.
- **Rollback:** if it hangs, the watchdog should restart it; otherwise hold the power button and choose **Recovery** in the boot menu. If R7 does not start after step 2, flashing `recovery` does not undo the package change.

## 4. Touch probe and bus speed, start A: divider unchanged

**OWNER OK: this powers the touch chip.** `[unverified]`: this bundle has never run on the phone. It fits kernel package `7.3.3-r7` only and installs nothing.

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

**OWNER OK.** `[unverified]`. Do step 3 first, then copy the bundle again: `/tmp` and `/run` are empty after a restart. Use the same commands as step 4 with **one change**:

```sh
sh clock.sh apply           # instead of: sh clock.sh time
```

- **Expected:** `CLOCK_DIV is now 0004`, then `PASS: recording`. In `show`, the transfers say `div 0004` and take longer than in start A.
- **Stop when:** `CLOCK_DIV does not keep the value`, or any other `STOP`. Do not probe then.
- **Rollback:** step 3.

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

Only in a start whose probe ended with `PASS`. `[unverified]` with this bundle.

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

## 6. R8: PENDING

**Do not run this step yet.** On 2026-12-28 at 11:38 the R8 build was still running on build-host.example.invalid (`~/nord2-work/denniz-pipeline-r8`), with no artifact. R8 sets `clock-div = <1>` for the touch bus. That change is in the device tree inside the kernel, so **R8 needs a flash of `recovery`** as well as the package upgrade.

All of these must be true first:

- [ ] Start B showed a slow enough bus **and** a good chip ID.
- [ ] The build is finished, `make verify BUILD=<id>` passes, and its ID and hashes are written down here.
- [ ] `make test` passes. It fails now: `test_only_intended_differences` in `tests/test_touch.py` does not know the new `clock-div`.
- [ ] A package directory for R7 to R8 exists with checksums, and its upgrade and rollback ran once in QEMU (AGENTS.md).
- [ ] The owner agreed to flash `recovery`.

Planned order. **Everything here is `[unverified]`**; `<...>` is not known yet.

### 6a. Install the packages

**OWNER OK.** Copy the directory to `/root/nord2-example-23` as in step 2, check its hashes, then as root:

```sh
U="apk upgrade --repositories-file /dev/null -X /root/nord2-example-23/upgrade linux-oneplus-denniz oneplus-denniz-mobile"
$U -s | tail -5
$U
sync
install -m 644 /boot/boot.img /tmp/nord2-example-24.img
```

- **Expected:** exactly two packages, `7.3.3-r8` and `0.1-r2`.
- **Stop when:** any other package count, or an apk error.
- **Rollback:** `/root/nord2-example-22` must still be on the phone.
  ```sh
  cp /etc/apk/world /root/nord2-example-36
  apk add --repositories-file /dev/null -X /root/nord2-example-22/upgrade linux-oneplus-denniz=7.3.3-r7 oneplus-denniz-mobile=0.1-r1
  cp /root/nord2-example-36 /etc/apk/world
  ```

### 6b. Check the boot image on the PC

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

**OWNER OK, separately.** Enter fastboot with the first four commands of step 3, then:

```sh
fastboot getvar partition-size:recovery     # 8000000, with or without 0x
fastboot flash recovery r8-boot.img
fastboot reboot recovery
```

- **Expected:** `OKAY` for sending and writing. After the start, step 1 shows `7.3.3-r8` and `0.1-r2`, and no touch driver is loaded.
- **Stop when:** an error, a second device, or another product or size. Do not flash another partition.
- **Rollback:** this puts back what `recovery` holds now, the R6 kernel, which also runs the R7 modules. Then undo the packages as in 6a.
  ```sh
  fastboot flash recovery ~/nord2-work/denniz-r6-flash-7TCIUvfL/boot.img
  fastboot reboot recovery
  ```

### 6d. Touch on R8

**OWNER OK.** R8 has the ID check built in, so the installed tool is used:

```sh
sudo denniz-touch check
sudo denniz-touch probe     # answer "yes"
sudo denniz-touch test
```

- **Expected:** `PASS`, then the same touch results as in step 5.
- **Stop when:** as in step 5.
- **Rollback:** `sudo denniz-touch disable`, then step 3.
- **Autostart comes last,** with its own **OWNER OK**: one `probe` and two `sudo denniz-touch load` in three different starts, then `sudo denniz-touch enable`.

## Known gaps

- **The phone's present state is taken from notes**, not read. Step 1 settles it.
- **The login name is not in the repo.**
- **The bus speed on R8 cannot be measured with the present bundle.** `try.sh` accepts only `7.3.3-r7`, and the timing module refuses unless the device tree says `clock-div = 5`. TOUCHSCREEN.md asks for a new timing check on R8, so a changed module is needed.
- **R8 has no hashes, package directory, QEMU run or tested rollback yet.**
- **Whether the phone's `/boot/boot.img` keeps its partition UUIDs after an upgrade** has not been checked. 6b tests it before any flash.
- **The package rollback to R6 ran only in QEMU.** The rollback from R8 has not run anywhere.
- **No way back to stock Android is verified, and there is no backup of the present `userdata`.**

## Last resort: the phone does not start any more

**OWNER OK. Flashing `userdata` erases everything on the phone.** Try the rollback of 6c first. After that, the choices are the R6 pair in `~/nord2-work/denniz-r6-flash-7TCIUvfL` (its `SHA256SUMS` lists both files) or the r3 pair in `build-host.example.invalid:~/nord2-work/rollback-r3-on-phone`. Follow [FIRST-BOOT.md](FIRST-BOOT.md) sections 2 and 3 with the chosen pair and its own checksums, not the hashes printed there. The r3 pair also needs the r5 thermal module (R6-MOBILE.md section 4).
