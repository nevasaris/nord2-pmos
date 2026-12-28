# Phase 3B: why some LVTS controllers return junk

Initial investigation, 2026-12-27, followed by Boot A on the phone. Section 9 records review of the initial investigation.

## Summary

- **Leading hypothesis: the port sets up the MT6893 converters wrongly.** It uses an MT8192-style setup with automatic RC calibration ("auto-RCK"). The vendor's MT6893 driver calibrates once by hand, with a different command sequence and different analog settings.
- **The junk appears upstream of scaling, one conversion at a time.** A CPU read race or the sample rate alone is unlikely to explain it. Failures look close to random, at a rate typical of each controller. Exact independence is not proven.
- **The rate rose with temperature on the GPU controller:** about 48% at 28 °C and 66% at 32 °C. If that continues, the GPU sensors would be nearly blind when hot. That is an extrapolation, not a measurement.
- **The r4 filter makes this worse.** Averaging four samples spoils most results when half of the samples are bad.
- **A reset exists for MT6893.** It explains the reload failure better than the junk. **Its MCU bit differs from MT8192, so the MT8192 entry must not be copied.**
- **Next experiment: Boot B**, vendor setup on AP ctrl1 only. Boot A found a fixed denominator on almost every echo (sections 3 and 6). This is not permission to run B.

**What the data cannot decide:** whether the setup or the inherited start state is at fault, which part of the setup matters, and why two controllers are clean under the same setup.

## Sources

| Tag | File | Revision |
| --- | --- | --- |
| **V** | Vendor `drivers/misc/mediatek/thermal/mt6893/src/mtk_lvts_tc.c` | OP-R `48f1797695e2` |
| **V-cpu** | Vendor `thermal/common/thermal_zones/mtk_ts_cpu_noBank.c` | OP-R |
| **V-cfg**, **V-set** | Vendor `mt6893/inc/mach/mtk_thermal.h`, `mt6893/inc/tscpu_settings.h` | OP-R |
| **P** | Port `drivers/thermal/mediatek/lvts_thermal.c`, r3 (base plus `denniz.patch`). r4 changes only the sampling values | Base `b47fa6cd6f7c` |
| **BASE** | Other files of the pinned kernel | `b47fa6cd6f7c` |
| **MTK-v4** | MediaTek's own MT6873 driver, [posted to LKML in June 2021][v4]. Same chip family as MT8192 | v4, patch 2/3 |

The vendor files match the blob hashes in the saved OP-R tree. Downloads are in `/tmp/nord2-example-5`.

## 1. What separates clean from bad controllers

### New measurement on r3

In r3, a junk reading makes the driver sleep and retry. Each sleep shows up in the reading process's own `voluntary_ctxt_switches`, so an unprivileged shell can count junk per read. I took 3400 reads of each of the 17 zones, spaced out, about 1 to 20 minutes after boot.

| Controller | Sensors | r3: junk per conversion | r4: fitted from counters | r4 usable: predicted from r3 / seen |
| --- | --- | --- | --- | --- |
| AP ctrl0 | VPU0, VPU1 | **0.0%** | 0% | 100% / 100% |
| AP ctrl1 | GPU0, GPU1 | **63.4%** | 64.0% | 14% / 14% |
| AP ctrl2 | Infra, camera | **55.3%** | 58.7% | 24% / 20% |
| AP ctrl3 | Modem 0 to 2 | **12.3%** | 15.6% | 92% / 88% |
| MCU ctrl0 | Big cores 0, 1 | **54.9%** | 57.4% | 24% / 22% |
| MCU ctrl1 | Big cores 2, 3 | **0.1%** | 0% | 100% / 100% |
| MCU ctrl2 | Little cores 0 to 3 | **73.2%** | 71.1% | 6% / 8% |

Standard error is about 0.4 points for r3 if failures are independent. The rate drifts by a few points between runs.

**This is an indirect measure.** The driver sleeps at most eight times, so eight sleeps can mean a good ninth read or a cached value; such reads are counted only as "eight failures". Waiting for a new value or for a lock can also cause a switch. That explains single switches on clean sensors.

**Correcting for the read paths.** The shares in the task divide by all reads, including those with no new data yet. I excluded those ("not valid"). The rest can be compared:

- The valid bit is probably cleared by reading, which is not proven. The clean controllers show exactly nine failed attempts per sensor from probe and none later, while the fast retries on bad controllers often find no new value.
- If so, each valid read is a new measurement, and stopping at the first good one does not bias the ratio as long as failures are independent.
- r4 also changed the retry and check code, so r3 and r4 differ in more than sampling.

### Candidate causes

| Difference | Finding | Verdict |
| --- | --- | --- |
| Sensor count | Two-sensor controllers are both clean and bad | Not the cause |
| Individual sensor | Sensors on one controller agree within 1 point, even GPU0/GPU1 and the four little cores | **The fault belongs to the controller** |
| Offset, start order | Clean: AP first, MCU second. Bad: AP second and third, MCU first and third | No pattern |
| Sample rate, filter | r3 has no delays and one sample; r4 has 118 µs delays and four samples. **Similar rate per conversion** | Unlikely; other code changed too |
| Read timing | Failures hardly depend on the previous retry | Unlikely |
| Calibration word | Differs per sensor, while the rate does not | Unlikely |
| Measured block asleep | Infra is in use and still bad. Reading from a little core did not cure the little-core sensors | Unlikely |
| Setup sent by the driver | **Identical for all seven controllers** | Cannot explain the split alone |

