# Touchscreen on the OnePlus Nord 2 5G (DN2103, denniz)

Offline research, 2026-12-27, updated the same day with one unprivileged reading from the phone and a finished kernel build. At that time nothing had been flashed and Linux had never powered the chip. No private backup was opened.

> **Update, 2026-12-28:** the device-tree change is now packaged in kernel r6, for the experimental image in [R6-MOBILE.md](R6-MOBILE.md). There the module is blocked by default, and `denniz-touch` performs step 3 of this plan. R6 now runs on the phone; section 8 has the first live result, and everything before it was written earlier. The r4 packaging note in step 5 no longer applies: r6 carries the r5 thermal driver.
>
> **Later update, 2026-12-28:** the supervised R7 trial confirmed the bus-clock cause in one start with the divider set, and R8 was built with the fix.
>
> **Current state, 2026-12-28: touch works.** R8 is installed and flashed on the phone. The chip ID was right in four starts, touch loads at boot, and Phosh was used by touch. See "Supervised R8 result" in section 10 and [R8-MOBILE.md](R8-MOBILE.md). Sections 1 to 7 keep the original plan; do not repeat its steps.

## Summary

- **Controller: FocalTech FT3518**, a separate touch chip on `i2c0` at address `0x38`. OnePlus's Android 11 and 13 sources and the shipped device-tree images all agree. **Confirmed on this phone:** its ID reads `54 52`.
- **The driver already exists.** The pinned kernel supports `focaltech,ft3518` in `edt-ft5x06`, and the port already builds it as a module.
- **No firmware file is needed to start.** The chip runs from its own flash.
- **What was missing is device tree only:** `i2c0` is switched off, and the touch supply `vtp` is described in a node that no driver uses.
- **The device-tree change is written and built** (`denniz-touch.patch`, step 2). It runs on the phone since R6, with the corrected bus divider since R8.
- **Still open:** the bus speed on R8 was not measured, and the source of the chip's 1.8 V I/O supply is unknown.

Labels: **[V]** verified in a cited source. **[I]** inferred. **[U]** unknown. "Verified" never means measured on this phone.

## Sources

| Short name | Source | Revision |
| --- | --- | --- |
| **OP-R** | [OnePlusOSS/android_kernel_oneplus_mt6893][opk], Android 11 | `LOCAL-ARTIFACT-DIGEST` |
| **OP-T** | Same repository, Android 13 | `LOCAL-ARTIFACT-DIGEST` |
| **OP-T-mod** | [OnePlusOSS/android_vendor_mediatek_kernel_modules_mt6893][opm], `oneplus/mt6893_t_13_nord_2_5g` | `LOCAL-ARTIFACT-DIGEST` |
| **BASE** | MT6891-Mainline/linux, 7.3.3 | `LOCAL-ARTIFACT-DIGEST` |
| **PORT** | `device/testing/linux-oneplus-denniz/denniz.patch` | this checkout, `REWRITTEN-COMMIT` |
| **COMM** | Community trees: SakilMondal, nattolecats | `LOCAL-ARTIFACT-DIGEST`, `LOCAL-ARTIFACT-DIGEST` |
| **LOS** | mt6893-development/android_device_oplus_denniz | `LOCAL-ARTIFACT-DIGEST` |
| **EFF** | effeffe/android_device_oneplus_denniz | `LOCAL-ARTIFACT-DIGEST` |
| **PMA** | pmaports | `LOCAL-ARTIFACT-DIGEST` |

The main OP-R files and `oplus6893_20827.dts` from OP-T match the git blob hashes in GitHub's tree for those commits.

Short file names used below:

| Name | Path |
| --- | --- |
| `touch.dtsi` | OP-R `arch/arm64/boot/dts/mediatek/oplus6893/common/cust_oplus20817_touch.dtsi` |
| `ft3518.c`, `ft3518_core.h` | OP-R `drivers/input/touchscreen/oplus_touchscreen/Focal/ft3518/focal_drivers_ft3518.c` and `ft3518_core.h` |
| `common.c` | OP-R `drivers/input/touchscreen/oplus_touchscreen/touchpanel_common_driver.c` |
| `touch.c` | OP-R `drivers/input/touchscreen/touch.c` |
| `edt.c` | BASE `drivers/input/touchscreen/edt-ft5x06.c` |

---

## 1. Which controller

### 1.1 From model to driver

| Step | Evidence | |
| --- | --- | --- |
| DN2103 is project **20831** | docs/PHASE-3-DESIGN.md section 1.1 (two related community trees) | [V], community only |
| 20831 uses the 20817 board files | OP-R `oplus6893/20817/common/20817_common.dtsi:18` | [V] |
| That board includes `touch.dtsi` | OP-R `oplus6893_20817.dts:34` | [V] |
| `touch.dtsi` names one chip: `chip-name = "FT3518"`, for projects `<20817 20827 20831>` | `touch.dtsi:6,33` | [V] |
| Android 13 has the same node | OP-T `oplus6893_20827.dts:1104–1135` | [V] |
| The Android 11 build includes the FT3518 driver | OP-R `oplus6893_defconfig:341–342`; `oplus_touchscreen/Makefile:8`; `Focal/Makefile:7` | [V] |
| Android 13 moved the driver to the modules repository | OP-T `drivers/input/touchscreen/oplus_touchscreen` is a link to `vendor/oplus/kernel/touchpanel/`; OP-T-mod has `Focal/ft3518/` with the same IDs and power order (`focal_drivers_ft3518.c:1212–1244`) | [V] |
| Touch firmware from a DN2103 build is named for FT3518 | LOS `proprietary-files.txt:1` (`DN2103_11_F.45`) and `:627–629` (`odm/firmware/tp/20817/FW_FT3518_SAMSUNG.img`) | [V] |

**Shipped images agree.** The community trees contain prebuilt `dtbo.img` files. They were decoded as data only. Every overlay for the 20817/20827/20831 family has one touch node, FT3518, with the same address, pins and supply as the source:

| Image | SHA-256 starts | Overlays with FT3518 for 20831 |
| --- | --- | --- |
| EFF, dated 2021-10 | `LOCAL-ARTIFACT-DIGEST` | 2, 4, 5, 6, 7 |
| COMM (both trees, same file) | `LOCAL-ARTIFACT-DIGEST` | 2, 4, 5, 6, 7 |
| LOS | `LOCAL-ARTIFACT-DIGEST` | 1, 2 |

### 1.2 Other candidates

| Chip | Where it appears | Applies to DN2103? | How to tell it apart |
| --- | --- | --- | --- |
| **FT3518** | All of the above | **Yes** | `i2c0` `0x38`; register `0xA3` = `0x54` and `0x9F` = `0x52` |
| Synaptics S3908 | Same images, projects 20171, 20131 and others | No, other phones | `i2c0` `0x4b` |
| Samsung S6SY792 | Same images, projects 20171, 20131 | No, other phones | `i2c0` `0x48` |
| Goodix GT9886 / GT9896S | MediaTek reference overlays and other boards | No | `i2c0` `0x5d` / `spi4` |
| Novatek NT36672C | PORT `:3901–3933` (firmware named `k10a`) | No, copied from a Xiaomi tree | `spi0`; an LCD part, but this phone has an OLED |
| `xiaomi-touch` | PORT `:2389–2392` | No, not a chip | Already disabled, PORT `:4010` |

