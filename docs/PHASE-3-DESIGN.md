# Phase 3 design: charger evidence and LVTS fix

Offline follow-up to [PHASE-3.md](PHASE-3.md), 2026-12-27. **Nothing here has been implemented or tested**, and the phone was not contacted.

## Summary

- **Charger: identified, but its live settings are unknown.** OnePlus source puts an MP2650-family charger on `i2c11` at `0x5c`, with a two-cell pack. The **vendor** normal charge limit is **4.435 V per cell (8.87 V pack)**. No charger register has been read on this unit; see the vendor-versus-live table in 1.5.
- **The charger may not enforce battery temperature itself.** One OnePlus setup path turns its temperature input off and leaves the job to software. This port has no such software.
- **LVTS: a likely cause was found, not proven.** OnePlus filters four samples per reading. This port acts on **one unfiltered sample**, so a single bad value can raise a false alarm. Evidence for and against is in 2.2.
- **Fix:** restore the vendor sampling, then replace the "3 of 5 reads" check with one that separates *hot*, *not hot* and *unknown*. Keep mode 3. Do not turn the direct hardware reset back on yet.
- **Next decision:** approve writing the LVTS patch and its offline tests. No device access is needed for that step.

### Corrections to docs/PHASE-3.md

- **Immediate registers reading `0000` are not evidence of a zero sample.** The driver runs these controllers in filtered mode and does not start immediate measurements. A zero sample is still plausible, for the reasons in section 2.
- **Fix 4, a hardware reset for the CPU domain, was ranked too early.** Zero CPU-domain interrupts in 20.5 h still allows up to about one false reset every 7 h (95% bound). See section 2.6.

## Sources

| Tag | Source | Revision |
| --- | --- | --- |
| **OP-R** | [OnePlusOSS/android_kernel_oneplus_mt6893][opr], Android 11 | `48f1797695e24d46986a7c87dd91dd21cbf8c342` |
| **OP-T** | Same repository, branch `oneplus/mt6893_t_13_nord_2_5g` | `634e3bd86b7e384235b34ff5fbd3b5b97a7dad7a` |
| **BASE** | [MT6891-Mainline/linux][base], this port's kernel base | `b47fa6cd6f7cc99ef54b6b2712ff4c872eb72439` |
| **PORT** | `device/testing/linux-oneplus-denniz/denniz.patch` | This checkout, `REWRITTEN-COMMIT` |
| **COMM** | Community device trees: [SakilMondal][sm], [nattolecats][nl] | `e82166614d46`, `fa267cc70b3e` |

**Provenance check (offline):** every OP-R and OP-T file cited here matches, by git blob hash, the file at the stated path in the GitHub tree listing for that commit. The reconstructed PORT driver is exactly the BASE `lvts_thermal.c` plus the PORT patch hunk. The BASE file itself and the COMM files were not hash-checked against their repositories.

Short names used below:

- `charger.dtsi` = OP-R `arch/arm64/boot/dts/mediatek/oplus6893/common/oplus6893_20817_charger.dtsi`
- `mp2650.c`, `mp2650.h` = OP-R `drivers/power/oplus/charger_ic/oplus_mp2650.{c,h}`
- `oplus_charger.c` = OP-R `drivers/power/oplus/oplus_charger.c`
- `vendor LVTS` = OP-R `drivers/misc/mediatek/thermal/mt6893/src/mtk_lvts_tc.c`

---

## 1. Charger

### 1.1 Does this source describe a DN2103?

**Yes, with one community link in the chain.**

| Step | Evidence | Strength |
| --- | --- | --- |
| DN2103EEA is project **20831** | COMM, both `libinit/init_oneplus_denniz.cpp` (lines 13–16 and 14–17) | Two community trees that share code |
| Project 20831 uses the 20817 board files | OP-R `oplus6893/20817/common/20817_common.dtsi:18`: `match-projects = <20817 20827 20831>` | Official |
| Those board files include the charger file | OP-R `oplus6893_20817.dts:25,36` | Official |
| Android 13 source agrees | OP-T `cust_mt6893_oplus_charge_20827.dtsi:163,2343–2351`: same charger, address and cell count. Its board file `oplus6893_20827.dts:334` also lists 20831 | Official |
| Two-cell boards use the MP2650 driver | OP-R `oplus_battery_mtk6893R.c:6834–6851`: `vbatt_num == 1` uses MT6360 operations, otherwise `oplus_get_chg_ops()`, which returns the MP2650 operations (`mp2650.c:2001`) | Official |