The split therefore needs something that differs per converter, such as analog or timing tolerance, or leftover state. The vendor keeps a separate RC reference per controller (**V** 1186–1210), so such differences are expected. **[Inference]** The rate was similar in two boots (r4, then r3), which fits tolerance better than random leftover state.

**One small CPU effect:** with the reader on CPU7, junk on big cores 0 and 1 fell by about 5 to 10 points, and those sensors were up to 1 °C warmer. Waking the core and warming it cannot be separated here.

### Temperature

- **GPU, original journal (r3, 20 h):** 48% at 28 °C, 56% at 29 °C, 58% at 30 °C, 71% at 31 °C, 66% at 32 °C. Those values rest on 152, 100, 117, 35 and 40 events. The fitted slope is 0.23 per °C on the logit scale, with a standard error of 0.04 when hours are treated as groups. Uptime alone shows no trend. Today's 63% at 32 °C fits.
- **Limits:** the samples were taken right after false alarms and cover 7 °C. The temperature is the hottest later good reading, so it depends on the junk rate itself. Load and time were not controlled. **This is a correlation, not a proven effect of heat.** The other controllers have no comparable history.

## 2. Port against vendor, step by step

"PORT" lines are in **P**; vendor lines are in **V** unless marked.

| Step | Port | Vendor MT6893 | Differs |
| --- | --- | --- | --- |
| Block reset | Optional reset, absent from the device tree, so skipped (1268, 1856; `denniz.patch:48–70`) | AP and MCU reset at every probe and resume (2110–2159; V-cpu 2486, 1778) | **Yes** |
| Order | Each controller is set up and started before the next (1554 on) | Each step runs on all controllers; sensing starts at the end (V-cpu 2493–2580) | Yes |
| Stop old sensing first | No | Relies on the reset at the start; disables all points only after calibration, before controller setup (V-cpu 2486, 2578) | **Yes** |
| Clock | `CLKEN` = 1 (1282) | Same (1054) | No |
| Device reset | `0xC103FFFF` (1985) | `0x8103FFFF` (1057) | Bit 30 only |
| Read device ID | `0xC502FF55`: register **0xFF** (1985) | `0x8502FC55`: register **0xFC** (1061) | **Yes** |
| ID check | Bit 7 only (1312); stops on failure | Exact ID, `0x81` + controller number (1064–1067); only logs a mismatch | Yes |
| Bit 30 of every command | Set | Clear. MTK-v4 calls it `CK26M_ACTIVE` and leaves it off for MT6873 | **Yes** |
| Release the counting state machine (`03`), 20 µs window | Registers `03`=00, `04`=20, `05`=00, sent **last** (1991–1993) | Same values, sent **first** (1098–1101) | Order |
| `0A` | `8C` | `C4` (1103) | **Yes** |
| `0C` | `FC` | `7C` (1105) | **Yes** |
| `09` | `8D` | `8D` (1107) | No |
| `08`, sensor enable and oscillator | `F1` once, no toggle | `F5`, `FC`, `F5` (1116–1120), again for each RC count, then `F1` "disable" (877–878). **Both end at `F1`** | **Toggle only** |
| `07`, latency | `A6` | `A6` (1123) | No |
| `0E`, RC calibration mode | `01`: **automatic** (1992) | `00`: **manual** (788; `LVTS_DEVICE_AUTO_RCK` is 0, V-cfg:51) | **Yes** |
| RC count | Not measured | Counted once per sensor, compared with eFuse, eFuse used if off by over 6% (763–902) | **Yes** |
| Single mode during the RC count | – | `06`=`78`, start with `03`=`02`, then back (803–822) | **Yes**; part of manual mode |
| `0D`, back to normal sensing | Not written | `10` (901) | **Yes** |
| Register `00` | Nine extra writes: 30, F6, 50, 60, AC, FC, 9D, F1, E1 (1994–1996) | Never written; only read, as the count result (830) | **Yes** |
| `EDATA` | eFuse word unchanged (1345) | eFuse word × RC count ÷ 16384 (950–953) | **Yes**; follows from the mode |
| `06`, single low-power mode | `B8`, during device setup | `B8`, during controller setup (2038) | Order |
| `TSSEL` | `0x13121110` (1375) | Same (2034) | No |
| `CALSCALE` | Computed but **never written** (1382) | `0x300` (2036) | **Yes** |
| `MSRCTL0` | r3: 0, r4: `0x492` | `0x492` | r3 only |
| `MONCTL1`, `MONCTL2` | r3: 0, r4: `0x10000C`, `0x10001` | Same as r4 | r3 only |
| Pause around reads | None | None for normal reads. Pause and release exist for the SODI3 idle state, which stops the 26 MHz clock (1820–1912, 1914–1966) | No for normal reads |
| Command finished? | Fixed 2–4 µs wait (1224) | 3 µs wait; bit 24 checked on reads (345–370, 390). The Android 13 MT6893 file also checks writes (its lines 397–410) | Yes |
| Invalid words | Retries on the calibration word | Zero becomes 26.1 °C. **No handling of the calibration word at all** (1704–1722) | **Yes** |
| Temperature formula | −250460, +250460 (94–95) | −252500, +252500 (299–300) | Yes, about 0.7 °C at 117 °C |
| Shutdown | Clock stopped without stopping sensing (1886) | Stop sensing, wait for idle, reset device, stop clock (V-cpu 1724–1726) | **Yes** |

Two points stand out:

- **The vendor chose the mode per chip.** Its Android 13 tree uses automatic calibration for MT6873, MT6785 and MT6781, but manual for MT6893, MT6885, MT6877, MT6853 and MT6833. The source gives no reason.
- **The vendor does not handle calibration words.** That suggests they were not a normal sight in its setup. It is weak evidence.
- **The settings are not independent.** Manual calibration brings its own mode, toggle and restore commands, and the vendor notes that automatic mode forces low power and may ignore some analog settings (1109–1113). "Calibration mode" and "analog settings" cannot be tested as two clean factors.
- **The 118 µs intervals assume a 26 MHz clock.** The vendor comment calculates with 66 MHz (1505–1509). The real clock was not measured.

## 3. What the calibration word means

**The data fits junk entering before the filter, one conversion at a time.**

- **The filter mixes it.** If each of four samples fails independently and the middle two are averaged, one failure rate predicts all three shares. For the GPU controller, 64% predicts 54.6 / 31.8 / 13.6% (junk / too cold / usable). Observed: 54.6 / 31.9 / 13.6%. AP ctrl2 and ctrl3 also fit. **MCU ctrl0 does not fit exactly:** 2.5 points too few "too cold" results, far more than chance; MCU ctrl2 is slightly off. Rates that vary in time or between sensors, or some clustering, would explain that.
- **"Too cold" is a class, not a measured mixture.** r4 did not store the values.
- **Little memory.** In r3, the chance of another failure stays about the same after one, two or five failures. In the journal, correlations between snapshots 1 ms apart and between GPU0 and GPU1 are small (−0.05 to +0.08).

So **a read racing with an update is unlikely as the main cause.** It would not explain averages of junk and good values, nor similar rates with fresh data arriving at very different speeds.

**Boot A correction:** `MSR & 0xffff = floor(EDATA × 16384 / (RDATA & 0xffff))` in 54,007/54,132 fresh pairs (99.77%). The count is the **denominator**, not the multiplier. A typical 0x8a60 calibration and 0x3f70 result imply about 35,738. Exactly 0x4000 gives unity. The arithmetic works even on echoes: 21,059/21,085 echoes have low RDATA 0x4000. The figure 21,087 includes two different implausibly cold results (0x9fcc and 0xba9b), neither an echo. Conversely 27 usable results were followed by 0x4000. MSR and RDATA are sequential reads, not latched pairs.

This points upstream of scaling, to a fixed converter result or substitution on the way into RDATA, not a bad division. **V** uses RDATA0 for device replies (386–404), dumps the registers (1604–1625), checks transfer/count completion separately (622–665), and uses 14 fractional bits in calibration and temperature maths (414, 950–953). It does not define 0x4000 as an error. A unity default, reset residue, overflow substitution or not-ready value are possibilities, not decoded flags. No evidence distinguishes them or locates the substitution inside the analog device.

**Two consequences for r4:**

- At 73% junk, the filter leaves about 6% usable; single samples would leave 27%. The filter helps only when junk is below about 23%.
- If the GPU rate keeps rising with heat, retries cannot save it. Data from 27 to 34 °C cannot say where it goes. **Until that is measured, do not load the GPU on r3 or r4 on the strength of these sensors.**

## 4. Reset

**Documented in the vendor source for MT6893,** base `infracfg_ao` at `0x10001000`:

| Domain | Set | Clear | Bit | Source |
| --- | --- | --- | --- | --- |
| AP | `0x10001120` | `0x10001124` | **0** | V 2121–2136, V-set 749–750 |
| MCU | `0x10001730` | `0x10001734` | **10** | V 2143–2158 (`0x400`), V-set 753–754 |

| Chip | AP | MCU | Source |
| --- | --- | --- | --- |
| MT6885, MT8195 | Bit 0 | Bit 10 | Vendor MT6885 driver; BASE `clk-mt8195-infra_ao.c:202,207` |
| MT6873, MT8192 | Bit 0 | **Bit 12** | Vendor MT6873 driver; BASE `clk-mt8192.c:950,954` |

**The port cannot use it yet.** Its reset table lists only four UFS resets and stops at bank 3, so bank 4 (`0x730`) is missing (BASE `clk-mt6893-infra_ao.c:169–181`). On MT6893, bit 12 of bank 4 is undocumented; writing it could reset something else.

**What else a reset may affect:**

- **All LVTS state in that domain,** including limits left by the bootloader.
- **Other processors that read LVTS.** If built with SSPM support, as this phone's vendor configuration is, the vendor kernel sends the SSPM processor the golden temperature after setup (V-cpu 2584–2586) and may announce suspend and resume (1686, 1888). Whether its firmware runs or reads LVTS here is unknown. The mainline driver warns that such a reader may see extreme values and reset the phone (P, comment in `lvts_probe`).
- **The TOPRGU thermal request.** The bootloader leaves it on, and the port turns it off only when arming, about 25 s after boot. **Turn it off before any LVTS reset.**
- **The voltage-tuning block (SVS/PTP)** shares the AP address page. It has its own reset on MT8192 and MT8195 (bank 3, bit 5). MT6893 was not confirmed.

**Reload failure [inference]:** unloading stops the clock while sensing is still running, which can leave the controller stuck mid-transfer. The vendor comments describe that risk for SODI3 (1955–1960). Only a block reset or reboot would clear it.

### Who else can access LVTS? Offline check after Boot B review

**No Linux start path found for either coprocessor on this port. Exclusive ownership is not established.** This kernel is not an unmodified mainline tree. Checked the prepared port sources, the configuration embedded in the shipped r3 kernel and the decompiled r3 package `mt6893-oneplus-denniz.dtb` (SHA-256 `e9e0abaa6c18a2c6713bd064027af8bced6f2075fb64579bd94275cf4e215ea8`), not a live DT after bootloader fixups.