- The Android 11 config also enables Synaptics and Samsung options (`oplus6893_defconfig:328–331`), but the published makefiles contain no code for them. They are not evidence of a second supplier.
- **The stock driver does not reject a wrong chip.** `fts_get_chip_info` returns success even when the ID does not match (`ft3518.c:1206–1229`). So a phone that worked under Android does not strictly prove FT3518; only a register read does.
- **[U]** Whether a repaired phone could carry another touch chip. This panel is damaged and may not be original.

---

## 2. Hardware facts for the FT3518

| Item | Value | Source |
| --- | --- | --- |
| Bus | `i2c0`, controller at `0x11015000`, address `0x38` | `touch.dtsi:1,5`; BASE `mt6893.dtsi:5529–5532` |
| Bus speed | 400 kHz (`0x61a80`) | EFF `dtbo.img`, overlay 2, `/fragment@50` |
| Bus pins | GPIO 204 = SCL0, GPIO 205 = SDA0, both function 1 | BASE `pinctrl-mtk-mt6893.h:2094–2107` |
| Interrupt | **GPIO 21**, falling edge, pull-up | `touch.dtsi:14,59–64`; `common.c:6045,6628` |
| Reset | **GPIO 20**, active low | `touch.dtsi:15`; `ft3518.c:130–141` |
| Main supply | `vtp` = **MT6360 LDO2, 3.0 V** | `touch.dtsi:9–10`; OP-R `mt6360.dtsi:182–187` |
| I/O supply | **[U]** No `vcc_1v8` entry for this board. [I] A rail that is always on | `touch.dtsi`; compare `common.c:6386` |
| Panel coordinates | 4320 × 9600 for a 1080 × 2400 display (four steps per pixel) | `touch.dtsi:21–22` |
| Contacts | 10 | `touch.dtsi:19` |

**Power-up order [V]** (`ft3518.c:1133–1151`, `ft3518_core.h:21–22`):

1. Hold reset low, wait 1 ms.
2. Turn on 3.0 V.
3. Wait 10 ms, then release reset.
4. Wait 200 ms before talking to the chip.

Power-down: reset low, then supply off.

**Orientation.** The stock driver reports X and Y as read, with no swap or inversion (`ft3518.c:1479–1482`, `common.c:304–305`). [I] X runs left to right and Y top to bottom in portrait. Confirm by touching the corners.

### Relationship to the display

The touch chip is **separate from the display chip**. The display is a Samsung AMS643YE05 or YE01 OLED on DSI.

| | Touch | Display |
| --- | --- | --- |
| Reset | GPIO 20 | GPIO 42 (OP-R `oplus6893_common.dtsi:977,991`) |
| Supply | MT6360 LDO2, 3.0 V | MT6360 LDO3 `VMC`, 3.0 V (`oplus6893_common.dtsi:979,993`; `oplus20615_samsung_ams643ye05_1080p_dsi_cmd.c:509,528`) |

- In the shipped overlays for this board, only touch nodes use `vtp`. **[V]**
- **No shared reset or main supply was found.** A shared 1.8 V rail cannot be excluded. **[U]**
- The stock driver also detects gestures with the screen off, so the chip does not need an active picture. **[I]**

### Firmware

- **Stored in the chip's flash.** The stock update code erases and writes flash, then restarts the chip (`ft3518.c:483–549`).
- **Not loaded at each start.** An update runs only when Android writes to a control file (`common.c:2643–2674`), and is skipped when the versions match (`ft3518.c:1290–1303`). The "no flash" option is absent from this board's node.
- **File:** `tp/20817/FW_FT3518_SAMSUNG.img`, built from `touch.c:160–163` with `tp_type = <8>` meaning SAMSUNG (`tp_devices.h`).
- **Where it comes from:** the `odm` partition of official OxygenOS. A public copy is in `mt6893-development/proprietary_vendor_oplus_denniz` at `LOCAL-ARTIFACT-DIGEST` (67,116 bytes). It is proprietary and no licence was found there, so do not redistribute it. If ever needed, extract it from this phone or an official OnePlus update.
- **Recommendation: leave the firmware alone.** The mainline driver has no update code, which is a safety benefit.

---

## 3. Mainline support and the state of this port

### 3.1 The driver

FT3518 support is upstream: commit [`LOCAL-ARTIFACT-DIGEST`][ft3518] (January 2026), with the binding in `LOCAL-ARTIFACT-DIGEST`. A shipping example is `sm6125-xiaomi-laurel-sprout.dts`.

| Check | Result |
| --- | --- |
| In BASE? | Yes, `edt.c:1458–1460,1507`; binding `edt-ft5x06.yaml:43` |
| Built by the port? | Yes, as a module: `CONFIG_TOUCHSCREEN_EDT_FT5X06=m`, PORT `:4933` |
| Touch data layout | Matches. It reads `0x00–0x3E`, which covers the same registers as the stock driver (`edt.c:1036–1043`; `ft3518_core.h:33–35,74–75`) |
| Coordinates | It uses the upper 12 bits, so the result should be 1080 × 2400 pixels directly (`edt.c:327–328`). [I] |
| Power order | Supply on, 5 ms, release reset, 300 ms (`edt.c:1175–1238`). It asserts reset only **after** turning the supply on. A pin setting of "output low" restores the stock order |
| Chip check | **It never reads the chip ID.** It reads `0xBB`, `0xA6` and `0xA8` (`edt.c:846,902,908`), so a successful load is not proof of identity |

Missing, and not needed for Catacomb: wake gestures, fingerprint area, charger and game modes, firmware update, sub-pixel coordinates.

### 3.2 What the port provides

| Need | State | Action |
| --- | --- | --- |
| I2C controller driver | Built in, PORT `:5014` | None |
| `i2c0` node | **Disabled**, PORT `:3966–3968` | Enable |
| `i2c0` child nodes | **Wrong phone:** three Xiaomi chips, PORT `:3203–3265`. One, `ti,bq27z561`, has a mainline driver that would probe `0x55` | Delete all three |
| `i2c0` clock | Uses `infracfg_ao 5` (BASE `mt6893.dtsi:5534`). The stock kernel uses the `imp_iic_wrap_c` gate (OP-R `mt6893.dts:6125`), and the port already had to make that change for `i2c10–13` (PORT `:4089–4103`) | Use `<&imp_iic_wrap_c 0>`. [I] |
| `i2c0` speed | 100 kHz (BASE `:5548`). A 63-byte report takes about 6 ms, against 5.5–8 ms between reports at 120–180 Hz | Set 400 kHz |
| `i2c0` pins | No pin setup in the node. State left by the bootloader is unknown | Select the I2C function only; leave the bootloader's pull settings alone |
| GPIO and interrupts | Working driver; both pins support interrupts (BASE `pinctrl-mtk-mt6893.h:252–274`). GPIO 24, 25 and 155 are already used this way | None |
| **`vtp` supply** | **Broken.** See below | Add a regulator node |

**The supply trap.** `vtp` is defined at PORT `:681–689` inside `mt6360_ldo_dts`, a leftover vendor node with no driver. The working MT6360 node is `subpmic@34` (PORT `:3328`), and it has no `regulator` child. The mainline driver looks only there (BASE `mt6360-regulator.c`, `.regulators_node = "regulator"`). A touch node pointing at the existing `mt_pmic_vtp_ldo_reg` label would wait forever (BASE `of_regulator.c:680`).

