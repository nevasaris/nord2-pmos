# R6: experimental mobile image for the OnePlus Nord 2 5G (DN2103)

**Status: replaced on the phone by [R8](R8-MOBILE.md). Touch does not work reliably in R6 or R7: the bus runs too fast.** Live results of R6 are in [R7-MOBILE.md](R7-MOBILE.md), those of R8 in docs/R8-MOBILE.md. The text below was written before the first boot. One handset only: its panel is damaged at the bottom, and the image contains its private Wi-Fi calibration. Do not publish it.

| | |
| --- | --- |
| Build ID | `EXAMPLE-BUILD-ID` (from uncommitted changes) |
| Directory | `build-host.example.invalid:~/nord2-work/denniz-pipeline-r6/artifacts/EXAMPLE-BUILD-ID` |
| `boot.img` | `LOCAL-ARTIFACT-DIGEST` |
| `oneplus-denniz.img` | `LOCAL-ARTIFACT-DIGEST` |

**Read section 4 before flashing.** The main warning: nothing can cool this SoC yet, and the phone's current system would be erased with no backup of its own data.

## 1. What is in it

| Part | Choice |
| --- | --- |
| Kernel | `7.3.3-r6`: r5 thermal driver unchanged, plus `denniz-touch.patch` and the new `denniz-usable-area.patch` |
| Shell | Phosh, drawn by the Mali-G77 by default. Software drawing can be selected over SSH |
| Mesa | `999926.3.3-r0`: Alpine's 26.3.3 with the Mali-G77 added |
| Screen | Portrait, rows 0–1679 of 2400. The lower 720 rows stay black and ignore touch |
| Apps | Console (terminal), Firefox, Portfolio (files), Settings (Wi-Fi, Bluetooth, sound), mpv and Amberol (media) |
| Audio | PipeWire and WirePlumber, for Bluetooth and USB audio. **No internal speaker or microphone** |
| Rescue | USB and Wi-Fi SSH with your key, as before. Independent of the shell |
| Off at first boot | Touch driver, shell, suspend |

### Why Phosh instead of Catacomb

- **It has a way out without OpenGL.** Phosh's compositor can draw with the CPU alone (pixman). Catacomb needs OpenGL, so its fallback would be llvmpipe, a heavy CPU load.
- **It includes the requested settings screens.** Catacomb has no graphical Wi-Fi, Bluetooth or sound settings.
- The path from GPU to screen is the same for both, so Catacomb would not lower that risk.

### How the lower part is switched off

The kernel offers a 1080×1680 display, so every program, dialog and the keyboard fits inside it by construction. The touch driver uses the same limit and shortens its axis to match, so positions are **not** rescaled. A finger that lands on or slides into the lower part is ignored until it is lifted.

The value comes from the device tree (`denniz,usable-height`). To change it, set `USABLE_HEIGHT` in `/etc/denniz/mobile.conf` and restart through fastboot (docs/R7-MOBILE.md). Kernel messages before the shell starts keep the built-in value.

### How the GPU reaches the screen

The GPU and the display are separate devices. Mesa's `kmsro` layer lets Panfrost draw into buffers that belong to `simpledrm`, which copies them to the bootloader's framebuffer. Two kernel gaps were fixed for this:

- **Stale picture data.** The Mali-G77 does not keep CPU caches up to date, and `simpledrm` read its buffers through them. The patch now synchronises caches before each copy.
- **No frame pacing.** `simpledrm` reported every frame as shown at once, so programs could draw without limit. It now paces frames at 30 Hz.

**GPU clock and voltage are untouched.** The device tree has no GPU frequency table, so the GPU stays at the rate the bootloader set. Do not write to `core_clk_rate`.

## 2. Checked offline, and what only the phone can show

