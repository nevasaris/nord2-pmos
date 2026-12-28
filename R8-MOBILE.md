# R8: R7 with the touch bus fixed, for the OnePlus Nord 2 5G (DN2103)

**Status: installed and flashed on the phone on 2026-12-28. Touch works and loads at every boot.** The chip ID was right in all four starts. Phosh with software drawing was used by touch for about 3 minutes. The shell does not start at boot. **Do not leave the phone unattended:** nothing can cool this SoC, and Linux does not control charging.

**The phone's renderer setting is back to `gpu`.** `denniz-ui start` would therefore draw with the GPU, which has not been tried on R8. For the tested way, run `sudo denniz-ui renderer software` first.

[R7-MOBILE.md](R7-MOBILE.md) and [R6-MOBILE.md](R6-MOBILE.md) still describe everything not mentioned here, including how to restart this phone. **Do not use a plain `reboot`.**

| On the phone | |
| --- | --- |
| Packages | `linux-oneplus-denniz-7.3.3-r8`, `oneplus-denniz-mobile-0.1-r2` |
| `recovery` | The phone's own `/boot/boot.img` after the upgrade: `LOCAL-ARTIFACT-DIGEST` |
| Kernel | `#1 SMP PREEMPT Mon Dec 28 09:53:58 UTC 2026` |
| Touch autostart | On |
| Shell | Stopped, disabled at boot. Its unit is in state `failed` after the last stop, see below |
| Rollback packages | `/root/nord2-example-23/rollback`. **`/root/nord2-example-22` was absent** |

Build ID, image pair and package hashes: [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 6.

## What changed

| Part | Change |
| --- | --- |
| Device tree in the kernel | `clock-div = <1>` for the touch bus, so the driver aims at about 400 kHz. Needs a flash of `recovery` |
| Touch driver | Accepts the chip only after `54 52` three times in a row, and again before use |
| `denniz-touch`, `denniz-ui` | Tell apart a working, a refused and an unchecked driver. `enable` needs good starts in three boots |

Why: [TOUCHSCREEN.md](TOUCHSCREEN.md) sections 9 and 10.

## What R8 showed on the phone (2026-12-28)

Raw excerpts: `tests/touch/trial-r8.txt`. The full logs are not in the repo, because they contain private data.

### Install and flash

- The upgrade changed exactly the two packages. The rebuilt boot image passed `verify-recovery-image.py` and has the same partition UUIDs as the R6 image that was in `recovery`.
- Only `recovery` was flashed; sending and writing ended with `OKAY`.
- **The R8 kernel is running:** its build time in the boot log matches the kernel inside the flashed image. The device tree in that image has `clock-div = <1>` for the touch bus, and the live one was read as `00 00 00 01`.

### Chip ID, by start

| Start | Touch started by | `54 52` | Source |
| --- | --- | --- | --- |
| 1, after the flash | `denniz-touch probe` | 6 of 6 | Raw log |
| 2 | `denniz-touch load` | 6 of 6 | Session report. The raw log shows only that the driver was accepted |
| 3 | `denniz-touch load` | 6 of 6 | As start 2 |
| 4 | Autostart | 6 of 6 | Raw log |

The session reports call starts 2 and 3 "start 1" and "start 2". No interrupts came in 3 s without touch, in every start (raw log for start 1, reports for the others). **Autostart was verified with one restart.**

### Touch, recorded with `evtest`

| Start | Contacts | Single taps | Two fingers at once | Drag, first to last position | X | Y |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 9 | 3 top left, 3 top right | (643, 1565) and (418, 1646) | (496, 249) to (389, 1649) | 105–960 | 113–1649 |
| 2 | 6 | 2 top right, 1 top left | (380, 1156) and (773, 959) | (595, 28) to (630, 1657) | 127–1023 | 28–1657 |
| 3 | 7 | One in each corner; lower ones at (88, 1585) and (1005, 1566) | (726, 1049) and (351, 1312) | (808, 28) to (545, 1676) | 67–1005 | 28–1676 |

- Every contact ended, all positions are inside 1080×1680, and two fingers had separate slots and IDs.
- **No taps were missed in start 3.** The owner confirmed one tap on each lower side, which is what the log has.
- "Lower corners" means the corners of the usable area, not of the glass. The driver ignores everything below row 1679.

### Phosh, software drawing

- **About 3 minutes** in start 4; the guard ran for 2 min 59 s.
- **The owner confirmed by touch:** unlock, app list, opening an app, on-screen keyboard, scrolling and going home.
- Highest sampled values: SoC 43.956 °C, battery 29.1 °C. Limits are 60 °C and 42 °C.
- No `malformed` lines in the kernel log or journal. Phosh's compositor reported three times that touch events were handled 22–25 ms late.
- **The stop needed SIGKILL again.** The compositor `phoc` ignored the stop request for 3 s, so systemd killed it, and `denniz-ui.service` ended as `failed` with result `timeout`. SSH and touch kept working. The next `denniz-ui start` is written to clear that state; this was not tried in this session.

### Where the reports and raw logs disagree

The raw logs were used here.

| Report says | Raw log or owner |
| --- | --- |
| Drag in start 2 ended at X 648, in start 3 at X 546 | Last positions are X 630 and X 545 |
| Two of six expected taps "did not appear" in start 3 | The owner made one tap on each lower side; nothing was missed |
| Lists `phosh-before.log` | That file does not exist. The state before the session is only in the report |

These come from the reports alone, with no raw log: chip ID and idle interrupts in starts 2 and 3, no `malformed` kernel lines in starts 1 to 3, idle interrupts in start 4, the live `clock-div` reading, the renderer being set back to `gpu`, `/root/nord2-example-22` being absent, and SSH returning 29 s after the flash.

## Still open, most important first

1. **No CPU or GPU throttling.** Only the guard stops the shell at the limits.
2. **No charging control** from Linux.
3. **The rollback has not been run on the phone,** only in QEMU.
4. **Long sessions.** 3 minutes is the longest on R8.
5. **Phosh on the GPU with R8,** and on any version beyond 60 s.
6. **Shell stop needs SIGKILL** and leaves the unit `failed`, with both renderers.
7. **The bus speed on R8 was not measured.** Right IDs and clean touch fit a correct speed but do not prove it. The present timing tool accepts only R7.

Also not tested: more than two fingers, a finger that stays in the lower part, and which rows near the damage still sense touch.

## Back to R7 (not run on the phone)

**Needs approval; someone with the phone.** Turn touch autostart off first: the older kernel has the bus fault.

1. On the phone, as root:
   ```sh
   denniz-touch disable; denniz-ui stop
   cp /etc/apk/world /root/nord2-example-36
   apk add --repositories-file /dev/null -X /root/nord2-example-23/rollback linux-oneplus-denniz=7.3.3-r7 oneplus-denniz-mobile=0.1-r1
   cp /root/nord2-example-36 /etc/apk/world    # drop the version pins
   sync
   ```
2. Enter fastboot and check the device as in PHONE-TEST-CHECKLIST.md step 3. Then put back what `recovery` held before, the R6 kernel, which also runs the R7 modules:
   ```sh
   fastboot flash recovery ~/nord2-work/denniz-r6-flash-7TCIUvfL/boot.img
   fastboot reboot recovery
   ```

If R8 does not start at all, do step 2 first, then step 1 over SSH. Leave touch off on R7.
