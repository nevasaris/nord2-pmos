"""Offline evidence that the touch bus runs about five times too fast, and tests of the check (docs/TOUCHSCREEN.md section 10)."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parent.parent
SOURCES = Path(__file__).resolve().parent / "touch"
DIAG = REPO / "tools/i2c0-diag"

SPEED = """
#include <stdio.h>
#include <string.h>
#include <errno.h>
typedef unsigned short u16;
#define GENMASK(h, l) (((~0u) << (l)) & (~0u >> (31 - (h))))
#define DIV_ROUND_UP(a, b) (((a) + (b) - 1) / (b))
#define HZ_PER_GHZ 1000000000UL
#define div_u64(a, b) ((a) / (b))
#define dev_dbg(...) do { } while (0)
#define I2C_MAX_STANDARD_MODE_FREQ 100000
#define I2C_MAX_FAST_MODE_FREQ 400000
#define I2C_MAX_FAST_MODE_PLUS_FREQ 1000000
#define I2C_MAX_HIGH_SPEED_MODE_FREQ 3400000
#include "i2c-mt65xx-speed.h"
struct mtk_i2c_compatible { int timing_adjust, ltiming_adjust; };
struct mtk_i2c {
	void *dev; struct { int scl_int_delay_ns; } timing_info; unsigned int clk_src_div, speed_hz;
	u16 timing_reg, high_speed_reg, ltiming_reg; struct mtk_i2c_ac_timing ac_timing;
	const struct mtk_i2c_compatible *dev_comp;
};
#include "i2c-mt65xx-speed.c"
int main(void)
{
	static const struct mtk_i2c_compatible mt8192 = { 1, 1 };
	struct mtk_i2c i = { .dev_comp = &mt8192 };
	while (scanf("%u %u", &i.clk_src_div, &i.speed_hz) == 2) {
		struct mtk_i2c_ac_timing *t = &i.ac_timing;
		memset(t, 0, sizeof(*t));
		mtk_i2c_set_speed(&i, 124800000);
		printf("%x %x %x %x %d\\n", t->inter_clk_div, t->htiming, t->ltiming, t->ext,
		       124800000 / (t->inter_clk_div + 1) / (((t->htiming >> 8 & 7) + 1) * ((t->htiming & 63) + 1) +
							     ((t->ltiming >> 6 & 7) + 1) * ((t->ltiming & 63) + 1)));
	}
}
"""


def walks(memory: list[int], first: int, stale: int, data: list[int], steps: tuple[int, ...]) -> set[int]:
    """Can data be sent by a chip that repeats its last loaded byte when it is late?

    It starts with the stale byte or near register `first` and then moves on by one of `steps` registers.
    Returns the registers it may have ended at (-1: still the stale byte); empty when this cannot explain data.
    """
    states = None
    for byte in data:
        options = {-1, *range(first, first + max(steps))} if states is None else \
            {new for old in states for new in
             ({-1, *range(first, first + max(steps))} if old < 0 else {old + step for step in steps})}
        states = {at for at in options if (stale if at < 0 else memory[at]) == byte}
    return states


class SpeedTests(unittest.TestCase):
    def test_real_bus_speed(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "speed.c").write_text(SPEED)
            subprocess.run(["cc", "-w", "-I", SOURCES, "-o", f"{tmp}/speed", f"{tmp}/speed.c"], check=True)
            result = subprocess.run([f"{tmp}/speed"], input="5 400000\n5 100000\n1 400000\n5 3400000\n", text=True,
                                    capture_output=True, check=True)
        # CLOCK_DIV, HTIMING, LTIMING, EXT_CONF, and the speed if CLOCK_DIV is the only divider.
        self.assertEqual(result.stdout.splitlines(), [
            "0 1b 23 1201 1950000", "0 13b 7f 7e01 503225", "0 419 123 5801 402580", "1f 2 2 101 650000"])


class LateChipTests(unittest.TestCase):
    """The recorded bursts, compared with the registers read one by one just before."""

    @classmethod
    def setUpClass(cls):
        cls.groups, group = [], {}
        for line in (SOURCES / "trace-bursts.txt").read_text().splitlines():
            if line.startswith("#"):
                continue
            kind, data = line.split(": ")
            if kind == "all" and group:
                cls.groups.append(group)
                group = {}
            group[kind] = [int(byte, 16) for byte in data.split()]
        cls.groups.append(group)
        cls.groups = [group for group in cls.groups if "by-1" in group]
        cls.memories = [group["by-1"] + [0xFF] * 80 for group in cls.groups]

    def explained(self, steps: tuple[int, ...]) -> tuple[int, int]:
        good = total = 0
        for group, memory in zip(self.groups, self.memories):
            reads = [(memory, 0, {0xFF}, group["by-8"][:8]), (memory, 1, {0xFF}, group["head"]),
                     (memory, 0, set(memory), group["all"])]
            # The next block must start with the byte that follows the last one sent: the chip loads ahead.
            ends = walks(memory, 0, 0xFF, group["by-8"][:8], steps)
            reads.append((memory, 8, {memory[at + 1] for at in ends}, group["by-8"][8:16]))
            total += len(reads)
            good += sum(any(walks(m, first, s, data, steps) for s in stale) for m, first, stale, data in reads)
            if "used" in group:  # read first; the packet may have changed before the others were read
                total += 1
                good += any(walks(m, 1, s, group["used"][:15], steps) for m in self.memories for s in set(m))
        return good, total

    def test_every_burst_repeats_or_skips_loaded_bytes(self):
        good, total = self.explained((0, 1, 2))
        self.assertEqual((good, total), (35, 35))
        self.assertLess(self.explained((1,))[0], 20)

    def test_the_chip_sends_a_byte_it_had_only_loaded(self):
        """Twice, a second block begins with 5a: not register 8, and never sent in the first block."""
        found = 0
        for group, memory in zip(self.groups, self.memories):
            first, second = group["by-8"][:8], group["by-8"][8:16]
            if second[0] != memory[8]:
                found += 1
                self.assertNotIn(second[0], first)
                self.assertEqual({memory[at + 1] for at in walks(memory, 0, 0xFF, first, (0, 1, 2))}, {second[0]})
        self.assertEqual(found, 2)

    def test_chip_id_reads_mix_right_and_loaded_bytes(self):
        """Clean start with the trial driver: each half is right, or always the same wrong byte after the first."""
        reads = "00:01 54:52 0b:01 0b:01 54:01 0b:52 0b:01 0b:01 0b:01 0b:01".split()
        self.assertEqual({pair.split(":")[0] for pair in reads[1:]}, {"54", "0b"})
        self.assertEqual({pair.split(":")[1] for pair in reads}, {"52", "01"})


class DiagnosticTests(unittest.TestCase):
    def test_module_on_a_simulated_controller(self):
        source = (DIAG / "denniz_i2c0_diag.c").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "denniz_i2c0_diag.c").write_text(re.sub(r"(?m)^#include <linux/.*\n", "", source))
            subprocess.run(["cc", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused", "-Wno-sign-compare",
                            "-Wno-format-truncation", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            "-I", tmp, SOURCES / "i2c0-diag.c", "-o", f"{tmp}/diag"], check=True)
            result = subprocess.run([f"{tmp}/diag"], capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr[-2000:])

    def test_only_one_register_is_written(self):
        source = (DIAG / "denniz_i2c0_diag.c").read_text()
        writes = re.findall(r"write[bwlq]\w*\((.*?)\);", source)
        self.assertEqual(set(writes), {"DIV_DENNIZ, base + CLOCK_DIV", "0, base + CLOCK_DIV"})
        self.assertNotRegex(source, r"i2c_transfer|i2c_smbus|regulator|gpio")

    def test_script_refuses_the_wrong_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "id").write_text("#!/bin/sh\necho 0\n")
            Path(tmp, "id").chmod(0o755)
            result = subprocess.run(["sh", DIAG / "clock.sh", "apply"], capture_output=True, text=True,
                                    env={"PATH": f"{tmp}:/usr/bin:/bin"})
        self.assertEqual(result.returncode, 1)
        self.assertIn("copy this directory to /run", result.stderr)


if __name__ == "__main__":
    unittest.main()