This unit's own project number has not been read. Its gauge (bq28z610 on `i2c7`) and pack voltage match these files.

### 1.2 Identity, bus and address

| Item | Finding | Source |
| --- | --- | --- |
| Compatible | `oplus,mp2650-charger` | `charger.dtsi:2269` |
| Bus and address | `i2c11`, **`0x5c`**, 100 kHz | `charger.dtsi:2262–2270` |
| Driver included in the build | `CONFIG_OPLUS_CHARGER_MTK6893=y` selects `oplus_mp2650.o` | OP-R `oplus6893_defconfig:387`, `charger_ic/Makefile:107` |
| OTG enable pin | GPIO 129 | `charger.dtsi`, same node |

**Exact chip: not certain.** Driver comments mention an "MP2762A" ripple problem and "mp2762" damage (`mp2650.c:1305,1601`), so the driver serves more than one part. The probe does not check a chip ID. Treat it as *MP2650-compatible* until register `0x15` is read.

**In this port,** `i2c11` is at `0x1101a000` (BASE `mt6893.dtsi:5810`). The BASE node has no `status` property, so it is enabled, and the patch changes only its clock (PORT lines 4093–4095). The earlier live session reported eight I2C adapters; that count was not rechecked here. The Linux adapter number for `i2c11` is not known, and the charger has no node.

### 1.3 Pack topology

**Two cells in series.** This is board-specific:

- `qcom,vbatt_num = <2>` (`charger.dtsi:131`), battery name `BLP861` (`:300`), 4500 mAh typical (`:47`).
- OnePlus multiplies the gauge capacity by the cell count (`oplus_charger.c:1313–1314`). The live design value of 2220 mAh becomes 4440 mAh, close to the rated 4500.
- The live pack reads about 8.6 V.

**Unit trap:** device-tree voltages are **per cell**; the driver receives pack voltage and halves it (`oplus_charger.c:3239`, `mp2650.c:776–805`). The gauge in Linux reports the **pack**.

### 1.4 Stock charge limits

All from `charger.dtsi`. Voltages are millivolts per cell, currents are milliamps.

| Battery temperature | Voltage per cell | Pack | Ordinary charger current | Lines |
| --- | --- | --- | --- | --- |
| Below −2 °C | Charging stopped by software | – | – | 51 |
| −2 to 0 °C | 3980 | 7.96 V | 300 | 51–53 |
| 0 to 16 °C | 4435 | 8.87 V | 1100 | 55–76 |
| **16 to 45 °C** | **4435** | **8.87 V** | **1100** | 80–82 |
| 45 to 53 °C | 4130 | 8.26 V | 600 | 86–88 |
| Above 53 °C | Charging stopped by software | – | – | 93 |

- **Units:** temperatures are tenths of a degree. The two coldest values are stored as positive numbers and negated in code (`oplus_charger.c:1854–1873`).
- **Other normal settings:** termination 120 mA (`:44`), recharge drop 100 mV (`:45`), software-full 4385 mV (`:107`), software over-voltage step-down 4445 mV (`:124`), time limit 63,360 s (`:111`).
- **Do not use 4500 mV.** It appears only in the fast-charge finishing stages (`:156–183`), which depend on software supervision.
- **Rounding:** register `0x04` has 12.5 mV steps, so 4435 mV becomes **4425 mV per cell, 8.85 V pack** (`mp2650.h:98–101`).

**These are stock limits for a new pack.** This one has 1311 cycles and 89% of its design capacity. Stock values are an upper bound, not a recommendation.

### 1.5 Vendor limits versus live readings

| Quantity | Vendor value (source only) | Verified live on this unit |
| --- | --- | --- |
| Charge voltage limit | 4435 mV per cell normal (4425 after rounding), 4500 mV in fast-charge stages; chip default 4200 mV per the header | **Not read.** Only indirect: gauge pack voltage 8.734–8.738 V (4.367–4.369 V per cell) during one ~100 mA top-up |
| Charge current limit | 1100 mA ordinary, 2000 mA PD/QC, 600 mA at 45–53 °C | **Not read.** Gauge showed 95–104 mA once |
| Battery temperature cutoff | Software only: stop below −2 °C and above 53 °C | **None in Linux.** Chip input state unknown (1.8) |
| Watchdog | 40 s, kicked by Android | Unknown |
| Chip safety timer | Turned **off** by stock init (`mp2650.c:1821`, `:761–767`) | Unknown |
| Input | — | 4.91 V, default USB power, no PD contract |