- Vendor OP-R `oplus6893_defconfig:218,263` enables `CONFIG_MTK_TINYSYS_SCP_SUPPORT` and `CONFIG_MTK_TINYSYS_SSPM_SUPPORT`. Its conditional thermal IPI calls are not evidence of an active reader on the port. No enabled SSPM support symbol, matching `mediatek,sspm` driver or `thermal_to_sspm` in the r3 build. The `sspm@10400000` node and reserved regions exist; a memory reservation or an SSPM clock parent does not start firmware.
- `scp@10700000` is **okay**, compatible `mediatek,scp`, with `mediatek,no-auto-start`; `scp-start`, `sensor-hub` and `scp_dvfs` disabled (`mt6893.dtsi:3504–3514`, board DTS `:767–769,3513–3519`). The vendor-style SCP helper and Chopin starter **exist in source** but their parent build switches are off (`drivers/misc/mediatek/Makefile:8–10`, `scp/rv/Makefile:1–2`, r3 config `:2550–2552`). The debug switch alone does not build the helper. `CONFIG_MTK_SCP=m` is a different remoteproc driver: its match table (`drivers/remoteproc/mtk_scp.c:1589–1595`) lists MT8183/86/88/92/95 variants, not this generic compatible. SCPSYS power domains are not an SCP firmware loader.
- The board DTS comment about no SCP in recovery (`:3521–3523`) and the disabled interrupt workaround are clues, not a firmware trace. The Chopin driver's bootloader image comments concern another board. Neither proves whether this phone's loader or secure world preloads, starts or leaves active an SSPM/SCP reader. PSCI via SMC and CPU idle remain enabled (`mt6893.dtsi:153–224`, r3 config `:651,662–663,2189`); vetoing system suspend does **not** disable CPU idle or secure firmware.
- Rechecked Boot A run3. All clocks were off at first observation. After setup, sampling start and end agree on chip IDs, EDATA, CALSCALE, selector, sensing and timing settings across all seven. Changes were confined to live CONFIG/MSRCTL1 bits and expected arming registers. No persistent unexplained writer detected; a reader or transient write could be invisible.

**Before considering B:** retain the ownership gate. With separate approval, use the known r3/Boot A setup at supervised idle, check the live DT, bound drivers, remoteproc states and available boot/firmware logs without starting anything. Compare read-only snapshots before/after ordinary idle intervals, accounting for r3 arming and live status bits. Do not send an IPI, read extra MSR values, probe powered-off windows, force deeper idle or reset anything. Unexpected changes or firmware activity are reasons to stop. Clean snapshots cannot exclude a read-only client; positive assurance would need boot-chain/firmware documentation or a trusted passive bus trace. No phone checks made here.

## 5. Ranked hypotheses

After Boot A, in decreasing order of confidence. No probability estimates.

| # | Hypothesis | For | Against | Cheapest test that could refute it |
| --- | --- | --- | --- | --- |
| **1** | **Wrong converter setup for MT6893**: automatic RC calibration, analog settings, missing oscillator toggle, or timing with little margin | Largest difference from the vendor; per-conversion fault; the vendor avoids this mode on this chip; its driver shows no sign of the problem | Two controllers are clean with the same setup. MT8192 is supported upstream with these commands. No proof that a missed deadline returns this word | Full vendor setup on a bad controller. **Junk stays: weaker, not refuted,** because reset and command order would still differ |
| **2** | **Lost commands or retained state**: no reset, incomplete writes | No reset or stop before setup; no completion check; would differ per controller; reload is known to break | Weaker: all seven clocks off before setup, all IDs correct; hidden state still unknown | Check command completion in B |
| **3** | **Clock/idle or another processor** | Vendor has SSPM and idle hooks | No strong shared pattern; no proof of ownership | Check firmware participation before running B |
| **4** | **Missing CALSCALE** | Confirmed 0 instead of 0x300 | All seven divide correctly, even on echoes; upstream effects undocumented | Included in B, isolate later if useful |
| **5** | **Measured block asleep** | Many CPU sensors are bad | Infra is bad; reading from the same cluster does not cure it | Already mostly refuted |
| – | Sample rate, filter, CPU read race | – | Sections 1 and 3 | Unlikely as the main cause; Boot A samples without retries |

## 6. Experiments

The earlier proposal, one boot with a different setup per controller, is withdrawn. It mixed factors that belong together, compared different controllers with each other, and removed protection from five of seven.

| Boot | Change | Purpose |
| --- | --- | --- |
| **A, run3 complete** | None. r3 with a read-only sampler | Direct junk rates, their pattern over time, and what the bootloader leaves |
| **B, offline only** | Only AP ctrl1 gets the full vendor setup | Does the vendor sequence as a whole help? |

### Boot A

**Code:** `tests/lvts/diag/boot-a.patch`, on top of r3 (`denniz.patch` only, not r4). It is not part of the kernel package. The module and its one-boot switch are in `~/nord2-work/denniz-boot-a`.

**What it does:**

1. **Registers.** Before the first LVTS write of each domain it records 20 registers per controller and the TOPRGU thermal request. It repeats this after setup, at the start and at the end of sampling.
2. **Sampling.** Once arming has ended in both domains, it reads every sensor about every 188 ms for 10 minutes, about 3190 times. No retries. A late tick can be followed closely by the next. It also stores `RDATA0–3` (read just afterwards, so possibly from another conversion), the time since the last zone read, and the hottest good reading of MCU ctrl1 as trusted temperature.
3. **End.** It stops by itself. Memory is fixed at 1 MB. Each tick is at most 45 register reads.
4. **Results.** `/sys/kernel/lvts_boot_a/state` and `data`, readable by any user, until the next reboot. `parse_boot_a.py` gives rates with intervals, rates per minute, correlation in time and between sensors of one controller, stale and skipped samples, and the registers. Read `data` only once the state is "done"; earlier copies can be inconsistent.

