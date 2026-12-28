# R8: R7 with the touch bus fixed, for the OnePlus Nord 2 5G (DN2103)

**Replaced on the phone by R9 on 2026-12-28:** [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 7. The rest describes R8.

**Status: installed and flashed on the phone on 2026-12-28. Touch works and loads at every boot.** The chip ID was right in all four starts. Phosh was used by touch for about 3 minutes with software drawing and 5 minutes on the GPU. **The picture is wrong in both:** the status bar flickers and is partly missing. The GPU adds flicker elsewhere, white lines and distortion. The shell does not start at boot. **Do not leave the phone unattended:** nothing can cool this SoC, and Linux does not control charging.

**Warning: the renderer setting is `gpu`, so a plain `denniz-ui start` now uses the renderer with the most picture faults.** The off-screen GPU test has passed, so nothing stops it. Run `sudo denniz-ui renderer software` first. That keeps the status bar fault but not the others.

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

Raw excerpts: `data/records/trial-r8.txt`. The full logs are not in the repo, because they contain private data.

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
- **Correction:** the owner first said everything worked. Later the same day they said the status bar had been wrong here too: it flickered and parts were not shown properly. So only the touch steps passed, not the picture.
- Highest sampled values: SoC 43.956 °C, battery 29.1 °C. Limits are 60 °C and 42 °C.
- No `malformed` lines in the kernel log or journal. Phosh's compositor reported three times that touch events were handled 22–25 ms late.
- **The stop needed SIGKILL again.** The compositor `phoc` ignored the stop request for 3 s, so systemd killed it, and `denniz-ui.service` ended as `failed` with result `timeout`. SSH and touch kept working. The next `denniz-ui start` is written to clear that state; this was not tried in this session.

### Phosh, drawn by the GPU

Same start as the software session, 13:47:51 to 13:52:56.

| | |
| --- | --- |
| GPU test before it | Passed once: `Mali-G77 MC9 (Panfrost)`, OpenGL ES 3.1, Mesa 26.3.3, 200 frames correct. It draws 256×256 off screen and never uses the display path |
| Renderer | `renderer gpu on /dev/dri/card0`; the compositor ran with `WLR_RENDERER=gles2` |
| Length | 5 min 5 s, ended by a timer set beforehand |
| Highest sampled values | SoC 45.531 °C, battery 29.0 °C |
| **Owner** | Touch fine, no freeze, faster than software. **Flicker, some white lines, distortion in some places; status bar flickers and is partly missing** |
| Kernel log | No Panfrost, IOMMU or display error, no `malformed` line |
| Compositor log | Once in each session: `Stacked surface phosh top-panel background and target phosh top-panel surface not in same layer`, and a 3 s configure timeout at the start |
| Not logged | Buffer format, modifier, stride, damage, frames pushed or skipped |
| Stop | SIGKILL again, unit `failed`. SSH and touch kept working. `denniz-ui start` had cleared the earlier `failed` state by itself |

No screenshot or photo exists. The shell had already stopped when the owner reported the faults.

### Where the reports and raw logs disagree

The raw logs were used here.

| Report says | Raw log or owner |
| --- | --- |
| Drag in start 2 ended at X 648, in start 3 at X 546 | Last positions are X 630 and X 545 |
| Two of six expected taps "did not appear" in start 3 | The owner made one tap on each lower side; nothing was missed |
| GPU report puts `gpu-test.log` in its own directory | It is in the directory of the software session |
| Software report: "everything worked" | Corrected by the owner: the status bar was wrong |
| Lists `phosh-before.log` | That file does not exist. The state before the session is only in the report |

These come from the reports alone, with no raw log: chip ID and idle interrupts in starts 2 and 3, no `malformed` kernel lines in starts 1 to 3, idle interrupts in start 4, the live `clock-div` reading, the renderer being set back to `gpu`, `/root/nord2-example-22` being absent, and SSH returning 29 s after the flash.

## Still open, most important first

1. **No CPU or GPU throttling.** Only the guard stops the shell at the limits.
2. **No charging control** from Linux.
3. **The rollback has not been run on the phone,** only in QEMU.
4. **Picture faults.** Gone on R9 with both renderers, says the owner: [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 7.
5. **Long sessions.** 5 minutes is the longest on R8.
6. **Shell stop needs SIGKILL** and leaves the unit `failed`, with both renderers.
7. **The bus speed on R8 was not measured.** Right IDs and clean touch fit a correct speed but do not prove it. The present timing tool accepts only R7.

Also not tested: more than two fingers, a finger that stays in the lower part, and which rows near the damage still sense touch.

## Status bar flicker: cause found (2026-12-28)

**The right half of the screen ran out of data at the start of a frame.** The bootloader sends the picture through two halves, 540 columns each. It sets the line buffer levels of the left half (RDMA0) only; the right half (RDMA1) kept its reset values.

| | Left | Right, as the bootloader leaves it |
| --- | --- | --- |
| Entries filled before sending starts | 446 | 32 |
| Entries used of 2240 | 2240 | 192 |
| "Ran empty" flag | Clear | Set |

That is why only the first rows moved, only in the right half (battery and the end of the clock), and why it went on while `phoc` was paused. The vendor driver gives both halves the same levels (OP-R `mtk_disp_rdma.c`, `mtk_rdma_set_ultra_l()`).

Trial with the owner's OK: the 11 level registers were copied from left to right through `/dev/mem`, nothing else.

| | Frames | Right half ran empty |
| --- | --- | --- |
| Before, text console at 30 Hz | 374 | **85** |
| After, text console at 30 Hz | 355 | 0 |
| After, Phosh with software drawing | 1238 in three counts | 0 |

**The owner says it no longer flashes.** The values are lost at a restart. `denniz-display-fifo.patch` (kernel package r9) sets them at boot. **Installed and flashed the same day; the kernel set the values at boot** ([PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 7). The driver is built into the kernel, so it needs the package and a flash of `recovery`.

- **White lines and distortion with the GPU:** possibly the same cause, since GPU drawing competes for memory and a small buffer empties sooner. On R9 the owner sees none, and no frame of 6754 ran empty. There is no count with the GPU from before the change, so the cause is likely, not proven.
- **Pushes also ignore the panel's refresh signal** (measured: random phase, panel period 16.8 ms). That can still tear moving pictures. It is not what caused the flicker.

Tool, raw values and counts: `~/nord2-work/denniz-picture-session/trial` on the PC.

## Status bar and the round corners (2026-12-28)

**The Wi-Fi and battery icons are moved clear of the corners and the camera hole.** The owner looked at a trial and approved it.

- **Description:** `oneplus-denniz-panel.json`, corner radius 115 px, hole X 0-158 and rows 0-115, from the Android device tree. The digits hidden in the console test agree with it. gmobile 0.7.5 finds it by the name `oneplus,denniz` through `G_RESOURCE_OVERLAYS`.
- **Why the file alone does nothing:** Phosh 0.59 moves icons on an internal display only, and `simpledrm` called itself "Unknown". `denniz-display-connector.patch` (kernel r9) calls it DSI, which the panel is. The output is then named `DSI-1`; `denniz-ui-session` reads the name from the kernel, so it works with both.
- **Result in the trial screenshot:** first icon at X 166, last at X 1025.
- The trial used a preloaded library instead of the kernel change. **Kernel r9 and `oneplus-denniz-mobile` r3 are installed, and the output is named `DSI-1`.** The owner found the icons whole. Details: [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 7.

## Picture faults: diagnosis from source and logs

**Written before the cause above was found.**


**No cause is proven.** Read offline on 2026-12-28: this repo's patches, the kernel tree they apply to, and the release sources of Phosh and phoc 0.59.0, wlroots 0.20.2, gmobile 0.7.5 and Mesa 26.3.3. The Phosh, phoc, wlroots and gmobile versions are those of Alpine 3.25; [ASSUMPTION] the phone has the same.

### How a picture reaches the panel

1. **Compositor.** Software: pixman draws into a plain buffer of `simpledrm`. GPU: Panfrost draws into the same kind of buffer, linear only. In both, only changed areas are redrawn.
2. **Copy.** `simpledrm` waits for the GPU, synchronises CPU caches (`denniz-usable-area.patch:68–84`), then copies the changed areas into the **one** framebuffer at `0x78810000`, at once (`drm_sysfb_modeset.c:363`).
3. **Push.** The panel keeps its own picture and changes only when a frame is sent. `denniz-lkfb` triggers that from its own timer (`denniz.patch:8054–8069`). The display hardware, still set up by the bootloader, then reads the framebuffer for about 10 ms (`denniz.patch:8012`).

**Copy and push do not know about each other.** The "vblank" programs wait for is a 30 Hz software timer (`denniz-usable-area.patch:106`, `:136`), not the panel. The push timer asks for 33 ms, which at this kernel's 250 Hz tick becomes at least 36 ms: 28 pushes per second at most. So a copy can land in the middle of a read, and the overlap drifts. This is certain from the code. Whether it is what the owner saw is not.

### (a) Status bar, both renderers

| Possible cause | For | Against | Confidence |
| --- | --- | --- | --- |
| **Parts missing: camera hole and round corners** | The bar is 64 rows high. The [LineageOS-based device tree](https://github.com/oneplus-denniz/android_device_oneplus_denniz) (`005d68d`) gives a cutout of X 0–158, rows 0–115, and a corner radius of 115 px. That covers the network icons on the left and clips the battery on the right. gmobile has no file for `oneplus,denniz`, so Phosh does not move them | Values are from Android, not measured here. **Does not explain flicker** | **Likely** |
| Flicker: display push, bootloader state or the panel | Shared by both renderers. The bar is what is read first after each trigger. The panel is damaged | No flicker is noted for the text console, but it ran at 2 Hz and nobody looked for it | Possible |
| Flicker: copy during a read | Shared by both renderers | Only shows where the picture changes. A bar that stays the same cannot tear | Possible |
| Compositor puts the panel background over the bar | The "not in same layer" message names exactly this surface, in both sessions | Logged once per session. phoc sorts again after the second surface moves. The bar was right in QEMU with software drawing | Unlikely |
| Something else writes to the top rows | A debug feature, `fb_mirror`, once overwrote this framebuffer every 2 s | Off by default (`denniz.patch:7942`). It would hit the whole screen | Unlikely |

### (b) Flicker, white lines, distortion, GPU only

| Possible cause | For | Against | Confidence |
| --- | --- | --- | --- |
| **Copy during a read (tearing)** | Certain to be possible, see above. The GPU draws more frames, so more collisions | Software drawing has it too. Mixes old and new picture only, so it does not explain white lines that are in neither | **Likely for flicker and distortion in motion**; weak for white lines |
| GPU draws wrongly: compressed (AFBC) or tiled program windows, or skipped unchanged tiles (CRC) | Mesa's G77 support is our own patch. The GPU test covers none of these | No GPU fault logged | Possible |
| Display starved of memory while the GPU works | No Linux driver reserves bandwidth for the display | Nothing measured; no underrun counter is read | Possible |
| Stale CPU cache lines | The G77 is not cache coherent. Would give dashes 16 pixels wide, one row high | R6 patch cleans and drops the whole buffer after the GPU is done; the order looks right | Unlikely |
| Partial redraw or buffer age | Both renderers redraw only changes | Same code for software drawing, where it was not reported | Unlikely |
| Wrong stride, or compressed buffer sent to the display | Software uses 4320 bytes per row, the GPU should use 4352 | `simpledrm` uses the buffer's own stride and accepts linear only. An error would slant the whole picture | Very unlikely |
| Scale 2 and rounding | | Whole number, no resampling. Same in software | Very unlikely |

### What a fix would probably involve

- **Missing parts:** a gmobile panel file for `oneplus,denniz` with cutout and corner radius. No kernel change.
- **Tearing:** one driver for copy and push: wait until the display is idle, copy, then trigger once and report the frame as shown when it is done. Kernel change, so a flash.
- **GPU drawing:** turn off the Mesa feature that run D points to, then fix it.
- **Display starvation or panel:** needs display register readings first.

## Supervised picture test (not run)

**Owner OK needed. Under 10 minutes, no flash, no package change, no reboot.** All commands are `[unverified]` on this phone except `denniz-ui` and reading temperatures. Names and paths come from the sources above.

**Stop** at 60 °C SoC, 42 °C battery, a lost SSH session, a frozen phone, smell or swelling: `sudo denniz-ui stop`, and unplug USB for heat, smell or swelling. The guard stays on in every run. Stop at 10 minutes even if runs are missing.

Use an empty home screen, so that no private content is in the pictures. The owner films or photographs the top third, and says what they see with their own eyes: **a camera adds dark bands of its own.**

### Setup

```sh
sudo denniz-ui status          # shell not active, below 38 C, 7 controllers armed
sudo systemd-run --unit=picture-deadline --on-active=10min /usr/bin/denniz-ui stop
P=/sys/module/denniz_lkfb/parameters
sudo cat /sys/kernel/debug/logstore/fb_mirror     # expect N
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
shot() { busctl --user call org.gnome.Shell.Screenshot /org/gnome/Shell/Screenshot org.gnome.Shell.Screenshot Screenshot bbs false false "$XDG_RUNTIME_DIR/$1.png"; }
whole() { busctl --user set-property mobi.phosh.Phoc.DebugControl /mobi/phosh/Phoc/DebugControl mobi.phosh.Phoc.DebugControl DamageWhole b "$1"; }
```

### A. Text console, no Phosh (1.5 min)

```sh
sudo chvt 1
sudo sh -c 'printf "\033[2J\033[H" >/dev/tty1; for r in 1 2 3 4 5; do printf 1234567890123456789012345678901234567890123456789012345678901234567 >/dev/tty1; done'
echo 30 | sudo tee $P/hz; grep . $P/frames $P/skipped; sleep 20; grep . $P/frames $P/skipped
echo 0 | sudo tee $P/hz; sleep 10      # panel shows its own stored picture
echo 2 | sudo tee $P/hz
```

Owner: photo of the top. Which digits are hidden in each of the five rows, left and right? Any flicker at 30, and at 0? Each character is 16×32 pixels.

### B. Phosh, software (1.5 min)

```sh
sudo denniz-ui renderer software; sudo denniz-ui start     # owner unlocks, stays on the home screen
shot soft                              # owner: photo at the same moment
sudo pkill -STOP -x phoc; sleep 15; sudo pkill -CONT -x phoc     # hands off the screen
sudo denniz-ui stop
```

While `phoc` is paused, Linux draws nothing but frames are still pushed.

### C. Phosh, GPU (3 min)

```sh
sudo denniz-ui renderer gpu; sudo denniz-ui start          # owner unlocks, scrolls the app list for 20 s
shot gpu                               # home screen, with a photo
sudo pkill -STOP -x phoc; sleep 15; sudo pkill -CONT -x phoc
whole true; sleep 20                   # full redraw. First 10 s hands off, then scroll
shot gpu-whole; whole false
sudo denniz-ui stop
```

### D. GPU with special buffer layouts off (1.5 min)

```sh
sudo mkdir -p /run/systemd/system/denniz-ui.service.d
printf '[Service]\nEnvironment=PAN_MESA_DEBUG=linear,noafbc,nocrc\n' | sudo tee /run/systemd/system/denniz-ui.service.d/90-test.conf
sudo systemctl daemon-reload; sudo denniz-ui start
sudo cat /proc/$(pgrep -x phoc)/environ | tr '\0' '\n' | grep PAN_      # must print the setting
shot gpu-plain                         # same scrolling and photo as in C
sudo denniz-ui stop
```

### Reading the result

| Cause | What it should look like |
| --- | --- |
| Camera hole, corners | A: up to 10 digits hidden at the left in rows 1 to 4, a few at the right edge in row 1, the same at every rate. B and C: screenshot has the icons, photo does not |
| Display push or bootloader state | Flicker in A at 30, gone at 0. Goes on while `phoc` is paused |
| Panel itself | Flicker in A even at 0 |
| Copy during a read | Only where the picture moves. Gone while paused, screenshot clean. **Full redraw of a still screen shows nothing**, because old and new are the same |
| Display starved of memory | Still screen is clean while paused but flickers with full redraw on the GPU. Screenshot clean |
| GPU draws wrongly | Faults are in the screenshot too, and gone or changed in D |
| Partial redraw, buffer age | Faults stay while paused and vanish with full redraw |
| Stale cache lines | Short dashes that stay while paused, but are not in the screenshot |
| Compositor layers | Bar is wrong in the screenshot as well, in B and C |

More than one can be true. The screenshot shows what the compositor drew, not what `simpledrm` copied. If the still screen flickers with full redraw and the screenshot is clean, D decides between the GPU and the display.

### Undo

```sh
sudo rm -r /run/systemd/system/denniz-ui.service.d; sudo systemctl daemon-reload
systemctl --user unset-environment PAN_MESA_DEBUG
sudo systemctl stop picture-deadline.timer
echo 2 | sudo tee $P/hz
sudo denniz-ui renderer software       # safer. "gpu" is what was set before
sudo denniz-ui status
```

Copy `/run/user/<uid>/*.png` to the PC, then delete them on the phone. Everything except the renderer setting is also gone after a restart.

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
2. Enter fastboot and check the device as in docs/PHONE-TEST-CHECKLIST.md step 3. Then put back what `recovery` held before, the R6 kernel, which also runs the R7 modules:
   ```sh
   fastboot flash recovery ~/nord2-work/denniz-r6-flash-7TCIUvfL/boot.img
   fastboot reboot recovery
   ```

If R8 does not start at all, do step 2 first, then step 1 over SSH. Leave touch off on R7.

## R11 lag: software renderer switched to GPU (2026-12-28)

The owner reported lag in Phosh on R11 with software drawing. Read-only checks found the shell and Firefox on `WLR_RENDERER=pixman`, `GSK_RENDERER=cairo`, `LIBGL_ALWAYS_SOFTWARE=1`, with load about 0.5, 5.4 GB RAM free, no swap use, no throttling and temperatures 39–42 °C SoC. **Cause: software rendering.** With the owner's OK, `denniz-ui renderer gpu` was set and Phosh restarted; phoc ran with `WLR_RENDERER=gles2`, `GSK_RENDERER=gl`, the `panfrost-job` interrupt counter rose 0 → 877, `denniz_lkfb` skipped 0, and a screenshot showed a clean passcode keypad with no white lines. SoC max 41.1 °C, battery 31.5 °C. The shell stays enabled at boot and touch works. **The owner did not answer whether the lag is gone**; the GPU setting is kept and can be reverted with `sudo denniz-ui renderer software`. Details: [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 11.