| Checked | How | Result |
| --- | --- | --- |
| Image pair | `make verify`, twice | Pass: matched pair, clean filesystem, expected packages, settings and device tree |
| Thermal driver | Compared with the r5 module | Identical apart from the build ID. Kernel configuration identical too |
| Rescue path | Compared with the r3 image | Same login hash, SSH key, calibration, groups, SSH and firewall rules, enabled services |
| Mesa accepts this GPU | Same source and patch, built on the PC with Mesa's fake Panfrost driver, id `0x9080` | `Mali-G77 (Panfrost)`, OpenGL ES 3.1. **The fake driver draws nothing** |
| Mesa stays in place | `apk upgrade`, `apk upgrade -a`, and asking for the stock version | Kept; the last one ends in an error |
| Usable rows | This image in QEMU, with the patched display driver and a framebuffer like the phone's | 1080×1680; rows 1680–2399 black in every capture |
| Shell | Same, software renderer, simulated touch | Unlock, launcher, terminal, keyboard, Settings and Firefox fit the usable part. Blank and wake with the power key work |
| OpenGL path to the screen | Same, with llvmpipe in place of the GPU | Phosh drew correctly through `simpledrm` |
| Safety stops | Same, and offline tests | Shell refuses to start without thermal sensors; the guard stops it; SSH stays up |

QEMU used a plain Linux 7.3.3 with the same display patch, **not the phone's kernel**: that one only starts on the phone's hardware. The final build was checked for boot, first-boot state, terminal, keyboard and Mesa upgrades. Unlocking by touch, Firefox, Settings, blank and wake, the OpenGL path and the live guard were checked on the build before it. Since then: larger keyboard keys, log names, a faster stop, and a clean rebuild after a build-container fault that made some install scripts skip steps.

**Only the phone can show:**

- that the GPU draws correct pictures through this path, and how warm it gets;
- that the touch chip is an FT3518, answers, and works near the damage;
- the r5 thermal driver under load. It has passed 30 minutes idle only;
- picture quality, tearing and speed at 30 Hz;
- Bluetooth audio and USB audio. Both are enabled but were never tried on this phone.

## 3. Limits

- **Do not leave it running unattended.** There is no CPU or GPU throttling, and Linux does not control charging.
- **No suspend.** The kernel refuses it. "Screen off" means a black picture.
- **No brightness control.** No panel driver exists.
- **Internal audio is not supported.** The kernel tree has only a sound card for a Xiaomi board with different amplifiers. It is not built, because wrong amplifier settings can damage a speaker.
- **USB audio needs a powered hub.** The phone never supplies power to the port. While in host mode, USB SSH is down.
- **Mesa stays behind Alpine.** `apk upgrade` keeps the patched build, and `apk upgrade -a` refuses to replace it. A future Alpine that needs a newer Mesa will report a conflict: rebuild `device/testing/mesa` then. Do not remove `oneplus-denniz-mobile` to get past it.
- **Kernel updates never reach `recovery` by themselves**, as before.

## 4. Before flashing: rollback

**Flashing R6 replaces `userdata`. Everything on the phone now is lost**, including Wi-Fi profiles, logs, SSH host keys and the r5 module installed there. No backup of the present system exists.

| What | State |
| --- | --- |
| r3 pair that matches the phone's current `boot.img` | **Available**, copied to `build-host.example.invalid:~/nord2-work/rollback-r3-on-phone` with checksums, both images verified as a pair |
| r5 thermal module | Available in the same directory. The r3 pair has the r3 module, so copy this one after a rollback |
| `recovery` partition as it was before touch work | Available, checksums rechecked: `~/Projects/oneplusnord2-5g/recovery-before-touch`. **Useless alone once `userdata` is replaced**, because it looks for the old root filesystem |
| TWRP | Available, checksum matches docs/FIRST-BOOT.md |
| Other r3 pair, `EXAMPLE-BUILD-ID` | Images match their checksums and each other. `make verify` still fails on its archived `kernel.config` (docs/PHASE-3A.md) |
| `latest-verified` of the headless pipeline | **Do not use.** It is r4, which failed on the phone |
| **Current `userdata`** | **Gap: not backed up** |
| **Stock Android** | **Gap: no verified way back** |

Copy anything you need from the phone first, at least `/etc/NetworkManager/system-connections`, and keep it private. To roll back, flash the r3 pair with the steps in docs/FIRST-BOOT.md and check its `SHA256SUMS` instead of the hashes printed there.

## 5. First boot, supervised

Have an inline USB meter if possible, the phone out of its case on a hard surface, and a second way in: Wi-Fi SSH and USB SSH.

**Stop at 60 °C on any SoC zone, 42 °C battery, a lost SSH session, a smell or swelling.** Unplug USB; power off does not cut power on this phone. `sudo denniz-ui status` shows temperatures at any time.

### Flash

