# Phase 3A: LVTS patch, for independent review

Implements sections 2.4 and 2.7 of [PHASE-3-DESIGN.md](PHASE-3-DESIGN.md).

| Gate | Status |
| --- | --- |
| **L0**, offline review and tests | **Pass.** All 478 events in the phone's journal were replayed, plus 7 from earlier boots |
| **L1**, arm64 build compared with r3 | **Pass for the module.** No r4 package or image was built |
| **L2**, on the phone | **Fail:** calibration words still common, one controller armed minutes late |
| **L3, L4** | Not started |

The new module has never run on the phone. Committed locally, not pushed.

## Changes

| File | Change |
| --- | --- |
| `device/testing/linux-oneplus-denniz/denniz-lvts-confirm.patch` | New, applied last. Changes `lvts_thermal.c`, adds `lvts_hwp.h` (decision code with no hardware access) |
| `device/testing/linux-oneplus-denniz/APKBUILD` | Adds the patch and its checksum, `pkgrel` 3 to 4 |
| `tests/test_lvts.py`, `tests/lvts/` | Offline tests that take the code from the packaged patches, plus the original journal samples |
| `tools/nordbuild/remote_ops.py`, `tools/nordbuild/verify.py`, `tests/test_pipeline.py` | Archive the configuration of the kernel that was built |

Driver behaviour, MT6893 only unless noted:

- **Sampling:** `MSRCTL0=0x492`, `MONCTL1=0x10000c`, `MONCTL2=0x10001`. The values read back are logged at probe.
- **Normal reads:** zero, calibration word, below −40 °C or no valid bit is retried up to 8 times. Then the last good value is used if it is at most 1 s old, else `-EAGAIN`.
- **Stage 3 event:** status cleared first, then checked in a work item: hot, cool or unknown, in windows of 20 samples. A cool verdict re-arms at once. Unknown never counts as a false alarm.
- **Unknown for 5 s:** restart if there is other evidence of 95 °C, otherwise degraded and still checked every 100 ms.
- **Zone polling:** three hot readings restart the phone, also before arming. A zone that cannot be read for more than 1 s starts a check by itself.
- **Hot samples expire** after 5 s without another hot one.
- **Arming** is retried every 10 s without limit. Suspend and removal stop all work; resume arms again.
- **Ten false alarms in 10 min** turn that comparator off; the controller is then sampled every 100 ms.
- **Default is mode 3.** The direct hardware reset (mode 2) stays available but off. The TOPRGU request is switched off when arming, as before.
- **New read-only file** `hwp_status` on each LVTS device: state and sample counts per controller.
- **All SoCs:** a lock around the interrupt-enable register. Without it, a zone update could silently undo arming.

## Defects found in this review, now fixed

| Defect in the first version | Effect | Regression test |
| --- | --- | --- |
| A sensor that died while hot started no check. The comparator sees a calibration word as cold, so no event comes | **Missed heat**, until some other event | Unreadable at 100 °C and at 30 °C, no event |
| An event arriving during a running check could be dismissed on samples taken before it. The first version could reach this only narrowly; the fix above would have made it common | **Missed heat** | Event at 1000 different moments of a check |
| Hot samples never expired | Three old glitches could restart a cool phone | Samples 4.9 s and 5.1 s apart |
| A failing zone read could start a check after suspend or removal had stopped them | Register access with the clock off | 600 runs with failing reads during suspend or removal |
| A check resumed after suspend kept its old samples | A verdict on stale data | Leftover hot samples; leftover cool samples of a degraded controller |
| The 5 s limit for an unreadable controller started again at every resume | **Missed heat** if the phone wakes only for short periods | Unreadable at 100 °C, awake 2 s at a time; one hour asleep must not count |

### Short suspends: zone votes and cached readings

Resume does not clear the hot votes of zone reads or the last good reading. **This is not a defect, and clearing the votes would be one.**

- **Why the votes stay:** after a resume, stage 3 is off for at least 1 s and the kernel reads each zone once immediately. A phone awake for under 1 s at a time may get one GPU reading per wake-up. A test with 118 °C and 600 ms wake-ups restarts on the third; with cleared votes it never does.
- **Why they are safe:** a restart still needs a hot reading after the resume. One cool reading clears the votes, and their 5 s age limit includes the time asleep.
- **Cached reading:** it is reported only while under 1 s old, including the time asleep. It never counts as a vote, and stage 3 is not armed on it, because arming is tried 1 s after the resume.

The check's own samples are different: three new ones take 15 ms, so dropping the old ones costs nothing.

### Kernel behaviour confirmed

