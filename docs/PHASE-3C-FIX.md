# Phase 3C: permanent LVTS fix — vendor MT6893 converter setup

Replaces the shelved r4 patch (`denniz-lvts-confirm.patch`, pkgrel 4). The r4 approach
(four-sample filter + echo rejection, with the MT8192-style auto-RCK setup) failed gate L2:
calibration words stayed at 34–51 % on four controllers and one controller armed only after
4+ minutes. This fix changes the **converter setup**, not just the sampling.

## Design

The fix is a normal kernel package change on top of r3 (`denniz.patch`). `denniz.patch` is
unchanged; the new `denniz-lvts-confirm.patch` (pkgrel 5) replaces the r4 patch and adds two
new files under `drivers/thermal/mediatek/`:

- `lvts_mt6893.h` — the vendor MT6893 device setup (manual RC calibration, vendor start-up
  commands and analog values), gated behind `lvts_data::check_samples`.
- `lvts_hwp.h` — sample classification and over-temperature decisions. No register access,
  clock or allocation, so the same code runs in the offline simulation.

### 1. Vendor MT6893 converter setup (all controllers)

`check_samples = true` is set for **all seven** MT6893 controllers (both the MCU and AP
domains). Each controller runs the vendor sequence from OP-R `mtk_lvts_tc.c`:

1. Stop sensing and wait for idle.
2. Reset the device (`0x8103ffff`) and read the device ID (`0x8502fc55`), checking
   `0x81 + controller id`. Unlike the port, bit 30 (`CK26M_ACTIVE`) is left clear, matching
   the vendor.
3. Release the counting state machine (`03`/`04`/`05`), the `0A=C4`/`0C=7C`/`09=8D` analog
   values, the `08` oscillator toggle (`F5`/`FC`/`F5`), latency `07=A6`, and manual RC mode
   `0E=00`.
4. Manual RC calibration per sensor: single mode `06=78`, toggle, kick `03=02`, wait, read the
   RC count, and write `EDATA = RC × fuse R ÷ 16384`. A zero, or a count more than 6 % off the
   fuse reference, falls back to the fuse reference. The measured count has **no range check**:
   the vendor accepts any nonzero value within 6 % and uses the fuse otherwise, so the known
   junk count `0x4000` (16384) falls through to the fuse instead of aborting. Only the fuse
   reference itself is range-checked (1500–4500).
5. Normal selector `0D=10`, single low-power mode `06=B8`, `TSSEL=0x13121110`,
   `CALSCALE=0x300` (the port computed this but never wrote it), `MONCTL1=0x10000c`,
   `MONCTL2=0x10001`.
6. Enable sensing (`MONCTL0 = BIT(9) | valid_sensor_mask`).

**Why all controllers, not only the bad five.** Boot B proved the vendor setup on the GPU
controller (AP ctrl1) cut its junk from 64 % to 0.0 % over 6,384 reads (measured through the
four-sample filter, `MSRCTL0=0x492`); the other six were
left on r3 as controls. The fault is a per-converter tolerance (PHASE-3B section 1), so the two
clean controllers are clean only under the current conditions — the GPU rate already rose with
temperature, and no controller is proven immune. The vendor driver uses manual RCK for **all**
MT6893 controllers, so uniform setup is the vendor-tested configuration. Trade-off: we lose the
in-production control group, and the clean controllers have not been measured under manual RCK
on this phone (Boot B changed only AP ctrl1); the vendor's own shipped kernel is the evidence
that manual RCK is correct for all seven.

### 2. No hidden sensors, per-controller arming