1. Copy `boot.img`, `oneplus-denniz.img` and `SHA256SUMS` from the artifact directory. Check them.
2. Follow docs/FIRST-BOOT.md sections 2 and 3 with these files: `userdata` first, then `recovery`. Nothing else.
3. The SSH host key is new. Your SSH key, user name and password are the same as before.

### Look first, change nothing

```sh
uname -r
sudo denniz-ui status      # after about a minute: 7 LVTS controllers armed, 17 zones, about 30 C
lsmod | grep edt           # must print nothing
sudo denniz-touch check    # must end with PASS
sudo denniz-gpu info       # note the GPU clock
```

Then connect Wi-Fi with `nmtui` and log in once over Wi-Fi. Leave it idle for 30 minutes before going on.

### Touch

**Not with R6 or R7.** Use R8, where these steps passed on the phone. There, `enable` also needs good starts in three boots.

```sh
sudo denniz-touch probe     # asks for "yes", powers the chip, reads its ID
sudo denniz-touch test      # corners, then one slow finger from top to bottom. Ctrl+C ends it
sudo denniz-touch enable
```

- `probe` stops unless the chip answers `0x54 0x52`. If it stops, restart through fastboot (docs/R7-MOBILE.md, "Restarting this phone"); the driver stays blocked.
- In `test`, X should run 0–1079 and Y 0–1679. Reports must end when the finger enters the lower part.

### GPU

Start cool, below 40 °C.

```sh
sudo denniz-gpu test        # 20 s of small pictures off screen, each one checked
sudo denniz-ui start        # shell on the GPU
```

- **Expected renderer:** `Mali-G77 MC9 (Panfrost)`.
- `test` stops by itself at 60 °C or 42 °C, on wrong pixels, or if another renderer is used. The shell will not start on the GPU before it passes.
- Keep `journalctl -f -t denniz-ui -t denniz-guard` open over SSH while the shell runs. Use it for 5 minutes, stop it, let the phone cool, then repeat for longer.
- `denniz-guard` stops the shell at the same limits, or when sensors cannot be read.

Only when several runs were fine: `sudo denniz-ui enable` starts the shell at boot.

### If the picture is wrong or the shell hangs

```sh
sudo denniz-ui stop
sudo denniz-ui renderer software
sudo denniz-ui start
```

Software drawing does not open the GPU at all. If the phone itself hangs, the watchdog should restart it after about 30 s; hold the power button otherwise. The shell does not start at boot unless it was enabled.

## 6. Using it

| Task | How |
| --- | --- |
| Shell over SSH | `sudo denniz-ui status`, `start`, `stop`, `enable`, `disable` |
| Renderer | `sudo denniz-ui renderer gpu` or `software`, then stop and start |
| Size, frame rate, limits | `/etc/denniz/mobile.conf` |
| Bluetooth audio | Settings → Bluetooth, then choose the output in Settings → Sound |
| USB audio | `sudo denniz-usb host 10` over **Wi-Fi SSH**, with a powered hub. It returns to USB SSH after 10 minutes; `denniz-usb keep` prevents that |
| Sound check | `wpctl status`, `aplay -l`. No card is normal without Bluetooth or USB audio |

## 7. Building it again

The mobile image has its own remote directory, so it cannot replace headless outputs. `pipeline.conf` (not tracked):

```ini
remote_root = ~/nord2-work/denniz-pipeline-r6
variant = mobile
rootless = 1
```

- **While this file exists, every `make` command uses the R6 directory.** Rename it to work on the headless image.
- **`rootless`** runs pmbootstrap in an unprivileged Podman container. It needs no sudo and no loop devices; `tools/rootless/make-image.py` writes the filesystems. The headless build is unchanged.
- **Password:** the image keeps your existing login. Its hash is read from `private/login-hash` in the remote directory (mode 600), taken from the r3 image. It is never printed.
- **Build:** stage the new files with `git add`, then run `make bootstrap` once and `make image DIRTY=1`.
- `make verify BUILD=<id>` also runs `tools/verify-mobile.py`, which inspects the finished images.

| File | Purpose |
| --- | --- |
| `device/testing/linux-oneplus-denniz/denniz-usable-area.patch` | Usable rows, frame pacing and cache handling |
| `device/testing/mesa` | Mesa with the Mali-G77 |
| `device/testing/oneplus-denniz-mobile` | Shell, tools and settings |
| `tests/test_mobile.py` | Offline tests |