**Precision:** 2000 independent samples give about ±2.2 points (95%). The parser widens its intervals when the minutes disagree. The intervals do not cover variation between boots, a hidden rhythm between sampling and conversions, or samples missing for a reason.

**What the parser warns about:** protection not armed, an unfinished run, holes in time, a stall before the end (the module does not count those ticks as missed), and sensors with too few samples or a value that never changes. **A frozen register with its valid bit set would otherwise count as thousands of good samples.** An unmapped TOPRGU is shown as unknown.

#### Are the added reads harmless?

| Register | Side effects |
| --- | --- |
| Most controller registers | The vendor dumps them with plain reads (**V** 219–246, more in the Android 13 file) |
| `CALSCALE`, `PROTTA`, `PROTTB` | Not in the vendor's dumps. The mainline driver's debug file reads them. No effect known |
| `MONINTSTS` | Cleared by writing, not by reading. r3 reads it in every interrupt |
| `RDATA0–3` | The vendor reads them during normal sensing when debugging (1604–1625, 1758). No effect known |
| **`MSR0–3`** | **Probably clears the valid bit.** See below. Left out of the register snapshots for that reason |
| TOPRGU `0x30`, `0x34` | r3 reads both before arming |

If a controller's clock is off when the driver starts, only `CLKEN` is read, because other reads might hang. Reading `CLKEN` itself on a block that is off is not proven safe; r3 writes that register first. No converter command is sent.

#### Two readers of one register

- **Sampler takes a value just before a zone read:** the zone read waits up to 0.4 ms for the next one, as r3 already does. In my earlier run on r3, 10 of 57,800 zone reads failed although most were quick retries, so new values arrive fast enough. In a simulation with a much slower controller (3 ms), failed zone reads rose by 1.6%.
- **Zone read takes a value just before the sampler:** the sample is stored as stale and not counted.
- **The sampler avoids** a sensor during a zone read and a controller during a stage 3 check. Both are recorded. **This uses flags, not a lock,** so rare overlaps remain possible: a zone read can start on another CPU just after the flag was checked, and may then fail once. A long interrupt at the wrong moment could cost a stage 3 check one of its five reads; it needs three. The check starts with over 1 ms of register dumps, which makes that unlikely.
- **It starts after arming,** so it cannot delay arming. If arming never ends, it starts after 2 minutes.
- **188 ms** does not line up with the zone polling at 250 and 1000 ms. Other rhythms are not excluded.

#### Differences from r3

| Difference | Why it cannot be avoided |
| --- | --- |
| Up to 90 extra register reads before the first write of each domain, and again after setup. They delay setup and the interrupt request slightly | Requirement 2. The sequence of writes itself is not interrupted |
| The MCU snapshot may come after the AP domain was set up, or the reverse | Each domain is started separately. Their registers are separate |
| Zone reads set a flag, a time and counters | Keeps the two readers apart |
| A stage 3 check sets a flag | Leaves the check its registers |
| Suspend is refused while waiting and sampling, at most about 12 minutes. A suspend that began before the driver loaded is not stopped | Suspend stops the LVTS clock |
| The module cannot be unloaded | Reloading breaks the sensors until reboot |

**Protection is that of r3, with its known weaknesses:** the stage 3 check can miss real heat (docs/PHASE-3.md, T3). Boot A does not improve that.

#### Test evidence

- **Register writes:** the r3 driver and Boot A run on the same simulated hardware through setup, arming, false alarms and real heat. The writes have the same values, order and **simulated** time. The simulation gives register reads no cost and counts whole milliseconds, so this does **not** show equal timing on the phone, where the added reads take time.
- **Heat while sampling:** 16 runs, with the valid bit staying set or cleared by reading. Both domains are armed, and both drivers restart at the same simulated time. That took up to 10 s after the heat began, which is r3's known weakness.
- **Heat after sampling:** the same, 2 runs. My first version tested only this and did not say so.
- **Slow conversions (3 ms):** neither driver can arm, and **neither restarts at 118 °C.** This is an expected failure of r3, not a pass for protection. Failed zone reads rise by up to 1.6% with the sampler.
- **Ten scenarios:** full run, snapshots, never-valid and stuck controllers, arming given up, one domain missing, staying off checks and zone reads, late ticks, no memory, unbinding, other SoCs.
- **Ten deliberate defects** were all caught.
- **Parser:** recovers seven known rates from data written by the real code within 2.5 points, and shows correlation when it is put in. Damaged data (frozen sensor, hole, early end, unknown TOPRGU, unarmed domain) is flagged.
- **Limits:** simulated registers do what I assume. Real side effects of reads, bus timing and true parallel execution are not covered.

#### Build

Built on build-host.example.invalid in a private directory, without network, sudo or the pipeline's chroots.

| Check | Result |
| --- | --- |
| Method: r3 rebuilt the same way | Same as the shipped r3 module except the 20-byte build ID |
| Kernel configuration | Same as the one embedded in the r3 kernel |
| Version string | `7.3.3-oneplus-denniz SMP preempt mod_unload aarch64`, same as r3 |
| Name, parameters, aliases | Same as r3 |
| Imported symbols | 12 added, none removed; all 69 are exported by the rebuilt r3 kernel, and their names are in the shipped one |
| Warnings | None for this driver, also with `W=1 -Werror` |
| Size | 38,424 to 49,072 bytes |