The vendor header gives a chip default of 4.2 V per cell (8.40 V pack). The gauge reported **8.738 V** while charging, or 4.369 V per cell. At about 100 mA, internal resistance can explain only tens of millivolts. **[Inference]** If the header default is right, something has already programmed a higher limit, most likely the bootloader or an earlier Android boot. Stock code writes several values in turn: 4.2 V in its register-by-register reset (`0x4E` to `0x04`, `mp2650.c:1287`), then 4500 mV during init (`:1815`, `oplus_wireless.h:97`), then the temperature-band value (normally 4435 mV, written as 4425 mV) when charging is configured (`oplus_charger.c:3239`). Which one survived is unknown.

**This is the most important unknown.** One read of register `0x04` would settle it.

### 1.6 Watchdog

| Question | Answer | Source |
| --- | --- | --- |
| Chip default | Off, per the vendor header | `mp2650.h:216–217` |
| Stock setting | 40 s, set at the end of init | `mp2650.c:1797–1860` |
| Who resets the timer | The Android charging loop, except during fast charging | `oplus_charger.c:6546–6549` |
| Fault flag | Register `0x14`, bit 7 | `mp2650.h:448–450` |
| **What happens when it expires** | **Unknown.** Not stated in the source | Needs the datasheet |
| Related: chip charge safety timer | Header default on (12 h); stock init turns it off | `mp2650.h:206–214`, `mp2650.c:1821` |

Nothing in this port services the timer. It is either off, or it has expired and the chip has done whatever it does. Do not assume that expiry stops charging.

### 1.7 Stopping a charge

| Action | Register | Vendor function |
| --- | --- | --- |
| Stop charging | `0x08` bit 4 = 0 | `mp2650_disable_charging`, `mp2650.c:973` |
| Run from the battery despite USB | `0x08` bit 3 = 1 | `mp2650_suspend_charger`, `:1119` |

OnePlus uses both for its "do not charge" command (`oplus_charger.c:742–744`). Hazards when reusing this code:

- **Register `0x08` also holds** full reset (bit 7), watchdog kick (bit 6), OTG boost (bit 5), a temperature-compensation select (bit 2) and battery switch control (bits 0–1). Never write a fixed value to it.
- **Failures can be hidden.** Disable returns success without writing when the driver is marked suspended (`mp2650.c:980–983`). The suspend function ignores bus errors (`:1119–1135`).
- **Poweroff does not stop charging.** The shutdown hook only turns OTG off (`:2480–2483`).
- **The stock probe writes immediately.** It resets the chip, sets 4500 mV, turns off the chip's safety timer and enables charging (`:1797–1860`, called from probe at `:2320`). **Do not port it.**

### 1.8 Battery temperature protection may be off in the chip

The vendor's register-by-register reset writes `0x36` to register `0x0A` (`mp2650.c:1293`, in `mp2650_reset_charger`). By the header's own definitions, bits 5–4 = `11` **disable the temperature input** (`mp2650.h:242–246`). The first reset after probe is a full chip reset instead (`:1274–1281`), where the header says the input is on (JEITA mode).

The register-by-register path is not rare. Stock `hardware_init` runs it on every call after the first, and stock calls `hardware_init` again from the battery driver's probe (`oplus_battery_mtk6893R.c:6888`) and whenever charging is turned on (`oplus_charger.c:3533`). **[Inference]** After a stock Android session that charged, the temperature input was most likely off. Nothing else in the driver writes `0x0A`.

So this phone's state depends on what ran last before Linux, including the bootloader, whose code is not public. Until register `0x0A` is read, **assume no hot-battery cutoff**.

### 1.9 Telemetry first: proposal

A new, small, **read-only** driver. It would have no write function, no probe-time setup, no interrupt and no OTG pin control.

