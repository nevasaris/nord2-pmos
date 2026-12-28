"""Offline tests of the FT3518 packet reader (docs/TOUCHSCREEN.md section 8).

The code under test is cut out of the pinned driver after applying the packaged patches, and runs on a
simulated chip and input device (tests/touch/harness.c).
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
SOURCES = Path(__file__).resolve().parent / "touch"
DRIVER = "drivers/input/touchscreen/edt-ft5x06.c"
BASE_BLOB = "d6c3d033b83df0de4f14a5a69a72e7f1a59de193"  # MT6891-Mainline b47fa6cd6f7c
PATCHES = ("denniz-usable-area.patch", "denniz-ft3518-packets.patch", "denniz-ft3518-identify.patch")


def cut(source: str) -> str:
    """The definitions and handlers that need no kernel, unchanged and in file order."""
    parts = [source[source.index("#define NO_REGISTER"):source.index("static const struct regmap_config edt_ft5x06_i2c")]]
    for name in ("static bool edt_ft5x06_ts_check_crc", "static bool edt_ft5x06_contact_active",
                 "static irqreturn_t edt_ft5x06_ts_isr"):
        if name in source:
            at = source.index(name)
            parts.append(source[at:source.index("\n}\n", at) + 3])
    if "#define FT3518_REG_HEAD" in source:
        parts.append(source[source.index("#define FT3518_REG_HEAD"):source.index("struct edt_ft5x06_attribute {")])
    at = source.index("static void edt_ft5x06_ts_set_tdata_parameters")
    parts.append(source[at:source.index("\n}\n", at) + 3])
    parts += re.findall(r"static const struct edt_i2c_chip_data \w+ = \{.*?\n\};\n", source, re.S)
    return "\n".join(parts)


def cut_probe(source: str) -> str:
    """Everything the probe uses except the interrupt handlers, sysfs settings and debugfs, unchanged."""
    parts = [source[source.index("#define WORK_REGISTER_THRESHOLD"):source.index("static bool edt_ft5x06_ts_check_crc")]]
    if "static unsigned int edt_ft3518_board_chunk" in source:
        at = source.index("static unsigned int edt_ft3518_board_chunk")
        parts.append(source[at:source.index("\n}\n", at) + 3])
    parts.append("static const struct regmap_config edt_M06_i2c_regmap_config;\n")
    parts.append(source[source.index("static int edt_ft5x06_ts_identify"):source.index("static void edt_ft5x06_ts_remove")])
    parts += re.findall(r"static const struct edt_i2c_chip_data \w+ = \{.*?\n\};\n", source, re.S)
    return "\n".join(parts)


def generic_events(stream: list[int], state: tuple) -> tuple[str, tuple] | None:
    """What the generic reader reports for 63 bytes from register 0x00, in the notation of the capture."""
    down, x, y = state
    events = []
    for i in range(10):
        a, b, c, d = stream[3 + 6 * i:7 + 6 * i]
        px, py = (a & 15) << 8 | b, (c & 15) << 8 | d
        if a >> 6 == 3 or c >> 4 >= 10:
            continue
        if c >> 4:
            return None  # the capture has slot 0 only
        if a >> 6 == 1 or py >= 1680:
            events += ["-"] * down
            down = False
            continue
        events += [] if down else ["+"]
        events += [f"X{px}"] * (px != x) + [f"Y{py}"] * (py != y)
        down, x, y = True, px, py
    return " ".join(events), (down, x, y)


class CaptureTests(unittest.TestCase):
    """Which arrangement of an ordinary one-finger packet explains the phone's capture?"""

    def explained(self, arrange) -> int:
        packets = [arrange([0, 0, count, event << 6 | 2, xl, yh, 0x55, misc, area] + [255] * 54)
                   for count, event in ((0, 1), (1, 0), (1, 2)) for xl in (0x05, 0x45, 0x9F, 0xA2, 0x87, 0xC5)
                   for yh in (3, 4, 5) for misc in (0, 0x45, 0x85, 0xC5) for area in (0, 5)]
        frames = [line for line in (SOURCES / "capture-generic.txt").read_text().splitlines() if line[0] != "#"]
        self.assertEqual(len(frames), 86)
        states = {(down, 0, y) for down in (False, True) for y in (0, 255, 257)}
        for number, frame in enumerate(frames):
            results = [generic_events(stream, state) for stream in packets for state in states]
            states = {result[1] for result in results if result and result[0] == frame}
            if not states:
                return number
        return len(frames)

    def test_only_eight_doubled_registers_explain_it(self):
        def doubled(count):
            return lambda t: ([0] + [byte for byte in t[:count] for _ in "12"] + t[count:])[:63]
        self.assertEqual(self.explained(doubled(8)), 86)
        for count in (0, 4, 6, 7, 9, 10, 16):
            self.assertLess(self.explained(doubled(count)), 20, count)
        for shift in (1, 2):
            self.assertEqual(self.explained(lambda t: (t[shift:] + [255] * shift)[:63]), 0)
            self.assertEqual(self.explained(lambda t: ([0] * shift + t)[:63]), 0)
        self.assertEqual(self.explained(lambda t: t), 0)


