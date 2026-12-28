# Phase 3F: automatic over-temperature charge stop (offline)

Offline design and source change after R10. **The phone was not contacted.** Nothing was built as an image, installed, flashed or rebooted; no full kernel build was started. The supervised phone plan below requires separate owner approval, `make verify` (kernel/DT change) and the established package/recovery route.

## Design chosen

Kernel thermal framework, with the MP2650 driver acting as both a `thermal_zone` sensor and a cooling device:

- `mp2650-charger` registers a one-state thermal cooling device `mp2650-charge` (`0` = no thermal inhibit, `1` = inhibit charge). State 1 clears `CHG_EN` in register `0x08` via the existing limiting-only read-modify-write; state 0 restores it. No other register, current, voltage, fast-charge or NTC setting is touched.
- The charger node is also a `#thermal-sensor-cells = <0>` provider. A new `battery-thermal` zone in the board DTS reads `POWER_SUPPLY_PROP_TEMP` from the `bq28z610-0` gauge, so the battery has a real trip/hysteresis in the kernel thermal framework without adding a userspace daemon.
- The 17 existing LVTS zones each get a new `55 C` passive trip (`5 C` hysteresis) whose cooling map points only at `mp2650_charge`. The existing `75/95/115 C` trips, CPU idle cooling, `117 C` LVTS reset and seven controllers are unchanged.
- Manual `charge_behaviour` is still available. While the thermal cooling device is in state 1, a manual `auto` write returns `-EBUSY`; manual `inhibit-charge` is allowed and persists as a separate request. An already-disabled boot state is remembered as a manual inhibit, so the policy never enables charging that the bootloader left off.
- State 0 on the first thermal update does not write: a cool boot with charging enabled and no manual inhibit leaves the boot state untouched.

### Fail-safe behaviour

- Missing gauge, failed `POWER_SUPPLY_PROP_TEMP` read, or an out-of-range reading (`< -20 C` or `> 80 C`) makes the battery zone report the fail-safe value `45 C` (`MP2650_FAILSAFE_TEMP_MC`), above the `40 C` inhibit trip, instead of returning an error that the thermal core would ignore. Charging stays inhibited while the reading is unavailable and resumes only when a valid reading is below `37 C`.
- A failed charger read/write or read-back mismatch keeps the requested inhibit state and schedules a retry every 5 s (`mp2650_retry_work`). A thermal release whose write fails is retried; the driver does not treat a failed write as success.
- The thermal registration is best effort after the power supply: if the cooling device or battery zone cannot be created, the driver logs an error and keeps the existing manual control rather than dropping all control. A probe read failure still leaves charging in its boot state; the driver deliberately does not write a guessed `0x08` value.

### Thresholds and recorded zones

Recorded R10 logs: 18 zones = `battery-thermal` (type `bq28z610-0`, gauge temperature, no trips before this change) plus 17 LVTS zones (`vpu0/1`, `gpu0/1`, `infra`, `cam`, `md0/1/2`, `cpu-b0..3`, `cpu-l0..3`). Existing trips: CPU zones `75000`, `95000`, `115000` mC; other LVTS zones `115000` mC; LVTS hardware reset `117000` mC.

| Rule | Trip / hysteresis | Release | Margin |
| --- | --- | --- | --- |
| Battery | `40000` mC / `3000` mC | `37000` mC | Below the `42000` mC test stop limit and `45000` mC vendor normal-charge boundary |
| SoC (all 17 LVTS zones) | `55000` mC / `5000` mC | `50000` mC | Below the `60000` mC test stop limit, `75000` mC CPU passive trip, `115000` mC hot trip and `117000` mC hardware reset |

Battery safe charging range from the stock source (`docs/PHASE-3D-COOLING-CHARGING.md`): full rate `16-45 C`, reduced rate `45-53 C`, software stop above `53 C`. This policy only inhibits on high temperature; charging below `16 C` is still outside the safe range and is not covered. A capacity/"full enough" ceiling is not added here; the charger's own termination and 12 h timer remain as before and are unproven.

## Offline checks done

- `make test`: all tests pass, including `tests/test_charge_thermal.py` (thresholds, all 17 SoC maps, fail-safe constant, manual-release lockout, retry path, limiting-only source checks, and a compiled truth table for the enable condition).
- build-host.example.invalid isolated compile in a new directory (`~/charge-thermal-build`): all existing patches plus `denniz-charge-thermal.patch` apply cleanly; `denniz_defconfig`, `olddefconfig`, the Denniz DTB and `drivers/power/supply/mp2650_charger.o` compile with no error and no mp2650/DT warning. `CONFIG_CHARGER_MP2650=y`, `CONFIG_THERMAL=y`, `CONFIG_THERMAL_OF=y`.
- Decompiled DTB has the `mp2650_charger` node with `#cooling-cells = <2>` and `#thermal-sensor-cells = <0>`, 17 `trip-charge` nodes at `0xd6d8` (55000 mC), one `battery-thermal` zone at `0x9c40` (40000 mC), and 18 cooling maps to the charger cooling device (`0x1f4 0 1`). DTB SHA-256: `339602aec5df9ff32a7254913aa3b957dd461d8e87ad263afeaefc8440372966`; `mp2650_charger.o` SHA-256: `3542f712eb718306d74b628a7017a7f9ba920427ad406d52f9f7c52590d8d828`. No full image or kernel was built; `make verify` and QEMU/phone runs were not run.

## Supervised phone test plan (only after approval)