**The label trap.** The port's labels for LDO1 and LDO3 are swapped compared with OnePlus: PORT `:672` calls LDO1 `vmc`, while OnePlus's `VMC`, which feeds the **display**, is LDO3. Use only the name `ldo2` for touch, and never copy the other labels.

---

## 4. Risks

| Risk | Harm | Prevention |
| --- | --- | --- |
| **Wrong voltage on LDO2.** The regulator can reach 3.6 V, and the leftover node allows 1.2–3.6 V | **Could damage the chip** | Minimum and maximum are both 3.0 V. The kernel sets this at boot, with the output still off |
| **Changing LDO1 or LDO3 by mistake** | **Could damage the display** or blank it. No Linux driver can restart this panel | Add only `ldo2`; check `VMC` readings before and after |
| **Firmware update** | **Can leave the touch chip dead.** The update erases before it writes | Do not port or run the update code |
| Driving the wrong pin | Low to moderate. 20 and 21 are confirmed by shipped images | Never drive GPIO 41 or 42 (display) |
| Scanning the bus with `i2cdetect` | Unpredictable for unknown chips | Address only `0x38` |
| Interrupt storm | Freeze and watchdog restart. This happened with GPIO 12 (PORT `:4030–4032`) | Falling edge with pull-up; load the module by hand first |
| Writing the driver's debugfs `mode` file | Puts the chip in factory mode | Leave it alone |
| Suspend | The driver cuts the supply and restores settings on resume (`edt.c:1346–1436`). Untested here | Test last |
| Cracked glass | Touch may be dead near the damaged rows, or everywhere | See step 4 |

**The bootloader framebuffer is not involved.** Touch uses no display register, and the port's frame-push driver does not use `i2c0`.

---

## 5. Staged plan

| Step | Kernel build? | Size | Can it harm hardware? |
| --- | --- | --- | --- |
| 1. Read regulator and pin state | No | Small | No |
| 2. Add the device-tree change | **Done**, on the phone since R6 | Small | Not until flashed |
| 3. Flash, power the chip, read its ID | No further build | Small | Low risk; first time power is applied |
| 4. Test touch | No | Small | No |
| 5. Make it permanent, test suspend | Package change only, if step 4 passes | Medium | Low |

### Step 1: first safe probe

On the running phone, over SSH:

```sh
# No root needed. Expect one entry named LDO2 under the MT6360.
for r in /sys/class/regulator/regulator.*; do
  case "$(cat "$r/name")" in
    LDO1|LDO2|LDO3) readlink -f "$r"; grep -H . "$r"/name "$r"/state "$r"/microvolts ;;
  esac
done

# Root needed. Reads pin settings only.
grep -E '^pin (20|21|204|205) ' /sys/kernel/debug/pinctrl/*/pins
```

- **Why it is safe:** it only reads. Nothing is powered, driven or addressed on `i2c0`.
- **Useful results:** LDO2 is present, and whether it is on and at what voltage; LDO3 is the display baseline; whether GPIO 204 and 205 are already in I2C mode.
- **Stop if** LDO2 is missing or `dmesg` shows MT6360 errors. Then the supply must be solved first.

This step prepares the ground. It does **not** identify the chip.

**Live result so far** (coordinator, unprivileged read on r3): `LDO2` belongs to the working MT6360 driver, is **disabled**, reads **1,800,000 µV** and has no users. So the touch chip has no main supply today, and the voltage setting must be raised to 3.0 V before use.

**Display baseline**, read later the same day: `LDO3` is **enabled at 3,000,000 µV**; `LDO1` is disabled at 1,800,000 µV.

**Still to read:** the four pins (root).

### Step 2: device-tree change (on the phone since R6)

**Patch:** `device/testing/linux-oneplus-denniz/denniz-touch.patch`, on top of `denniz.patch` and `denniz-volume-keys.patch`. It only appends to the board file. It is **not** in `APKBUILD`.

| Part | Value | Checked against |
| --- | --- | --- |
| Supply | `ldo2` under `subpmic@34/regulator`, minimum = maximum = 3.0 V, not always-on | `touch.dtsi:9–10`, OP-R `mt6360.dtsi:182–187` |
| Interrupt | GPIO 21, falling edge, pull-up, pin value `0x1500` | `touch.dtsi:14,59–64` |
| Reset | GPIO 20, active low, starts low, pin value `0x1400` | `touch.dtsi:15,80–86`, `ft3518.c:130–141` |
| Bus pins | GPIO 204 and 205, function 1: `0xcc01`, `0xcd01` | BASE `pinctrl-mtk-mt6893.h:2094–2107` |
| Bus clock | `imp_iic_wrap_c 0`, with the DMA clock unchanged | OP-R `mt6893.dts:6125`; the working `i2c10–13` use the same clock block |
| Removed | `bq2597x-slave@66`, `bq27z561@55`, `xmusb350-charger@35` | PORT `:3203–3265` |

**Fixed phandles.** The new nodes use the numbers `0x7001–0x7003`. This tree still has numeric references to deleted nodes. With automatic numbers, other nodes were renumbered and leftover references matched the new ones: for example, `mt6315_them_intr` still refers to `0x99`, which became the `i2c0` pin node. Fixed, unused numbers avoid both effects.

#### Can it affect the display?

**Not through software, as far as the sources show.** The display uses LDO3.

| Question | Answer |
| --- | --- |
| Do LDO1 and LDO3 get settings when `regulator` first appears? | No. The kernel looks for a child with the regulator's own name and finds only `ldo2`. For the others it takes the same path as in r3: empty settings, no voltage change (`of_regulator.c:496–527`; `core.c` `regulator_register`, `machine_constraints_voltage`) |
| Can the cleanup after 30 s switch them off? | No, for two separate reasons. `regulator_ignore_unused` stops the whole cleanup (`core.c:6864–6867`). Even without it, regulators without settings lack permission to change state and are skipped (`core.c:6815`) |
| Is that flag really active? | Yes. It is part of the kernel's built-in command line, and `CONFIG_CMDLINE_FORCE=y`, so the boot image header cannot remove it |
| What does change at boot? | One voltage setting, LDO2 from 1.8 V to 3.0 V, with its output still off |
| What if that write fails? | The MT6360 regulator driver fails to load and touch has no supply. It does not switch anything off |

**One electrical link remains.** LDO1, LDO2 and LDO3 share an input inside the MT6360 (`LDO_VIN1`). Turning on LDO2 loads that input. The stock phone runs both together, so this is expected to be harmless, but it is not measured. It applies when the module loads, not at boot.

#### Is the chip unpowered until the module loads?

Yes, if the module is blocked (step 3). Checked in the built tree:

- **LDO2:** its only user is `touchscreen@38`. It is not marked always-on or boot-on. The old `vtp` node is a different node without a driver.
- **GPIO 20 and 21:** the only other enabled node that names one is the leftover `/touch` node, and no driver in this kernel matches it. No enabled node selects these pins, and there are no GPIO hogs.
- **Timing:** the kernel applies a device's pin settings only when a driver starts to bind (`drivers/base/dd.c:685`). Without the driver, GPIO 20 and 21 keep the bootloader's state.
- **Driver match:** only `edt-ft5x06.c` in this kernel source knows `focaltech,ft3518`.

