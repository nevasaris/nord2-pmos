# OnePlus Nord 2 5G (`oneplus-denniz`)

> **Local device wiki · 2026-12-25 UTC.** This page follows the layout of a Nura device page. It describes one local port and is not an official support or installation page.

[Hardware support](#hardware-support) · [Flash mode](#flash-mode) · [Bootloader](#bootloader) · [Installing](#installing) · [Known issues](#known-issues) · [See also](#see-also)

## Device information

| | |
| --- | --- |
| Manufacturer | OnePlus |
| Model | Nord 2 5G, DN2101 / DN2103 |
| Device codename | `oneplus-denniz` |
| Released | 2021 |
| Type | Handset |
| Original software | Android 11 (OxygenOS / ColorOS); Android 13 available for some variants |
| Architecture | `aarch64` |
| Chipset | MediaTek Dimensity 1200-AI (MT6893) |
| CPU | 1 × Cortex-A78 at up to 3.0 GHz, 3 × Cortex-A78 at up to 2.6 GHz, 4 × Cortex-A55 at up to 2.0 GHz |
| GPU | Mali-G77 MC9 |
| Display | 1080 × 2400 Fluid AMOLED, 90 Hz |
| Storage | 128 / 256 GB UFS 3.1 |
| Memory | 6 / 8 / 12 GB, depending on variant |
| Local test device | EU DN2103, 128 GB-class UFS, about 6.84 GiB RAM visible to Linux, damaged panel |
| Tested bootloader | Unlocked, OxygenOS 11 A.20 |

## Port information

| | Local status |
| --- | --- |
| Boots | **Yes, RAM trial only.** Nura/postmarketOS v26.12 booted from a USB-loaded RAM rootfs. |
| Kernel | Linux `7.3.3-geef0384d9c17` in the booted trial, from an MT6891-Mainline fork plus Denniz patches. Not an unmodified upstream kernel. |
| Packages | `linux-oneplus-denniz` 7.3.3-r1, `device-oneplus-denniz` 0.3 and the local-only `firmware-oneplus-denniz-private`. Persistent install boots from `recovery` with root in `userdata`. |
| Prebuilt images | No published images. Private trial images are not installation media. |
| Persistent installation | **Yes, on this unit.** Boot image in `recovery`, root in `userdata`. SSH key login, NTP time sync, LVTS mode 3 and the fastboot handoff module verified. |
| Target UI | None (headless). |
| Tested variants | Only the EU DN2103 above. DN2101, other revisions, and newer bootloaders are untested. |
| Official status | The [Nura device page][official-device] currently lists **booting: no** and **packaged: no**. The private RAM trial does not change those entries. |

## Hardware support

This table describes the **booted RAM trial**, not the packaged port or the earlier bring-up author's handset. **Yes** means exercised; **Partial** means limited operation or enumeration only; **No** means no usable endpoint was observed in this build; **Untested** means no functional result is recorded. **N/A** means the device lacks that feature.

| Feature | Status | Notes |
| --- | --- | --- |
| Fastboot / flashing | Yes | A test image was written to `recovery` and booted on this handset. `fastboot boot` is not a usable test path on this LK. Flashing `userdata` with the packaged image is untested. |
| USB networking | Yes | USB ECM and key-authenticated SSH worked. USB ACM was available for private diagnostics. |
| Internal storage | Partial | UFS controller and three LUNs enumerated. Persistent root, filesystem writes from the new port, and updates are untested. |
| SD card | N/A | No microSD slot. |
| Screen | Partial | Portrait console via LK framebuffer and `simpledrm`. Native panel driver, brightness, and refresh control unverified. The test panel has damaged rows; its crop is not a device default. |
| Touchscreen | No | No touchscreen input node. The exact controller on the test unit is not established. |
| Buttons | Partial | Power and volume input nodes were present; events and wake behavior were not exercised. |
| 3D acceleration | Partial | Panfrost bound and exposed a render node. No rendering test on the trial build. |
| Wi-Fi | Yes | Persistent install, device package 0.3: NetworkManager on `wlan0`, 2.4 GHz and 5 GHz (channel 36, 702 Mbit/s TX), DHCP, IPv4 ping, DNS. Firmware and calibration come from a local-only package built from this unit's backup. Regulatory domain is still world (`00`). |
| Bluetooth | Partial | `hci0` present; the per-unit address loads from the private firmware package. BlueZ installed; scan and pairing not tested. |
| Battery | Partial | Gauge reported charge, state, and temperature. Charging, limits, and cutoff behavior are not verified. |
| CPU frequency scaling | No | No CPUFreq policies; MT6893 MCUPM CPUFreq disabled in this config. |
| SoC temperature / cooling | No | Only the battery-gauge thermal zone was exposed. The LVTS module was not loaded. |
| Audio / microphone | No | No usable ALSA card or audio endpoint. |
| Cameras | No | No usable camera or media capture node. |
| Camera flash | Untested | No functional result. |
| GPS / GNSS | Untested | No functional result. |
| Mobile data | No | No usable modem or WWAN endpoint. |
| SMS | No | No usable modem endpoint. |
| Calls | No | No usable modem endpoint. Do not rely on this build for calls, including emergencies. |
| USB OTG / host mode | Untested | USB device mode worked; host peripherals, role swaps, and negotiated PD were not verified. |
| NFC | Untested | No functional result. |
| Fingerprint reader | Untested | No functional result. |
| Accelerometer / magnetometer | Untested | No motion or heading result. |
| Ambient light / proximity | Untested | No functional result. |
| Haptics | Untested | No functional result. |
| Full disk encryption | Untested | No persistent install tested. |
| Suspend / resume | Untested | CPU idle counters are not evidence of system suspend. |
| Power off | Untested | Earlier bring-up reported that Linux poweroff does not cut power. |
| Reboot to fastboot from Linux | Partial | Works with the out-of-tree [test module](FASTBOOT-HANDOFF.md), which sets the MT6359 RTC fast-boot flag the stock kernel uses. Not built into the kernel yet. |
| Free software bootloader | No | Uses the stock MediaTek preloader and LK. |

## Flash mode

The [Nura device page][official-device] documents selecting **Fastboot** with **Volume Down** from the boot menu. The local trial used fastboot on the already-unlocked OxygenOS 11 A.20 baseline. `fastboot devices` can confirm that the host sees the phone without writing to it.

The tested boot image uses Android header v2 and fits the 128 MiB `recovery` partition. LK reads a stock DT table and a separate recovery DTBO; the Linux kernel has its own embedded Denniz DT. Do not infer the layout from another OnePlus model.

## Bootloader

The local test unit was already unlocked on OxygenOS 11 A.20. The [Nura device page][official-device] describes the stock unlock flow and notes that OxygenOS 13 must first be downgraded to OxygenOS 11; OxygenOS 12 is not tested there. Unlocking erases internal storage. This port has no validated unlock or downgrade procedure for other firmware versions.

## Installing

**No validated installation procedure yet.** The [first-boot runbook](FIRST-BOOT.md) is a supervised test for this handset, not a general install guide. It uses `recovery` for the boot image and `userdata` for root, erases all Android user data, and accepts backed-up TWRP as the fallback. There is no verified stock restore. See the [local build instructions](../README.md#build-on-108010) to reproduce the images.

## Known issues

- **Not safe for unattended operation.** SoC thermal monitoring, CPUFreq, and charging behavior still need supervised validation. The first headless release also requires repeatable cold boot, USB SSH, and Wi-Fi with automatic time sync.
- **Clock and Wi-Fi setup are incomplete.** The RTC returned an incorrect year, no automatic time sync was active, and factory Wi-Fi calibration is not part of the packages.
- **Recovery may not persist after Android boots.** The trial notes record Android replacing the recovery image after a normal Android boot.
- **Display testing is limited by the damaged panel.** No claims about normal display or touch operation on an undamaged unit.

## See also

- [OnePlus Nord 2 5G on the Nura wiki][official-device] — model specifications and stock bootloader notes.
- [Local port repository](../README.md) — package sources, build host, and validation procedure.
- `STATUS.md` and `HANDOVER.md` in the separate trial directory — per-build evidence and earlier results.

[official-device]: https://wiki.nura.eco/wiki/OnePlus_Nord_2_5G_(oneplus-denniz)
