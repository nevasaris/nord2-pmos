# Phase 3: thermal, CPUFreq, charging and idle power

**Verdict: not safe for unattended use, and not ready for load tests.** The phone is cool and stable at idle, but three gaps remain:

1. The LVTS sensors work, but nothing can cool the SoC. The last-resort reset is unreliable on the GPU controller.
2. The battery charges with no Linux charger driver bound. Linux cannot see, limit or stop it.
3. CPUFreq is not built. The voltages suggest the A78 cores are parked at a low operating point, so **enabling CPUFreq would raise peak heat**, not only save power.

Read-only assessment of one DN2103 on 2026-12-27, about 06:49–06:55 UTC (host clock). Nothing was changed on the phone.

## Method and limits

- **Installed:** `linux-oneplus-denniz` 7.3.3-r3, `device-oneplus-denniz` 0.4-r2. Uptime at first contact was 20 h 29 min.
- **Connection:** direct route over `usb-interface` (172.16.42.2 to 172.16.42.1). The ED25519 key matched `[host-key fingerprint omitted]` exactly. Used a temporary known-hosts file, strict checking, public key only, no forwarding. The key matches the earlier observation; it has **not** been independently authenticated.
- **Access:** unprivileged sysfs, procfs and journal reads. No sudo, control writes, load, reboot or cable change. SSH logins may have created normal log entries, and ADC reads trigger conversions.
- **Not measured:** actual CPU frequency, power draw, charger registers, eFuse level, behaviour above about 35 °C, a full charge, suspend or poweroff.
- **Sources:** statements about unpatched mainline code are from general kernel knowledge, marked *[mainline]*. That source is not in this repository.
- **Phone clock:** about 17 h 37 min behind the host, unsynchronized; the RTC reads 2082. Use uptime, not dates, to correlate its logs.

## 1. Thermal protection

### Observed

| Item | State |
| --- | --- |
| LVTS | Module loaded, both domains bound, 17 SoC zones readable, `hw_reset_mode=3` |
| Idle temperatures | About 28–33 °C across the SoC zones; battery 25–26 °C |
| Cooling devices | **None** |
| CPU zones (8) | Passive trips at 75 and 95 °C, `hot` trip at 115 °C |
| Other SoC zones (9) | One `hot` trip at 115 °C |
| Battery zone | No trips |
| Critical trips | **None in any zone** |
| Stage 3 | Armed on both domains at 117 °C, about 28 s into the boot log |
| Kernel watchdog | Enabled, 31 s. systemd `RuntimeWatchdogUSec=0` |

`README.md` and `docs/DEVICE-WIKI.md` still say LVTS is not loaded by default. That is out of date for this install.

### Finding T1: no action before 117 °C

The 75 and 95 °C trips have cooling maps, but those need CPUFreq cooling devices, which do not exist. The 115 °C trips are type `hot`, which only notifies the driver and does not shut down *[mainline]*. The LVTS patch adds no `hot` handler, and thermal netlink is disabled. The only effective SoC action is therefore the 117 °C stage 3 path.

### Finding T2: constant false alarms from the GPU controller

- **447 false stage 3 events** by 73,884 s of uptime, averaging one every 165 s.
- **All came from AP controller `+0x100` (GPU0/GPU1).** The CPU domain interrupt count was zero. No event was confirmed.
- The hottest valid reading during these events was 34.0 °C.
- Mode 2 (direct hardware reset) would probably have reset the phone at the first event, 153 s into boot. **Do not switch globally to mode 2.**

Every dump shows immediate registers of `0000`, which decode to 280 °C. A zero sample reaching the comparator is a plausible cause, but is not proven.

### Finding T3: the confirmation step can miss a real overheat

Mode 3 needs at least 3 of 5 reads near the threshold, and skips reads that return the calibration word instead of a temperature. In 894 GPU dump samples:

| Reads returning the calibration word | Rate |
| --- | --- |
| GPU0 | 56.0% |
| GPU1 | 53.9% |
| Both at once | 30.4% |

If those rates apply during a real event and reads are independent, one attempt confirms a genuine overheat only **39–43%** of the time when one GPU sensor is hot, or 83% when both are. A miss disables stage 3 on that controller for 5 s. One event had no valid reading in any round and was still treated as "not confirmed": the logic **fails open**.

This estimate covers the GPU controller only. The source comment reports similar bad reads, up to about 50%, on the four-sensor little-core controller, but the CPU domain was not measured here.

### Finding T4: the hardware backstop is off

Mode 3 switches off the hardware (TOPRGU) thermal reset that the bootloader left on, so protection depends on a working kernel. The 31 s watchdog may cover a kernel hang; that is untested.

