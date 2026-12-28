# Phase 3D: CPU cooling first, GPU and charging evidence

Offline review after R9. **The phone was not contacted.** This note covers the installed R9 state and the proposed r10 source change in this commit. No image or package was built, installed or flashed.

## Verdict

**R9 is not safe to leave alone on USB.** Its LVTS reset path is a useful last resort, but R9 has no CPU or GPU slowdown, and Linux cannot inspect or stop the charger. The most urgent charging fact — the live MP2650 charge-voltage, termination, watchdog and battery-temperature settings — is still unknown.

The smallest heat change with good evidence is now written: mainline CPU idle-injection cooling at the existing 75 °C and 95 °C passive trips. It never raises a clock or voltage. It does **not** cool the GPU, make charging safe, or make unattended use acceptable.

## Sources and limits

- Port source: `device/testing/linux-oneplus-denniz/denniz.patch`, `denniz-lvts-confirm.patch`, R9 package patches and `denniz_defconfig`.
- Installed observations: `PHASE-3.md`, `R6-MOBILE.md`, `R8-MOBILE.md`, `PHONE-TEST-CHECKLIST.md`, and the saved R8/R9 session logs those notes summarize.
- OnePlus Android 11 source, commit `48f1797695e24d46986a7c87dd91dd21cbf8c342`:
  - `arch/arm64/boot/dts/mediatek/oplus6893/common/oplus6893_20817_charger.dtsi`
  - `drivers/power/oplus/charger_ic/oplus_mp2650.c` and `.h`
  - `drivers/power/oplus/oplus_charger.c`
  - `drivers/power/oplus/oplus_battery_mtk6893R.c`
  - vendor LVTS and CPUFreq sources named in `PHASE-3-DESIGN.md` and `PHASE-3B-SENSORS.md`.
- Pinned kernel source on build-host.example.invalid: `~/nord2-work/denniz-pipeline-r9/kernel-dev/pristine`, base `b47fa6cd6f7c`.

No MP2650 datasheet, bootloader source, battery maker limits, live charger registers, actual CPU frequency, or GPU clock value was available. Statements below distinguish source facts from inference.

# Part 1: present state

## CPU clocks

**R9 has no active CPUFreq policy.** The custom driver and its MCUPM device-tree node exist in the source (`denniz.patch:4176`, `:6631-6638`), but `CONFIG_ARM_MT6893_MCUPM_CPUFREQ` is not set. The phone previously showed no policies (`PHASE-3.md:75-76`), and R9 kept the R8 kernel modules (`PHONE-TEST-CHECKLIST.md:357-359`).

The custom driver says the bootloader-loaded **MCUPM firmware owns the CPU PLLs and Vproc/Vsram rails** (`denniz.patch:6658-6675`). With its Linux driver absent, Linux neither knows nor requests OPP changes. Live rail readings suggested A78 at the lowest table voltage and A55/CCI at the highest, but voltage is not frequency (`PHASE-3.md:78-84`). Therefore:

- controller now: bootloader/MCUPM inherited state;
- actual frequencies: **unknown**;
- Linux CPU thermal slowdown on installed R9: **none**;
- SSPM/SCP thermal control: no Linux start path found; secure or boot-chain firmware activity remains unknown (`PHASE-3B-SENSORS.md`, section 4).

## GPU clock

Panfrost runs the Mali-G77, but the Denniz DT has no GPU OPP table. The clock and voltage stay at the bootloader-set values (`R6-MOBILE.md:46`). There is consequently no Panfrost devfreq device, no devfreq cooling device and no thermal map for GPU0/GPU1. An earlier direct MFGPLL rate change hung boot because the vendor switches to a safe sub-clock first (`denniz.patch:29-31`).

R9's five-minute GPU session reached 45.7 °C SoC and 30.2 °C battery, below the supervised limits, but that is not a load or throttling proof (`PHONE-TEST-CHECKLIST.md:455-466`).

## Thermal trips and final action

Installed R9 uses the permanent MT6893 LVTS converter setup and mode 3 confirmation. R9 reported all 17 zones and seven controllers armed (`PHONE-TEST-CHECKLIST.md:319-331`). The driver defaults to sensor-confirmed mode 3 (`denniz-lvts-confirm.patch:486-490`) and calls `emergency_restart()` on confirmed heat (`:629`).

