# DN2103 A.20: bootloader reboot from Nura

**Status: verified on 2026-12-26.** With the test module loaded, `systemctl reboot --force --reboot-argument=bootloader` from Nura reached LK fastboot: the host saw one device, `is-userspace: no`, `product: oplus6893`, `partition-size:recovery: 8000000`. No new boot image is required to investigate it. Preserve the working `recovery` and `userdata`.

## Evidence

- The config embedded in the saved A.20 `boot.img` enables `MTK_WATCHDOG_COMMON_V2`, `MTK_PMIC_CHIP_MT6359P`, `MTK_RTC`, `MT6358_MISC`, and `RTC_DRV_MT6358`. The last option matters: the [vendor RTC Makefile](https://github.com/OnePlusOSS/android_kernel_oneplus_mt6893/blob/48f1797695e24d46986a7c87dd91dd21cbf8c342/drivers/misc/mediatek/rtc/Makefile#L16-L50) excludes the legacy `mtk_rtc_common.c` implementation. Use the MFD misc driver, not the legacy RTC or generic watchdog example.
- Stock `arch_reset("bootloader")` calls `rtc_mark_fast()` and `wd_sw_reset(0)` ([restart handler](https://github.com/OnePlusOSS/android_kernel_oneplus_mt6893/blob/48f1797695e24d46986a7c87dd91dd21cbf8c342/drivers/watchdog/mediatek/wdk/wd_api.c#L659-L720)). The [selected misc driver](https://github.com/OnePlusOSS/android_kernel_oneplus_mt6893/blob/48f1797695e24d46986a7c87dd91dd21cbf8c342/drivers/mfd/mt6358-misc.c#L708-L717) uses a masked update of `RTC_PDN1` bit 13, then commits the write. It does not replace the entire register.
- The saved device tree reports the vendor misc base as `0x580`; vendor PDN1 is offset `0x34`, hence PMIC register `0x5b4`, mask `0x2000`. In Nura the MFD RTC resource starts at `0x588`, so the **same register is offset `0x2c`**. The commit register likewise corresponds to vendor `+0x42` / Nura `+0x3a`. These are **PMIC regmap addresses**, not CPU physical addresses.
- On this handset the saved bootloader log contains a preloader read of `pdn1 = 0x2000`, a later LK read of `pdn1 = 0x0` with the same adjacent RTC values, and an LK fastboot-mode message. This is evidence that the stock boot chain consumed the flag on a successful transition; it does not establish that a failed transition will clear it.
- The [stock watchdog-v2 reset path](https://github.com/OnePlusOSS/android_kernel_oneplus_mt6893/blob/48f1797695e24d46986a7c87dd91dd21cbf8c342/drivers/watchdog/mediatek/wdt/common/wdt_v2/mtk_wdt_v2.c#L587-L730) clears the bypass-power-key flag for mode 0, selects hardware reset, and disables the PMIC wrapper immediately before the software reset. Nura's `mtk_wdt_restart()` does not reproduce this sequence. A standalone RTC marker is therefore a hypothesis, not a proven fix.
- Live read-only SSH check: `7.3.3-oneplus-denniz`, `rtc0` bound to `mt6397-rtc` under the MT6359 PMIC, compatible `mediatek,mt6358-rtc`, module loading enabled, module signing and symbol versioning disabled. LVTS mode remained `3`.

## Temporary-module assessment

**Read-only probe completed on the running DN2103.** The RTC resource in `/proc/iomem` was `0x588–0x5c3`; the vendor base property was `0x580`. The live `10026000.pwrap` debugfs regmap identified itself as `mt-pmic-pwrap`, range `0-fffe`. Using the packaged driver's 16-bit, stride-2 format, a seek and single-row read returned `05b4: 0000`: **the fastboot flag was clear**. LVTS mode was `3`, uptime 785 seconds. This used the existing regmap read interface; no temporary module, register write, or reboot was needed. It verifies the baseline, not a transition to fastboot.

A temporary handoff module built against the exact kernel remains feasible in principle. No write on module load, no raw MMIO, no watchdog override. Stop on a mismatch, read error, or an already-set flag. Do not copy the installed module ABI from the older RAM trial.

A later write-capable test needs a separate decision: register a callback only for the explicit `bootloader` request while the RTC is still usable, preserve unrelated bits, handle commit/readback failures, and account for differences in the final reset. A reboot notifier returning an error is not itself a guarantee that Linux cancels a reboot. Without a verified independent recovery route, a persistent marker followed by a failed reset could still strand the phone. Do not autoload a test module or perform a live trial as part of a diagnostic check.

Acceptance: the host sees `fastboot devices`, `fastboot getvar is-userspace` returns `no`, `product` is `oplus6893`, and the handset can return to the existing Nura recovery image without reflashing. SSH loss alone is not success.

## Test module

Source: [`denniz_fastboot_handoff.c`](../device/testing/linux-oneplus-denniz/denniz_fastboot_handoff.c). Built on the build host against the pinned tree with the phone's exact `/proc/config.gz` (identical `.config` after `olddefconfig`), GCC 16.2.0 from the pmbootstrap cache. `vermagic` matches the installed `lvts_thermal` module; all 17 imported symbols are exported by the running kernel. SHA-256 `a3eae3534deb3c45454ed6683a7b8b99aad52e6bfcc6a7f1cd04c6e581fb110e`; copied to `~/denniz_fastboot_handoff.ko` on the phone.

Behaviour: refuses to load unless the machine is `oneplus,denniz`, `rtc0` is bound to `mt6397-rtc` at base `0x588` with the MT6358 commit register, and `RTC_FAST_BOOT` is clear. Loading only reads. On a restart with command exactly `bootloader` it sets bit 13 under the RTC driver's lock, commits it, reads it back and logs the result. Any other reboot is untouched. Not autoloaded; `rmmod` disarms it.

Residual risk: Nura's watchdog reset differs from the stock sequence. Evidence suggests the bootloader clears the flag when it consumes it, but if LK hangs in its fastboot path the hardware watchdog should return to `recovery` (seen in the earlier bring-up); a persistent loop has not been ruled out.