Each controller arms **individually**. `mt6893_arm_domain()` walks the controllers and, for
each, runs `mt6893_sane()` — every described sensor must give three valid, plausible
(below threshold − 15 °C, above −20 °C) conversions read **directly from the measurement
register** within a bounded 20-sweep × 5 ms window. A sensor that is valid but has no thermal
zone (a hidden sensor) fails sanity, so that controller never arms and is logged. On success the
controller's `PROTCTL`/`PROTTC` are set, read back, the stage 3 status cleared, and the
stage 3 interrupt enabled. A controller that fails sanity, or whose write-back check fails, is
logged `NOT armed` and retried; the healthy controllers arm at once. This fixes the r4 defect
(PHASE-3B section 7) where one degraded controller silently held back its whole domain, and
the sanity check reads registers directly, so arming no longer waits on the 1 s zone cache
(r4's 4+ minute delay). Healthy controllers arm in ~15 ms each.

### 2a. Setup is retried

A single bad RC count, ID read or command timeout no longer costs a controller until reboot.
`mt6893_setup()` runs the whole sequence up to 3 times, each time from stop/idle/reset. Only
after the retries are exhausted is the controller marked `setup_failed` (logged once as
`dev_crit` and visible in `hwp_status`); the watch script must treat `setup_failed=1` as STOP.

### 3. The manual-calibration echo trap

With vendor coefficients a stale/manual `EDATA` echo reads **~189.4 °C** (measured in the
simulation: 189,442 mC), above the 117 °C trip. `lvts_hwp_classify()` rejects, before any hot
judgement:

- the original fuse R echo (`raw == calibration`),
- the new manual EDATA echo (`raw == edata`),
- a fixed `RDATA` pattern (`rdata & 0xffff == 0x4000`), the Boot A echo marker.

All sanity, confirmation and zone-polling reads go through this classification, so a controller
that returns only manual echoes (hot-looking) can neither false-restart nor be silently armed.
Real heat is unaffected: the classification only drops the exact echo signatures, and the
three-hot-vote and blind-heat paths still restart on real temperatures.

### 4. No four-sample filter (single samples for this image)

`MSRCTL0` is written **0** (single sample). r4 proved the filter mixes echoes into plausible
~110 °C values when they are common (PHASE-3A L2). **Boot B ran the four-sample filter
(`MSRCTL0=0x492`)** — its 0.0 % junk on the GPU was measured *through* that filter, which hides
isolated echoes, and it changed one controller only, so the fix cannot assume zero echoes on the
other six. Single samples plus the software classification reject each echo individually instead
of mixing it; the vendor periodic timing (`MONCTL1`/`MONCTL2`) is kept so the stage 3 comparator
still runs periodic measurements. One echo (189 °C) still trips the comparator, so `false_alarms`
and `polled` are recorded per controller in `hwp_status`. If comparators are given up while the
software junk rate stays near 0 %, `MSRCTL0=0x492` is the next thing to try.

### 5. Reload and suspend are refused, not made safe

Unloading `lvts_thermal` cuts the clock while sensing runs and leaves the converters stuck until
reboot (r3 and r4). The documented MT6893 resets exist but are **not usable here**: the infra
reset controller is only described up to bank 3, so the AP (bank 0, bit 0) and MCU (bank 4,
bit 10) thermal resets are absent from `clk-mt6893-infra_ao.c`, and a shared MCU/SSPM reader has
not been ruled out (PHASE-3B section 4). So the module pins itself
(`try_module_get(THIS_MODULE)`) so `rmmod` fails with "module is in use", sets
`suppress_bind_attrs` so the sysfs unbind is not offered, and `lvts_remove` (still reachable on
unbind) stops sensing and waits for idle before cutting the clock.

**System suspend is refused on MT6893** twice: a PM notifier returns `-EBUSY` at
`PM_SUSPEND_PREPARE` (before any device sleeps, as Boot B did), and the noirq `lvts_suspend`
callback returns `-EBUSY` as a second barrier. Resume does not re-run the device setup, so a
converter that dropped its manual calibration while the clock was gated would read about 239 °C
and could restart the phone. Re-running `mt6893_setup()` on resume is the follow-up; until then
the phone stays awake.

### 6. Kept from r4

Invalid-sample classification (zero, not-valid, cold), bounded read retries, suspend/remove
safety, the `hwp_status` sysfs file, and the mode 3 sensor-confirmed reset (now per controller).
Dropped: the four-sample filter, the domain-wide arming, and the confirm-then-rearm window in
favour of the register-level sanity check.

## Differences from r4

| Aspect | r4 | This fix |
| --- | --- | --- |
| Converter setup | MT8192-style auto-RCK, unchanged | Vendor MT6893 manual RCK + analog values, all 7 controllers |
| CALSCALE | computed, never written | written (0x300) |
| Device commands | `0xC103…` (bit 30 set), ID reg 0xFF | `0x8103…`/`0x8502FC55` (vendor, bit 30 clear), ID reg 0xFC |
| Filter | 4-sample (0x492) | none (0), single sample |
| Arming | whole domain, zone-cache sanity | per controller, direct register sanity |
| Echo handling | calibration word only (cold) | original + manual EDATA + RDATA 0x4000 |
| Reload | unsafe, undocumented | rmmod refused, unbind suppressed, stop+idle in remove |
| Suspend | allowed, no re-setup | refused on MT6893 |
| Setup failure | abort once | retried 3 times, then setup_failed |

## Test evidence

All gates offline, `make test`, `make check`, `git diff --check` pass.

- **Vendor writes match the vendor sequence.** The `vendor CONFIG writes on AP ctrl1` scenario
  captures every `LVTS_CONFIG` word the driver sends and compares it to the 33-command vendor
  stream (reset, ID, init, per-sensor RCK, normal selector, single mode). Exact match.
- **Calibration is exercised with real counts.** Whole-driver scenarios feed measured RC counts
  through `on_rdata`: 2750 (kept), 2920/2921 (the 6 % boundary), 0 (fuse), and 0x4000 (fuse,
  not aborted); each checks the exact EDATA of all 17 sensors and the fallback flags.
- **Failure and recovery paths.** A transient wrong ID is recovered by the retry; a stall at
  each of the 33 CONFIG command positions and each readback-register corruption ends in
  `setup_failed` (never a hang); a TOPRGU request that will not clear rejects the domain;
  RDATA 0x4000 through the driver is vetoed as an echo with no false restart; MT6893 refuses
  suspend.
- **Deliberate-defect mutations.** Thirteen defects applied to the packaged source are each
  caught by a scenario: EDATA shift 13, RC count ignored, RC read from the wrong register, 6 %
  fallback disabled, EDATA readback removed, MONCTL0 enable readback removed, PROTTC/PROTCTL
  arming readback removed, the 30 µs counting wait removed, RDATA veto removed, TOPRGU check
  always "ok", the module pin removed, remove stop/idle removed, and the resume skip removed.
- **r3 writes unchanged for other SoCs at probe.** `test_other_socs_unchanged` replays the
  register trace of all 11 non-MT6893 configurations before and after the patch; identical.
  This covers probe and reads only. On removal the other SoCs now also get a `MONCTL0` write
  (filtered mode) and all SoCs lose the sysfs bind/unbind attribute (sensible, but not covered
  by the trace test).
- **Echo trap.** The decision test measures the manual EDATA echo at 189,442 mC and confirms it
  classifies as an echo, not heat; `only manual EDATA echoes` never restarts, `manual EDATA
  echoes never restart` (20 false events) never restarts, and the original journal's 485 events
  replay with no false restart.
- **Abort paths.** A wrong device ID aborts only AP ctrl1 (others arm); a bogus RC reference
  aborts on "fuses" while the other controllers arm. A failed controller logs "disabled, NOT
  protected".
- **Heat.** 300 runs at 118 °C / 56 % bad reads: 0 missed, worst 62 ms. 300 runs of bad bursts:
  0 missed, worst 830 ms. `test_heat_the_previous_driver_missed`: previous driver 167/400,
  patched 400/400.
- **Arming.** Per-controller arming: a dead-from-boot GPU leaves AP ctrl0 armed while the GPU
  stays degraded; healthy controllers arm in milliseconds (r4's late arming is gone).
- **Removal, stress, false-alarm limit, mode 1/2, test threshold, hwp_status** all pass
  (55 whole-driver scenarios, 0 failures), including suspend refusal through the PM notifier and
  the noirq callback, module pinning and `suppress_bind_attrs`, removal stopping sensing before
  the clock, resume skipping a failed controller, and the RC counting wait.
- **Boot A/B diagnostics are unaffected.** `tests/lvts/diag`, `test_lvts_boot_a.py` and
  `test_lvts_boot_b.py` build **r3 plus the diagnostic patches** and pass unchanged: they do not
  compile or exercise this fix, they only confirm the fix does not disturb the diagnostics.

The module pinning and `suppress_bind_attrs` are verified by inspection and the arm64 build;
the simulation cannot model `rmmod` or sysfs unbind.

## Remaining risks

- **No phone data for the permanent fix.** The vendor setup was proven on one controller
  (Boot B, GPU only). The other six controllers and the two formerly-clean controllers have not
  run the vendor setup on this phone.
- **System suspend is refused** on MT6893 (re-setup on resume is the follow-up); the phone stays
  awake until it is implemented.
- **Exclusive LVTS ownership is unproven** (PHASE-3B section 4). No SSPM/SCP reader was found,
  but positive assurance would need boot-chain documentation.
- **Temperature coefficients.** The port keeps 250460; the vendor uses 252500, about 0.7 °C low
  near 117 °C. Not a blocker; left unchanged to keep r3 behavior.
- **Register meaning** comes from names and vendor comments, not a datasheet.
- **`make check` and the arm64 build** are offline; no image was built or flashed.

## Pre-flash checks (before any image build or boot)

- Read the seven RC eFuse references under r3 (root, read-only): the 88 bytes at offset 0x1c0
  of the eFuse nvmem. Only reference 4 (the GPU) has been read on this phone; an out-of-range
  reference on another controller aborts that controller after all three setup attempts.
- Write and test the watch script with the STOP list: `setup_failed=1`, a missing `hwp_status`,
  fewer than 17 readable zones, any controller unarmed after 60 s, `degraded=1`, `polled=1`, a
  reset, a kernel warning, a zone at 45 °C or more, or a 5 °C jump.
- Commit the fix without `.lvts-work/` and `denniz-touch.patch`.
- Keep a verified r3 boot.img + rootfs pair with checksums, and the TWRP recovery image with a
  checksum. Copy user data first: restoring the r3 pair erases userdata.
- The old r3 build `EXAMPLE-BUILD-ID` fails `make verify` (archived config); settle that
  before relying on it for rollback.
- Remove and sync `/etc/modprobe.d/lvts-boot-a.conf`, `lvts-boot-b.conf` and any L2 override.
- L2 gate limits: `MSRCTL0` is now intended to be 0. Done = all seven armed, echo below 1 % per
  controller, no zero readings and nothing above 130 °C over 30 minutes idle, and AP ctrl0 /
  MCU ctrl1 no worse than in Boot A.
- During the test: no suspend and no GPU load until L2 passes.

## Changes-3 (review follow-up)

- Measured RC count: no range check; any value more than 6 % off (or 0, or 0x4000) uses the
  fuse; only the fuse reference is range-checked.
- `mt6893_setup()` retries the full sequence 3 times, with a 10–20 ms pause between attempts,
  before `setup_failed`; the final message reports the first failure step.
- MT6893 refuses suspend through a PM notifier at `PM_SUSPEND_PREPARE` and again in the noirq
  callback; resume no longer re-enables sensing on a failed controller.
- `suppress_bind_attrs`; `lvts_remove` stops sensing and waits for idle before the clock is cut.
- Whole-driver tests for real RC counts (2750/2920/2921/0/0x4000), exact EDATA for 17 sensors,
  timeouts at every command, each write-readback failure (config, enable and arming), RDATA
  0x4000, TOPRGU failure, suspend refusal, module pinning, removal stop-idle, resume skip and
  the RC counting wait; a thirteen-defect mutation set, all caught. 55 scenarios, 0 failures.
- Removed the unused `saved_irq`/`saved_low`/`saved_high` fields.

## Files changed

- `device/testing/linux-oneplus-denniz/denniz-lvts-confirm.patch` — replaced with the vendor-setup
  patch (adds `lvts_hwp.h`, `lvts_mt6893.h`; rewrites `lvts_thermal.c`).
- `device/testing/linux-oneplus-denniz/APKBUILD` — pkgrel 4 → 5, new checksum.
- `tests/lvts/sim.h`, `tests/lvts/logic_test.c`, `tests/lvts/driver_test.c`, `tests/test_lvts.py`
  — adapted for the new decision code and vendor writes.
- `.gitattributes` — skip whitespace checks on `*.patch` (their diff context lines).
- `docs/PHASE-3A.md` — L2 outcome noted (consistency).
- `docs/PHASE-3C-FIX.md` — this document.

## build-host.example.invalid arm64 build

Built on build-host.example.invalid in an isolated directory (`~/lvts-cfix-build`), no sudo, no network, holding the
pipeline lock shared only to copy the pristine source and toolchain; no chroot or existing
`/var/tmp` directory was disturbed.

| Check | Result |
| --- | --- |
| Method: r3 rebuilt the same way | Same as the shipped r3 module except the 20-byte build ID |
| Kernel configuration | Identical to the one embedded in the r3 kernel, unchanged after the patch |
| Version string | `7.3.3-oneplus-denniz SMP preempt mod_unload aarch64`, same as r3 |
| Name, description | Same as r3; only the `hw_reset_mode` parameter text changed |
| Imported symbols | 10 added (`__msecs_to_jiffies`, `__udelay`, `_dev_crit`, `_raw_spin_lock`, `_raw_spin_unlock`, `disable_irq`, `ktime_get_with_offset`, `sysfs_emit_at`, `system_highpri_wq`, `try_module_get`), `jiffies` removed; all exported by the rebuilt kernel, 0 unresolved |
| Warnings | None for this driver, also with `W=1 -Werror`; the pre-existing `mtk_logstore_probe` section mismatch is unchanged |
| Size | 38,424 to 60,832 bytes |

Stripped fix module SHA-256: `bd7a5dd9a25669b6cb27c18fe46643061a384be21b59e72e573ad26f499af3fd`.
No package or image was built or flashed.