At boot, `i2c0` itself does start, and GPIO 204 and 205 are switched to I2C. No message is sent to `0x38`.

**Side effect: bus numbers change.** There are no I2C aliases in the tree, so numbers follow probe order. `i2c0` normally comes first, which shifts every other bus by one; for example, the MT6360 may move from `2-0034` to `3-0034`. Kernel drivers use the device tree and are not affected. **Any script that uses `/dev/i2c-N` must look up the bus by address instead.** None was found in this repository.

#### Build results

Built on build-host.example.invalid in `/var/tmp/nord2-example-27`, in a sandbox without network or sudo. The pipeline's chroots and trees were not used for building; the lock was held shared while copying. First r3, then the same tree plus this patch.

| Check | Result |
| --- | --- |
| r3 configuration | Rebuilt configuration identical to the one in the shipped r3 kernel, before and after |
| r3 device tree | Rebuilt, packaged and embedded copies identical |
| r3 modules | All 1,593 rebuilt modules match the shipped r3 modules, apart from debug data and build IDs |
| r3 kernel image | Same size and version text, but **20,512 bytes differ** from the shipped one: one block of read-only data is shifted by 32 bytes. Cause not found |
| Release with the patch | `7.3.3-oneplus-denniz`, unchanged |
| Exported symbols, all modules | Identical with and without the patch, so the modules on the phone still match |
| Kernel image with the patch | Same size. The device tree changes, and data placed after it moves by about 800 bytes. Symbol names are unchanged |
| Device tree | 8 nodes added, 3 removed, 5 properties of `i2c0` changed. **Nothing else** |
| New compiler warnings | None. The device-tree compiler repeats its old warnings |

| File in `keep/touch/` | SHA-256 |
| --- | --- |
| `Image.gz` | `LOCAL-ARTIFACT-DIGEST` |
| `Image` | `LOCAL-ARTIFACT-DIGEST` |
| `mt6893-oneplus-denniz.dtb` | `LOCAL-ARTIFACT-DIGEST` |

This is an r3 kernel plus the touch change. It contains **no** r4 thermal code.

**Test:** `tests/test_touch.py`. `make test` applies the patch to a small tree made from the real `i2c0` and `i2c5` blocks. Eleven deliberate mistakes, such as 3.1 V, `ldo3` or a wrong pin, each make it fail. The comparison with the whole r3 tree needs built files and is skipped visibly without them; it passed against the shipped r3 kernel:

```sh
DENNIZ_TOUCH_BASE=r3/Image DENNIZ_TOUCH_NEW=touch/Image python3 -m unittest tests.test_touch
```

### Step 3: flash, power up and prove identity

**Needs the user's approval. No image has been assembled.**

#### 3a. Block the module first, on the running phone

```sh
printf 'blacklist edt_ft5x06\ninstall edt_ft5x06 /bin/false\n' | sudo tee /etc/modprobe.d/denniz-touch-test.conf
sync
modprobe -n -v edt_ft5x06     # must print: install /bin/false
```

- Tested with `modprobe` on the r3 module set: without this file, the touchscreen's device name loads the driver. With it, nothing is loaded.
- **Do not rely on the image's command line for this.** The kernel ignores the header's command line, so `modprobe.blacklist=` there would do nothing.
- The initramfs of r3 build `EXAMPLE-BUILD-ID` contains only `xts`, `uinput` and `dm-mod`. The phone's own initramfs may differ: list its modules and confirm that `edt-ft5x06` is absent.

#### 3b. Back up the current `recovery`

The image on the phone cannot be replaced by a pipeline image with other partition UUIDs. Proposed, read-only on the partition:

```sh
# The phone has no by-partlabel links. Find the name again after every reboot.
grep -l '^PARTNAME=recovery$' /sys/class/block/*/uevent    # 2026-12-27: sdc1, 134217728 bytes
sudo dd if=/dev/sdc1 of="$HOME/recovery-before-touch.img" bs=4M
sudo sha256sum /dev/sdc1 "$HOME/recovery-before-touch.img"   # must match
```

**Done on 2026-12-27.** Both files are in `~/Projects/oneplusnord2-5g/recovery-before-touch/` on the computer, with `SHA256SUMS`; the full copy is also in the phone's home directory.

| File | SHA-256 |
| --- | --- |
| `recovery-before-touch.img`, whole partition, 128 MiB | `LOCAL-ARTIFACT-DIGEST` |
| `phone-boot-boot.img`, the phone's `/boot/boot.img` | `LOCAL-ARTIFACT-DIGEST` |

The partition starts with exactly `/boot/boot.img`, which passes `verify-recovery-image.py`. Its kernel has the same build time as the running one. After it, the partition holds leftover data from something larger, so the verifier does not accept the full copy as an image. **Build the test image from `phone-boot-boot.img`.**

For a repeat, copy the file to the computer with the USB cable, check the SHA-256 again there, and keep it out of the repository. Also record `uname -v`, which shows exactly which r3 build is running. Do not continue without two matching copies.

#### 3c. What the test image must contain

Start from the backup and replace **only the kernel**:

| Part | Must be |
| --- | --- |
| Kernel | `keep/touch/Image.gz` from the build above |
| Initramfs | The one in the backup, byte for byte |
| Command line | The one in the backup, with this phone's own `pmos_boot_uuid` and `pmos_root_uuid` |
| Recovery DTBO | Unchanged, SHA-256 `LOCAL-ARTIFACT-DIGEST…` |
| LK device-tree table | Unchanged, SHA-256 `LOCAL-ARTIFACT-DIGEST…` |
| Header | Android version 2, same addresses, page size and OS version |

The touch change is inside the kernel. It must **not** be put in the LK table or the DTBO.

Checks before flashing: `verify-recovery-image.py` passes; unpacking both images shows that only the kernel, its size, the offsets that follow from it and the image ID differ; the image is under 128 MiB; `tests/test_touch.py` passes on the kernel taken from the image.

#### 3d. After the first boot

1. `lsmod | grep edt` must be empty.
2. Repeat step 1, adding `VTP` to the list of names, because LDO2 has that name now. Expect `VTP` **disabled at 3,000,000 µV**, and LDO1 and LDO3 as before.
3. Check the console, Wi-Fi, USB, the battery gauge and `dmesg` for `mt6360` and `i2c` errors.

**Stop here if anything differs.** The chip is still off.

#### 3e. Power the chip and read its ID

With someone present:

1. Find the bus whose path contains `11015000.i2c`. Do not assume a number.
2. `sudo modprobe --ignore-install edt_ft5x06`. This turns on 3.0 V and releases reset.
3. Read two registers: `sudo i2cget -f -y <bus> 0x38 0xa3`, then the same with `0x9f`. `-f` is needed because the driver holds the address. `i2c-tools` must be installed.

| Result | Meaning |
| --- | --- |
| `0x54` and `0x52` | **FT3518 confirmed** (`ft3518_core.h:27–28,50–52`) |
| `0x54` and another value | A related FocalTech chip. Stop and compare |
| Driver reports that its probe failed | It has switched the supply off again. Check pins and clock. Do not raise the voltage |
| Bus timeouts | Clock or pin setup, not the touch chip |