| Report | Register | Conversion | Confidence |
| --- | --- | --- | --- |
| Charge voltage limit | `0x04` bits 6–1 | 3712.5 + 12.5 × code, mV per cell | Vendor code |
| Charge current limit | `0x02` | 50 mA × code | Vendor code |
| Termination, pre-charge | `0x03` | Termination: 100 mA × low nibble. Pre-charge: report raw only | Vendor code for termination. For pre-charge, the code writes `mA ÷ 60 + 1` (`mp2650.c:831–833`), which does not match the header's 400 mA default |
| Enable, suspend, OTG | `0x08` bits 4, 3, 5 | Flags | Vendor code |
| Watchdog, timer, termination enable | `0x09` | Bit fields | Vendor code |
| Temperature input mode | `0x0A` bits 5–4 | `11` = off | Vendor header |
| Status, faults | `0x13`, `0x14` | Bit fields | Vendor header |
| Chip revision | `0x15` | Raw value | Vendor header |
| Input voltage, current | `0x1C–0x1F` | 25 mV and 6.25 mA per step, bits 15–6 | Vendor code |
| Battery voltage, charge current | `0x16–0x17`, `0x1A–0x1B` | 12.5 mV and 12.5 mA per step | Header only: **pack or cell not stated**; compare with the gauge |

Rules:

- Read only registers `0x00–0x29`. The stock driver's register dump reads `0x00–0x22` plus `0x48–0x49` on every sixth call (`mp2650.c:1670–1700`, `mp2650.h:26–28`); the header marks `0x13–0x29` as read-only.
- Report raw values beside converted ones. On a bus error, report *unknown*, never zero.
- Whether reading `0x14` clears its faults is unknown. Log the first value.
- **Never scan the bus.** Address only `0x5c`, after confirming that the adapter belongs to `1101a000.i2c`.

**Quicker alternative:** `CONFIG_I2C_CHARDEV=y` is already set (PORT line 6423). A person with sudo could read registers `0x04`, `0x08`, `0x09`, `0x0A`, `0x13`, `0x14` and `0x15` with no kernel change. It needs approval for sudo, and possibly installing `i2c-tools`. This is the fastest way to answer 1.5 and 1.8.

Charge control should be a later, separate design with write-then-read-back checks.

### 1.10 Charger evidence still missing

| Gap | Status |
| --- | --- |
| MP2650 datasheet: watchdog expiry, true defaults, read-to-clear bits | Public copy could not be retrieved: the distributor returned a web page instead, and a second search candidate timed out |
| Exact chip on this board | Needs register `0x15` or the chip marking |
| Bootloader's charger settings | Not in the public kernel source |
| This unit's project number and stock device tree | Probably in the private backup. **Not opened; needs your permission** |
| Cell maker's limits for BLP861 | Not found |

---

## 2. LVTS false alarms and missed overheating

### 2.1 What differs from the vendor

| Setting | This port | OnePlus |
| --- | --- | --- |
| Filter per sensor | `0`: **one sample** (BASE `lvts_thermal.c:70,1222–1224`) | `0x492`: four samples, drop highest and lowest, average two (`vendor LVTS:1475–1528`) |
| Sampling intervals | All `0` (BASE `:66–69`) | Period unit 12, other intervals 1 (`vendor LVTS:116–206`) |
| Zero reading | Ignored during confirmation, but **reported as 280 °C** by normal reads | Software reads replace it with a 26 °C placeholder (`:1704–1722`). The comment blames hardware init not yet finished and says zero would otherwise trigger a software reset |

The project's own filter description confirms the meaning of `0x492` (code `010` per sensor). The order of the vendor interval fields is inferred from names and comments and should be checked against its header before coding. OP-T uses the same filter.

### 2.2 Bad samples

| Raw value | Decodes to | Effect |
| --- | --- | --- |
| `0x0000` | 280 °C | Looks hot. **Can trip the alarm** |
| `0x8a93`, `0x8960` (GPU calibration words) | −262, −257 °C | Look cold. **Can hide real heat** |
| Normal range, −40 to 130 °C | `0x51e3` to `0x2672` | Usable |

**Most likely cause [inference]:** a single zero sample reaches the comparator, because no filter removes it.

