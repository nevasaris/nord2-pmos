"""Offline tests of the MT6893 LVTS patch (gate L0 of docs/PHASE-3-DESIGN.md).

The code under test is taken from the packaged patches. The whole driver runs
against simulated hardware. lvts/lvts_thermal.base.c is the unmodified driver of
the pinned kernel commit; its hash is checked against denniz.patch. Replace it
when the pinned commit changes the driver.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

from nordbuild import apkbuild  # noqa: E402

PACKAGE = REPO / "device/testing/linux-oneplus-denniz"
PATCH = "denniz-lvts-confirm.patch"
SOURCES = REPO / "tests/lvts"
SAMPLES = SOURCES / "journal-samples.txt"
BASE = SOURCES / "lvts_thermal.base.c"
DRIVER = "drivers/thermal/mediatek/lvts_thermal.c"
HEADER = "drivers/thermal/mediatek/lvts_hwp.h"
HEADER2 = "drivers/thermal/mediatek/lvts_mt6893.h"
CC = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
CFLAGS = ["-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror"]
# shift: MT7987 relies on a shift by 32 in the kernel base
SANITIZE = ["-fsanitize=undefined", "-fno-sanitize=shift", "-fno-sanitize-recover=all"]


def file_patch(patch: str, path: str) -> str:
    """The part of a git patch that changes one file."""
    parts = re.split(r"^(?=diff --git )", (PACKAGE / patch).read_text(), flags=re.MULTILINE)
    found = [part for part in parts if part.startswith(f"diff --git a/{path} ")]
    if len(found) != 1:
        raise AssertionError(f"{patch}: {len(found)} sections for {path}")
    return found[0]


def blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def index(patch: str) -> list[str]:
    return re.search(r"^index ([0-9a-f]{40})\.\.([0-9a-f]{40})", patch, re.MULTILINE).groups()


def write_header(directory: Path) -> None:
    """Recreate the new header from the patch that adds it."""
    lines = file_patch(PATCH, HEADER).split("@@\n", 1)[1].splitlines(keepends=True)
    assert all(line.startswith("+") for line in lines)
    text = "".join(line[1:] for line in lines)
    assert blob(text.encode()) == index(file_patch(PATCH, HEADER))[1]
    (directory / "lvts_hwp.h").write_text(text)


def run(*command, **kwargs) -> str:
    result = subprocess.run([str(item) for item in command], text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=600, **kwargs)
    if result.returncode:
        raise AssertionError(f"{command[0]} exited with {result.returncode}:\n{result.stdout}")
    return result.stdout


class PackagingTests(unittest.TestCase):
    def test_no_later_patch_touches_the_driver_and_checksums_match(self):
        recipe = apkbuild.parse(PACKAGE / "APKBUILD")
        patches = [name for name in recipe.source_names() if name.endswith(".patch")]
        for name in patches[patches.index(PATCH) + 1:]:
            text = (PACKAGE / name).read_text()
            self.assertNotIn("drivers/thermal/mediatek/lvts", text, name)
            self.assertNotIn("lvts_thermal", text, name)
            self.assertNotIn("lvts_hwp", text, name)
            self.assertNotIn("lvts_mt6893", text, name)
            self.assertNotIn("mt6893_lvts_", text, name)
        for name in patches:
            digest = hashlib.sha512((PACKAGE / name).read_bytes()).hexdigest()
            self.assertEqual(recipe.checksum_map()[name], digest, name)

    def test_patch_continues_from_the_port_patch(self):
        self.assertEqual(index(file_patch("denniz.patch", DRIVER))[1], index(file_patch(PATCH, DRIVER))[0])


@unittest.skipUnless(CC, "no C compiler")
class DecisionTests(unittest.TestCase):
    def test_decision_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            write_header(tmp)
            (tmp / "linux").mkdir()
            (tmp / "linux/bits.h").write_text("#define BIT(n) (1U << (n))\n")
            (tmp / "linux/types.h").write_text(
                "#include <stdbool.h>\n#include <stdint.h>\n"
                "typedef uint8_t u8; typedef uint32_t u32; typedef uint64_t u64;\n")
            run(CC, *CFLAGS, *SANITIZE, "-I", tmp, SOURCES / "logic_test.c", "-o", tmp / "logic")
            output = run(tmp / "logic", SAMPLES)
            print("\n" + output, end="")
            self.assertNotIn("FAIL", output)


@unittest.skipUnless(CC, "no C compiler")
class DriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.tmp = Path(temporary.name)
        base = BASE.read_bytes()
        port = file_patch("denniz.patch", DRIVER)
        new = file_patch(PATCH, DRIVER)
        if blob(base) != index(port)[0]:
            raise AssertionError(f"{BASE.name} is not the file denniz.patch was made for")

        tree = cls.tmp / "tree"
        driver = tree / DRIVER
        driver.parent.mkdir(parents=True)
        driver.write_bytes(base)
        for name, part in (("old", port), ("new", new + file_patch(PATCH, HEADER) + file_patch(PATCH, HEADER2))):
            output = run("patch", "-p1", "--fuzz=0", "-d", tree, input=part)
            if "offset" in output or "fuzz" in output:
                raise AssertionError(output)
            if blob(driver.read_bytes()) != index(part)[1]:
                raise AssertionError(f"{name}: unexpected result")
            (cls.tmp / name).mkdir()
            shutil.copy(driver, cls.tmp / name)
        shutil.copy(tree / HEADER, cls.tmp / "new")
        shutil.copy(tree / HEADER2, cls.tmp / "new")

        text = (cls.tmp / "new/lvts_thermal.c").read_text()
        stubs = cls.tmp / "include"
        for name in re.findall(r"#include <(.+)>", text) + ["linux/bits.h", "linux/types.h"]:
            (stubs / name).parent.mkdir(parents=True, exist_ok=True)
            (stubs / name).write_text('#include "sim.h"\n')
        (cls.tmp / "thermal_hwmon.h").write_text("")
        ids = sorted(set(re.findall(r"\.dt_id = (\w+)", text)))
        (cls.tmp / "ids.h").write_text("enum { " + ", ".join(ids) + " };\n")
        for name, flags in (("old", ["-DOLD"]), ("new", [])):
            # warnings are for the real kernel build; the stubs cause many
            run(CC, "-std=gnu11", "-O1", "-g", "-w", *SANITIZE, *flags,
                "-I", stubs, "-I", SOURCES, f'-DDRIVER="{cls.tmp / name}/lvts_thermal.c"',
                f'-DDT_IDS="{cls.tmp}/ids.h"', SOURCES / "driver_test.c", "-o", cls.tmp / f"{name}/test")

    def test_scenarios(self):
        output = run(self.tmp / "new/test", SAMPLES)
        print("\n" + output, end="")
        self.assertNotIn("FAIL", output)

    def test_other_socs_unchanged(self):
        old = run(self.tmp / "old/test", "trace")
        self.assertEqual(old.count("mediatek,"), 11)
        self.assertEqual(old, run(self.tmp / "new/test", "trace"))

    def test_heat_the_previous_driver_missed(self):
        """One hot GPU sensor, 56 % bad reads, 400 events: how many reset within 1 s."""
        old, new = (int(run(self.tmp / f"{name}/test", "missed")) for name in ("old", "new"))
        print(f"\nresets of 400: previous driver {old}, patched {new}")
        self.assertLess(old, 300)
        self.assertEqual(new, 400)

    MUTATIONS = [
        # (file, defect source, mutated source, the scenario that must catch it)
        ("lvts_mt6893.h", "* c->calibration[j] >> 14", "* c->calibration[j] >> 13",
         "RC count 2750: exact EDATA for 17 sensors"),
        ("lvts_mt6893.h", "rc = readl(b + 0xb0) & 0xffffff;", "rc = 0;",
         "RC count 2920: 6% boundary, kept"),
        ("lvts_mt6893.h", "readl(b + 0xb0)", "readl(b + 0xb4)",
         "RC count 2920: 6% boundary, kept"),
        ("lvts_mt6893.h", "> 1061)", "> 0x7fffffff)",
         "RC count 2921: 6% boundary, fuse used"),
        ("lvts_mt6893.h", "if (readl(reg) != c->edata[j])", "if (0)",
         "each readback failure ends in setup_failed"),
        ("lvts_mt6893.h", "if (readl(LVTS_MONCTL0(b)) != (BIT(9) | c->valid_sensor_mask))", "if (0)",
         "each readback failure ends in setup_failed"),
        ("lvts_thermal.c", "if (readl(LVTS_PROTTC(b)) != raw || readl(LVTS_PROTCTL(b)) != v)", "if (0)",
         "each readback failure ends in setup_failed"),
        ("lvts_mt6893.h", "udelay(30);", "udelay(1);",
         "RC counting wait is present"),
        ("lvts_thermal.c", "if (!try_module_get(THIS_MODULE))", "if (0)",
         "module pinned and unbind suppressed"),
        ("lvts_thermal.c", "\t\t\tmt6893_stop(c->base);\n\t\t\tmt6893_stopped(c->base);",
         "\t\t\t/* stop/idle removed */", "removal stops sensing before the clock"),
        ("lvts_thermal.c", "if (lvts_td->lvts_ctrl[i].setup_failed)\n\t\t\tcontinue;",
         "/* skip removed */", "resume skips a failed controller"),
        ("lvts_hwp.h", "(rdata & 0xffff) == 0x4000", "(0)",
         "RDATA 0x4000 vetoed through the driver"),
        ("lvts_mt6893.h", "return ok;", "return true;",
         "TOPRGU failure rejects the domain"),
    ]

    def test_mutations_caught(self):
        """Each deliberate defect in the calibration code must make its scenario fail."""
        survived = []
        for fname, old, new, case in self.MUTATIONS:
            src = self.tmp / "mutant"
            shutil.rmtree(src, ignore_errors=True)
            shutil.copytree(self.tmp / "new", src)
            path = src / fname
            text = path.read_text()
            if old not in text:
                raise AssertionError(f"mutation source not found: {fname}: {old!r}")
            path.write_text(text.replace(old, new, 1))
            run(CC, "-std=gnu11", "-O1", "-g", "-w", *SANITIZE,
                "-I", self.tmp / "include", "-I", SOURCES,
                f'-DDRIVER="{src}/lvts_thermal.c"', f'-DDT_IDS="{self.tmp}/ids.h"',
                SOURCES / "driver_test.c", "-o", src / "test")
            result = subprocess.run([str(src / "test"), "case", case],
                                    text=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, timeout=300)
            caught = result.returncode != 0
            print(f"mutation {fname}: {old!r}: {'caught' if caught else 'SURVIVED'}")
            if not caught:
                survived.append((fname, old))
        self.assertEqual(survived, [])


if __name__ == "__main__":
    unittest.main()