Adding ordinary critical trips is not yet a safe fix. The kernel's protection action is `shutdown`, earlier bring-up reported that poweroff does not cut power, and the forced-poweroff fallback delay is 0 (disabled).

## 2. CPUFreq

### Observed

- No CPUFreq policies. `CONFIG_ARM_MT6893_MCUPM_CPUFREQ` is **not set**, and `denniz_defconfig` never mentions it.
- The driver source and device-tree node exist. Device `11bc00.mcupm-cpufreq` is present and unbound.
- The four supplies it needs are registered.

| Rail | Clusters | Live voltage | Match in the driver's table |
| --- | --- | --- | --- |
| `6_vbuck1` | A78 (cpu4–6, cpu7) | 650 mV | Lowest voltage |
| `7_vbuck3` | A55 (cpu0–3) and CCI | 1000 mV | Highest voltage (2.0 GHz for A55) |

Voltage is not frequency, so the parked speeds are an **inference**. If correct, enabling the driver opens the A78 range up to 2.6/3.0 GHz at 1050 mV.

### Risks in the current driver

- **Hard-coded table.** It assumes CPU level 1 (eFuse `0x40`) and does not check this chip.
- **Undervolting is on by default.** `eem=2` applies computed voltages. First tests need `eem=0`.
- **Would load automatically** as a module, because the device-tree node matches. It needs a blacklist until proven.
- **No suspend/resume handling.** Unloading does not restore the boot operating point; only a reboot should be relied on.

Once bound, it should register cooling devices for cpu0, cpu4 and cpu7, matching the existing cooling maps. This needs a live check.

## 3. Charging safety

### Observed

| Item | Reading |
| --- | --- |
| Battery supply | bq28z610 gauge only; no charger supply |
| Capacity | 98%, full charge 1985 mAh of 2220 mAh design (89%) |
| Cycle count | **1311** |
| Pack voltage at rest | 8.61–8.62 V |
| USB input | 4.91 V; Type-C reports default USB power, 5 V, no PD contract |
| MT6360 charger node | Disabled |

**Charging started during sampling.** Status changed to `Charging` at 95–104 mA and 8.734–8.738 V, about 98% charge. It had stopped by the next sample about 24 s later, and two more windows (36 s and 44 s) showed no current. Short top-up cycles at the top of charge are likely, but their frequency is unknown.

### Findings

- **C1: Linux does not control charging.** The device tree says denniz charges through an MP2650. No node or driver for it exists in the port. The charger runs on hardware defaults or bootloader settings.
- **C2: no software battery limits.** There is no charge-stop control and no battery temperature trip. The gauge may have its own protection, but its settings were not checked.
- **C3: the limits in the tree are the wrong ones.** The inherited `charger` and battery nodes come from a Xiaomi board and describe a 4.46 V single cell. This pack reads about 8.6 V, consistent with two cells in series. **Do not enable the MT6360 charger or reuse those limits.**
- **C4: poweroff may not stop anything.** It is reported not to cut power, and charging without Linux would continue regardless.

The Type-C controller also logged two pairs of hard resets, at 4206 s and 21790 s. The cause is unknown; the phone kept running.

These readings do not show that charging is safe. The correct voltage limit for this pack is not established here.

## 4. Idle power

### Observed

| Metric | Result |
| --- | --- |
| CPU idle | 99.95% since boot; 99.86% over 60 s |
| Time in core power-down (cpu0 / 4 / 7) | 98.6% / 98.7% / 98.8% since boot |
| Interrupts, context switches | About 331/s and 357/s, including the SSH sampling |
| Suspend | `freeze` and `deep` offered; 0 successes, 0 failures: never tried |
| Power button and idle action | Ignored by logind |
| GPU | Runtime status `active` |
| Wi-Fi | Not connected, power saving off; Bluetooth unblocked |

**Actual idle power is unknown.** The gauge reads 0 mA because USB is carrying the system.

CPU idling is good, so remaining savings are probably elsewhere:

- Only the first idle state per core is enabled; the deeper cluster and system states were removed.
- The kernel command line keeps unused clocks, regulators and power domains on (`clk_ignore_unused regulator_ignore_unused pd_ignore_unused`).
- The A55/CCI rail stays at 1000 mV without CPUFreq.
- `systemd-resolved` is the largest CPU user (140 s in 20.5 h), probably retrying without a network. The LVTS interrupt thread is next, at 21 s.

## 5. Ranked fixes