Reading the pinned kernel confirmed two assumptions:

- After `-EAGAIN` the thermal core keeps polling a zone every 250 ms and never disables it.
- `emergency_restart()` does not return on arm64. If the restart handlers fail, the CPU spins with interrupts off, and only the watchdog can recover the phone. That recovery is untested.

## L0: offline tests

Run with `make test`. The pinned base driver is kept in `tests/lvts/lvts_thermal.base.c` and checked against the hash in `denniz.patch`.

| Check | Result |
| --- | --- |
| `make check`, `make test`, `git diff --check` | Pass; 38 tests |
| Patch on pinned source | Applies with no fuzz or offset; blob hashes match |
| **Case 1:** 485 original events | No restart; armed again after each. 859 cool samples, 1081 calibration words, no zeros or other values |
| One GPU sensor at 118 °C, 56% bad reads, 400 runs | Reset within 1 s: previous driver **167**, patched **400** |
| Both GPU sensors at 118 °C, 56% bad reads, 300 runs | None missed, worst 56 ms |
| Same, bad bursts up to 500 ms, 300 runs | None missed, worst 830 ms (1490 ms in 10,000 runs of the decision code alone) |
| Random events, bad reads, suspends and task switches, then heat, 300 runs | None failed |
| 11 other SoC configurations | Register writes at probe and readings identical before and after. MT7987 readings not compared: the base has no conversion for it |
| 20 deliberate defects | All caught |

### Journal samples

`tests/lvts/journal-samples.txt` holds **485 original events**:

- **478 from the phone's current boot,** the one docs/PHASE-3.md describes with 447 events. It is still running and still logging. This is every event in its journal, exported on 2026-12-27 at about 80,800 s uptime.
- **7 from three earlier boots,** recovered from local session records. The journal no longer holds those boots.

**Export:** over USB, unprivileged and read-only, with the ED25519 host key checked against the expected fingerprint. Only `lvts: stage 3` lines were taken, with hostname and pointer removed on the phone. The temporary host-key file and raw export have been deleted.

**Cross-checks:** the first 447 events give the same counts as docs/PHASE-3.md: 501 GPU0, 482 GPU1 and 272 double calibration words in 894 snapshots. The 24 events recovered earlier are identical in the export.

What the data shows:

- **The false-alarm limit would have been reached.** At the logged times, the tenth event within 10 minutes is event 165, about 7.3 h after boot. If the filter does not reduce the events, the GPU comparator will be given up within hours and that controller polled every 100 ms until reboot. That is safe by design, but gate L2 should expect it.
- **GPU controller only.** No other controller has ever raised an event, so no other dumps exist.

Limits: each event has only two snapshots, 1 ms apart, which the whole-driver test repeats in turn. For 265 events that leaves at least one sensor unreadable, so the driver reports degraded and does not restart. The old driver did not log the valid bit; the test assumes it was set.

## L2: first run on the phone, 2026-12-27: FAIL

r4 ran for one clean boot, idle at 31-35 C. The installed module stayed r3.

- **The filter does not remove calibration words.** They were up to about half of all samples on the affected controllers; the L2 limit is 1%. Filtered mixes that decode as too cold were common as well.
- **The controller of the four little cores (MCU ctrl2) armed only 261-276 s after boot.** It was degraded 5 s after probe and had about 5% usable samples. The driver logged its domain as armed at 38 s regardless.
- Two controllers (AP ctrl0, MCU ctrl1) had no bad samples after probe, so the fault is not common to all of them.
- No zero reading, false alarm or restart in the first minutes. All 17 zones read plausibly, thanks to the read retries.
- **Reloading the module breaks the sensors until reboot,** with r3 as well. The device tree has no `resets` entry for LVTS, so the driver's domain reset is skipped (likely cause, not proven). Do not swap this module live.

As agreed for this gate, the limit is not relaxed: the sampling design has to be revisited before r4 is used.

**Resolution:** the permanent fix in [PHASE-3C-FIX.md](PHASE-3C-FIX.md) replaces this r4 patch (vendor MT6893 converter setup). The r4 patch file was replaced; it exists only in git history.

## L1: arm64 module

**Repeated for the final patch.** Built on build-host.example.invalid in a private directory from copies of the pinned source and the cross toolchain, in a sandbox without network or sudo. The pmbootstrap chroots, their mounts and the shared build trees were not touched. The pipeline lock was held shared while copying.