Module SHA-256: `f7bf8d42c6a483702f043fed620a4bf9bc90f62c15ff99e9ca3457276080938f`. Logs are in `/var/tmp/nord2-example-1` on build-host.example.invalid.

**One-boot switch:** my first version was unsafe on failure. If the marker could not be written, a later boot could have run the module unexpectedly, and a crash before the marker reached the disk could have repeated the test. The coordinator has replaced the switch and its test; I read them but did not run them.

- **Fixed, by reading:** the module loads only after the marker was written and synced.
- **Still open, by reading:** if the marker cannot be written at all, for example on a read-only disk, that boot runs r3 but the marker still says "next". **A later boot would then run the module.** If the intended boot did not run Boot A, remove `/etc/modprobe.d/lvts-boot-a.conf` and check that it is gone before rebooting again.

#### Running it (needs approval and a person present)

1. Copy `~/nord2-work/denniz-boot-a/boot` to the phone and run `enable.sh` as root. It removes the finished r4 test.
2. Reboot. The marker must be on disk before the module loads, so a crash returns to r3.
3. **At once, run `watch.sh NEW-DIRECTORY` on the computer.** A loaded module does not prove protection: sampling also starts when arming failed. The script checks every few seconds:
   - it is the intended boot, in protection mode 3
   - both domains are armed within a minute
   - all 17 zones are present and readable, none at 45 °C or more
   - battery below 42 °C and less than 10 °C above its start; the current is shown
   - no kernel warning, no reboot, no lost connection
4. **On "STOP", reboot to r3 at once.** The docs/PHASE-3.md stop criteria apply as well. Keep the phone idle, without load.
5. When sampling is done, the script collects the results by itself. Then run `parse_boot_a.py NEW-DIRECTORY/data` and read its warnings first.
6. Reboot. Check that r3 runs in mode 3 and both domains are armed. Never unload or rebind the driver.

**USB and charging:** Linux cannot control charging, and Boot A keeps the phone awake. USB is still the better choice, because without it nobody can watch the run. Someone must be present to unplug the phone if a limit is reached.

#### Reading the result

| Outcome | Meaning |
| --- | --- |
| Rates as in section 1 | Supports the indirect measurement; use them as the baseline for Boot B |
| The parser warns about frozen, missing or thin data | Do not use the rates of that sensor; repeat the run |
| Bad and clean controllers inherited different registers | Start state gains weight |
| `CALSCALE` is not `0x300` | Missing scale remains possible; see revised ranking in section 5 |
| Junk comes in runs, or together on several sensors | Points to a shared cause such as clock or idle state, not to random conversion errors |
| `CONFIG` bits 24 or 25 differ between snapshots | **Nothing:** they are live status bits (**V** 622–665) |
| Setup registers, or the other `CONFIG` bits, change without a write | Suggests that something else writes to LVTS. Not proof |
| `RDATA` differs between junk and good results | An association only. It is read later, may belong to another conversion, and its meaning is not known |

### Boot A result and decision

Reparsed `~/nord2-work/denniz-boot-a/run3/data` and counted fresh CSV rows: 3192 ticks, none skipped, 54,132 fresh. MCU0–2: 51.2%, 0.0% (rounded), 73.5% echoes; AP0–3: 0.0%, 64.0%, 50.6%, 12.4%. Largest absolute junk correlation (junk vs usable, where defined) was 0.0535 or less at lags 1–5 and 0.0408 or less across all same-tick sensor pairs, including different controllers. Not proof of independence. All CLKEN read zero before setup (not proof of earlier bootloader activity or reset); afterwards IDs 0x81–0x87, CALSCALE zero. The trusted minute medians span only 31.2–31.7 °C.

**Keep Boot B.** A scale-only boot is simpler but less informative given the reciprocal fit. A stop-only test has less motivation now. Test the vendor bundle, including its filter; also inspect mixed cold and false-hot results, not just exact echoes. A filtered result need not match the last denominator.

**Not a safe fallback:** r3 already rejects EDATA in single-sample confirmation. Rejecting a later RDATA instead misses some echoes and discards good readings. Rejecting MSR 0x4000 would discard ordinary temperatures. Neither software test changes the hardware comparator. An auto echo looks cold and may suppress the event itself; a manual echo looks hot. With only one hot sensor and independent conversions, three usable votes out of five occur with probability `10q³−15q⁴+6q⁵` for usable fraction q: about 25% on AP1, 12% on MCU2, 0.86% at 90% junk, even assuming an event and five fresh reads. Other hot sensors can help confirmation but cannot guarantee the selected comparator fires. No bound on time to detect heat; no hot data to justify extrapolation.

### Boot B: built offline, not approved for use

- **Only AP ctrl1 changes,** with the complete vendor sequence, no domain reset, the same sampler. The other six controllers are the comparison in the same boot; Boot A is the comparison for AP ctrl1.
- **Before the first device command:** switch the TOPRGU thermal request off and verify it; stop sensing on AP ctrl1 and wait for idle. Abort on any timeout or unexpected ID (`0x85` expected).
- **Values:** the RC reference is number 4, not 1. Check for zero or implausible counts, use 64-bit products, read back `EDATA`, and restore `08`=`F1`, `0D`=`10`, `06`=`B8`.
- **A false-hot trap:** with manual calibration `EDATA` is near 5874. If junk still repeated it, it would read about **191 °C** and lie beyond the 117 °C limit. So AP ctrl1 must have no stage 3, no restart path and no thermal zone, and junk must be counted for the old **and** the new word.
- **Open first:** whether SSPM or the idle firmware touches LVTS.
- **Limits of the answer:** success would credit the whole sequence, not one part. Failure would not clear the setup, because reset and order would still differ. Repeat on AP ctrl2 before drawing conclusions. No automatic step to a reset test.