@unittest.skipUnless(shutil.which("cc"), "no C compiler")
class Ft3518Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.tmp)
        cls.base = (SOURCES / "edt-ft5x06.base.c").read_text()
        target = cls.tmp / DRIVER
        target.parent.mkdir(parents=True)
        target.write_text(cls.base)
        for name in PATCHES:
            hunks = [part for part in re.split(r"(?m)^(?=diff --git )", (PACKAGE / name).read_text())
                     if part.startswith(f"diff --git a/{DRIVER} ")]
            subprocess.run(["patch", "-s", "-p1", "-F0"], input="".join(hunks), text=True, cwd=cls.tmp, check=True)
        cls.patched = target.read_text()
        cls.probes = {name: cls.compile_probe(name, text) for name, text in (("base", cls.base), ("patched", cls.patched))}
        cls.programs = {name: cls.compile(name, text) for name, text in (("base", cls.base), ("patched", cls.patched))}

    @classmethod
    def compile(cls, name: str, source: str) -> Path:
        directory = cls.tmp / name
        directory.mkdir()
        (directory / "driver.inc").write_text(cut(source))
        program = directory / "harness"
        subprocess.run(["cc", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused", "-Wno-sign-compare",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        *(["-DPATCHED"] if name != "base" else []), "-I", directory, SOURCES / "harness.c",
                        "-o", program], check=True)
        return program

    @classmethod
    def compile_probe(cls, name: str, source: str) -> Path:
        directory = cls.tmp / f"probe-{name}"
        directory.mkdir()
        (directory / "probe.inc").write_text(cut_probe(source))
        subprocess.run(["cc", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused", "-Wno-sign-compare",
                        "-Wno-pointer-sign", "-Wno-format-truncation", "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all", "-I", directory, SOURCES / "probe.c", "-o", directory / "probe"],
                       check=True)
        return directory / "probe"

    def probe(self, *args: str, program: Path | None = None, step: str = "") -> list[str]:
        result = subprocess.run([program or self.probes["patched"], *args], capture_output=True, text=True, timeout=30,
                                env={"STEP": step})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr[-2000:])
        self.assertNotIn("BROKEN", result.stdout)
        return result.stdout.splitlines()

    @staticmethod
    def order(lines: list[str]) -> list[str]:
        """Steps without times and log lines."""
        return [line.split(" ", 1)[1] for line in lines if line[0].isdigit()]

    def check_off(self, lines: list[str], error: int) -> None:
        """Failed, nothing published, reset active before the supply goes, and still active at the end."""
        steps = self.order(lines)
        self.assertIn(f"probe returns {error}", steps)
        self.assertFalse([s for s in steps if s.startswith(("irq requested", "input ", "attribute"))])
        after = steps[steps.index(f"probe returns {error}") + 1:]
        self.assertEqual(after, ["reset active", "vcc off", "iovcc off", "reset pin given back, active"])
        self.assertEqual(lines[-1], "end: vcc 0, iovcc 0, reset active")

    GOOD = ["read a3+1", "read 9f+1"] * 3

    def test_probe_order_on_this_board(self):
        lines = self.probe("oneplus,denniz", "ft3518", "48", "54:52")
        steps = self.order(lines)
        self.assertEqual(steps[:5], ["reset active", "iovcc on", "vcc on", "reset released", "read a3+1"])
        times = {step: int(line.split()[0]) for line, step in reversed([(l, l.split(" ", 1)[1]) for l in lines
                                                                       if l[0].isdigit()])}
        self.assertGreaterEqual(times["iovcc on"] - times["reset active"], 1000)
        self.assertGreaterEqual(times["reset released"] - times["vcc on"], 10000)
        self.assertGreaterEqual(times["read a3+1"] - times["reset released"], 300000)
        # ID, generic bursts, ID again, and only then the interrupt and the input device.
        self.assertEqual(steps[4:10], self.GOOD)
        self.assertEqual(steps[10:13], ["read bb+22", "read a6+2", "read a8+1"])
        irq = steps.index("irq requested, flags 2002")
        self.assertEqual(steps[irq - 6:irq], self.GOOD)
        self.assertEqual(steps[irq + 1:irq + 4], ["input generic ft5x06 (48), 1080 x 1680", "attribute chip_id",
                                                  "probe returns 0"])
        # Unbinding: input and interrupt first, then reset, then the supply.
        self.assertEqual(steps[irq + 4:], ["input gone", "irq given back", "reset active", "vcc off", "iovcc off",
                                           "reset pin given back, active"])
        self.assertFalse([step for step in steps if step.startswith("WRITE")])
        self.assertEqual(sum(line.startswith("log: ft3518 id") for line in lines), 6)

    def test_wrong_id_is_refused_after_ten_reads(self):
        for ids in (["00:01"], ["54:5c"], ["00:52"], ["ff:ff"], ["0:0:-6"], ["54:52", "54:52", "00:01"] * 5):
            with self.subTest(ids=ids):
                lines = self.probe("oneplus,denniz", "ft3518", "48", *ids)
                self.check_off(lines, -19)
                self.assertEqual(sum(line.startswith("log: ft3518 id after reset") for line in lines), 10)
                self.assertFalse([s for s in self.order(lines) if s.startswith("read") and s[5:9] not in ("a3+1", "9f+1")])
                reads = [int(line.split()[0]) for line in lines if line.endswith("read a3+1")]
                self.assertEqual({b - a for a, b in zip(reads, reads[1:])}, {100000})

    def test_late_id_is_accepted_only_when_steady(self):
        lines = self.probe("oneplus,denniz", "ft3518", "48", "00:01", "0:0:-6", "54:52", "00:01", "54:52")
        self.assertIn("probe returns 0", self.order(lines))
        self.assertEqual(sum(line.startswith("log: ft3518 id after reset") for line in lines), 7)

    def test_id_lost_after_the_generic_reads_is_refused(self):
        lines = self.probe("oneplus,denniz", "ft3518", "48", "54:52", "54:52", "54:52", "00:01")
        self.check_off(lines, -19)
        self.assertEqual(sum(line.startswith("log: ft3518 id before use") for line in lines), 10)

    def test_other_failures_also_leave_the_chip_off(self):
        self.check_off(self.probe("oneplus,denniz", "ft3518", "48", "54:52", step="irq"), -16)
        lines = self.probe("oneplus,denniz", "ft3518", "48", "54:52", step="input")
        self.assertEqual(self.order(lines)[-6:], ["probe returns -12", "irq given back", "reset active", "vcc off",
                                                 "iovcc off", "reset pin given back, active"])
        self.assertEqual(self.order(self.probe("oneplus,denniz", "ft3518", "48", step="reset")),
                         ["reset fails", "probe returns -5"])
        self.assertEqual(self.probe("oneplus,denniz", "ft3518", "48", step="vcc")[-1],
                         "end: vcc 0, iovcc 0, reset active")

    def test_probe_of_other_devices_is_unchanged(self):
        """Same steps at the same times as the pinned driver, ID registers never read."""
        for board, chip in (("other", "ft3518"), ("other", "ft5452"), ("other", "ft5506"), ("oneplus,denniz", "ft5506")):
            for a8 in ("48", "43", "5a", "59"):
                for step in ("", "vcc", "reset", "irq", "input"):
                    with self.subTest(board=board, chip=chip, a8=a8, step=step):
                        before = self.probe(board, chip, a8, "00:01", program=self.probes["base"], step=step)
                        after = self.probe(board, chip, a8, "00:01", step=step)
                        if board != "other":  # the usable rows, older than this change
                            after = [line.replace("x 1680", "x 2400") for line in after]
                        self.assertEqual(before, after)
                        self.assertFalse([line for line in after if "read a3" in line or "read 9f" in line])

    def test_deliberate_probe_defects_are_caught(self):
        checks = (self.test_probe_order_on_this_board, self.test_wrong_id_is_refused_after_ten_reads,
                  self.test_id_lost_after_the_generic_reads_is_refused, self.test_probe_of_other_devices_is_unchanged)
        good = self.probes["patched"]
        self.addCleanup(self.probes.__setitem__, "patched", good)
        for number, (old, new) in enumerate((
            ('edt_ft3518_check_id(tsdata, &client->dev, "after reset")', "0"),
            ('edt_ft3518_check_id(tsdata, &client->dev, "before use")', "0"),
            ("#define FT3518_ID_GOOD			3", "#define FT3518_ID_GOOD			1"),
            ("#define FT3518_ID_READS			10", "#define FT3518_ID_READS			50"),
            ("			good = 0;\n", "			;\n"),
            ("msleep(FT3518_ID_DELAY);", "msleep(0);"),
            ("	if (data->denniz)\n		gpiod_set_value_cansleep(data->reset_gpio, 1);\n", ""),
            ("usleep_range(10000, 11000);", "usleep_range(5000, 6000);"),
            ('tsdata->ft3518 && of_machine_is_compatible("oneplus,denniz")', "true"),
            ('tsdata->ft3518 && of_machine_is_compatible("oneplus,denniz")', "tsdata->ft3518"),
        )):
            with self.subTest(old):
                self.assertEqual(self.patched.count(old), 1)
                self.probes["patched"] = self.compile_probe(f"defect{number}", self.patched.replace(old, new))
                caught = 0
                for check in checks:
                    try:
                        with unittest.TestCase().subTest():
                            type(self)(check.__name__).debug()
                    except AssertionError:
                        caught += 1
                self.assertGreater(caught, 0)

    def run_harness(self, program: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([program, *args], capture_output=True, text=True, timeout=120)

    def test_base_is_the_pinned_driver(self):
        data = self.base.encode()
        self.assertEqual(hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest(), BASE_BLOB)

    def test_packets(self):
        result = self.run_harness(self.programs["patched"])
        self.assertEqual((result.returncode, result.stdout), (0, "all good\n"), result.stderr[-2000:])

    def test_live_packets(self):
        lines = [line.split(": ") for line in (SOURCES / "trace-live.txt").read_text().splitlines() if line[0] != "#"]
        packets = "".join(("00 " if kind == "by-1" else "01 ") + data + "\n" for kind, data in lines)
        result = subprocess.run([self.programs["patched"], "packets"], input=packets, capture_output=True, text=True,
                                timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        seen = {}
        for (kind, _), found in zip(lines, result.stdout.splitlines(), strict=True):
            seen.setdefault(kind.split()[0] + (" burst" if kind.startswith("used 0") else ""), set()).add(found)
            if kind.startswith("used"):
                self.assertEqual(found.split()[0], kind.split()[2])  # as on the phone
        self.assertLessEqual(seen["used burst"], {"-74", "-61"})  # EBADMSG, or the wake-up packet
        self.assertEqual(seen["by-1"] - {"-61"}, {"1 0 602,1140", "1 2 602,1140", "1 1 602,1140"})
        self.assertEqual(seen["used"] - {"-61"}, {"1 1 516,1166", "1 2 516,1166"})

    def test_other_chips_are_unchanged(self):
        before = self.run_harness(self.programs["base"], "others")
        after = self.run_harness(self.programs["patched"], "others")
        self.assertEqual((before.returncode, after.returncode), (0, 0), after.stderr[-2000:])
        self.assertEqual(before.stdout, after.stdout)
        self.assertGreater(before.stdout.count("down"), 500)

    def test_nothing_is_written_to_the_chip(self):
        for name, more in ((PATCHES[1], "|gpiod_|regulator_"), (PATCHES[2], "|regulator_")):
            added = "".join(line[1:] for line in (PACKAGE / name).read_text().splitlines(True)
                            if line.startswith("+") and not line.startswith("+++"))
            self.assertNotRegex(added, r"regmap\w*_write|regmap_update|i2c_\w*(write|transfer)" + more)

    def test_deliberate_defects_are_caught(self):
        for number, (old, new) in enumerate((
            ("#define FT3518_REG_HEAD			0x01", "#define FT3518_REG_HEAD			0x00"),
            ("#define FT3518_REG_TAIL			0x10", "#define FT3518_REG_TAIL			0x0f"),
            ("if (id == FT3518_ID_NONE)\n			break;", "if (id == FT3518_ID_NONE)\n			continue;"),
            ("(seen & BIT(id)) || ", ""),
            ("c.type == TOUCH_EVENT_RESERVED", "false"),
            ("!count || ", ""),
            ("c.x > max_x || ", ""),
            (" || c.y > max_y", ""),
            ("if (count > FT3518_CONTACTS)", "if (0)"),
            ("return seen ?: -ENODATA;", "return seen;"),
            ("listed ? c->type : TOUCH_EVENT_UP", "listed ? c->type : TOUCH_EVENT_ON"),
            ("if (buf[FT3518_HEAD_LEN - 1] == 0xff)", "if (1)"),
            ("get_unaligned_be16(record) & 0x0fff", "get_unaligned_be16(record) & 0x07ff"),
            ('of_machine_is_compatible("oneplus,denniz") ? 1 : 0', "0"),
            ('of_machine_is_compatible("oneplus,denniz") ? 1 : 0', "1"),
            ("part = chunk ? min_t(unsigned int, chunk, len - done) : len;", "part = len;"),
        )):
            with self.subTest(old):
                self.assertEqual(self.patched.count(old), 1)
                program = self.compile(f"defect{number}", self.patched.replace(old, new))
                self.assertNotEqual(self.run_harness(program).returncode, 0)


if __name__ == "__main__":
    unittest.main()