| Check | Result |
| --- | --- |
| Method check: r3 rebuilt the same way | Same as the shipped r3 module **except for the 20-byte build ID** |
| Shipped r3 module | Identical in the r3 package and in the `latest-verified` image |
| Kernel configuration | Identical to the one embedded in the r3 kernel |
| Version string | Same: `7.3.3-oneplus-denniz SMP preempt mod_unload aarch64` |
| Parameters, aliases, dependencies | Same as r3 |
| Imported symbols | 8 added, 1 removed (`jiffies`). All 64 are exported by the rebuilt r3 kernel, and their names are present in the shipped r3 kernel |
| Warnings | None for this driver, also with `W=1 -Werror`. The kernel has 869 warning lines elsewhere and one section mismatch in `mtk_logstore_probe`; both predate this patch |
| Size | 38,424 to 50,216 bytes |

Added symbols: `__msecs_to_jiffies`, `_dev_crit`, `_raw_spin_lock`, `_raw_spin_unlock`, `disable_irq`, `ktime_get_with_offset`, `sysfs_emit_at`, `system_highpri_wq`.

Stripped r4 module SHA-256: `7516d64a7f6c8cb1f5bf87f2aacfc385e687b8abee122a3e5bc1694c4b5c2620`. Modules and logs are in `/var/tmp/nord2-example-4` on build-host.example.invalid; `/var/tmp/nord2-example-3` holds the superseded first build. **This module is evidence, not a release.**

**Still open:** the `kernel-dev` toolchain on build-host.example.invalid lacks `libexpat`, which stops a full kernel build at `drm/msm`. It was added to the private copy only, from the existing package cache.

## Pipeline: wrong archived kernel.config

**Cause, in `tools/nordbuild/remote_ops.py`:** the pipeline looked for the kernel's `.config` in the build chroot after the package build. By then `abuild` has deleted the source tree (its default `CLEANUP`) and pmbootstrap has zapped the build chroot. The search found nothing and said nothing. The image step then fell back to the development tree's `.config`, which dates from revision `REWRITTEN-COMMIT`, before `SYN_COOKIES`, `INPUT_UINPUT` and `UHID` were enabled.

**Fix:** the configuration is now read from the kernel inside `boot.img`, which embeds it (`CONFIG_IKCONFIG`). There is no fallback; an image without it fails. `make verify` also compares the archived file with the embedded one. Three regression tests fail on the old code and pass now. Read-only on build-host.example.invalid, the new code returns the real r3 configuration from the existing `boot.img`.

**Consequence:** the existing `latest-verified` build, `EXAMPLE-BUILD-ID`, was left untouched. Its images are fine, but `make verify` will now **fail** on it, correctly, because its `kernel.config` and the configuration hash in its manifest are wrong. The next image build will be correct.

## Review these first

1. **Hidden heat is still possible.** Two zeros plus two calibration words in one filtered reading decode to about 9 °C and count as cool. A test of all mixes shows this is the only one that hides 118 °C. The 485 journal events contain no zeros in the real sensors, but they were taken without the filter. Only gate L2 can settle it.
2. **The effective reset point is now about 112 °C**, not 117 °C, because zone polling restarts from threshold − 5 °C. This follows design case 9.
3. **A degraded controller restarts the phone whenever any SoC sensor reaches 95 °C**, not only at the 5 s mark. A CPU under load could cause that.
4. **A dead controller's last good reading has no age limit**, as designed. If it was 95 °C or more, the phone restarts once, even much later.
5. **A sensor stuck at a plausible cool value cannot be detected.**
6. **Samples are 5 ms apart.** If the hardware needs longer per round, one measurement could be counted more than once. The real round time is unknown.
7. **One dead sensor keeps its whole domain unarmed**, as before. Polling and the repeated check still cover it.
8. **Event during a check:** the driver relies on the hardware latching the status while the interrupt is off. If it does not, the re-armed comparator must fire again.

Choices the design did not specify:

- "Fresh" evidence means 2 s, because non-CPU zones are polled every 1 s.
- The 95 °C evidence limit drops to threshold − 5 °C when a lower test threshold is set.
- Polled hot readings must be at least 10 ms apart, so rapid sysfs reads of one bad value cannot cause a restart.
- Mode 3 skips the 1 s "pending after arming" test, since every event is checked anyway.
- Suspend also disarms modes 1 and 2, and resume arms them again.

**Noticed, not changed:** the base driver computes `CALSCALE` (`0x300`) but never writes it; the vendor driver does.

## Not done

- All device gates (L2 to L4).
- A pipeline image build with the corrected configuration step; it is tested offline only.
- An r4 package or image.
- True parallel execution. The simulation switches tasks only at sleeps and, in some tests, before locks.