#### Implementation and evidence

Apply `tests/lvts/diag/boot-a.patch` then `boot-b.patch` to r3 only. Neither goes into the package. `~/nord2-work/denniz-boot-b` contains both patches, `boot/`, `watch.sh`, fake SSH, loader tests and both parser files (B imports the shared decoder from A). The B parser requires magic LVBB; A still requires LVBA. B appends 16 little-endian words to the header. Use `parse_boot_b.py DATA` or `--json` for the setup and separate counts, `--csv` for samples. No Boot A directory changes.

- **Preflight failure can mean zero zones and no LVTS protection on all seven controllers.** Before sampler allocation, publication, pinning or device commands, each MT6893 probe now prepares its actual r3 mapping and threshold (DT or override), requires mode 3 and 117000 mC, and checks TOPRGU. Under the shared lock, clear and verify REQ_MODE bit 18 **before** clearing REQ_IRQ_EN bit 18, then verify both; preserve unrelated bits. The before snapshot uses saved pre-clear values. A shared failure rejects both probes without pinning or exposing a half-started sampler. A failure confined to one probe does not unwind an already accepted domain. Do not bypass this gate with unverified r3 commands, unload or retry in place. **Reboot immediately.** Successful insmod alone does not establish binding.
- **Sampler unavailable:** memory, sysfs or PM notifier failure retains the full r3 setup on AP1, including both GPU zones and stage 3. No vendor sequence or experiment. The global TOPRGU gate still applies. By contrast, **local AP1 abort** after sampler initialization leaves sensing, MONINT and PROTTC off, acknowledges status, issues no recovery command and keeps the clock on for diagnostics. The other six controllers continue. Even a pending GPU interrupt encountered on the shared line is only acknowledged. The ID check uses the low byte. Step 12 checks TSSEL, CALSCALE, MONCTL1/2, MSRCTL0, isolation and sensing enable by readback.
- `/sys/kernel/lvts_boot_b/state`: `ap1=ok step=13` means setup completed, not proof of working measurements. Abort steps: 1 isolation/RGU, 2 idle, 3 fuses, 4 reset/ID, 5 setup, 6–7 manual counts, 8 normal selector, 9–10 EDATA write/read, 11 final B8, 12 scale/isolation/start. `cmd` is the last command attempted. Each status wait is at most 100 polls spaced by 2 µs. RC[4] uses the top bytes of fuse words 10–12, high first. Conservative experimental ranges: R 25000–45000 and RC 1500–4500. Zero measured RC uses the fuse, as does a plausible nonzero measurement with integer `1000 × max/min > 1061`; both flagged. Other out-of-range counts abort. The vendor does not specify these diagnostic bounds.
- **Suspend stays vetoed until reboot**, including after abort and DONE. The PM notifier covers the experiment's entire lifetime, with a second refusal in the MT6893 device suspend callback even on sampler fallback. Neither can protect a system where both probes failed; neither excludes CPU idle. `watch.sh` tolerates early SSH, an unsaved `next` marker and absent/waiting state up to 90 seconds of phone uptime, but stops on known preflight/sampler failures or abort. After setup it requires 15 non-GPU zones, successful setup, both arming messages, `start_mask=6f` during sampling/done (PROTTC nonzero and stage 3 interrupt enabled on the six controls at sampling start), and `frozen=0` (after 100 ticks, two distinct valid values per sensor in the latest 100). It also stops on a 5 °C jump in zone maximum. This checks neither continuous arming nor calibration accuracy. Echoes can vary with good readings and pass the liveness check. The GPU has **no thermal protection from LVTS**. A pending manual echo can be hotter than the limit; even a plausible result can be a mixture.
- **Do not infer effectiveness from junk/usable shares.** Inspect the raw distribution and CSV. With four-sample trimming, two 5954 echoes and two good values near 16384 can yield about 11169, roughly 110 °C by the port conversion: neither echo nor above trip. The parser warns separately about fresh AP1 readings in 100–<117 °C and ≥117 °C, including exact false-hot echoes. These are screening bands, not a way to distinguish heat from mixtures or catch all mixtures. The original signature is compared as a 16-bit word.
- Offline simulation: identical ordered writes **within each control domain**, excluding AP1, through initialization, arming, false event and heat on AP2 during sampling. AP skips two zones and can arm before MCU, so inter-domain order and wall time differ. Checked the 33 device commands, timeout at every command, idle/count stalls, bad ID/fuses/RC, zero and ratio fallback, both EDATA readbacks, all final setting readbacks, both-domain preflight failure without a pin, 17-zone fallback for memory/sysfs/notifier faults, pending false-hot GPU IRQ, frozen sampling, suspend refusal after normal and aborted DONE, live state, mixture warnings and binary parser. Six deliberate defects caught. All 20 LVTS tests, `make check`, `git diff --check`, loader tests including fallback lock ownership and 60 parallel starts, and 15 fake watch cases passed (`bash tests/lvts/diag/test-watch.sh ~/nord2-work/denniz-boot-b`, including early SSH, missing state and preflight failure). Boot A run3 JSON matches the original parser byte for byte.
- build-host.example.invalid `/var/tmp/nord2-example-2`: isolated copy of the previous prepared arm64 tree/toolchain under network-disabled bwrap. LVTS source identical to r3 before patching, `.config` identical to shipped embedded configuration, Module.symvers identical to the r3 build. Rebuilt stripped r3 **byte-identical** to shipped. B after review: 57,112 bytes, same modinfo including vermagic, 13 additional imports, all 70 exported by the rebuilt kernel and names present in shipped kernel. Driver clean under `W=1 -Werror`; unrelated `mtk_logstore_probe` section mismatch in both modpost logs. Module SHA-256 `0d3f7a5b41ee04f58a249ef6787bcc9b2fdaca541258fe3d2dea5ff14b4344f5`; incremental patch `5216eedfffa88154bffce3e44fb20bafd2fe11a076d2980cd6cfc9b4287e7519`.

