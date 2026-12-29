"""R17: i2c8 transfers go through the AP register bank; every other controller keeps its exact register accesses.

The whole driver runs on simulated hardware (i2c8/sim.h). i2c8/i2c-mt65xx.base.c is the driver of the pinned kernel after
denniz.patch, that is, what R16 ran; its hash is checked against that patch. The packaged patch is applied to it here.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "device/testing/linux-oneplus-denniz"
PATCH = PACKAGE / "denniz-i2c8-ap.patch"
SOURCES = Path(__file__).resolve().parent / "i2c8"
BASE = SOURCES / "i2c-mt65xx.base.c"
DRIVER = "drivers/i2c/busses/i2c-mt65xx.c"
FLAGS = ["-std=gnu11", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-Wno-unused-parameter",
         "-Wno-unused-variable", "-Wno-sign-compare", "-Wno-type-limits", "-Wno-missing-field-initializers",
         "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
# registers of one bank
ADDR, MASK, STAT, START, FIFO_CLR, MCU_INTR = 0x4, 0x8, 0xC, 0x24, 0x38, 0x40


class ApBankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = shutil.which("cc") or shutil.which("gcc")
        if not cls.compiler or not shutil.which("patch"):
            raise unittest.SkipTest("no host C compiler or patch")
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        work = Path(cls.directory.name)
        (work / DRIVER).parent.mkdir(parents=True)
        shutil.copy(BASE, work / DRIVER)
        subprocess.run(["patch", "-p1", "-N", "-F0", "-s", "-i", PATCH], cwd=work, check=True)
        cls.patched = (work / DRIVER).read_text()
        cls.build("base", BASE.read_text())
        cls.build("patched", cls.patched)

    @classmethod
    def build(cls, name: str, source: str) -> None:
        path = Path(cls.directory.name) / name
        path.mkdir()
        (path / "driver.inc").write_text(re.sub(r"(?m)^#include <linux/.*\n", "", source))
        subprocess.run([cls.compiler, *FLAGS, "-I", path, "-I", SOURCES, SOURCES / "harness.c", "-o", path / "run"], check=True)

    @classmethod
    def trace(cls, version: str, controller: str, scenario: str) -> str:
        result = subprocess.run([Path(cls.directory.name) / version / "run", controller, scenario], text=True, timeout=60,
                                capture_output=True, env={"ASAN_OPTIONS": "detect_leaks=0"})
        if result.returncode:
            raise AssertionError(result.stdout[-2000:] + result.stderr[-4000:])
        return result.stdout

    @staticmethod
    def message(trace: str, number: int = 1) -> list[str]:
        """Register accesses of one transfer."""
        part = re.split(r"(?m)^== .*\n", trace)[number + 1]
        return re.findall(r"(?m)^(?:[rw]d? .*|delay \d+|IRQ .*)$", part)

    def test_base_is_the_driver_of_r16(self):
        data = BASE.read_bytes()
        blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        section = (PACKAGE / "denniz.patch").read_text().split(f"diff --git a/{DRIVER} ", 1)[1]
        self.assertEqual(re.search(r"^index \w+\.\.(\w+)", section, re.M).group(1), blob)

    def test_before_the_fix_i2c8_times_out_as_on_the_phone(self):
        trace = self.trace("base", "i2c8", "id")
        self.assertIn("ret -110\n", trace)
        self.assertNotIn("IRQ", trace)

    def test_other_controllers_keep_their_exact_register_accesses(self):
        """i2c0 (touch), i2c11 (charger), another multi-channel node, and i2c8 on another board."""
        for controller in ("i2c0", "i2c11", "i2c4", "i2c8-other-board"):
            with self.subTest(controller):
                before = self.trace("base", controller, "all")
                self.assertEqual(self.trace("patched", controller, "all"), before)
                self.assertGreater(len(re.findall(r"(?m)^[rw]d? ", before)), 200)
                self.assertGreaterEqual(before.count(" good\n"), 4)
                self.assertNotRegex(before, r"(?m)^[rw] 1[0-9a-f]{2} |WRONG|BAD")

    def test_id_read_is_the_vendor_sequence_in_the_ap_bank(self):
        trace = self.trace("patched", "i2c8", "id")
        self.assertIn("ret 2\ndata 0c 74 good\n", trace)
        self.assertEqual(self.message(trace), [
            "w 14c 56b", "w 148 404", "w 110 3a", "w 128 1801", "w 11c a", "w 134 3", "w 120 1d", "w 12c 23", "w 130 0",
            "w 104 68", "w 10c 1ff", "w 138 5", "w 108 129", "w 114 1", "w 144 2", "w 118 2", "w 100 3", "w 140 1", "w 124 1",
            "IRQ 1", "w 108 fe00", "r 10c 1", "w 10c 1ff", "r 100 c", "r 100 74"])

    def test_reset_stays_in_the_base_bank(self):
        trace = self.trace("patched", "i2c8", "id")
        self.assertEqual(self.message(trace, 0), ["w 8 0", "r c 0", "w c 0", "w 50 1", "w 34 3", "w 20 1d", "w 2c 23", "w 30 0",
                                                  "wd c 1", "delay 5"])

    def test_timing_is_what_the_vendor_formula_gives(self):
        """mtk_i2c_calculate_speed() and i2c_set_speed() for clock-div 5, set_ltiming, cnt_constraint and a 45 % duty cycle."""
        source = 124800000 // 5

        def step(speed: int) -> int:
            khz = speed // 1000
            return (source // 1000 // 2 + khz - 1) // khz  # fits 64 steps, so one sample per step; not reduced by one

        high, low = step(400000 * 50 // 45), step(400000 * 50 // 55)
        want = {"AP_CLOCK_DIV": (5 - 1) << 8 | (5 - 1), "AP_TIMING": high | 1, "AP_LTIMING": low,
                "AP_SCL_LOW_MAX": -(-(source // 1000 * 2) // (low + 1))}
        for name, value in want.items():
            self.assertEqual(int(re.search(rf"#define {name}\s+(0x\w+)", self.patched).group(1), 16), value, name)
        self.assertLessEqual(source / (high + 1 + low + 1), 400000)

    def test_all_lengths_and_recovery(self):
        trace = self.trace("patched", "i2c8", "all")
        self.assertEqual(re.findall(r"BUS 34 tx (\d+) rx (\d+) count (\d+) (\w+)", trace), [
            ("1", "2", "2", "fifo"), ("3", "0", "1", "fifo"), ("8", "0", "1", "fifo"), ("9", "0", "1", "dma"),
            ("1", "200", "2", "dma"), ("4096", "0", "1", "dma"), ("1", "4095", "2", "dma"), ("1", "2", "2", "fifo"),
            ("0", "2", "1", "fifo"), ("1", "2", "2", "fifo"), ("1", "2", "2", "fifo")])
        self.assertEqual(re.findall(r"(?m)^ret (.*)$", trace), "0 2 1 1 1 2 1 2 2 1 -6 2 -5 2".split())
        self.assertNotRegex(trace, r"WRONG|BAD|EARLY")

    def test_only_reset_and_arbitration_use_the_base_bank_and_the_ccu_bank_is_never_touched(self):
        for scenario in ("all", "stuck", "arbiter", "flood"):
            used = {int(at, 16) for at in re.findall(r"(?m)^[rw] (\w+)", self.trace("patched", "i2c8", scenario))}
            self.assertLessEqual({at for at in used if at < 0x100}, {0x8, 0xC, 0x50, 0x34, 0x20, 0x2C, 0x30, START}, scenario)
            self.assertLess(max(used), 0x200)
            self.assertNotIn(0x184, used)  # ERROR: no source shows that reading it is harmless

    def test_held_line_is_an_error_and_the_next_read_works(self):
        trace = self.trace("patched", "i2c8", "stuck")
        self.assertEqual(re.findall(r"(?m)^ret (.*)$", trace), ["0", "-5", "2"])
        self.assertIn("w 24 2", self.message(trace))

    def test_a_transfer_parked_by_the_arbiter_is_released_and_sent_again_once(self):
        trace = self.trace("patched", "i2c8", "arbiter")
        self.assertIn("ret 2\ndata 0c 74 good\n", trace)
        accesses = self.message(trace)
        self.assertEqual([item for item in accesses if item in ("w 124 1", "w 24 2")], ["w 124 1", "w 24 2", "w 124 1"])

    def test_one_log_line_per_timeout_and_four_per_boot(self):
        trace = self.trace("patched", "i2c8", "flood")
        self.assertEqual(trace.count("ret -5\n"), 10)
        self.assertEqual(trace.count("LOG "), 4)
        self.assertIn("addr 34 op 3 timeout, irq 0000, START 0001", trace)
        self.assertNotIn("LOG ", self.trace("patched", "i2c8", "id"))

    def test_unknown_source_clock_is_refused(self):
        self.assertIn("LOG main clock 26000000, no AP bank timing\nret -22\n", self.trace("patched", "i2c8", "clock"))

    def test_simulation_notices_the_mistakes_that_matter(self):
        for name, old, new, sign in (
                ("stale", "\tap_writew(i2c, AP_INTR_ALL, OFFSET_INTR_STAT);\n\tap_writew(i2c, AP_FIFO_CLR",
                 "\tap_writew(i2c, AP_FIFO_CLR", "EARLY"),
                ("no-irq-route", "\twritew(1, i2c->base + AP_BANK + AP_MCU_INTR);", "\twritew(0, i2c->base + AP_BANK + AP_MCU_INTR);",
                 "ret -110"),
                ("base-irq", "\ti2c->irq_stat = ap_readw(i2c, OFFSET_INTR_STAT);", "\ti2c->irq_stat = mtk_i2c_readw(i2c, OFFSET_INTR_STAT);",
                 "ret -110")):
            with self.subTest(name):
                self.assertEqual(self.patched.count(old), 1)
                self.build(name, self.patched.replace(old, new))
                self.assertIn(sign, self.trace(name, "i2c8", "id"))

    def test_patch_is_packaged_and_only_adds_lines_to_the_driver(self):
        text = PATCH.read_text()
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn(f"{hashlib.sha512(PATCH.read_bytes()).hexdigest()}  {PATCH.name}\n", recipe)
        self.assertRegex(recipe, r"denniz-audio-speaker\.patch\n\tdenniz-audio-i2s3-clk\.patch\n\tdenniz-audio-micbias\.patch\n\tdenniz-i2c8-ap\.patch\n\tdenniz_fastboot")
        self.assertGreater(int(re.search(r"^pkgrel=(\d+)$", recipe, re.M).group(1)), 21)
        self.assertNotIn("DIAG", recipe)
        self.assertEqual(re.findall(r"^\+\+\+ b/(\S+)", text, re.M), [DRIVER])
        self.assertEqual(re.findall(r"^-(?!--).*$", text, re.M), [])
        added = "".join(line[1:] for line in text.splitlines(True) if line.startswith("+"))
        self.assertNotRegex(added, r"\b(gpio|regulator|arm_smccc|mt_secure)\w*")


if __name__ == "__main__":
    unittest.main()