Also record `0xA6` (firmware version), `0xA8` (vendor) and `0xE3` (panel). Do not write any register.

If the display changes, the log floods or SSH stalls, **reboot**; the module stays blocked. Prefer that to unloading: unloading cuts the supply but leaves the reset pin high, which is not the stock order.

#### 3f. Return to the present image

1. Enter bootloader fastboot: `systemctl reboot --force --reboot-argument=bootloader` if Nura runs (docs/FASTBOOT-HANDOFF.md), otherwise the phone's boot menu.
2. Confirm the device as in docs/FIRST-BOOT.md, and check the backup's SHA-256.
3. `fastboot flash recovery recovery-before-touch.img`, then start recovery.

`userdata` is not touched, so the root filesystem and installed modules stay as they are. If the backup should fail, the known fallback is the saved TWRP image, which does not start Nura.

#### Alternative without flashing: not built

The kernel supports adding device-tree parts at run time (`CONFIG_OF_OVERLAY=y`). A small test module could do that, and a reboot would undo it. It is less simple than it sounds: the regulator driver reads its settings only when it starts, so it would have to be restarted, and that code would need its own review. **Recommendation:** use the image, because it tests what would later ship.

### Step 4: touch test

Use `evtest`. Proof of success:

- Corners read near (0, 0) and (1079, 2399) in the expected directions.
- Two or more fingers are tracked separately.
- The interrupt count rises with touch and stays still without it.

**Map the damaged area.** Drag a finger slowly down to the bottom edge and note the last row that reports. A dead zone there is damage, not a driver fault.

### Step 5: make it permanent

Remove `denniz-touch-test.conf`, add `denniz-touch.patch` to `APKBUILD` after `denniz-volume-keys.patch`, and check a cold boot. Test suspend separately.

**Packaging note:** r4 contains the LVTS change that failed gate L2 (docs/PHASE-3A.md). Any image for the phone must use the r3 thermal driver, so do not simply add this patch to the current r4 recipe.

Send the FT3518 board node upstream only when a proper denniz device tree exists.

### Files that could settle open points

| File | What to read | Value |
| --- | --- | --- |
| `~/Projects/oneplusnord2-5g/backup-from-twrp/recovery.img` (private; **not opened**) | The touch node in its recovery device-tree overlay | Low. It is the installed TWRP, so it shows what that build expects, not what chip is fitted |

**No backup file can replace step 3.** If Android is ever booted again, `getprop ro.boot.prjname` would confirm project 20831, and its kernel log would contain `read chip id:0x5452`.

---

## 6. What else Catacomb needs

| Area | State | Verdict |
| --- | --- | --- |
| **GPU rendering** | Panfrost is built in with an MT6893 entry (PORT `:6442`; BASE `panfrost_drv.c:1194`) and exposed a render node (docs/DEVICE-WIKI.md:53). Rendering is untested | Test early, after the GPU temperature protection work. docs/PHASE-3.md:150 requires that before any GPU load |
| **Showing the picture** | The display is `simpledrm`; the GPU is a separate device. Catacomb opens one device for both (`src/udev.rs:395–398` at `LOCAL-ARTIFACT-DIGEST`). Current Mesa tries its `kmsro` bridge as a fallback for display-only devices and supports Panfrost there | [I] Likely to work, not proven. Software rendering is the fallback and would be slow |
| **Refresh rate** | The panel updates only when `denniz-lkfb` pushes a frame, **2 Hz by default**, 60 at most (PORT `:8009–8040`) | **Blocks usable touch.** Raise `denniz_lkfb.hz`; measure CPU, heat and tearing. A real display driver is the proper fix |
| **Brightness and screen off** | No panel driver, so no brightness control and no true "off" | Black screen at best. OLED wear is a concern |
| **Suspend** | Never tried (docs/PHASE-3.md:130). Catacomb's default setup **suspends after 210 s** (PMA `initrc`, `swayidle`) | Disable that line first. Nothing can restart the panel after a failed resume |
| **systemd or elogind** | The package lists `elogind` and `polkit-elogind` (PMA `main/postmarketos-ui-catacomb/APKBUILD:16,20`), but `systemd-logind` provides `elogind` (`extra-repos/systemd/systemd/APKBUILD:478`), the systemd build of `polkit` provides `polkit-elogind` (`extra-repos/systemd/polkit/APKBUILD:76`), and the package declares `pmb:support-systemd` (`:62`) | **No conflict expected.** [I] Check the dependency result with a dry-run install |
| **Damaged bottom rows** | Catacomb's gesture bar is at the bottom of the screen (`src/output.rs`, 15 px at scale 1) | Likely to hit the damaged area. Catacomb has a "deadzone" setting that can move the usable bottom edge up |

**Suggested order:** touch, then a still picture through Panfrost, then refresh rate, then a session with suspend disabled.

---

## 7. Open questions

| Question | Settled by |
| --- | --- |
| Is this phone's chip an FT3518? | **Answered:** yes, ID `54 52` |
| Is LDO2 on now, and at what voltage? | **Answered:** off, set to 1.8 V |
| Does the MT6360 accept the 3.0 V setting? | **Answered:** yes, `VTP` reads 3,000,000 µV |
| Where does the 1.8 V I/O supply come from? | Partly answered: the chip answers, so the rail is on. **Which rail it is stays open** |
| Are GPIO 204 and 205 already in I2C mode? | No longer matters: the bus works on R8 |
| Does `i2c0` work with the proposed clock? | **Answered:** not with `clock-div = <5>`; with `<1>` in R8 it does (section 10). Speed not measured |
| Does the glass still sense touch near the damage? | Partly answered: positions down to row 1676 were reported. The driver ignores rows from 1680 on, so **those were not mapped** |
| Does this phone's firmware use the standard touch layout? | **Answered:** yes, once the bytes arrive correctly (section 10) |

---

## 8. First live result and the packet fix (2026-12-28)

**The chip is an FT3518** (`0x54 0x52`), confirmed on the second supervised boot. The first boot returned `0x00 0x01`; the bus speed explains it (section 10). **Touch did not work in Phosh:** taps produced presses and releases in the same frame, X up to 3999, and Y jumping between 0, 255 and 257.

**Update, same day: solved with single-register reads.** The test module below worked on the phone with `ft3518_chunk=1`; bursts stayed corrupt. R7 has this built in for this board: [R7-MOBILE.md](R7-MOBILE.md). Some R6 and R7 starts still failed earlier, at the chip ID (section 9); R8 fixes the cause. The rest of this section is from before that test.

### What went wrong

**The bytes were already wrong when the driver got them.** The generic driver reads 63 bytes from register `0x00`. In the capture, the first eight registers arrive **twice**. This one assumption explains all 86 complete frames. An ordinary packet, a shifted one, or any other number of doubled registers does not (`tests/test_ft3518.py`).

So the statement in section 3.1 that the layout matches is not enough: the register map may be right, but this way of reading it fails here.

**Cause found later: the bus runs too fast, see section 10.** When this was written: Both the chip and the I2C controller are possible. Eight is also the size of the controller's buffer, which may be a coincidence. OnePlus' bus driver uses nearly the same transfer sequence, so the sources do not decide it.