| Protection | Installed R9 result |
| --- | --- |
| CPU passive trips | 75 °C and 95 °C, but no cooling device on R9, so no action |
| CPU and non-CPU `hot` trips | 115 °C; notify only, not shutdown |
| Kernel `critical` trips | None |
| LVTS comparator | 117 °C on both domains (`denniz.patch:52-64`) |
| Mode 3 software polling backstop | Restarts on sustained readings near threshold; effective point is about 112 °C by design |
| Kernel watchdog | About 31 s in the earlier live read; recovery from thermal-path failure is untested (`PHASE-3.md:33-34`) |
| Forced poweroff fallback | Disabled; ordinary critical shutdown is not yet a safe final action (`PHASE-3.md:65-69`) |

**What hardware does by itself:** the LVTS comparator can assert the shared TOPRGU thermal-reset request in direct mode 2, but mode 3 deliberately disables that direct request and handles the interrupt in Linux because the old GPU setup produced false alarms. The permanent setup fixed the observed converter problem and has armed cleanly on R9, but the direct reset path has not earned a long clean trial. PMIC or silicon thermal shutdown may exist, but no source or live proof here establishes its threshold or coverage. Do not count it as protection.

## Charging controller and pack

The active Linux power supply is the TI bq28z610 fuel gauge on `i2c7`; it reports the two-cell pack but does not control the charger (`denniz.patch:4137-4145`, `PHASE-3.md:100-106`). The MT6360 charger child is deliberately disabled because Denniz charges through another chip (`denniz.patch:4104-4113`). The Type-C port is sink-only and advertises 5 V only (`denniz.patch:4114-4121`).

OnePlus board source identifies an MP2650-family charger on `i2c11`, address `0x5c`, 100 kHz (`oplus6893_20817_charger.dtsi:2262-2277`). The board is two cells (`:129-136`). Stock normal limits are per cell: 4.435 V and 1.1 A from 16-45 °C, 4.130 V and 0.6 A from 45-53 °C, with software stopping above 53 °C (`:80-93`). The ordinary termination current is 120 mA and recharge drop 100 mV (`:43-45`). These are source values for a new pack, not verified live settings or recommendations for this 1311-cycle pack.

### Who controls it now

- **Linux:** nobody. There is no MP2650 node or driver in the port (`PHASE-3.md:108-115`).
- **Bootloader or the last Android session:** probably left the MP2650 registers that now govern charging; exact state unknown.
- **MP2650-family chip:** performs whichever current, voltage, enable, termination, timer and NTC behavior those surviving registers request.
- **bq28z610 gauge:** reports voltage, current, temperature, state of charge and health data. Its protection/FET configuration has not been read, so it is not credited with a cutoff.
- **OnePlus fast charge:** stock source uses proprietary WRAP/charger-ID software and a two-cell path (`oplus6893_20817_charger.dtsi:127-137`). That software is absent, the Linux Type-C policy is 5 V only, and the observed session had no PD contract (`PHASE-3.md:105`). Fast charge is therefore not expected to be active, but only a USB-meter/current trace can prove that for a session.

### Hardware timers, end-of-charge and temperature

The MP2650 header says register `0x09` selects a watchdog, charge safety timer and charge-termination enable (`oplus_mp2650.h:199-224`). Stock init is not a safe template: it disables hardware charge termination, disables the charge safety timer, enables charging, enables a 40 s watchdog and sets 500 mA input (`oplus_mp2650.c:1797-1856`). Android kicks that watchdog in its charging loop (`oplus_charger.c:6542-6549`). What watchdog expiry does is not stated in the source.

Stock's later register-by-register reset writes `0x36` to register `0x0a` (`oplus_mp2650.c:1283-1294`), which the header decodes as NTC control disabled (`oplus_mp2650.h:242-246`). Android supplies its own software temperature bands. Linux supplies none. Until `0x0a` is read, assume the charger chip's battery-temperature cutoff is unavailable.

### USB left connected at 100%

**Unknown, and not proven safe.** At about 98%, the gauge once showed a 95-104 mA top-up at 8.734-8.738 V, then zero current about 24 s later; two later windows also showed zero (`PHASE-3.md:101-108`). This fits charge termination or a top-up/recharge cycle, but no full charge was observed.

