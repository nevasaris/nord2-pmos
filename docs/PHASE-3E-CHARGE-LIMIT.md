# Phase 3E: limiting-only MP2650 charge control

Offline change and phone test plan after the R9 register read in `docs/PHASE-3D-COOLING-CHARGING.md`. **The phone was not contacted.** Nothing was built as an image, installed, flashed, or rebooted; no full kernel build was started. The supervised phone plan below requires separate owner approval and the `make verify` step required by `AGENTS.md`.

## Change

No in-tree charger driver binds the MP2650-family chip at `i2c11` (`i2c-6`) address `0x5c`. The smallest available place is therefore a new, minimal `power_supply` driver in the existing kernel patch series; the vendor driver is not enabled or ported (its probe resets the chip, raises limits, disables termination/timer, and enables its watchdog).

`denniz-charge-limit.patch` adds:

- `drivers/power/supply/mp2650_charger.c`: I2C driver for compatible `mps,mp2650`, built-in with `CONFIG_CHARGER_MP2650=y`.
- one DT child under `&i2c11`: `charger@5c` with only `compatible` and `reg`, plus the bus's missing `#address-cells = <1>` / `#size-cells = <0>` so the reg parses without a new warning.
- Kconfig and Makefile entries and one defconfig line.

### Driver behaviour

- **Probe reads only.** It reads register `0x08` once and logs the raw value and whether bit 4 (CHG_EN) is set. It performs no write; the boot state is unchanged.
- **One standard control:** `POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR` on `/sys/class/power_supply/mp2650-charger`, offering only `auto` and `inhibit-charge`. Any other behaviour is rejected with `-EINVAL` (no force-discharge or awake mode).
- **Masked read-modify-write of `0x08` only:** every write reads `0x08`, clears CHG_EN (bit 4) to inhibit, or sets it to restore, clears the write-1-to-clear reset/watchdog-kick bits (7 and 6, so they are never written as 1), and preserves every other bit. No other register is written.
- **Read-back and errors:** after the write it reads `0x08` again and returns `-EIO` with `dev_err` if the byte differs from the expected value; read and write bus errors are logged and returned. A mutex serialises the read-modify-write.
- **Restore:** writing `auto` sets bit 4 again; every other bit is preserved from the current register read.
- **Limiting only:** no current or voltage limit is raised (none is written at all), no fast charge is enabled, no NTC or protection setting is changed, and no daemon is added.

## Offline tests

- `make test`: all offline tests pass.
- build-host.example.invalid isolated compile in a new directory (`~/charge-limit-build`): all existing patches plus `denniz-charge-limit.patch` apply cleanly; `denniz_defconfig`, `olddefconfig`, the Denniz DTB, and `drivers/power/supply/mp2650_charger.o` compile with no error. `CONFIG_CHARGER_MP2650=y`, `CONFIG_POWER_SUPPLY=y`, `CONFIG_I2C=y` in the resulting config. No new DT warning remains and no mp2650 compile warning was produced. No full image or kernel was built.
- Not done: `make verify` and any QEMU/phone run. A kernel/DT change still requires `make verify` before a phone proposal.

`tests/test_charge_limit.py` checks the patch packaging, the DT node, that probe only reads, that only register `0x08` has a write call, that only `auto`/`inhibit-charge` are offered, the read-back and mutex in the write path, and compiles the pure control-byte helper against the live value `0x16` (inhibit `0x16 -> 0x06`, restore `0x06 -> 0x16`) and other mixed bits.

## Risks and unknowns