| | Generic driver | OnePlus driver |
| --- | --- | --- |
| Reads | `0x00`, 63 bytes | `0x01`, 15 bytes; then `0x10`, 47 bytes if there is a third contact, else only `0x3e` |
| Contact count | Ignored | At most 10; an active contact with count 0 is an error |
| End of list | Skips unused records and reads on | Stops at the first unused record |
| Contacts no longer listed | Stay down | Released |
| `FF 00 FF`, `FF FF FF` at the start | Parsed as contacts | Wake-up, ignored; firmware restart |
| Position | 12 bits, whole pixels | The same 12 bits plus two for quarter pixels. No register setting is involved |

### The change

`denniz-ft3518-packets.patch` (kernel recipe `r7`) gives the FT3518 its own reader with OnePlus' reads and rules. Other chips keep the generic code. It also rejects, as a whole, a packet with a repeated ID, an ID from 10 to 14, a reserved event or a position outside the panel; these checks are stricter than OnePlus'.

- **Nothing is written to the chip**, and no setting is changed.
- **A bad packet changes nothing** and is logged. If the stock reads are doubled as well, touch stays silent instead of producing false taps.
- `ft3518_trace=N` logs the next N packets, read in four ways. Register reads only.
- `ft3518_chunk=N` limits a read to N bytes, in case only long reads fail. Both can be changed while the driver runs.

**This may not be enough to make touch work.** It is certain only that the old reader cannot work with these bytes.

### Test module

| | |
| --- | --- |
| Directory | `build-host.example.invalid:~/nord2-work/ft3518-r6/artifact`, with `SHA256SUMS` and `PROVENANCE.txt` |
| `edt-ft5x06.ko` | `LOCAL-ARTIFACT-DIGEST` |
| Fits | R6 build `EXAMPLE-BUILD-ID` only. Same configuration, version string and exported symbols |

It was not loaded anywhere. The R6 image was not changed.

### One-boot test (needs approval; someone with the phone)

**Superseded by section 9.** Where this says reboot, restart through fastboot (docs/R7-MOBILE.md).

Nothing is installed: the module lies in `/run` and is gone after a reboot. Do **not** run `denniz-touch enable`, and do not unload a loaded driver.

1. **Reboot first.** The old driver is probably still loaded. Then, over SSH as root:
   ```sh
   test ! -d /sys/module/edt_ft5x06 && test ! -e /var/lib/denniz/touch-enabled && echo ready
   denniz-touch check                  # the corrected script (11015000.i2c0); must end with PASS
   ```
2. **Copy** `edt-ft5x06.ko` to `/run/edt-ft5x06.ko` and compare its SHA-256 with the table.
3. **Load it by hand** and check the chip:
   ```sh
   insmod /run/edt-ft5x06.ko usable_height=1680
   i2cget -f -y 0 0x38 0xa3; i2cget -f -y 0 0x38 0x9f      # 0x54 and 0x52, else reboot
   ```
4. **Trace one tap** in the middle of the usable area:
   ```sh
   echo 12 > /sys/module/edt_ft5x06/parameters/ft3518_trace
   dmesg | grep ft3518
   ```
   "by 1" is the reference. Its bytes 1 to 8 should look like `00 01 8x xx 0x xx xx xx`: state, count, position, pressure, area. Then `ff`.

   | "used" line | Next |
   | --- | --- |
   | Same bytes as the reference, from byte 1; `result 1` | Go to step 5 |
   | Doubled or rejected, but "by 8" agrees with "by 1" | `echo 8 > /sys/module/edt_ft5x06/parameters/ft3518_chunk`, trace again |
   | Only "by 1" is plausible | The same with `echo 1` |
   | Nothing is plausible | Stop, keep the log, reboot |

5. **Check the events** with `denniz-touch test`: three taps must give three tracking IDs, each ended once. X stays within 0–1079 and Y within 0–1679. Tap the corners, use two fingers, then drag slowly into the lower part: the contact must end and not return until the finger is lifted.
6. **Only then try Phosh**, with software rendering and an automatic stop:
   ```sh
   systemd-run --on-active=60s denniz-ui stop; denniz-ui start
   ```
7. **Reboot.** The driver is blocked again and nothing was changed on disk.

**Reboot at once** if the display changes, SSH stalls or the log floods. Keep the output of `dmesg | grep ft3518` in every case: it decides whether the I2C driver needs a fix of its own.

## 9. Chip ID check and start order (2026-12-28)

**Status: run once on the phone, on a fresh start. It refused the chip as designed:** no touch device, `VTP` off. The reads were `00 01`, `54 52`, `0b 01`, `0b 01`, `54 01`, `0b 52`, then four times `0b 01`, all without an I2C error. **The trial series below was stopped and is not needed any more:** section 10 has the cause, and R8 the fix.

### What was seen

| Supervised probe | `0xa3` `0x9f` | `0xa6` | `0xa8` | `0xe3` |
| --- | --- | --- | --- | --- |
| R6, 1st | **`00 01`** | `0b` | `01` | `00` |
| R6, 2nd | `54 52` | `0b` | `01` | `01` |
| R7, 1st | **`00 01`** | `0b` | `48` | `00` |

- **Both bad starts look alike**, and the firmware register is the same in all three. So it is not evidence of another chip, and not of a boot mode either: the chip's boot ID would be `54 5c`, read in another way.
- **The driver never looked.** It read `0xbb` and `0xa6` in bursts, published an input device, and stayed inserted. The ID was read once, from user space, afterwards.
- No interrupt storm, and the display supplies did not change.

### Order of power and reset

| | OnePlus (`fts_power_control`) | R7 | Trial driver |
| --- | --- | --- | --- |
| Reset active before power | At least 1 ms | Only through the pin setting in the device tree; the driver asks for the pin after power | At least 1 ms, by the driver |
| Reset held after power | 10 ms | 5–6 ms | 10–11 ms |
| Wait after release | 200 ms | 300 ms | 300 ms |
| Power-down | Reset active, then supply off | Supply off with reset released | Reset active, then supply off |

- **Polarity checked:** OnePlus drives GPIO 20 low for reset. The device tree says active low, so "active" in the driver is the same low level.
- **Ownership checked:** only the touch node uses LDO2 (`VTP`, fixed at 3.0 V) and GPIO 20. The display uses LDO3 and GPIO 42; neither is touched.
- **The shorter hold time may be the cause, but nothing proves it.** The pin setting already held reset low before power in R7.

### The change

`denniz-ft3518-identify.patch`, kernel recipe `r8`. Only for an FT3518 on `oneplus,denniz`; nothing is written to the chip. The packet reader of section 8 and the limit of 1680 rows are unchanged.

1. After reset, read `0xa3` and `0x9f` one at a time, up to 10 times, 100 ms apart. **`54 52` must come three times in a row.**
2. Then the generic identification with its bursts.
3. **The same check again**, in case the bursts upset the chip. Only then the interrupt and the input device.
4. On any failure: no input device, reset active, `VTP` off. Every read is in the kernel log as `ft3518 id`.
5. `chip_id` in the device directory exists only while a chip that passed is in use.

`denniz-touch` and `denniz-ui` (recipe `0.1-r2`) now tell four states apart: `off`, `unbound` (inserted, chip refused), `unverified` (driver without the check) and `on`. User space no longer reads the chip. A good start is stored with the driver's SHA-256 and the boot. `load` needs one, `enable` three from different boots. Records of R6 and R7 do not count, and a failed start deletes them and the autostart.