Stock source requests `recharge_after_full` (`oplus6893_20817_charger.dtsi:136`) and has both chip-status and software-full paths. But stock init also disables chip termination and the safety timer. Therefore the behavior at 100% depends on live register state left by bootloader/Android. It may stop and periodically top up, hold constant voltage, or use another protection path. No claim beyond the short 98% observation is justified.

# Part 2: options, smallest first

## CPU heat

1. **Idle-injection cooling at existing passive trips — implemented here.** Mainline `CPU_IDLE_THERMAL`; 10 ms idle periods, one cooling device per CPU, 0-75% state from 75 °C and 75-100% from 95 °C. Low structural risk: it only removes execution time and never changes PLLs or rails. Risks: latency, reduced SSH responsiveness near 100%, and no phone proof yet.
2. **MCUPM CPUFreq, initially blacklisted/manual.** Build as a module, require `eem=0`, check the chip's CPU level, cap every policy to low OPPs before allowing a governor, and prove cooling devices. Medium/high risk: binding initializes firmware tables and can raise dormant A78 performance and voltage; removal does not restore the boot state.
3. **Critical reboot below the LVTS last resort.** Only after cold tests prove `emergency_restart` and the complete boot loop. Do not use poweroff until a meter proves it removes or safely limits power. Medium risk: reboot loop while hot.

## GPU heat

1. **Existing supervised guard:** stop the shell/load at conservative temperatures. It reduces exposure but is not throttling and does not protect arbitrary workloads.
2. **Panfrost devfreq plus `DEVFREQ_THERMAL`.** Preferred end state, using a board-specific OPP table and cooling maps for GPU zones. Requires vendor-confirmed OPP voltages, safe MFG clock-parent switching, regulator ownership, and a read-back test. High risk until those facts exist; a direct MFGPLL write already hung boot.
3. **Thermal daemon that stops GPU clients.** Smaller than devfreq but process-specific and easy to bypass. Useful only as a temporary second guard, not unattended protection.

No GPU clock patch is proposed now.

## Charging

1. **Operating rule:** USB only while a person is present; otherwise unplug. No software change, lowest risk.
2. **Read six MP2650 registers once:** voltage `0x04`, enable/suspend `0x08`, watchdog/timer/termination `0x09`, NTC `0x0a`, status `0x13`, revision `0x15`. No scan and no fault register `0x14` initially because read-to-clear behavior is unknown.
3. **Read-only power-supply/I2C driver.** Probe must perform no reset, setup, GPIO or writes. Report raw and decoded values; bus error means unknown. Low risk after the one-shot read proves identity.
4. **Limiting-only control.** Add only charge disable/suspend and lower current/voltage controls, exposed through standard `power_supply` properties where possible. Every write needs masked update, read-back and failure reporting. Initial default must preserve the existing state; a later explicitly enabled safety policy may only reduce or stop charge. Medium risk because a wrong register write is a battery/fire hazard.
5. **Battery-temperature and charge-ceiling policy.** Only after charge disable is proven. Stop, rather than increase, on missing gauge data, high battery temperature or a conservative user ceiling. Never enable the vendor driver: its probe resets the chip, writes 4.5 V-per-cell fast-charge values, disables termination/timer and enables charging (`oplus_mp2650.c:1797-1856`, `:2315-2321`).

Never raise voltage/current, enable fast charging, bypass NTC/protection, or reuse the inherited Xiaomi single-cell limits.

# Part 3: first heat change and offline proof

## Change

`linux-oneplus-denniz` r10 source now enables:

```text
CONFIG_POWERCAP=y
CONFIG_IDLE_INJECT=y
CONFIG_CPU_IDLE_THERMAL=y
```

Each CPU has a `thermal-idle` node with a 10 ms idle duration and 500 µs exit-latency limit. Each CPU sensor maps to its corresponding CPU's idle device. Existing CPUFreq maps, trip temperatures, 115 °C hot trips and 117 °C LVTS reset remain unchanged (`denniz.patch:25-31`, `:491-562`, `:5222-5227`).

This is CPU-only. It is intentionally useful even while the unproven MCUPM CPUFreq driver remains disabled.

## Offline tests