| Evidence | Direction |
| --- | --- |
| This port uses no filter and zero intervals (PORT driver, unchanged from BASE `:66–70`); OP-R and OP-T both use `0x492` and non-zero intervals | Supports |
| The vendor driver special-cases zero readings (`:1704–1722`) and has a debug switch named `DUMP_LVTS_REGISTER_FOR_ZERO_RAW_ISSUE` (`:216`, `:2043`) | Supports: zeros were a known problem on this SoC |
| Unless `CONFIG_LVTS_DYNAMIC_ENABLE_REBOOT` is set, the vendor arms the direct hardware reset on every controller with no software check (`:2077–2107`). That option is not in `oplus6893_defconfig`, and its Kconfig default was not checked. Stock phones are not known to reboot every few minutes | Supports, if the option is off. Not measured here |
| The vendor's zeros appeared in **filtered** readings, and its comment links them to hardware init | Against "the filter removes zeros". Zeros may also persist after init |
| Only the GPU controller raised events, while all controllers share the same settings | Unexplained |
| The dumps are taken after the interrupt; their hottest valid reading was 34.0 °C. docs/PHASE-3.md does not record whether any filtered-register value was zero | No direct evidence of a zero at the comparator |

**Filtering alone is not a safe fix.** The filter sorts four raw samples, drops the lowest and highest, and averages the middle two. The conversion is linear (PORT `lvts_raw_to_temp`), so the result is the average of two temperatures. Zero is the lowest raw value and calibration words are above every valid one:

| Four samples | Middle two | Result |
| --- | --- | --- |
| Two zeros, two at 30 °C | Zero, 30 °C | About 155 °C: **still a false alarm** |
| Two calibration words, two at 118 °C | 118 °C, calibration word | About −72 °C: invalid under the −40 °C rule below, so not falsely cool |
| Two zeros, two calibration words | Zero, calibration word | About 9–11 °C: looks valid and **cool**, while carrying no real measurement |

The last row is the remaining **false cool** case. **[Assumption]** The hardware filters raw codes this way; the order is from the BASE comment, not from a datasheet.

Restoring the vendor intervals may remove the calibration words altogether, if they come from reading too fast. That must be measured, not assumed.

### 2.3 Other gaps in the current path

| # | Gap | PORT lines |
| --- | --- | --- |
| G1 | Bad reads count as "not hot", so the check fails open | 8323–8349 |
| G2 | Stage 3 stays off for 5 s after each miss | 8351, 8174–8177 |
| G3 | After 6 failed attempts (about 1 min), protection is **never armed**. A reboot while still hot could cause this | 8514–8519 |
| G4 | Old temperatures are reported as current for up to 5 s | 8146, 8265 |
| G5 | Built-in default is mode 2. If the modprobe file is lost, the phone would probably reset within minutes of boot (first observed event at 153 s, mean interval 165 s) | 8181 |
| G6 | Interrupt status is cleared after the long check, so a new event could be erased | BASE handler, end |
| G7 | Delayed work is not stopped on suspend and could touch the block with its clock off | `lvts_suspend` |

### 2.4 Proposed change

**Scope:** one additional patch to `lvts_thermal.c`, MT6893 only. No device-tree, CPUFreq or trip changes. `hw_reset_temp` stays at 117 °C.

**A. Sampling.** Add per-SoC filter and interval settings. MT6893 gets the vendor values; other SoCs keep theirs.

**B. Classify every sample** with one shared function, used by normal reads and confirmation:

| Class | Rule |
| --- | --- |
| Invalid | No valid bit, zero, equal to the calibration word, or colder than −40 °C |
| Hot | At or above threshold − 5 °C, including values above 130 °C |
| Near | Between threshold − 15 °C and threshold − 5 °C |
| Cool | Below threshold − 15 °C |

Normal reads return an error for invalid samples, never 280 °C. The old-value fallback drops from 5 s to 1 s.

**C. Decide with three outcomes, not two.** Sample all sensors on the controller every 5 ms:

| Outcome | Condition | Action |
| --- | --- | --- |
| **Hot** | Any one sensor gives 3 hot samples with no valid cool sample between them | Restart now |
| **Not hot** | **Every** sensor gives at least 3 valid samples, none hot (cool or near) | Count as false, re-arm at once |
| **Unknown** | Neither within 100 ms | Keep checking every 100 ms; do **not** call it false |

**D. When the outcome stays unknown for 5 s:** restart if any fresh reading on the SoC is at least 95 °C, or if this controller's last valid reading was. Otherwise log one critical message, mark the controller *degraded*, and keep checking. This avoids an endless reboot loop from a broken sensor on a cool phone. It is a policy choice; see the decisions below.

