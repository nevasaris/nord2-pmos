#!/usr/bin/env python3
"""Decode /sys/kernel/lvts_boot_a/data of the "Boot A" driver (docs/PHASE-3B-SENSORS.md section 6).

    parse_boot_a.py DATA          report
    parse_boot_a.py --json DATA   the same as JSON
    parse_boot_a.py --csv DATA    every sample, one line per sensor and tick

A sample is junk if it is exactly the sensor's calibration word (EDATA). Rates are shares of the
fresh samples (valid bit set). Intervals are 95 %, from the spread between one-minute blocks, but
never narrower than independent samples would give. They say nothing about other boots, or about
samples that are missing for a reason.

Serial correlation compares ticks that are really that far apart. Zero and other values are left
out of the correlations. RDATA is read just after the results and may belong to another conversion.
A valid but frozen register looks fresh, so look at the warnings and the distinct values as well.
Read the data once the state is "done"; before that it may change while it is copied.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import statistics
import struct
import sys

MAGIC = 0x4142564C
RUN_S = 600
FRESH = ("junk", "zero", "usable", "other")
LONG_SAME = 100  # identical usable values in a row, about 19 s; real ones vary by a few steps
NO_SENSOR, ZONE_BUSY, EVENT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD
STATES = ["idle", "waiting", "sampling", "done", "stopped"]
WHEN = ["before setup", "after setup", "sampling start", "sampling end"]
CONTROLLERS = [
    ("MCU ctrl0", ["big0", "big1"]), ("MCU ctrl1", ["big2", "big3"]),
    ("MCU ctrl2", ["little0", "little1", "little2", "little3"]),
    ("AP ctrl0", ["vpu0", "vpu1"]), ("AP ctrl1", ["gpu0", "gpu1"]),
    ("AP ctrl2", ["infra", "cam"]), ("AP ctrl3", ["md0", "md1", "md2"]),
]
REGISTERS = {
    0xE4: "CLKEN", 0x50: "CONFIG", 0x00: "MONCTL0", 0x04: "MONCTL1", 0x08: "MONCTL2",
    0x38: "MSRCTL0", 0x3C: "MSRCTL1", 0x40: "TSSEL", 0x48: "CALSCALE", 0x54: "EDATA0",
    0x58: "EDATA1", 0x5C: "EDATA2", 0x60: "EDATA3", 0xC0: "PROTCTL", 0xC4: "PROTTA",
    0xC8: "PROTTB", 0xCC: "PROTTC", 0x0C: "MONINT", 0x10: "MONINTSTS", 0x4C: "ID",
}
# Student's t, 97.5 %, by degrees of freedom
T = [0, 12.71, 4.30, 3.18, 2.78, 2.57, 2.45, 2.36, 2.31, 2.26, 2.23]


class FormatError(Exception):
    pass


def decode(data: bytes, boot_b=False) -> dict:
    if len(data) < 576:
        raise FormatError("file too short")
    (magic, version, header_size, record_size, snapshots, ctrls, nregs, period, count, state, missed,
     _errors) = struct.unpack_from("<12I", data)
    if magic != (0x4242564C if boot_b else MAGIC) or version != 1:
        raise FormatError(f"not a Boot {'B' if boot_b else 'A'} file of version 1")
    if (snapshots, ctrls, record_size) != (4, 7, 312):
        raise FormatError("unexpected layout")
    offset, factor = struct.unpack_from("<2i", data, 48)
    tables = struct.unpack_from("<112I", data, 56)
    calibration, zone_reads, zone_errors, zone_junk = (
        [list(tables[28 * t + 4 * c:28 * t + 4 * c + 4]) for c in range(7)] for t in range(4))
    events = struct.unpack_from("<7I", data, 504)
    armed = struct.unpack_from("<I", data, 532)[0]
    regs = struct.unpack_from(f"<{nregs}H", data, 536)
    at = 536 + 2 * nregs
    shots = []
    for _when in range(4):
        row = []
        for _c in range(7):
            ns, mode, irq_en, read = struct.unpack_from("<Q3I", data, at)
            values = struct.unpack_from(f"<{nregs}I", data, at + 20)
            row.append({"ns": ns, "rgu_mode": mode, "rgu_irq_en": irq_en,
                        "values": {regs[r]: values[r] for r in range(nregs) if read >> r & 1}})
            at += 20 + 4 * nregs + 4
        shots.append(row)
    gpu = {}
    if boot_b:
        trace = struct.unpack_from('<16I', data, at)
        at += 64
        gpu = dict(zip(('step', 'command', 'id', 'ref'), trace[:4]))
        for i, key in enumerate(('original', 'measured', 'fallback', 'chosen', 'edata', 'back')):
            gpu[key] = trace[4 + i * 2:6 + i * 2]
        gpu['original'] = [word & 0xffff for word in gpu['original']]
    if at != header_size or len(data) < header_size + count * record_size:
        raise FormatError("file is cut off or its layout is different")
    records = []
    for i in range(count):
        ns, *rest = struct.unpack_from("<Q56I28H7HHi", data, header_size + i * record_size)
        records.append({"ns": ns, "msr": rest[0:28], "rdata": rest[28:56], "age": rest[56:84],
                        "us": rest[84:91], "missed": rest[91], "trusted": rest[92]})
    return {"state": STATES[state], "period_ms": period, "missed": missed, "offset": offset,
            "factor": factor, "calibration": calibration, "zone_reads": zone_reads,
            "zone_errors": zone_errors, "zone_junk": zone_junk, "events": list(events), "armed": armed,
            "snapshots": shots, "records": records, "gpu": gpu}


def kind(value: int, calibration: int, temperature, original=None) -> str:
    if value in (NO_SENSOR, ZONE_BUSY, EVENT):
        return {NO_SENSOR: "none", ZONE_BUSY: "busy", EVENT: "event"}[value]
    raw = value & 0xFFFF
    if not value >> 16 & 1:
        return "stale"
    if not raw:
        return "zero"
    if raw == calibration & 0xFFFF or raw == original:
        return "junk"
    return "usable" if temperature(raw) >= -40000 else "other"


def correlation(pairs: list[tuple[bool, bool]]) -> float | None:
    """Phi coefficient; None if one side never changes."""
    n = len(pairs)
    a, b, both = (sum(x) for x in zip(*((x, y, x and y) for x, y in pairs))) if n else (0, 0, 0)
    spread = a * (n - a) * b * (n - b)
    return (n * both - a * b) / math.sqrt(spread) if spread else None


def lagged(row: list[str], ticks: list[int], lag: int) -> list[tuple[bool, bool]]:
    """Junk at a tick and at the one @lag later, where both were junk or usable."""
    at = {tick: kind == "junk" for tick, kind in zip(ticks, row) if kind in ("junk", "usable")}
    return [(junk, at[tick + lag]) for tick, junk in at.items() if tick + lag in at]


def longest_run(values: list[int]) -> int:
    best = length = 0
    previous = None
    for value in values:
        length = length + 1 if value == previous else 1
        previous = value
        best = max(best, length)
    return best


def largest_gap(times: list[int]) -> float | None:
    """In ns, None with fewer than two."""
    return max((b - a for a, b in zip(times, times[1:])), default=None)


def interval(blocks: list[tuple[int, int]]) -> tuple[float, float]:
    """95 % interval of a share from (hits, total) per time block."""
    blocks = [block for block in blocks if block[1]]
    hits, total = (sum(column) for column in zip(*blocks))
    p, z = hits / total, 1.96
    middle = (p + z * z / 2 / total) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / 4 / total ** 2) / (1 + z * z / total)
    low, high = middle - half, middle + half
    k = len(blocks)
    if k > 2:
        spread = sum((h - p * n) ** 2 for h, n in blocks) * k / (k - 1)
        wide = T[min(k - 1, 10)] * math.sqrt(spread) / total
        low, high = min(low, p - wide), max(high, p + wide)
    return max(0.0, low), min(1.0, high)


def thermal_request(shot: dict) -> dict:
    """The driver leaves both words zero if it could not map the TOPRGU."""
    known = shot["rgu_mode"] or shot["rgu_irq_en"]
    return {"reset_mode": bool(shot["rgu_mode"] >> 18 & 1) if known else None,
            "interrupt_mode": bool(shot["rgu_irq_en"] >> 18 & 1) if known else None}


def analyse(run: dict) -> dict:
    records = run["records"]

    def temperature(raw: int) -> int:
        return (raw * run["factor"] >> 14) + run["offset"]

    start = records[0]["ns"] if records else 0
    minute = [int((record["ns"] - start) // 60_000_000_000) for record in records]
    minutes = max(minute, default=-1) + 1
    ticks, tick = [], -1
    for record in records:
        tick += 1 + record["missed"]
        ticks.append(tick)
    expected = RUN_S * 1000 // run["period_ms"] + 1
    times = [record["ns"] for record in records]
    gap = largest_gap(times)
    end = max(shot["ns"] for shot in run["snapshots"][3])
    warnings = []
    result = {key: run[key] for key in ("state", "period_ms", "missed")}
    if run['gpu']:
        result['gpu'] = run['gpu']
        result['interpretation'] = ('AP1 uses the four-sample filter. Inspect the raw distribution and CSV '
                                    'before judging effectiveness: usable can include mixtures, and echo '
                                    'share is not per-conversion failure rate.')
        if run['gpu']['step'] != 13:
            warnings.append(f"AP ctrl1 incomplete or aborted at step {run['gpu']['step']}")
        if any(run['gpu']['fallback']):
            warnings.append('AP ctrl1 used fuse RC fallback')
    result.update(ticks=len(records), expected_ticks=expected,
                  duration_s=round((times[-1] - start) / 1e9, 1) if records else 0,
                  largest_gap_ms=round(gap / 1e6, 1) if gap is not None else None,
                  # a stall up to the end is not counted as skipped ticks
                  unsampled_tail_s=round((end - times[-1]) / 1e9, 1) if end and records else None,
                  armed={"mcu": bool(run["armed"] & 1), "ap": bool(run["armed"] & 2)}, warnings=warnings)
    if run["state"] != "done":
        warnings.append(f"the run is not complete, state {run['state']}")
    for bit, domain in ((1, "MCU"), (2, "AP")):
        if not run["armed"] & bit:
            warnings.append(f"thermal protection not armed: {domain}")
    if gap is not None and gap > 1.5e6 * run["period_ms"]:
        warnings.append(f"no sample for {gap / 1e9:.1f} s at the largest gap")
    if result["unsampled_tail_s"] is not None and result["unsampled_tail_s"] > 1.5e-3 * run["period_ms"]:
        warnings.append(f"last sample {result['unsampled_tail_s']} s before the end")
    trusted = [[r["trusted"] / 1000 for r, m in zip(records, minute) if m == b and r["trusted"] > -40000]
               for b in range(minutes)]
    result["trusted_temperature"] = [round(statistics.median(t), 1) if t else None for t in trusted]
    result["controllers"] = []
    for c, (name, sensors) in enumerate(CONTROLLERS):
        entry = {"name": name, "stage3_events": run["events"][c], "sensors": [], "pairs": []}
        kinds = []
        pooled = [[0, 0] for _ in range(minutes)]
        totals = Counter()
        for j, sensor in enumerate(sensors):
            i, calibration = 4 * c + j, run["calibration"][c][j]
            original = run['gpu']['original'][j] if run['gpu'] and c == 4 else None
            row = [kind(record['msr'][i], calibration, temperature, original) for record in records]
            kinds.append(row)
            count = Counter(row)
            fresh = sum(count[k] for k in FRESH)
            totals.update(count)
            blocks = [[0, 0] for _ in range(minutes)]
            for k, m in zip(row, minute):
                if k in FRESH:
                    for block in (blocks[m], pooled[m]):
                        block[0] += k == "junk"
                        block[1] += 1
            serial = [correlation(lagged(row, ticks, lag)) for lag in range(1, 6)]
            values = [r["msr"][i] & 0xFFFF for r, k in zip(records, row) if k in FRESH]
            usable = [r["msr"][i] & 0xFFFF for r, k in zip(records, row) if k == "usable"]
            hole = largest_gap([r["ns"] for r, k in zip(records, row) if k in FRESH])
            same = longest_run(usable)
            frozen = len(values) > 1 and len(set(values)) == 1
            if not fresh:
                warnings.append(f"{sensor}: no fresh sample")
            elif fresh < 2000:
                warnings.append(f"{sensor}: only {fresh} fresh samples")
            if frozen:
                warnings.append(f"{sensor}: every valid value is the same ({values[0]:#x}), "
                                "the register may be frozen")
            elif same >= LONG_SAME:
                warnings.append(f"{sensor}: the same value {same} times in a row, "
                                "the register may have been frozen")
            good = [temperature(r["msr"][i] & 0xFFFF) / 1000 for r, k in zip(records, row) if k == "usable"]
            near = [k == "stale" for r, k in zip(records, row)
                    if r["age"][i] < 100 and k not in ("busy", "event", "none")]
            far = [k == "stale" for r, k in zip(records, row)
                   if r["age"][i] >= 100 and k not in ("busy", "event", "none")]
            entry["sensors"].append({
                "name": sensor, "calibration": calibration, "fresh": fresh,
                "coverage": round(fresh / expected, 4),
                "largest_gap_s": round(hole / 1e9, 2) if hole is not None else None,
                "distinct": len(set(values)), "distinct_usable": len(set(usable)),
                "longest_same": same, "frozen": frozen,
                **{k: count[k] for k in ("stale", "busy", "event", "junk", "zero", "other", "usable")},
                "junk_rate": count["junk"] / fresh if fresh else None,
                "junk_interval": interval(blocks) if fresh else None,
                "junk_by_minute": [round(h / n, 3) if n else None for h, n in blocks],
                "serial": serial, "median_c": round(statistics.median(good), 1) if good else None,
                "stale_within_1ms_of_zone_read": [sum(near), len(near)],
                "stale_otherwise": [sum(far), len(far)],
                "zone": {"reads": run["zone_reads"][c][j], "junk": run["zone_junk"][c][j],
                         "errors": run["zone_errors"][c][j]}})
            if run['gpu']:
                entry['sensors'][-1].update(
                    original_echo=values.count(original) if original is not None else None,
                    edata_echo=values.count(calibration),
                    rdata_4000=sum(r['rdata'][i] & 0xffff == 0x4000
                                   for r, k in zip(records, row) if k in FRESH),
                    above_trip=sum(temperature(v) >= 117000 for v in values),
                    mixture_range=sum(100000 <= temperature(v) < 117000 for v in values))
                if c == 4:
                    counts = entry['sensors'][-1]
                    if counts['above_trip']:
                        warnings.append(f"{sensor}: {counts['above_trip']} values at or above 117 C; "
                                        "manual EDATA echoes can appear false-hot")
                    if counts['mixture_range']:
                        warnings.append(f"{sensor}: {counts['mixture_range']} values in the 100–<117 C "
                                        "possible mixture range, not proof of heat or a mixture")
        fresh = sum(totals[k] for k in FRESH)
        for key in ("junk", "zero", "other", "usable"):
            entry[key] = totals[key] / fresh if fresh else None
        entry["fresh"] = fresh
        entry["junk_interval"] = interval(pooled) if fresh else None
        for a in range(len(sensors)):
            for b in range(a + 1, len(sensors)):
                entry["pairs"].append({"sensors": [sensors[a], sensors[b]], "correlation": correlation(
                    [(x == "junk", y == "junk") for x, y in zip(kinds[a], kinds[b])
                     if x in ("junk", "usable") and y in ("junk", "usable")])})
        # what the raw data registers held beside a junk or a usable result of the first sensor
        entry["rdata"] = []
        for slot in range(4):
            values = {k: [r["rdata"][4 * c + slot] for r, x in zip(records, kinds[0]) if x == k]
                      for k in ("junk", "usable")}
            entry["rdata"].append({k: {"distinct": len(set(v)), "median": f"{int(statistics.median(v)):#x}",
                                       "zero": sum(not x for x in v) / len(v),
                                       "common": [f"{x:#x}" for x, _ in Counter(v).most_common(3)]}
                                   for k, v in values.items() if v})
        result["controllers"].append(entry)
    result["registers"] = [
        {"when": when, "controllers": [
            {"name": CONTROLLERS[c][0], "taken": bool(shot["ns"]), "seconds": round(shot["ns"] / 1e9, 3),
             "thermal_request": thermal_request(shot),
             "values": {REGISTERS.get(r, hex(r)): f"{v:#x}" for r, v in shot["values"].items()}}
            for c, shot in enumerate(row)]}
        for when, row in zip(WHEN, run["snapshots"])]
    return result


def share(value) -> str:
    return "    -" if value is None else f"{100 * value:5.1f}"


def signed(value) -> str:
    return "    -" if value is None else f"{value:+.2f}"


def report(result: dict) -> None:
    if 'gpu' in result:
        print('AP ctrl1:', result['gpu'])
        print(result['interpretation'])
        print('fresh counts: sensor original_echo edata_echo rdata_4000 at_or_above_117C 100_to_below_117C')
        for ctrl in result['controllers']:
            for s in ctrl['sensors']:
                print(s['name'], s['original_echo'], s['edata_echo'], s['rdata_4000'], s['above_trip'],
                      s['mixture_range'])
    print(f"state {result['state']}, {result['ticks']} of {result['expected_ticks']} ticks in "
          f"{result['duration_s']} s, {result['missed']} skipped, largest gap {result['largest_gap_ms']} ms, "
          f"{result['unsampled_tail_s']} s without samples at the end; "
          f"armed: MCU {result['armed']['mcu']}, AP {result['armed']['ap']}")
    for warning in result["warnings"]:
        print("WARNING:", warning)
    print("temperature per minute, from MCU ctrl1:", *result["trusted_temperature"])
    print("\ncontroller  junk %  (95 %)          zero  other  usable  fresh  stage 3 events")
    for c in result["controllers"]:
        low, high = c["junk_interval"] or (None, None)
        print(f"{c['name']:10} {share(c['junk'])}  ({share(low)} -{share(high)})  {share(c['zero'])}  "
              f"{share(c['other'])}  {share(c['usable'])}  {c['fresh']:6} {c['stage3_events']:4}")
    print("\nsensor    junk %   fresh  stale  busy event  median C  serial correlation, lag 1-5"
          "        zone reads/junk/errors")
    for c in result["controllers"]:
        for s in c["sensors"]:
            zone = s["zone"]
            print(f"{s['name']:8} {share(s['junk_rate'])}   {s['fresh']:5}  {s['stale']:5} {s['busy']:5} "
                  f"{s['event']:5}  {s['median_c'] if s['median_c'] is not None else '-':>8}  "
                  f"{' '.join(signed(x) for x in s['serial'])}   {zone['reads']}/{zone['junk']}/{zone['errors']}")
    print("\nsensor    coverage %  largest gap s  distinct values  distinct usable  longest same usable")
    for c in result["controllers"]:
        for s in c["sensors"]:
            gap = s["largest_gap_s"] if s["largest_gap_s"] is not None else "-"
            print(f"{s['name']:8}      {share(s['coverage'])}  {gap:>13}  {s['distinct']:15}  "
                  f"{s['distinct_usable']:15}  {s['longest_same']:19}{'  FROZEN' if s['frozen'] else ''}")
    print("\njunk % per minute")
    for c in result["controllers"]:
        for s in c["sensors"]:
            print(f"{s['name']:8}", *(share(x) for x in s["junk_by_minute"]))
    print("\ncorrelation of junk between sensors at the same tick")
    for c in result["controllers"]:
        print(f"{c['name']:10}", ", ".join(f"{'/'.join(p['sensors'])} {signed(p['correlation'])}"
                                          for p in c["pairs"]))
    print("\nstale samples within 1 ms after a zone read, and otherwise (is valid cleared by reading?)")
    for c in result["controllers"]:
        print(f"{c['name']:10}", ", ".join(
            "{} {}/{} {}/{}".format(s["name"], *s["stale_within_1ms_of_zone_read"], *s["stale_otherwise"])
            for s in c["sensors"]))
    print("\nRDATA read after junk and usable results of the first sensor (meaning and timing not known)")
    for c in result["controllers"]:
        for slot, data in enumerate(c["rdata"]):
            if len({x for v in data.values() for x in v["common"]}) == 1:
                print(f"{c['name']:10} RDATA{slot} always {next(iter(data.values()))['median']}")
                continue
            for k, v in data.items():
                print(f"{c['name']:10} RDATA{slot} {k:6} distinct {v['distinct']:5} median {v['median']:>10} "
                      f"zero {share(v['zero'])} %  common {' '.join(v['common'])}")
    print("\nregisters (bits 24 and 25 of CONFIG are live status)")
    word = {True: "on", False: "off", None: "unknown"}
    for shot in result["registers"]:
        for c in shot["controllers"]:
            if not c["taken"]:
                print(f"{shot['when']}: {c['name']}: not recorded")
                continue
            request = c["thermal_request"]
            print(f"{shot['when']}: {c['name']} at {c['seconds']} s, TOPRGU thermal request: "
                  f"reset {word[request['reset_mode']]}, interrupt {word[request['interrupt_mode']]}")
            print("   ", " ".join(f"{k}={v}" for k, v in c["values"].items()))
            if c["values"].get("CLKEN", "0x0") == "0x0":
                print("    controller clock off, nothing else read")


def main(boot_b=False, description=__doc__) -> int:
    parser = argparse.ArgumentParser(description=description, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("data", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--json", action="store_true")
    group.add_argument("--csv", action="store_true")
    args = parser.parse_args()
    try:
        run = decode(args.data.read_bytes(), boot_b)
    except (FormatError, OSError, struct.error, IndexError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    if args.csv:
        print("seconds,controller,sensor,kind,valid,raw,edata,rdata_same_slot,zone_age_us,trusted_mc")
        for r in run["records"]:
            for c, (name, sensors) in enumerate(CONTROLLERS):
                for j, sensor in enumerate(sensors):
                    i, calibration, value = 4 * c + j, run["calibration"][c][j], r["msr"][4 * c + j]
                    what = kind(value, calibration, lambda raw: (raw * run["factor"] >> 14) + run["offset"],
                                run['gpu']['original'][j] if boot_b and c == 4 else None)
                    seen = value < EVENT
                    print(f"{r['ns'] / 1e9 + r['us'][c] / 1e6:.6f},{name},{sensor},{what},"
                          f"{value >> 16 & 1 if seen else ''},{f'{value & 0xffff:#x}' if seen else ''},"
                          f"{calibration:#x},{r['rdata'][i]:#x},{r['age'][i] * 10},"
                          f"{r['trusted'] if r['trusted'] > -40000 else ''}")
        return 0
    result = analyse(run)
    if args.json:
        json.dump(result, sys.stdout, indent=1)
        print()
    else:
        report(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