| # | Fix | Why this order |
| --- | --- | --- |
| 1 | **Operating rule now:** no unattended use, no load, and no USB power without someone present | Needs no software change |
| 2 | **Identify the MP2650 setup** from the stock DN2103 device tree and driver: bus, address, limits, watchdog, charge enable. Then add read-only reporting before any control | Charging is active today and invisible |
| 3 | **Fix the GPU false alarms**, then make confirmation fail safe: retry bad reads until enough valid samples exist, and re-check quickly instead of after 5 s | Needed before any GPU load |
| 4 | **Restore a hardware reset for the CPU domain only.** The request line is shared, so stage 3 on the GPU controller must be off or fixed first | The CPU domain had no false alarms |
| 5 | **Prove a thermal end action.** Test reboot and poweroff cold, then add critical trips below 115 °C that use whichever works | A trip with an unreliable action is false safety |
| 6 | **Build CPUFreq as a blacklisted module** with a chip-level check and a low maximum frequency. First run with `eem=0` | Provides cooling, but also raises peak heat |
| 7 | **Add battery temperature handling** once charge disable works | Depends on fix 2 |
| 8 | **Reduce idle power:** Wi-Fi power saving, GPU runtime suspend, then the `*_ignore_unused` flags one at a time | Measure first; the flags can break boot |
| 9 | **Clean up:** remove the `vsram-proc1-test` voltage hook (currently unbound), correct the outdated LVTS text, fix time sync | Low risk |

Deeper idle states and suspend come last. A failed resume may need physical recovery.

## 6. Supervised test plan

Run stages in order, one change at a time. Each stage needs its own approval. Keep the phone on a non-flammable surface, out of its case, with a person present and TWRP recovery ready.

| Stage | Test | Pass |
| --- | --- | --- |
| A. Idle power | Inline USB meter, 30 min at rest. No phone changes | Repeatable average; battery current still 0 |
| B. Charger facts | Offline review of stock DN2103 sources | Charger address and pack limits confirmed from two sources |
| C. End action | From cold and idle: one reboot, then one poweroff, with the USB meter attached | Reboot returns to Nura; power draw shows whether poweroff works |
| D. LVTS fix | New module, mode 3, 24 h idle | No GPU false alarms; all zones plausible |
| E. Reset path | Set `hw_reset_temp=55000` for one supervised boot, with gentle warming only | Confirmed reset at the set point, normal reboot |
| F. CPUFreq bind | Manual load, `eem=0`, capped to low frequencies, idle only | 3 policies, 3 cooling devices, stable for 30 min |
| G. Throttling | One little core, then one A78, then a cluster; 60 s steps, cooling to 35 °C between steps; frequency cap raised one step at a time | Throttling starts at the trip and temperature levels off |
| H. Charging | Only after B, and with working charge disable. Start at 50–70%, 5 V only, log every 5 s | Stays within the confirmed limits, terminates, and stops on command |
| I. Unplugged idle | Battery only, Wi-Fi on, 2 h, logged off-device | Average current and capacity drop agree |

Stage E matters because it tests the protection path without approaching 117 °C. The driver arms only if every sensor is at least 15 °C below the threshold, so the phone must start below 40 °C. Mode 3 accepts readings within 5 °C of the threshold, so expect the reset from about 50 °C.

### Stop criteria

These are proposed conservative limits, not manufacturer limits. **Any one ends the test.**

| Signal | Stop |
| --- | --- |
| Any SoC zone | 85 °C, or a rise above 5 °C/s |
| Any SoC zone before cooling is proven (A–F) | 60 °C |
| Battery | 42 °C, or 10 °C above its starting temperature |
| Pack voltage | Above the limit confirmed in stage B. **No confirmed limit, no charge test** |
| Charge current | Above the approved test value, or any current after a stop command |
| Sensors | A CPU zone or the gauge unreadable or frozen for 10 s |
| System | Unexpected reset, SSH loss over 15 s, kernel warning, or regulator fault |
| Physical | Swelling, smell, hissing, screen lift, or too hot to hold |

**On stop:** end the load, then unplug USB. Do not rely on poweroff cutting power. For swelling, smell or smoke, do not handle or reconnect the phone; move people away and call the fire service.

## 7. Decisions needed before hardware changes

1. **Charging until fixed:** keep the phone on USB only while supervised, or leave it disconnected? *Recommended: supervised only.*
2. **Battery condition:** can someone inspect it for swelling before any load or charge test? It has 1311 cycles. *Recommended: required.*
3. **Stock sources:** may the saved DN2103 backup and OnePlus kernel source be read for the MP2650 details? *Recommended: yes, first.*
4. **Next kernel build:** approve an LVTS-only build first, with CPUFreq in a later one? *Recommended: separate builds, so failures can be attributed.*
5. **Thermal end action:** reboot or poweroff at the critical limit? *Recommended: decide after stage C.*
6. **Equipment:** is an inline USB power meter available? Stages A and C depend on it.
7. **SSH trust:** confirm the host key through a separate channel, such as the phone's console, before any session that makes changes.