- **Chip identity:** `0x15` reads `0x1D`, not the vendor header code, so the exact part remains unconfirmed. Only bit 4 of `0x08` and register semantics from the vendor header are used.
- **Does clearing CHG_EN alone stop current?** The vendor disable function clears bit 4; the vendor's "do not charge" path also sets suspend (bit 3). This driver deliberately changes only bit 4. A phone test must prove no charge current. If current continues, that is a failed result; do not silently add the suspend bit.
- **No automatic protection:** this is a manual `power_supply` control only. There is no temperature policy, no automatic cutoff, and no claim that unattended USB is safe yet. The charger NTC input was already disabled (`0x0A = 0x36`); this change does not touch it.
- **Partial failure:** a bus error or read-back mismatch after a write is reported, but the register may have changed. Check the raw byte and restore or unplug; do not retry blindly.
- Registers `0x00`, `0x02`, `0x03`, `0x04`, `0x09`, `0x0A` and `0x14` are not read or written by the driver.

## Supervised phone test plan (only after approval)

Stop limits: **SoC 60 °C**, **battery 42 °C** (also stop on a +10 °C rise from start, > 5 °C/s rise, unreadable or frozen sensor for 10 s, SSH loss over 15 s, any kernel warning, any I2C/write/read-back error, unexpected reset, or swelling/smell/hissing). Keep the phone out of its case on a non-flammable surface, with a person present. **On any stop:** do not write; unplug USB; do not rely on poweroff. Never use a plain `reboot`; use the established bootloader/recovery route.

Prerequisites (separate approvals): r11 kernel package built and installed through the approved route, `make verify` done, and approval to contact the phone and SSH in. Start cool and below the limits.

### 1. Read before (no writes)

```sh
uname -r
ls /sys/class/power_supply/
C=/sys/class/power_supply/mp2650-charger
G=/sys/class/power_supply/bq28z610-0    # or the visible gauge name
readlink -f /sys/bus/i2c/devices/6-005c/driver
cat "$C/charge_behaviour"
cat "$G/status" "$G/current_now" "$G/voltage_now" "$G/temp"
for z in /sys/class/thermal/thermal_zone*; do
    printf '%s %s ' "$z" "$(cat "$z/type")"; cat "$z/temp"
done
for r in 08 09 0a 04 15; do
    printf 'reg %s: ' "$r"
    sudo i2ctransfer -f -y 6 w1@0x5c "0x$r" r1
done
dmesg | grep -i mp2650
```

Pass: `mp2650-charger` exists, the driver is bound to `6-005c`, `charge_behaviour` reads `auto`, and probe logged `0x08=0x16 charging=enabled`. Baseline raw values should still be `0x09=0x4C`, `0x0A=0x36`, `0x15=0x1D` (record `0x04`). Gauge status shows charging with positive current. Stop before any write on a bus error or unexpected value; temperatures under 60 °C SoC and 42 °C battery.

### 2. One write

From the baseline above, issue exactly one write:

```sh
echo inhibit-charge | sudo tee "$C/charge_behaviour"
```

If the command fails, do not repeat: check `cat "$C/charge_behaviour"`, read `0x08` once, and unplug if unsure.

### 3. Read back

```sh
cat "$C/charge_behaviour"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
dmesg | tail -n 20
```

Pass: `inhibit-charge`, register `0x08` reads `0x06` (bit 4 clear, all other bits unchanged from `0x16`), and no read-back error in `dmesg`.

### 4. Verify no charge current

Wait 30–60 s, then:

```sh
cat "$G/status" "$G/current_now"
```

Pass: gauge current is zero or negative (not charging); no positive charge current. If current remains positive or the gauge still reports charging, **fail and restore/unplug**; record the values. Temperatures must stay below the limits throughout.

### 5. Restore

Only while temperatures are below the limits:

```sh
echo auto | sudo tee "$C/charge_behaviour"
cat "$C/charge_behaviour"
sudo i2ctransfer -f -y 6 w1@0x5c 0x08 r1
cat "$G/status" "$G/current_now"
```

Pass: `auto`, register `0x08` reads `0x16` again, no error in `dmesg`, and the gauge returns to charging. If the restore write or read-back fails, record the raw bytes and `dmesg`, unplug USB, and do not retry blindly.

Keep the session supervised and record every raw byte, temperature, and current value. A pass proves only that Linux can stop and restore charging on this unit; it does not prove unattended safety until the missing temperature/charge policy work is designed and tested.