**E. Polling backstop.** Use the existing thermal-zone polling (250 ms CPU, 1 s other). Three fresh hot readings on one sensor, with no cool one between them, trigger the same restart, even if the comparator never fires.

**F. Housekeeping:**

- Clear the stage 3 status **before** checking (G6). Run long checks in a work item so other controllers stay responsive.
- Keep trying to arm every 10 s instead of giving up (G3). If sensors are valid but hot, use the polling backstop meanwhile.
- Make mode 3 the built-in MT6893 default (G5).
- Stop all work on suspend and removal; re-arm on resume (G7).
- After 10 false alarms in 10 minutes, stop using that comparator until reboot. Poll that controller every 100 ms instead and log it once.
- Expose read-only counters per controller: armed, degraded, false alarms, invalid samples by type, unknown outcomes.

### 2.5 Failure modes

| Failure | Result with this design | Remaining risk |
| --- | --- | --- |
| Single zero sample | Filtered, or judged not hot | None expected |
| Frequent bad samples with real heat | Sampling continues until 3 hot readings | Delay, normally under 1 s if some reads are good |
| Filter mixes bad and hot samples | Calibration word with hot sample: about −72 °C, invalid, so unknown. Two zeros with two calibration words: about 10 °C, looks cool | **Main open risk**, the second case. Gate L2 must show zeros and calibration words have gone |
| One sensor dead | Controller can never be judged not hot; becomes degraded | Neighbours and polling still protect |
| Whole controller dead | Degraded; restart only if there is other evidence of heat | Local GPU overheating could be missed |
| Kernel hang | No thermal check runs | 31 s watchdog, untested for this case |
| Restart fails | Phone stays hot | Watchdog may recover; test in gate L4 |
| Phone reboots still hot | Polling backstop runs before arming | A few seconds at boot are unprotected |

**Expected improvement:** with the previously measured 56% bad reads, and assuming independent reads, today's check catches one hot GPU sensor about 39% of the time per attempt. The new check does not close a case on missing data. Bad reads may be clustered, so replay tests must include long bursts.

### 2.6 Shared reset path

Both domains use one request bit in the reset controller (TOPRGU bit 18; PORT lines 8408–8446). OnePlus also uses a single switch for all controllers (`vendor LVTS:2050–2110`). If it is on, **any** armed controller can reset the phone, with no software check.

Current evidence cannot justify that. With zero events observed, the 95% upper bound is about 3 ÷ hours observed:

| Clean observation | Could still mean one false reset every |
| --- | --- |
| 20.5 h (CPU domain today) | 7 h |
| 24 h | 8 h |
| 30 days | 10 days |

**Recommendation:** stay in mode 3. Revisit hardware reset only after about 30 clean days. If it is used for the CPU domain alone, stage 3 must be off on **all** AP controllers, leaving them on polling. Whether the two domains can be separated in hardware is unknown.

### 2.7 Offline regression cases

Put classification and decision logic in functions with no hardware access, then test them on the build machine with a simulated clock.

| # | Input | Expected |
| --- | --- | --- |
| 1 | Existing 30 °C dumps from the journal, all controllers | Never restart |
| 2 | One zero among normal samples | Not hot |
| 3 | Continuous zeros | Unknown, then degraded; never "280 °C" |
| 4 | Continuous calibration words | Unknown, then degraded; never not hot |
| 5 | 56% random calibration words, real 118 °C | Restart in every seeded run, within 1 s |
| 6 | Same as 5, but bad reads in bursts up to 500 ms | Restart; record worst delay |
| 7 | One sensor at 118 °C, the other at 40 °C | Restart |
| 8 | Hot sensor is not the comparator's selected sensor | Restart through polling |
| 9 | 111.9, 112.0 and 117 °C, held steady | No restart, restart, restart |
| 10 | 101–111.9 °C, held steady, plus a spurious comparator event | Not hot: no restart, re-armed |
| 11 | Raw values above 130 °C, sustained and single | Restart; no restart |
| 12 | Filtered mixes: calibration word with 118 °C; two zeros with two calibration words while the true value is 118 °C | First: invalid, then restart once clean samples arrive. Second: **documents the known limit**; must not be reported as solved |
| 13 | Valid bit never set | Unknown, then degraded |
| 14 | Arming at 105 °C, then cooling | Keeps retrying, then arms |
| 15 | New event during a check | Not lost |
| 16 | Suspend or module removal during a check | No register access afterwards |
| 17 | 10 false alarms in 10 minutes | Polling mode, one log line |
| 18 | Any other SoC's configuration | Register values unchanged |