**Stop limits:** SoC `60 C`, battery `42 C`, `+10 C` from start, `> 5 C/s` rise, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel warning, any I2C/write/read-back error, unexpected reset, or swelling/smell/hissing. Keep the phone out of its case on a non-flammable surface with a person present. **On any stop:** do not write, unplug USB first, do not rely on poweroff. Never use a plain `reboot`; use the established bootloader/recovery route. Start cool and below the limits.

Prerequisites (separate approvals): `make verify`, a package built from the new patch and installed through the approved route, and approval to contact/SSH the phone. Keep the R10 rollback package and recovery image ready.

### 1. Read before (no writes)

```sh
uname -r
ls /sys/class/power_supply/
C=/sys/class/power_supply/mp2650-charger
G=/sys/class/power_supply/bq28z610-0    # or the visible gauge name
cat "$C/charge_behaviour" "$G/status" "$G/current_now" "$G/voltage_now" "$G/temp"
for z in /sys/class/thermal/thermal_zone*; do
    printf '%s %s temp=' "$z" "$(cat "$z/type")"; cat "$z/temp"
    for t in "$z"/trip_point_*_temp; do printf '  %s=' "${t##*/}"; cat "$t"; done
done
for c in /sys/class/thermal/cooling_device*; do
    printf '%s type=' "$c"; cat "$c/type"
    printf 'max='; cat "$c/max_state"; printf 'cur='; cat "$c/cur_state"
done
dmesg | grep -iE 'mp2650|battery-thermal'
```

Pass: `battery-thermal` exists with `trip_point_0_temp=40000`, hyst `3000` (if exposed), `thermal-sensors` bound; 17 LVTS zones still have their old trips plus `55000`; cooling devices include `mp2650-charge` with `max=1` and `cur=0` while cool; `charge_behaviour` is `auto` (or the boot state), gauge reports Charging with positive current, `0x08=0x16` (if read). All bindings present: `battery-thermal` cdev0 -> `mp2650-charge`, and each LVTS zone's 55 C trip -> `mp2650-charge`. No kernel warning. Stop before any write on a missing zone, missing cooling device, bus error or unexpected value.

### 2. Heat and observe inhibit

Start below `40 C` SoC and `35 C` battery. Run a short bounded CPU load (same style as the R10 load check, e.g. eight busy loops) **only while watching temperatures**; stop the load at `58 C` SoC or `40 C` battery, whichever comes first. Do not heat the battery or phone externally.

```sh
C=$(grep -l '^mp2650-charge$' /sys/class/thermal/cooling_device*/type | head -n1)
for i in 0 1 2 3 4 5 6 7; do (while :; do :; done) & done
# poll every second; as soon as SoC reaches about 55 C:
#   read $C/cur_state, $C/../thermal_zone*/temp, charge_behaviour and gauge
# then stop the load:
kill $(jobs -p)
```

Pass to observe: when the hottest SoC zone reaches `55 C`, `mp2650-charge/cur_state` becomes `1`, `charge_behaviour` reports `inhibit-charge`, `0x08` reads `0x06`, and the gauge current is zero or negative. While inhibited, `echo auto | sudo tee "$C/charge_behaviour"` (charge_behaviour path) must be refused with busy and charging must stay off. Record the exact temperature at inhibit, raw `0x08`, gauge status/current and `dmesg`. If `cur_state` does not become 1 at `55 C`, stop at the session limits and record it as a failure; do not continue heating to force it.

### 3. Cool and observe resume

Stop all load and leave the phone idle. Watch the hottest zone fall; wait for it to pass below `50 C` and remain there.

```sh
cat "$C/cur_state"
cat /sys/class/power_supply/mp2650-charger/charge_behaviour
cat "$G/status" "$G/current_now"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
dmesg | grep -iE 'mp2650|battery-thermal' | tail -n 20
```

Pass: `cur_state` returns to `0` after the releasing zone is below `50 C` (SoC) or below `37 C` (battery), `charge_behaviour` returns to `auto`, `0x08` returns to `0x16`, and the gauge returns to Charging with positive current. If it stays inhibited below the release threshold, record the temperatures, registers and `dmesg`; unplug USB while inhibited (safe) rather than forcing a write.

### 4. Restore and close

After the session, leave the phone below the limits with `mp2650-charge/cur_state=0`, `charge_behaviour=auto`, `0x08=0x16` and the gauge charging; or unplug USB. To roll back, use the R10 package/recovery route from `docs/PHONE-TEST-CHECKLIST.md` section 8e. `make verify` and the R10 rollback on this unit remain prerequisites before touching the phone.

## Unproven and risks

- Nothing in this change has run on the phone or in QEMU. The DTB and driver compile only; the thermal framework binding, battery zone creation, step-wise governor trip/hysteresis behaviour, and cooling-device state transitions on this kernel are unproven.
- The fail-safe path (missing/failed/out-of-range gauge -> synthetic `45 C`) and the write-retry work are not exercised on hardware. A charger I2C failure still leaves the last requested state in place until a retry succeeds.
- The battery trip at `40 C` may be hard to reach safely without external heating; if the supervised session only reaches the `55 C` SoC trip, the battery path remains unproven.
- `bq28z610-0` is the first ida id; if the gauge enumerates differently the battery zone would always fail-safe to `45 C` (inhibiting charging) until the name is fixed. This is safe but disables charging.
- Charging below `16 C` is not inhibited; there is no capacity/"full enough" ceiling; charger termination and the 12 h timer stay unchanged and unproven. The exact chip identity (`0x15 = 0x1D`) and what a charger fault or timer expiry does remain open.
- A probe-time read failure leaves charging in the boot state, and a charger write failure cannot switch off a chip whose bus is dead. `battery-thermal` polling adds one gauge I2C read every 5 s (2 s while hot).