### Trial files

| | |
| --- | --- |
| Directory | `build-host.example.invalid:~/nord2-work/ft3518-r7-id/touch-try`, with `SHA256SUMS` and `PROVENANCE.txt` |
| `edt-ft5x06.ko` | `LOCAL-ARTIFACT-DIGEST` |
| `denniz-touch`, `denniz-lib.sh` | The new tools, used only from this directory |
| `try.sh` | Checks files, kernel and package version, then runs the new `denniz-touch` with this driver |
| `SHA256SUMS` itself | `LOCAL-ARTIFACT-DIGEST` |

Fits only kernel package `7.3.3-r7`. Installed files stay as they are.

### Trial plan (needs approval; someone with the phone)

The bad start appeared in two of three probes. **Ask for five good starts out of five.** If the fault still came that often, five in a row would happen by chance in about 1 of 240 series; three in a row in 1 of 27. A rarer fault can still slip through.

Before every start: phone cool, SSH works, shell off, touch autostart off.

1. **Start the phone fresh.** Three times through fastboot (docs/R7-MOBILE.md, "Restarting this phone"), and twice after `sudo poweroff`, one minute off, then **Recovery** in the boot menu. Whether `poweroff` really cuts power here is not proven; note what you see.
2. **Copy the directory to `/run/touch-try`** on the phone. Nothing in `/run` survives a restart.
3. **Probe once:**
   ```sh
   cd /run/touch-try
   sudo sh try.sh check       # must end with PASS
   sudo sh try.sh probe       # answer "yes"; must end with PASS
   sudo dmesg | grep -E 'ft3518|edt_ft5x06'    # keep this for every start, good or bad
   ```
4. **Only after PASS:** `sudo sh try.sh test`. Three taps, two fingers once, one slow drag to the bottom. Every contact must end; X stays within 0–1079, Y within 0–1679.
5. **Restart** before the next try. This removes everything.

| Result | Meaning | Next |
| --- | --- | --- |
| `54 52` six times | Good start | Count it |
| Wrong first, then right | The chip needed longer than 300 ms | Count it, keep the log |
| Wrong ten times after reset | Refused; `VTP` must be `disabled` | Stop the series, keep the log, restart |
| Right after reset, wrong before use | The bursts upset the chip | Stop: the generic identification must go on this board |
| Right in the log, but no touch or `malformed` lines | ID and packets fail separately | Stop, keep the log |

**Never try again without a restart, and do not unload the driver.** Stop at 60 °C SoC, 42 °C battery, a changed picture or a lost SSH session.

**What happened instead:** packages `7.3.3-r8` and `0.1-r2` were installed after the trial in section 10. One `probe` and two `load` passed in three different boots before `denniz-touch enable`.

## 10. Why reads are wrong without an error (2026-12-28)

**The touch bus runs too fast in R7: by calculation about 1950 kHz instead of 400 kHz.** Setting the divider gave right IDs and packets in one supervised start; see "Supervised R7 result" below. The FT3518 then has too little time to load each byte and sends its last loaded byte again. The bus sees nothing wrong. The wrong setting is proven from source and computed with the driver's own code; **the exact speed on the phone has not been measured,** but one read was too fast for 400 kHz.

### The clock divider

| | OnePlus `i2c-mtk.c` | Mainline `i2c-mt65xx.c` in R7 |
| --- | --- | --- |
| `clock-div = <5>` in the device tree | Divides, and **writes `0x0404` to `CLOCK_DIV`** (`set_dt_div = 1`) | Divides, but takes the divider as fixed in hardware and **writes `0`** |
| Meant for 400 kHz | 400 kHz | 390 kHz |
| Real speed, if `CLOCK_DIV` is the only divider | As meant | **1950 kHz** |

- The stock device tree read from this phone has `set_dt_div = 1` and `clock-div = 5` for this bus.
- All five mainline chips checked with a programmable divider like this one (MT8183, 8186, 8188, 8192, 8195) say `clock-div = <1>` everywhere. The `5` here was copied from the OnePlus tree.
- `tests/test_i2c0_speed.py` runs the driver's own calculation, assuming a source clock of 124.8 MHz.

**Other buses have the same mistake.** The battery gauge bus asks for 100 kHz and gets about 503 kHz. The MT6360 bus asks for 3.4 MHz, which the calculation cannot reach; it ends at about 650 kHz. Both work, so nothing was changed there.

### The bytes fit

| Seen | Explained by a chip that repeats its last loaded byte |
| --- | --- |
| Doubled bytes in bursts, now and then a missing one | **All 35 recorded bursts.** Correct bursts alone explain fewer than 20 |
| Twice, a second block of eight began with `5a`, which is not that register and was not sent in the first block | It is exactly the next byte the chip had loaded. **A fault in the phone's DMA or FIFO could hardly know it** |
| Single reads of registers in a row were right | The byte loaded ahead is the right one anyway |
| Chip ID: `54` or `0b`, `52` or `01`, in any mix | `0xa3` and `0x9f` do not follow each other. A late chip sends what it loaded after the previous read: register `0xa0` or `0xa4`. This needs `0xa0 = 0b` and `0xa4 = 01`, **which nobody has read yet** |

So the earlier values of `0xa6`, `0xa8` and `0xe3` are not reliable either.

### Possible causes, as listed before the trial

| | Cause | Would be wrong if |
| --- | --- | --- |
| 1 | Bus about five times too fast | Transfers already take as long as at 400 kHz, or IDs stay wrong at a measured 400 kHz |
| 2 | Chip needs more time between address and data. OnePlus waits 10 clocks between transactions (`DELAY_LEN`, with the note "not use 0x02"); mainline uses 2 | IDs and bursts are right after slowing the bus alone |
| 3 | DMA fault. OnePlus uses the FIFO up to 8 bytes, mainline always DMA | The same; it also does not explain `5a` |
| 4 | Another chip or a boot mode | Already unlikely: `54 52` appears in between |

Not the cause: both drivers send register address and read as one combined transfer, with the same lengths, address and DMA channel. Supply, reset level and pins match (section 9).

### Original test (stopped; do not repeat)

The original `tools/i2c0-diag/denniz_i2c0_diag.c` wrote the OnePlus value to `CLOCK_DIV` of this one controller and times every transfer. It starts no transfer, touches no pin, supply or other bus, and refuses if the setup differs from what is described here. The trial touch driver of section 9 is unchanged, with its strict ID check.

| | |
| --- | --- |
| Directory | `build-host.example.invalid:~/nord2-work/i2c0-diag/touch-i2c`, for kernel package `7.3.3-r7` only |
| `denniz_i2c0_diag.ko` | `LOCAL-ARTIFACT-DIGEST` |
| `edt-ft5x06.ko` | `LOCAL-ARTIFACT-DIGEST`, as in section 9 |
| `SHA256SUMS` itself | `LOCAL-ARTIFACT-DIGEST` |

**Needs approval; someone with the phone. One start, one probe.** Phone cool, SSH works, shell and touch autostart off.