- `tests/test_thermal_idle.py`: all eight nodes and maps, required config, unchanged trips/reset, and no invented GPU cooling map.
- build-host.example.invalid isolated build: `~/thermal-idle-build`, no network or sudo, new source/output directories. `denniz_defconfig`, `olddefconfig`, the Denniz DTB and `drivers/thermal/cpuidle_cooling.o` compiled. Decompiled DTB contains eight `thermal-idle` nodes, eight 10 ms durations and sixteen idle-map bounds. Pre-existing DT warnings remain; no new compile error.
- No package, full kernel, image or QEMU boot was built. A kernel/DT change requires `make verify` before any phone proposal under `AGENTS.md`.

Charging remains design and probe plan only.

# Part 4: supervised phone plan

Every stage requires the owner at the phone. Keep it out of its case on a non-flammable surface. No plain `reboot`; use the established bootloader/recovery route. **Stop:** SoC 50 °C for the first r10 checks, later 60 °C; battery 42 °C or +10 °C from start; rise over 5 °C/s; unreadable/frozen sensor for 10 s; SSH loss over 15 s; kernel warning; unexpected reset; swelling, smell or hissing. On heat or battery concern, stop load and unplug USB; do not rely on poweroff.

## A. First phone test: R9 read-only charger facts

**OWNER OK:** connect USB/SSH and allow one supervised `sudo` read. Do not install, reboot or scan a bus.

```sh
sudo denniz-ui status
for a in /sys/class/i2c-adapter/i2c-*; do
    printf '%s ' "${a##*/}"
    readlink -f "$a/device"
done
# Set B only to the adapter whose device path contains 1101a000.i2c.
B=<number>
test ! -e "/sys/bus/i2c/devices/$B-005c/driver" || { echo STOP:driver-bound; exit 1; }
for r in 04 08 09 0a 13 15; do
    printf 'reg %s: ' "$r"
    sudo i2ctransfer -f -y "$B" w1@0x5c "0x$r" r1
 done
sudo denniz-ui status
```

If `i2ctransfer` is absent, stop; do not install tools without another approval. Stop on any I2C error. Do not read `0x14`, write a data value, scan addresses, or repeat in the same start. Save raw bytes and decode offline. Undo: none; then unplug unless someone remains present.

## B. Before r10 reaches the phone

1. Run `make test`, `make verify` and the required kernel build; inspect the final DTB and embedded config.
2. Build an r10 package/image pair in a new build directory. Keep the verified R9 boot/root pair and TWRP checksum.
3. Because this changes the kernel and boot image, obtain separate owner approval for package install, `recovery` flash and restart. QEMU cannot prove cooling, but `make verify` is mandatory.

## C. First r10 boot: read only

```sh
uname -r
sudo denniz-ui status
for c in /sys/class/thermal/cooling_device*; do
    printf '%s type=' "$c"
    cat "$c/type"
    printf 'max='; cat "$c/max_state"
    printf 'cur='; cat "$c/cur_state"
done
for z in /sys/class/thermal/thermal_zone*; do
    printf '%s %s ' "$z" "$(cat "$z/type")"
    cat "$z/temp"
done
```

Pass: eight `idle-cpu*` cooling devices, maximum 100, current 0 while cool; 17 plausible zones; seven LVTS controllers armed; no warning. Leave idle and supervised for 30 minutes. Stop and roll back on a missing cooling device or any limit.

## D. Cooling action, separate OWNER OK

Start below 40 °C. Test one CPU only and first prove manual idle injection at 50%, without trying to reach the 75 °C trip:

```sh
C=$(grep -l '^idle-cpu0$' /sys/class/thermal/cooling_device*/type | head -n1)
test -n "$C" || { echo STOP:no-cpu0-cooling; exit 1; }
echo 50 | sudo tee "$C/cur_state"
time taskset -c 0 sh -c 'i=0; while [ $i -lt 2000000 ]; do i=$((i+1)); done'
echo 0 | sudo tee "$C/cur_state"
cat "$C/cur_state"
sudo denniz-ui status
```

Pass: command completes more slowly than a separately approved state-0 baseline, temperatures remain below limits, and `cur_state` returns to 0. Undo immediately on any interruption: `echo 0 | sudo tee "$C/cur_state"`; if uncertain, end load and restart through the approved route. Do not heat the phone to 75 °C until this mechanism and automatic binding have separate review.

## Biggest unknown

The live MP2650 register state — especially charge voltage, termination, timer/watchdog and NTC mode — determines whether USB left connected is merely aging the pack or can become unsafe. It must be read before any unattended-power claim.
