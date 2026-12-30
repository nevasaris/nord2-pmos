# OnePlus Nord 2 postmarketOS project review

**December 30, 2026 · R20 · commit `REWRITTEN-COMMIT` · OnePlus DN2103 (denniz), OxygenOS 11 A.20 bootloader**

The port is a functional Linux smartphone prototype. Phosh, GPU acceleration, touch, Wi-Fi, speakers, microphone and thermal management have all worked on this handset. **Make R21 a stabilization release.** Then investigate normal boot and power management before committing to a boot migration, cellular integration or camera development.

This snapshot combines repository review, local tests and simulated thermal sensors with the [recorded phone trials](PHONE-TEST-CHECKLIST.md#L2649). The review did not contact, flash or reboot the phone. The roadmap is a proposal. Phone access and changes still require owner approval.

## 1. Current situation

“Working” means demonstrated on this handset. Long-term reliability and other variants remain unverified.

| Component | Status | Evidence or limitation |
|---|---|---|
| Linux kernel | Working | 7.3.3-r24 |
| Persistent installation | Working | Boot image in `recovery`, root in `userdata` |
| USB networking and SSH | Working | Established development access |
| Internal storage | Working | Persistent installation and upgrades |
| Touchscreen | Working | FT3518 automatic initialization. R20 driver state confirmed, visual retest outstanding |
| GPU | Working | Mali-G77 acceleration demonstrated with Panfrost |
| Display | Partial | Bootloader framebuffer, 1080 × 1680 usable area on the damaged panel |
| Phosh | Working | GPU accelerated, starts automatically |
| Wi-Fi | Working | 2.4 and 5 GHz demonstrated |
| Bluetooth | Partial | Controller detected, pairing and functional testing outstanding |
| Speakers | Initial support | Both TFA9874 amplifiers, clean quiet playback |
| Microphone | Initial support | Stimulated capture confirmed |
| Battery gauge | Working | Temperature, voltage, current and capacity |
| Charging | Partial | Charge inhibition and restoration demonstrated |
| Thermal management | Partial | LVTS controllers armed and automatic charge inhibition demonstrated. Protection paths still need validation |
| CPU frequency scaling | Missing | No demonstrated working DVFS |
| Suspend and resume | Disabled | Major obstacle to portable use |
| Native display driver | Missing | Depends on bootloader initialization |
| Cellular modem | Missing | No demonstrated calls, SMS or mobile data |
| Cameras | Missing | No functional camera pipeline demonstrated |
| GPS, NFC and fingerprint | Unverified | Outstanding |

## 2. Current architecture

```text
MediaTek bootloader
    ├── boot ──────── Original Android boot image
    └── recovery ─── Linux kernel + initramfs
                          │
                      userdata
                          │
                     postmarketOS
                          ├── systemd / NetworkManager
                          ├── Phosh / Panfrost
                          └── PipeWire / WirePlumber
```

The [R20 installation record](PHONE-TEST-CHECKLIST.md#L2655) shows a userspace-only upgrade. The kernel and phone boot image remained unchanged from R19.

| Package | Installed version |
|---|---|
| linux-oneplus-denniz | 7.3.3-r24 |
| device-oneplus-denniz | 0.5-r0 |
| oneplus-denniz-mobile | 0.1-r8 |
| firmware-oneplus-denniz-private | 1-r1 |
| firmware-oneplus-denniz-tfa-private | 1-r0 |

## 3. Engineering strengths and verification

### Hardware debugging

The [audio investigation](AUDIO-BRINGUP.md) progressed from enumeration to application playback and capture.

| Release | Result |
|---|---|
| R12–R14 | Audio enumeration, codec and PCM support |
| R15–R16 | Speaker integration and I²C failure investigation |
| R17 | Correct MediaTek I²C register bank and amplifier detection |
| R18 | Speaker clock and audible playback |
| R19 | Microphone capture |
| R20 | Application-accessible PipeWire audio |

The [R20 repeat trial](PHONE-TEST-CHECKLIST.md#L2673) confirmed clean quiet playback by ear, microphone response to stimulation without clipping and both amplifiers returning to power-down at idle.

### Build and test infrastructure

The project supports incremental package and kernel builds, image and filesystem checks, QEMU upgrade and rollback testing, driver regression tests and separation of private firmware. The hardware test records make it possible to trace individual changes across releases.

| Check | Result |
|---|---|
| Local `make test` during review | 215 discovered, 207 passed, 8 skipped, 0 failed |
| Working tree at review | Clean |
| Recorded R20 build verification | `make verify` passed, 86/86 kernel checks and 135/135 audio checks passed |
| Recorded QEMU cycle | R19 boot, upgrade, R20 boot, rollback and R19 boot passed |

The eight skipped touchscreen comparisons require external kernel trees through `DENNIZ_TOUCH_BASE` and `DENNIZ_TOUCH_NEW`. Sandbox tracing caused LeakSanitizer failures even for an empty C program. The local rerun outside that sandbox passed. The [R20 build and QEMU results](PHONE-TEST-CHECKLIST.md#L2591) came from the existing build record. QEMU cannot validate phone hardware or the recovery boot path.

## 4. Review findings

### P0 — The thermal guard overcounts SoC sensors

[read_temps](../device/testing/oneplus-denniz-mobile/denniz-lib.sh#L16) counts every readable thermal zone except `bq28z610*` as a SoC sensor. R11 added a separate [battery-thermal zone](../device/testing/linux-oneplus-denniz/denniz-charge-thermal.patch#L396).

A local simulation with 14 readable SoC sensors, one battery-thermal zone and one gauge reported 15 SoC zones. The guard allowed operation even though the configured minimum is 15 readable SoC sensors. This weakens userspace monitoring. The kernel has independent thermal protections.

**Recommendation.** Count only identified LVTS zones. Add tests for 14 and 15 readable SoC zones with both battery sources present and for missing or unrelated sensors.

### P0 — The thermal test procedure conflicts with its stop limits

The [R11 trial](PHONE-TEST-CHECKLIST.md#L832) demonstrated charge inhibition near 55 °C and restoration below 50 °C. SoC temperature rose from 39.8 °C to 54.734 °C, about 14.9 °C above the start. The [procedure](PHONE-TEST-CHECKLIST.md#L842) requires stopping at a rise of 10 °C. A run starting at 39.8 °C would have to stop before reaching the target.

Resolve this conflict before further load testing. Preserve the stop limits. The battery-temperature cutoff, 45 °C fail-safe and write-retry behavior remain unproven on hardware.

### P0 — Device recovery and rollback remain incomplete

- Stock Android restoration remains unverified. The saved TWRP image restores only recovery.
- There is no current userdata backup, following the owner's earlier decision.
- Package rollback passed in QEMU. R20-to-R19 rollback on the phone remains untested.
- Normal reboot can enter Android, which has previously replaced recovery.

Document and validate an independent rescue path before changing boot targets. See the [recovery limitations](FIRST-BOOT.md#L80) and [device notes](DEVICE-WIKI.md#L96).

### P1 — Audio settings are unreliable across state changes

The [first R20 boot](PHONE-TEST-CHECKLIST.md#L2659) restored WirePlumber's saved `off` profile. Selecting `Speaker` manually restored the expected devices. Persistence across a subsequent boot still needs confirmation.

During [repeat playback](PHONE-TEST-CHECKLIST.md#L2676), volume returned to 100% after an immediate readback confirmed 40%. Restoring 40% after the sink suspended held during subsequent checks. Investigate the cause and verify volume after idle suspension before ordinary playback.

The [session script](../device/testing/oneplus-denniz-mobile/denniz-ui-session#L14) also overwrites the user's login-sound autostart file every session. Preserve existing settings and handle failures explicitly.

### P1 — Upgrade instructions can apply changes prematurely

- The [R20 dry run](PHONE-TEST-CHECKLIST.md#L2631) omits `--simulate` from `apk upgrade`. Executing the printed command can install packages.
- [Section 23b](PHONE-TEST-CHECKLIST.md#L2552) and [section 24b](PHONE-TEST-CHECKLIST.md#L2645) disagree on rollback paths. The R20 bundle contains the intended mobile 0.1-r7 package.
- The procedure hardcodes a home directory that differs from the trial user's path.
- The cleanup checks omit volume verification after the sink suspends.

Correct these instructions before reusing them.

### P2 — Documentation spans incompatible development stages

The [README](../README.md) describes R8, the [device wiki](DEVICE-WIKI.md) includes the RAM trial, and the phone checklist mixes current procedures with more than 2,600 lines of historical plans and results. Establish a current status page and separate active procedures from release history. Preserve the original evidence.

Suggested structure under `docs/` includes `STATUS.md`, `ROADMAP.md`, `ARCHITECTURE.md`, `RECOVERY.md`, `HARDWARE-SUPPORT.md`, `TESTING.md` and individual release records under `releases/`.

## 5. Boot strategy

**Keep recovery boot for now. Investigate normal boot offline.** The current route works on this handset and leaves the original boot partition intact. The bootloader does not provide a usable temporary `fastboot boot` path. Recovery is occupied by Linux, which limits independent rescue options.

Investigate boot-mode differences in SCP/SSPM firmware, CPU frequency scaling dependencies, power state, display initialization, suspend and reboot. The [board DTS discussion](PHASE-3B-SENSORS.md#L171) gives a reason to investigate SCP initialization. It does not establish that recovery causes the current hardware limitations.

A possible eventual layout is Linux in `boot`, the existing root in `userdata` and an independent rescue environment in `recovery`. Compare image layouts and bootloader requirements, establish a verified restoration path and obtain separate owner approval before any migration. Leave the existing partition layout untouched during investigation.

## 6. Proposed roadmap

### R21 — Stabilization and safety

Fix thermal-zone classification, review guard startup and failure handling, reconcile thermal test limits, correct upgrade and rollback instructions, resolve audio profile and volume persistence, preserve user settings, update status documentation and add regression tests.

**Exit criterion.** A repeatable upgrade with predictable audio behavior and correct thermal monitoring.

### R22 — Boot architecture investigation

Compare stock boot and recovery layouts, investigate LK initialization and SCP/SSPM/MCUPM dependencies, identify normal boot requirements, document independent rescue options and investigate reliable reboot and poweroff.

**Exit criterion.** An evidence-backed migration plan with a rollback strategy. Flashing `boot` would be a separate decision.

### R23 — Power measurement and CPU management

Measure idle, screen-on and screen-blank consumption before optimization. Investigate CPU frequency scaling, GPU runtime power management, clock and regulator dependencies and Wi-Fi power saving. Plan longer supervised charging checks after resolving the thermal test issues.

### R24 — Native display support

Investigate the MediaTek DRM pipeline and panel initialization. Work toward brightness control, actual panel power-down and refresh-rate control. Preserve this handset's damaged-panel workaround.

### R25 — Suspend and resume

After resolving power, display and firmware dependencies, validate wake sources, power button, touch, display, Wi-Fi, thermal monitoring and charging behavior across suspend and resume.

### R26 onward — Smartphone functionality

Prioritize Bluetooth pairing and audio, USB peripherals, sensors and orientation, cellular integration, GNSS, cameras, NFC and fingerprint. Begin offline modem feasibility research alongside power planning because its dependencies may influence the longer-term architecture.

## 7. Priority ranking

| Priority | Work | Difficulty | Benefit |
|---|---|---|---|
| 1 | Thermal guard corrections | Low | Very high |
| 2 | Recovery and rollback reliability | Medium | Very high |
| 3 | Audio stabilization | Low–medium | High |
| 4 | Normal boot investigation | Medium | Very high |
| 5 | Power measurement and CPU scaling | High | Very high |
| 6 | Native display and brightness | High | Very high |
| 7 | Suspend and resume | Very high | Very high |
| 8 | Bluetooth and sensors | Medium | High |
| 9 | Cellular modem | Very high | Very high |
| 10 | Cameras | Very high | Medium |

## 8. Overall assessment

Hardware bring-up has progressed substantially. Build engineering and automated testing are strengths. The desktop works, audio has passed initial supervised tests and thermal management still needs validation. Power management is early, physical recovery needs improvement and readiness for daily use or upstream submission remains low.

The highest-value work is to stabilize R20, establish a reliable recovery path and measure power consumption. These steps support almost every later hardware milestone.