1. Start fresh through fastboot (docs/R7-MOBILE.md, "Restarting this phone"). Copy the directory to `/run/touch-i2c`.
2. ```sh
   cd /run/touch-i2c
   sudo sh try.sh check       # must end with PASS
   sudo sh clock.sh look      # powers and changes nothing; must end with PASS
   ```
   Expect `CLOCK_DIV 0000` and a speed near 1950000 Hz "if not" divided. **On STOP, keep the output and end here:** the explanation is then wrong or incomplete.
3. ```sh
   sudo sh clock.sh apply     # must end with PASS and "CLOCK_DIV is now 0404"
   sudo sh try.sh probe       # answer "yes"
   sudo sh clock.sh show      # keep this output, good or bad
   ```
4. Look at the line `bb w1 r22` and the chip ID reads. If the probe failed there is no `bb` line; use the `a3` and `9f` lines.

| Time for `bb w1 r22` | Time for `a3 w1 r1` | Chip ID | Meaning |
| --- | --- | --- | --- |
| 560 µs or more | 90 µs or more | Right six times | **Cause 1 confirmed for this start.** Go to step 5 |
| No line | 90 µs or more | Wrong | The bus is slow enough and speed is not the whole cause. Next: cause 2 |
| Less than 300 µs | Less than 90 µs | Any | The write did not slow the bus. Cause 1 is wrong, or the divider works in another way |

   A 400 kHz bus cannot be faster than these limits; at 1950 kHz the bits alone take about 120 µs and 20 µs.
5. Only after a pass, compare burst and single reads:
   ```sh
   echo 4 | sudo tee /sys/module/edt_ft5x06/parameters/ft3518_trace
   # tap once in the middle of the usable area
   sudo dmesg | grep 'ft3518 0'
   ```
   All ways of reading the same packet must agree. Doubled bytes at a measured 400 kHz speak against cause 1.
6. Restart. This undoes everything.

**Stop and restart** at a changed picture, a lost SSH session, a stopped script, 60 °C SoC or 42 °C battery. Do not probe twice in one start, and do not unload the touch driver.

### Follow-up: measure the low field

The R7 phone log showed `CLOCK_DIV 0000` before the write and `CLOCK_DIV is now 0004` afterwards. The original module rejected that readback, wrote zero back, and stopped before timing any transfers. This confirms the upper bits did not stick, not that the low field divides the clock.

The revised module writes only `0x0004` and checks exact readback. The bundle is `build-host.example.invalid:~/nord2-work/i2c0-diag-low.mo1buR/touch-i2c-low`, with `SHA256SUMS` hash `LOCAL-ARTIFACT-DIGEST`. Built against R7 with `W=1` and `-Werror`; the register readback and refusal paths pass in simulation.

With someone at the phone, use two fresh starts and the stop limits above. Copy the revised bundle into `/run/touch-i2c-low` after each restart. After `sudo sh try.sh check`, run `sudo sh clock.sh time` on the first start (`CLOCK_DIV` stays `0000`) and `sudo sh clock.sh apply` on the second (must read back `0004`). On each start, run `sudo sh try.sh probe` once and collect `sudo sh clock.sh show`, even if the probe fails. Compare the timings for the same `a3 w1 r1` and `9f w1 r1` transfers across both starts, then compare the IDs. A readback of `0004` alone is not a pass. If the divided probe passes, verify packet agreement and real contacts and releases in the usable area. Restart to undo the trial; do not unload the touch driver.

### Supervised R7 result

Two fresh starts on 2026-12-28, one probe each, same modules. Raw output: `data/records/trial-r7-clock.txt`. Times are elapsed driver times including overhead, **not direct SCL measurements**.

| | Start A | Start B |
| --- | --- | --- |
| `CLOCK_DIV` readback | `0000` | `0004` |
| Chip ID | 5 of 10 reads `54 52`; the others `0b 01` (4) and `0b 52` (1). Refused, `VTP` off | 6 of 6 reads `54 52`. Accepted |
| `a3 w1 r1` | 110–279 µs (10 reads) | 161–363 µs (6 reads) |
| `9f w1 r1` | **51**–284 µs (10 reads) | 123–365 µs (6 reads) |
| `bb w1 r22` | Not reached | 817 µs (1 read) |
| Interrupts in 3 s without touch | Not reached | 0 |

- **Speed:** 51 µs in start A is too short for this read at 400 kHz (at least 90 µs). In start B every time is above its 400 kHz limit. Most single reads overlap between the starts, so they do not give an exact speed.
- **Packets, start B:** four packets from the first taps, each read four ways (singly, by 8, 15 and 63 bytes at once). All bytes agree where the reads overlap. Start A gave no packets; the doubled bytes are from earlier starts.
- **Events, start B:** two taps gave two contacts, each with one press and one release about 0.15 s later, at (590, 796) and (562, 815). An earlier capture ended without any event.
- Afterwards the phone was restarted into normal R7: both modules absent, touch autostart off. Nothing was flashed.

**Cause 1 is confirmed for this start,** by the criteria set before the test. **Limits:** one start per setting, and good IDs had also appeared by chance before the change. Repeated starts, a recorded drag, two fingers and corners were tested later, on R8 (below).

### Permanent fix (R8)

`denniz-touch.patch` sets `clock-div = <1>` for `i2c0` only, so mainline computes the divider and timings together. The driver computes about 403 kHz in the offline test. The changed device tree requires a new `boot.img`, `make verify`, and separate approval to flash `recovery`. The R8 build passed `make verify`, and was installed and flashed on 2026-12-28; its boot image contains the corrected Denniz DTB. The R7-to-R8 upgrade and R8-to-R7 rollback passed in QEMU. The R8 package signing key differs from R7's, so its public key is included in the upgrade bundle and must be copied to `/etc/apk/keys` before the upgrade. See [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 6 for the build ID, hashes, R8 boot-image check and phone steps.

### Supervised R8 result

Four starts on 2026-12-28 with the installed driver and no test module. Raw excerpts: `data/records/trial-r8.txt`. All values: [R8-MOBILE.md](R8-MOBILE.md).

| | Result |
| --- | --- |
| Chip ID | `54 52` in 6 of 6 reads in each start. Raw reads are kept for starts 1 and 4; starts 2 and 3 are from the session report |
| Events, starts 1 to 3 | 22 contacts, all ended, X 67–1023 and Y 28–1676. Two fingers and one drag in each start; all four corners of the usable area in start 3 |
| Bad packets | No `malformed` line in the kernel log of start 4; none in starts 1 to 3 according to the session reports |
| Autostart | On since start 3; verified with one restart |
| Phosh, software drawing | About 3 minutes; the owner confirmed unlock, app list, opening an app, keyboard, scrolling and home |

**The fix holds in four starts.** R6 and R7 had misread the ID in several.

**The transfer times were not measured on R8,** although this plan asked for it before autostart. `tools/i2c0-diag` accepts only R7 with `clock-div = 5`, so it needs a change first. The speed of about 403 kHz is still only computed.

[opk]: https://github.com/OnePlusOSS/android_kernel_oneplus_mt6893/tree/LOCAL-ARTIFACT-DIGEST
[opm]: https://github.com/OnePlusOSS/android_vendor_mediatek_kernel_modules_mt6893/tree/LOCAL-ARTIFACT-DIGEST
[ft3518]: https://github.com/torvalds/linux/commit/LOCAL-ARTIFACT-DIGEST
