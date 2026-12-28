"""Offline checks for the limiting-only MP2650-family charge control."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
PACKAGE = REPO / "device/testing/linux-oneplus-denniz"
PATCH = PACKAGE / "denniz-charge-limit.patch"
DRIVER = "drivers/power/supply/mp2650_charger.c"

HARNESS = """
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
typedef uint8_t u8;
#define BIT(n) (1U << (n))
%s
%s
int main(void)
{
	static const struct { u8 before; bool enable; u8 want; } cases[] = {
		/* the state read on R9: 0x08 = 0x16, charging enabled */
		{0x16, false, 0x06}, {0x16, true, 0x16},
		/* restore from inhibited, and idempotent inhibit */
		{0x06, true, 0x16}, {0x06, false, 0x06},
		/* other control bits are preserved */
		{0x36, false, 0x26}, {0x36, true, 0x36},
		/* write-1-to-clear reset/watchdog bits are never written as 1 */
		{0xD6, false, 0x06}, {0xD6, true, 0x16},
		/* enabling sets only CHG_EN */
		{0x00, true, 0x10}, {0x00, false, 0x00},
	};
	int bad = 0;

	for (unsigned int i = 0; i < sizeof(cases) / sizeof(cases[0]); i++) {
		u8 got = mp2650_ctrl_value(cases[i].before, cases[i].enable);

		if (got != cases[i].want)
			bad += printf("case %%u: 0x%%02x, %%d -> 0x%%02x, want 0x%%02x\\n",
				      i, cases[i].before, cases[i].enable, got, cases[i].want);
	}
	return bad != 0;
}
"""


def added_file(path: str) -> str:
    text = PATCH.read_text()
    match = re.search(
        rf"(?ms)^diff --git a/{re.escape(path)} .*?(?=^diff --git |\Z)", text
    )
    if not match:
        raise AssertionError(f"missing patch section for {path}")
    lines = match.group().splitlines()
    return "\n".join(
        line[1:] for line in lines if line.startswith("+") and not line.startswith("+++")
    ) + "\n"


def function(text: str, name: str) -> str:
    match = re.search(rf"(?ms)^static [^\n]*\b{name}\(.*?^\}}\n", text)
    if not match:
        raise AssertionError(f"missing function {name}")
    return match.group(0)


class ChargeLimitPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.patch = PATCH.read_text()
        cls.driver = added_file(DRIVER)

    def test_new_driver_is_built_in_and_packaged(self):
        self.assertIn("+CONFIG_CHARGER_MP2650=y\n", self.patch)
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn("\tdenniz-charge-limit.patch\n", recipe)
        digest = hashlib.sha512(PATCH.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  denniz-charge-limit.patch\n", recipe)

    def test_dt_node_is_the_probed_charger_on_i2c11(self):
        self.assertIn('compatible = "mps,mp2650";', self.patch)
        self.assertIn("charger@5c {", self.patch)
        self.assertIn("reg = <0x5c>;", self.patch)
        self.assertIn("#address-cells = <1>;", self.patch)
        self.assertIn("#size-cells = <0>;", self.patch)
        # No init or limit values in the node: probe leaves the chip as found.
        added = "".join(
            line[1:] for line in self.patch.splitlines(True)
            if line.startswith("+") and not line.startswith("+++")
        )
        node = re.search(r"charger@5c \{(?P<body>.*?)\n\t\};", added, re.S)
        self.assertIsNotNone(node)
        self.assertEqual(
            set(re.findall(r"^\s*([a-z-]+) =", node.group("body"), re.M)),
            {"compatible", "reg"},
        )

    def test_only_one_register_and_one_write_call(self):
        self.assertIn("#define MP2650_REG_CHG_CTRL\t0x08", self.driver)
        self.assertEqual(self.driver.count("i2c_smbus_write_byte_data"), 1)
        self.assertIn("i2c_smbus_write_byte_data(chg->client, MP2650_REG_CHG_CTRL", self.driver)
        for forbidden in ("regmap", "i2c_smbus_write_word_data", "i2c_smbus_write_i2c_block_data"):
            self.assertNotIn(forbidden, self.driver)

    def test_probe_only_reads(self):
        probe = function(self.driver, "mp2650_probe")
        self.assertIn("mp2650_read_ctrl", probe)
        self.assertNotIn("mp2650_set_chg_en", probe)
        self.assertNotIn("i2c_smbus_write", probe)

    def test_charge_behaviour_is_the_only_control(self):
        self.assertIn("POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR", self.driver)
        self.assertNotIn("CONSTANT_CHARGE", self.driver)
        self.assertIn("BIT(POWER_SUPPLY_CHARGE_BEHAVIOUR_AUTO)", self.driver)
        self.assertIn("BIT(POWER_SUPPLY_CHARGE_BEHAVIOUR_INHIBIT_CHARGE)", self.driver)
        for forbidden in ("FORCE_DISCHARGE", "INHIBIT_CHARGE_AWAKE"):
            self.assertNotIn(forbidden, self.driver)

    def test_rmw_write_has_read_back_and_error_reporting(self):
        body = function(self.driver, "mp2650_set_chg_en")
        self.assertEqual(body.count("mp2650_read_ctrl"), 2)
        self.assertIn("after != target", body)
        self.assertIn("-EIO", body)
        self.assertIn("dev_err", body)
        self.assertIn("mutex_lock", function(self.driver, "mp2650_set_property"))

    def test_set_property_rejects_other_behaviours(self):
        body = function(self.driver, "mp2650_set_property")
        self.assertIn("POWER_SUPPLY_CHARGE_BEHAVIOUR_AUTO", body)
        self.assertIn("POWER_SUPPLY_CHARGE_BEHAVIOUR_INHIBIT_CHARGE", body)
        self.assertIn("return -EINVAL;", body)

    def test_ctrl_value(self):
        defines = "".join(re.findall(r"^#define MP2650_.*\n", self.driver, re.M))
        func = function(self.driver, "mp2650_ctrl_value")
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "charge.c"
            source.write_text(HARNESS % (defines, func))
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-o", f"{tmp}/charge", source],
                           check=True)
            result = subprocess.run([f"{tmp}/charge"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