**Before any phone use:** repeat independent review of the revised module and switch, resolve firmware ownership and suspend/idle risk (section 4), approve power and live supervision, prove local abort and recovery. No load or reload. The B switch refuses existing A/B/L2 overrides; remove and sync them first. The loader now holds the lock until fallback modprobe returns. As with A, failure to persist the marker can leave `next` for a future boot. Remove and sync `/etc/modprobe.d/lvts-boot-b.conf` and verify removal after selection even on fallback, before another planned boot; use recovery if necessary. On **STOP or DONE**, reboot now to known r3 and verify protection. No phone use in this build or test.

## 7. Fix design: r4 reports a domain as armed too early

**Cause.** `lvts_hwp_work()` sets the domain flag, calls `lvts_hwp_arm()` for each controller, then logs "armed" for the whole domain (`denniz-lvts-confirm.patch:951–957`, `977–979`). `lvts_hwp_arm()` silently skips a controller that is being checked (`:535`). MCU ctrl2 was skipped at 38 s and armed at 261 to 276 s, with no message for either.

**Why it got that far:** the sanity check before arming uses normal zone reads. Their retries and the 1 s cached value hid that the controller was degraded.

**Design, not implemented:**

1. `lvts_hwp_arm()` returns whether stage 3 is really on.
2. The domain message lists the facts: `stage 3 armed on ctrl 0,1; NOT armed: ctrl 2 (no usable samples yet)`. It is a warning if any is missing.
3. When a check ends and arms a controller that was reported missing, log `ctrl 2 armed after N s`, once per change. A normal re-arm after a false alarm stays quiet.
4. The sanity check must not accept a cached value and must refuse a controller marked degraded. **Arm per controller, not per domain,** so one bad controller does not hold back healthy ones.
5. `hwp_status` already reports `armed` per controller correctly. Scripts should use it, not the log line.

**Tests to add to the simulation:** one controller unreadable at arming time, then recovering (exact messages, others armed at once); never recovering (never reported as armed); a cached value during the sanity check; a false alarm that re-arms without an extra message.

## 8. Gaps

- The meaning of the device registers comes from names and comments; there is no datasheet.
- Why the vendor avoids automatic calibration on MT6893 is not documented in the sources found.
- r3 and r4 junk rates come from one boot each and from indirect or mixed counters, plus the older GPU journal. Rates on other phones are unknown.
- r4 counters mix two read paths and do not store raw values, so "too cold" is identified as mixed samples by the model, not seen directly.
- Boot A establishes only CLKEN at handoff. Firmware access remains unresolved (section 4).
- Temperature dependence is known only for the GPU controller, between about 27 and 34 °C.

## 9. Second review

GPT-6.3 Astra reviewed the first version (`~/nord2-work/denniz-l2/astra-opinion.txt`). I checked its points against the sources and the raw data.

**Accepted and corrected above:**

- Eight sleeps are ambiguous in r3. Recounting gives its figures: 73.2% and 63.4%.
- Independence, "valid cleared by reading" and the count formula were stated too firmly. MCU ctrl0 does not fit the simple model.
- The vendor also ends with `08`=`F1`. My claim that the port alone leaves the sensor disabled was wrong.
- Manual calibration and analog settings are not separate factors; the mixed experiment could not have told them apart.
- Failure of the vendor setup would not refute hypothesis 1.
- `RDATA` has no confirmed meaning.
- The SSPM calls are conditional, and I cited the shutdown line for suspend.
- The temperature trend is a correlation from selected samples.
- All of its safety conditions for changing AP ctrl1, now listed under Boot B.

**Rejected:**

| Point | Why |
| --- | --- |
| "No general Android 13 write poll" | It cites `T85`, which is the **Android 11 MT6885** file. The Android 13 **MT6893** file does poll after every write (`T/mtk_lvts_tc.c:397–410`) |
| "Vendor dump only 00/04/08/0C/F0" | True for Android 11. The Android 13 MT6893 file dumps 34 device registers, including `00`–`0E` and `10`–`1B` (208–243). No longer needed: Boot A reads no device registers |
| Switch the TOPRGU request off before the first device write, **for Boot A** | It would change r3's order of writes, which Boot A must keep. r3 has started this way on every boot. Boot A records the state. Accepted for Boot B |
| Stop, idle and timeout checks, hiding the test sensor, extra arming rules, **for Boot A** | No controller is changed, so there is nothing to guard beyond r3. Accepted for Boot B |
| Disconnect from charging as a condition, **for Boot A** | USB is needed to watch the run live. My first reason, "no new risk", was wrong: charging is not controlled and suspend is refused |

**Its review of the finished module** (`~/nord2-work/denniz-l2/astra-boot-a-review.txt`) found no defect that needs a rebuild and confirmed the first two rejections above. Accepted and corrected in section 6: the unsafe switch, missing live checks, the overstated timing and heat evidence, flags described as exclusion, frozen values, uncounted gaps, `CONFIG` status bits, and the unknown TOPRGU state.

[v4]: https://lkml.iu.edu/hypermail/linux/kernel/2106.0/02926.html
