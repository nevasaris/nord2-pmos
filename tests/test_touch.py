"""Offline tests of the touchscreen device-tree change (docs/TOUCHSCREEN.md step 2).

The patch is always applied to a small tree made from the i2c0 and i2c5 blocks of
denniz.patch. The check against the whole r3 tree needs two built files, each a .dtb
or a kernel Image with the board tree inside:

    DENNIZ_TOUCH_BASE=r3/Image DENNIZ_TOUCH_NEW=touch/Image python3 -m unittest tests.test_touch
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parent.parent / "device/testing/linux-oneplus-denniz"
PATCH = PACKAGE / "denniz-touch.patch"
DTS = "arch/arm64/boot/dts/mediatek/mt6893-oneplus-denniz.dts"

PMIC = "/i2c5@11F00000/subpmic@34"
VTP = f"{PMIC}/regulator/ldo2"
BUS = "/i2c0@11015000"
TOUCH = f"{BUS}/touchscreen@38"
BUS_PINS = "/pinctrl/denniz-i2c0-pins"
TOUCH_PINS = "/pinctrl/denniz-touch-pins"
XIAOMI = {f"{BUS}/{name}" for name in ("bq2597x-slave@66", "bq27z561@55", "xmusb350-charger@35")}
ADDED = {f"{PMIC}/regulator", VTP, TOUCH, BUS_PINS, f"{BUS_PINS}/pins",
         TOUCH_PINS, f"{TOUCH_PINS}/irq", f"{TOUCH_PINS}/reset"}
CHANGED = {(BUS, name) for name in ("status", "clock-div", "clock-frequency", "clocks", "pinctrl-names", "pinctrl-0")}

STUB = """/dts-v1/;
/ {
	#address-cells = <2>;
	#size-cells = <2>;
	compatible = "oneplus,denniz", "mediatek,MT6893";
	pio: pinctrl { phandle = <2>; gpio-controller; #gpio-cells = <2>; interrupt-controller; #interrupt-cells = <2>; };
	infracfg_ao: infracfg { phandle = <0x3c>; #clock-cells = <1>; };
	imp_iic_wrap_c: wrap { phandle = <0xb5>; #clock-cells = <1>; };
	i2c0: i2c0@11015000 {
		reg = <0 0x11015000 0 0x1000>; #address-cells = <1>; #size-cells = <0>;
		clocks = <&infracfg_ao 5 &infracfg_ao 73>; clock-frequency = <100000>;
	};
	i2c5: i2c5@11F00000 { reg = <0 0x11f00000 0 0x1000>; #address-cells = <1>; #size-cells = <0>; };
};
"""


def parse(blob: bytes) -> dict[str, dict[str, bytes]]:
    """Flattened device tree as {node path: {property: value}}."""
    pos, strings, size = struct.unpack_from(">2I", blob, 8) + struct.unpack_from(">I", blob, 32)
    names, path, nodes = blob[strings:strings + size], [], {}
    while True:
        token, = struct.unpack_from(">I", blob, pos)
        pos += 4
        if token == 1:
            end = blob.index(0, pos)
            path.append(blob[pos:end].decode())
            nodes["/".join(path) or "/"] = {}
            pos = (end + 4) & ~3
        elif token == 2:
            path.pop()
        elif token == 3:
            length, name = struct.unpack_from(">2I", blob, pos)
            pos += 8
            nodes["/".join(path) or "/"][names[name:names.index(0, name)].decode()] = blob[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == 9:
            return nodes
        elif token != 4:
            raise ValueError(f"bad device tree token {token}")


def load(path: str) -> dict[str, dict[str, bytes]]:
    """A .dtb, or the one Denniz board tree inside an uncompressed kernel Image."""
    data, trees, pos = Path(path).read_bytes(), [], -1
    while (pos := data.find(b"\xd0\x0d\xfe\xed", pos + 1)) >= 0:
        size, = struct.unpack_from(">I", data, pos + 4)
        if b"oneplus,denniz\0" in data[pos:pos + size]:
            trees.append(parse(data[pos:pos + size]))
    if len(trees) != 1:
        raise ValueError(f"{path}: expected one Denniz tree, found {len(trees)}")
    return trees[0]


def cells(value: bytes) -> tuple[int, ...]:
    return struct.unpack(f">{len(value) // 4}I", value) if len(value) % 4 == 0 else ()


def block(label: str) -> str:
    """The first '&label { ... };' block that denniz.patch adds."""
    text = re.search(rf"^\+&{label} \{{\n.*?^\+\}};$", (PACKAGE / "denniz.patch").read_text(),
                     re.MULTILINE | re.DOTALL)
    return re.sub(r"^\+", "", text[0], flags=re.MULTILINE) + "\n"


class TouchChecks:
    """Checks for any pair of trees; subclasses set `base` and `new`."""

    def test_only_intended_differences(self):
        self.assertEqual(self.new.keys() - self.base.keys(), ADDED)
        self.assertEqual(self.base.keys() - self.new.keys(), XIAOMI)
        changed = {(path, name) for path in self.base.keys() & self.new.keys()
                   for name in self.base[path].keys() | self.new[path].keys()
                   if self.base[path].get(name) != self.new[path].get(name)}
        self.assertEqual(changed, CHANGED)

    def test_supply_is_exactly_3v0_and_off_until_used(self):
        self.assertEqual(self.new[VTP], {
            "phandle": struct.pack(">I", 0x7001),
            "regulator-name": b"VTP\0",
            "regulator-min-microvolt": struct.pack(">I", 3000000),
            "regulator-max-microvolt": struct.pack(">I", 3000000),
        })

    def test_no_other_mt6360_supply_is_described(self):
        self.assertEqual([path for path in self.new if path.startswith(f"{PMIC}/regulator/")], [VTP])
        self.assertEqual(self.new[f"{PMIC}/regulator"], {})

    def test_touchscreen_node(self):
        node, (pio,) = self.new[TOUCH], cells(self.new["/pinctrl"]["phandle"])
        self.assertEqual(node["compatible"], b"focaltech,ft3518\0")
        self.assertEqual({name: cells(node[name]) for name in node if name not in ("compatible", "pinctrl-names")}, {
            "reg": (0x38,), "interrupt-parent": (pio,), "interrupts": (21, 2), "reset-gpios": (pio, 20, 1),
            "vcc-supply": (0x7001,), "pinctrl-0": (0x7003,),
            "touchscreen-size-x": (1080,), "touchscreen-size-y": (2400,),
        })

    def test_pins(self):
        self.assertEqual(cells(self.new[f"{TOUCH_PINS}/irq"]["pinmux"]), (21 << 8,))
        self.assertEqual(self.new[f"{TOUCH_PINS}/irq"].keys(), {"pinmux", "input-enable", "bias-pull-up"})
        self.assertEqual(cells(self.new[f"{TOUCH_PINS}/reset"]["pinmux"]), (20 << 8,))
        self.assertEqual(self.new[f"{TOUCH_PINS}/reset"].keys(), {"pinmux", "output-low"})
        self.assertEqual({name: cells(value) for name, value in self.new[f"{BUS_PINS}/pins"].items()},
                         {"pinmux": (204 << 8 | 1, 205 << 8 | 1)})

    def test_bus(self):
        self.assertEqual([path for path in self.new if path.startswith(f"{BUS}/")], [TOUCH])
        bus = self.new[BUS]
        self.assertEqual(bus["status"], b"okay\0")
        self.assertEqual(cells(bus["clock-frequency"]), (400000,))
        self.assertEqual(cells(bus["clock-div"]), (1,))  # docs/TOUCHSCREEN.md section 10
        wrap, gate, infra, dma = cells(bus["clocks"])
        self.assertEqual((gate, dma), (0, 73))
        self.assertEqual(infra, cells(self.base[BUS]["clocks"])[2])
        self.assertNotEqual(wrap, infra)

    def test_new_phandles_match_nothing_old(self):
        for number, users in ((0x7001, {(TOUCH, "vcc-supply")}), (0x7002, {(BUS, "pinctrl-0")}),
                              (0x7003, {(TOUCH, "pinctrl-0")})):
            found = {(path, name) for path, node in self.new.items() for name, value in node.items()
                     if name != "phandle" and number in cells(value)}
            self.assertEqual(found, users)
            self.assertFalse([path for path, node in self.base.items() for value in node.values()
                              if number in cells(value)])


class PatchTests(unittest.TestCase):
    def test_patch_only_appends_to_the_board_file(self):
        text = PATCH.read_text()
        self.assertEqual(re.findall(r"^(?:---|\+\+\+) (.*)$", text, re.MULTILINE), [f"a/{DTS}", f"b/{DTS}"])
        self.assertEqual(len(re.findall(r"^@@ ", text, re.MULTILINE)), 1)
        self.assertFalse(re.search(r"^-(?!--)", text, re.MULTILINE))


@unittest.skipUnless(shutil.which("dtc"), "no dtc: the patch was NOT compiled")
class SmallTreeTests(TouchChecks, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        added = "".join(line[1:] for line in PATCH.read_text().splitlines(keepends=True)
                        if re.match(r"\+(?!\+\+)", line))
        old = STUB + block("i2c0") + block("i2c5") + '&i2c0 { status = "disabled"; };\n'
        with tempfile.TemporaryDirectory() as tmp:
            for name, source in (("base", old), ("new", old + added)):
                output = Path(tmp) / name
                subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb", "-o", output, "-"],
                               input=source, text=True, check=True)
                setattr(cls, name, load(str(output)))


BASE, NEW = os.environ.get("DENNIZ_TOUCH_BASE"), os.environ.get("DENNIZ_TOUCH_NEW")


@unittest.skipUnless(BASE and NEW, "set DENNIZ_TOUCH_BASE and DENNIZ_TOUCH_NEW: whole tree NOT compared with r3")
class WholeTreeTests(TouchChecks, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.new = load(BASE), load(NEW)

    def test_old_ldo_nodes_untouched_and_no_gpio_hog(self):
        self.assertEqual(self.new["/mt6360_ldo_dts/ldo3"], self.base["/mt6360_ldo_dts/ldo3"])
        self.assertEqual(self.new["/mt6360_ldo_dts/ldo1"], self.base["/mt6360_ldo_dts/ldo1"])
        self.assertFalse([path for path in self.new if "gpio-hog" in self.new[path]])


if __name__ == "__main__":
    unittest.main()
