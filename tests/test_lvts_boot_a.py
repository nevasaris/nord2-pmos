"""Offline tests of the "Boot A" measurement driver (docs/PHASE-3B-SENSORS.md section 6).

tests/lvts/diag/boot-a.patch goes on top of the r3 driver, that is the pinned kernel
plus denniz.patch only. It is an experiment and must stay out of the kernel package.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_lvts import (BASE, CC, DRIVER, PACKAGE, SANITIZE, SOURCES, blob, file_patch,  # noqa: E402
                       index, run)

DIAG = SOURCES / "diag"
PATCH = DIAG / "boot-a.patch"
PARSER = DIAG / "parse_boot_a.py"
HEADER = "drivers/thermal/mediatek/lvts_boot_a.h"


class PackagingTests(unittest.TestCase):
    def test_experiment_is_not_packaged(self):
        for path in PACKAGE.iterdir():
            self.assertNotIn("boot_a", path.read_text(errors="replace"), path)

    def test_no_write_restart_or_converter_command(self):
        added = [line[1:] for line in PATCH.read_text().splitlines() if re.match(r"\+(?!\+\+)", line)]
        code = re.sub(r"/\*.*?\*/", "", "\n".join(added), flags=re.DOTALL)
        for word in ("writel", "iowrite", "emergency_restart", "kernel_restart", "lvts_write_config",
                     "LVTS_CONFIG", "module_param"):
            self.assertNotIn(word, code)


@unittest.skipUnless(CC, "no C compiler")
class BootATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.tmp = Path(temporary.name)
        driver = cls.tmp / "tree" / DRIVER
        driver.parent.mkdir(parents=True)
        driver.write_bytes(BASE.read_bytes())
        port = file_patch("denniz.patch", DRIVER)
        sources = {}
        for name, patch in (("r3", port), ("a", PATCH.read_text())):
            output = run("patch", "-p1", "--fuzz=0", "-d", cls.tmp / "tree", input=patch)
            if "offset" in output or "fuzz" in output:
                raise AssertionError(output)
            (cls.tmp / name).mkdir()
            sources[name] = driver.read_text()
            (cls.tmp / name / "lvts_thermal.c").write_text(sources[name])
        if blob(sources["r3"].encode()) != index(port)[1]:
            raise AssertionError("not the r3 driver")
        header = (cls.tmp / "tree" / HEADER).read_text()
        (cls.tmp / "a/lvts_boot_a.h").write_text(header)

        for name in re.findall(r"#include <(.+)>", sources["a"] + header):
            stub = cls.tmp / "include" / name
            stub.parent.mkdir(parents=True, exist_ok=True)
            stub.write_text('#include "sim.h"\n#include "sim_boot_a.h"\n')
        (cls.tmp / "thermal_hwmon.h").write_text("")
        ids = sorted(set(re.findall(r"\.dt_id = (\w+)", sources["a"])))
        (cls.tmp / "ids.h").write_text("enum { " + ", ".join(ids) + " };\n")
        for name, flags in (("r3", ["-DR3"]), ("a", [])):
            run(CC, "-std=gnu11", "-O1", "-g", "-w", *SANITIZE, *flags, "-I", cls.tmp / "include",
                "-I", SOURCES, "-I", DIAG, f'-DDRIVER="{cls.tmp / name}/lvts_thermal.c"',
                f'-DDT_IDS="{cls.tmp}/ids.h"', DIAG / "boot_a_test.c", "-o", cls.tmp / name / "test")

    def compare(self, valid: str, events: int, seed: int = 0) -> tuple[dict, dict]:
        """Run r3 and Boot A on the same simulated hardware; their register writes must be equal."""
        results = [subprocess.run([self.tmp / name / "test", "writes", valid, str(events), str(seed)],
                                  text=True, capture_output=True, timeout=600, check=True)
                   for name in ("r3", "a")]
        facts = [json.loads(result.stderr) for result in results]  # nothing else may be on stderr
        writes = [re.findall(r"^\d+ -?\d+ \w{3} \w{8}$", result.stdout, re.MULTILINE) for result in results]
        self.assertGreater(len(writes[0]), 200)
        self.assertEqual(writes[0], writes[1])
        self.assertEqual(results[0].stdout, results[1].stdout)
        for key in ("armed", "heat_us", "restart_us", "events"):
            self.assertEqual(facts[0][key], facts[1][key], key)
        print(f"\nvalid bit {valid}, {events} false events, seed {seed}: {len(writes[0])} writes, "
              f"failed zone reads r3 {facts[0]['zone_errors']}, boot A {facts[1]['zone_errors']}, "
              f"restart {(facts[1]['restart_us'] - facts[1]['heat_us']) / 1e6 if facts[1]['restart_us'] else 'none'}",
              end="")
        return facts[0], facts[1]

    def assert_protected(self, facts: dict) -> None:
        self.assertEqual(facts["armed"], [1, 1])
        self.assertGreater(facts["restart_us"], facts["heat_us"])

    def test_heat_during_sampling(self):
        for valid in ("sticky", "clear"):
            for seed in range(8):
                r3, boot_a = self.compare(valid, 5, seed)
                self.assertEqual((boot_a["sampling_at_heat"], boot_a["sampling_at_end"]), (1, 1))
                self.assert_protected(r3)
                self.assert_protected(boot_a)
                # with a new value every 0.7 ms the sampler must not cost zone reads
                self.assertLessEqual(boot_a["zone_errors"], r3["zone_errors"] + 2)

    def test_heat_after_sampling(self):
        for valid in ("sticky", "clear"):
            r3, boot_a = self.compare(valid, 60)
            self.assertEqual((boot_a["sampling_at_heat"], boot_a["sampling_at_end"]), (0, 0))
            self.assert_protected(r3)
            self.assert_protected(boot_a)
            self.assertLessEqual(boot_a["zone_errors"], r3["zone_errors"] + 2)

    def test_slow_controllers_leave_both_drivers_unprotected(self):
        """One value in 3 ms: r3 cannot arm, so nothing restarts. Not a pass for protection."""
        for events in (5, 60):
            r3, boot_a = self.compare("slow", events)
            for facts in (r3, boot_a):
                self.assertEqual(facts["armed"], [0, 0])
                self.assertEqual(facts["restart_us"], 0)
            self.assertGreater(r3["zone_errors"], 500)
            self.assertLess(boot_a["zone_errors"], 1.05 * r3["zone_errors"])

    def test_scenarios(self):
        output = run(self.tmp / "a/test", "cases")
        print("\n" + output, end="")
        self.assertNotIn("FAIL", output)

    def parse_file(self, data: Path):
        return json.loads(run(sys.executable, PARSER, "--json", data)), run(sys.executable, PARSER, data)

    def parse(self, rates, stay=0):
        data = self.tmp / "data"
        run(self.tmp / "a/test", "data", data, *rates, stay)
        return self.parse_file(data)

    def test_parser_recovers_known_rates(self):
        rates = [55, 0, 73, 0, 63, 55, 12]
        result, report = self.parse(rates)
        print("\n" + report)
        self.assertEqual(result["state"], "done")
        self.assertGreater(result["ticks"], 3180)
        self.assertGreater(result["duration_s"], 599)
        self.assertLess(result["largest_gap_ms"], 200)
        self.assertLess(result["unsampled_tail_s"], 0.5)
        self.assertEqual(result["warnings"], [])
        for shot in result["registers"]:
            for controller in shot["controllers"]:
                self.assertIsInstance(controller["thermal_request"]["reset_mode"], bool)
        for rate, controller in zip(rates, result["controllers"]):
            low, high = controller["junk_interval"]
            # 7 intervals of 95 %: allow for one that just misses
            self.assertAlmostEqual(controller["junk"] * 100, rate, delta=2.5)
            self.assertLessEqual(low, controller["junk"])
            self.assertGreaterEqual(high, controller["junk"])
            self.assertLess(high - low, 0.05)
            self.assertAlmostEqual(controller["junk"] + controller["usable"], 1, places=6)
            for sensor in controller["sensors"]:
                self.assertGreater(sensor["fresh"], 2000)
                self.assertGreater(sensor["coverage"], 0.97)
                self.assertLess(sensor["largest_gap_s"], 1.5)
                self.assertGreater(sensor["distinct_usable"], 5)
                self.assertFalse(sensor["frozen"])
                if 0 < rate:
                    self.assertLess(abs(sensor["serial"][0]), 0.08)
            for pair in controller["pairs"]:
                self.assertLess(abs(pair["correlation"] or 0), 0.08)

    def test_parser_flags_incomplete_data(self):
        """Real data with a frozen sensor, a hole, a lost end, no TOPRGU and one domain unarmed."""
        data = self.tmp / "damaged"
        run(self.tmp / "a/test", "data", data, 55, 0, 73, 0, 63, 55, 12, 0)
        raw = bytearray(data.read_bytes())
        header, size = struct.unpack_from("<2I", raw, 8)
        count = struct.unpack_from("<I", raw, 32)[0]
        records = [raw[header + i * size:header + (i + 1) * size] for i in range(count)]
        for i, record in enumerate(records):
            struct.pack_into("<I", record, 8 + 4 * 4, 0x13F80)      # big2 never changes
            if i >= 2000:
                struct.pack_into("<I", record, 8 + 4 * 12, 0x13F90)  # vpu0 freezes later on
            struct.pack_into("<I", record, 8 + 4 * 25, 0x3F80)       # md1 never valid
        del records[1000:1100]
        struct.pack_into("<H", records[1000], 8 + 112 + 112 + 56 + 14, 100)
        del records[-50:]                                            # stalled before the end
        struct.pack_into("<I", raw, 32, len(records))
        struct.pack_into("<I", raw, 40, 100)
        struct.pack_into("<I", raw, 532, 1)
        for snapshot in range(4 * 7):
            struct.pack_into("<2I", raw, 576 + 104 * snapshot + 8, 0, 0)
        data.write_bytes(raw[:header] + b"".join(records))
        result, report = self.parse_file(data)
        sensors = {s["name"]: s for c in result["controllers"] for s in c["sensors"]}
        self.assertEqual({name for name, s in sensors.items() if s["frozen"]}, {"big2"})
        self.assertGreater(sensors["vpu0"]["longest_same"], 900)
        self.assertLess(sensors["vpu1"]["longest_same"], 10)
        self.assertIsNone(sensors["md1"]["junk_rate"])
        self.assertEqual((sensors["md1"]["coverage"], sensors["md1"]["largest_gap_s"]), (0, None))
        self.assertAlmostEqual(result["largest_gap_ms"], 101 * 188, delta=10)
        self.assertAlmostEqual(result["unsampled_tail_s"], 50 * 0.188, delta=0.3)
        self.assertAlmostEqual(sensors["gpu0"]["coverage"], (3192 - 150) / 3192, delta=0.01)
        self.assertAlmostEqual(sensors["gpu0"]["largest_gap_s"], 101 * 0.188, delta=0.6)
        for shot in result["registers"]:
            for controller in shot["controllers"]:
                self.assertEqual(controller["thermal_request"], {"reset_mode": None, "interrupt_mode": None})
        self.assertIn("reset unknown, interrupt unknown", report)
        text = "\n".join(result["warnings"])
        for expected in ("big2: every valid value is the same", "vpu0: the same value", "md1: no fresh sample",
                         "not armed: AP", "no sample for", "last sample"):
            self.assertIn(expected, text)
            self.assertIn(expected, report)
        self.assertNotIn("gpu0: ", text)

    def test_parser_does_not_bridge_skipped_ticks(self):
        sys.path.insert(0, str(DIAG))
        self.addCleanup(sys.path.remove, str(DIAG))
        import parse_boot_a

        rows = ["junk", "usable", "junk", "usable"]
        self.assertEqual(parse_boot_a.lagged(rows, [0, 1, 2, 3], 1),
                         [(True, False), (False, True), (True, False)])
        self.assertEqual(parse_boot_a.lagged(rows, [0, 1, 5, 6], 1), [(True, False), (True, False)])
        self.assertEqual(parse_boot_a.lagged(rows, [0, 1, 5, 6], 5), [(True, True), (False, False)])

    def test_parser_sees_serial_correlation(self):
        result, _ = self.parse([50] * 7, stay=60)
        for controller in result["controllers"]:
            for sensor in controller["sensors"]:
                self.assertAlmostEqual(sensor["serial"][0], 0.6, delta=0.12)


if __name__ == "__main__":
    unittest.main()