Case 1 has only two snapshots per event, so it checks classification, not full timing. Also required: a clean build with warnings as errors, module symbols matching the installed kernel, and the existing repository tests.

### 2.8 Validation gates

Each gate needs separate approval. docs/PHASE-3.md stop criteria apply throughout, including the 60 °C SoC limit before cooling is proven.

| Gate | Activity | Pass | Stop |
| --- | --- | --- | --- |
| **L0** | Code review and offline tests | All cases pass | Any missed-heat case fails |
| **L1** | Build on the approved build host; compare module details | Version string and symbols match r3 | Any mismatch |
| **L2** | Install the module, boot, 30 min idle, person present | 17 zones plausible; both domains armed; filter registers as intended; **calibration words below 1%**; no zero readings and no reading above 130 °C | Any reset, any missing zone, or bad readings still common |
| **L3** | 24 h supervised idle, checked at intervals | No unknown or degraded state; no more than 1 false alarm | Repeat false alarms or any reset |
| **L4** | One boot with `hw_reset_temp=55000`, starting below 40 °C, gentle warming | Restart at about 50–55 °C, normal reboot, then re-arms at 117 °C | No restart by 58 °C: remove the heat, unplug, end the test |

- **If L2 shows many calibration words,** the sampling change did not work. Do not relax the limit; return to design.
- **L4 proves the restart path, not accuracy at 117 °C.** Nothing here should be heated near 117 °C.
- At 55 °C both the comparator and the polling backstop can trigger the restart. Record which one fired; the comparator path is only proven if its log line appears.
- Passing all gates does **not** make the phone safe unattended. Charging and cooling remain open.

### 2.9 Rollback

LVTS is a loadable module on the root filesystem, so no `recovery` flash should be needed. The packaged initramfs list contains only `dm_mod`; confirm this on the real image.

1. Before installing, save the r3 `lvts_thermal.ko` and its checksum on the phone and the computer.
2. Keep `hw_reset_mode=3` in the modprobe file throughout.
3. To roll back: restore the saved module, run `depmod`, reboot, and check that both domains report "armed".
4. If SSH is lost, use the matched r3 image pair. **That erases `userdata`**, so back up anything needed first.

**Gap:** if the new module restarts the phone soon after every boot, there is no SSH window for step 3, and the image pair is the only proven route back. A non-destructive route, such as editing the root filesystem from TWRP, is not established.

Do not test by unloading the module on a running phone: that removes all SoC protection.

---

## 3. Order of work

1. LVTS patch and offline tests (gate L0). No device needed.
2. Charger register read, by sudo or a read-only driver. Independent of LVTS, and **more urgent if the phone stays on USB**.
3. LVTS gates L1–L4.
4. Read-only charger driver, then a separate charge-control design.
5. CPUFreq, still deferred.

Do not combine the LVTS and charger changes in one build.

## 4. Decisions needed

| # | Decision | Recommendation |
| --- | --- | --- |
| 1 | **Next: approve writing the LVTS patch and offline tests?** | Yes |
| 2 | Allow one supervised sudo session to read seven charger registers? | Yes. It answers the most urgent safety question |
| 3 | Allow access to the private backup, limited to the stock device tree and project number? | Yes, those items only |
| 4 | When a controller is unreadable but the phone is cool: restart, or continue as *degraded*? | Continue as degraded, with no GPU load |
| 5 | Leave the phone on USB meanwhile? | Only while supervised |
| 6 | Can you supply the MP2650 datasheet? | Helpful for watchdog behaviour; needed before charge control |

[opr]: https://github.com/OnePlusOSS/android_kernel_oneplus_mt6893/tree/48f1797695e24d46986a7c87dd91dd21cbf8c342
[base]: https://github.com/MT6891-Mainline/linux/tree/b47fa6cd6f7cc99ef54b6b2712ff4c872eb72439
[sm]: https://github.com/SakilMondal/android_device_oneplus_denniz/tree/e82166614d46396929eec850f1dae55fcc56b1e9
[nl]: https://github.com/nattolecats/device_oneplus_denniz/tree/fa267cc70b3e480073476b3b59ae0db1d5c75f76
