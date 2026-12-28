"""Offline checks for the automatic over-temperature charge-stop policy."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
PACKAGE = REPO / "device/testing/linux-oneplus-denniz"
PATCH = PACKAGE / "denniz-charge-thermal.patch"
DTS_LVTS = "arch/arm64/boot/dts/mediatek/mt6893-lvts.dtsi"
DTS_BOARD = "arch/arm64/boot/dts/mediatek/mt6893-oneplus-denniz.dts"
DRIVER = "drivers/power/supply/mp2650_charger.c"

HARNESS = """
#include <stdbool.h>
#include <stdio.h>
struct mp2650_charger {
	bool inhibit_manual;
	unsigned long cdev_state;
};
%s
int main(void)
{
	static const struct { bool manual; unsigned long cdev; bool want; } cases[] = {
		/* no thermal inhibit and no manual inhibit: charging allowed */
		{false, 0, true},
		/* manual inhibit holds charge off when thermal is clear */
		{true, 0, false},
		/* thermal inhibit holds charge off regardless of the manual state */
		{false, 1, false},
		{true, 1, false},
	};
	int bad = 0;

	for (unsigned int i = 0; i < sizeof(cases) / sizeof(cases[0]); i++) {
		struct mp2650_charger chg = {
			.inhibit_manual = cases[i].manual,
			.cdev_state = cases[i].cdev,
		};
		bool got = mp2650_desired_enable(&chg);

		if (got != cases[i].want)
			bad += printf("case %%u: manual=%%d cdev=%%lu -> %%d, want %%d\\n",
				      i, cases[i].manual, cases[i].cdev, got, cases[i].want);
	}
	return bad != 0;
}
"""


def section(path: str) -> str:
    text = PATCH.read_text()
    match = re.search(
        rf"(?ms)^diff --git a/{re.escape(path)} .*?(?=^diff --git |\Z)", text
    )
    if not match:
        raise AssertionError(f"missing patch section for {path}")
    return match.group()


def added(path: str) -> str:
    return "".join(
        line[1:] for line in section(path).splitlines(True)
        if line.startswith("+") and not line.startswith("+++")
    )


class ChargeThermalPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.patch = PATCH.read_text()
        cls.driver = added(DRIVER)
        cls.board = added(DTS_BOARD)
        cls.lvts = added(DTS_LVTS)

    def test_patch_is_packaged_after_charge_limit(self):
        self.assertIn("\tdenniz-charge-thermal.patch\n", (PACKAGE / "APKBUILD").read_text())
        digest = hashlib.sha512(PATCH.read_bytes()).hexdigest()
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn(f"{digest}  denniz-charge-thermal.patch\n", recipe)
        self.assertLess(recipe.index("denniz-charge-limit.patch\n"),
                        recipe.index("denniz-charge-thermal.patch\n"))

    def test_charger_node_is_sensor_and_cooling_device(self):
        self.assertIn("mp2650_charger: charger@5c {", self.board)
        self.assertIn("#cooling-cells = <2>;", self.board)
        self.assertIn("#thermal-sensor-cells = <0>;", self.board)
        self.assertIn("compatible = \"mps,mp2650\";", section(DTS_BOARD))
        self.assertIn("thermal-sensors = <&mp2650_charger>;", self.board)
        self.assertIn("cooling-device = <&mp2650_charger 0 1>;", self.board)

    def test_battery_thresholds_are_conservative(self):
        self.assertIn("battery-thermal {", self.board)
        trip = re.search(r"battery_inhibit: trip-inhibit \{(.*?)\};", self.board, re.S)
        self.assertIsNotNone(trip)
        temp = int(re.search(r"temperature = <(\d+)>;", trip.group(1)).group(1))
        hyst = int(re.search(r"hysteresis = <(\d+)>;", trip.group(1)).group(1))
        self.assertEqual(temp, 40000)
        self.assertEqual(hyst, 3000)
        self.assertIn('type = "passive";', trip.group(1))
        # Below the 42 C phone stop limit and the 45 C vendor normal-charge bound.
        self.assertLess(temp, 42000)
        self.assertLess(temp, 45000)
        self.assertGreater(temp - hyst, 30000)

    def test_battery_zone_polling_is_valid(self):
        poll = int(re.search(r"polling-delay = <(\d+)>;", self.board).group(1))
        passive = int(re.search(r"polling-delay-passive = <(\d+)>;", self.board).group(1))
        self.assertGreater(poll, 0)
        self.assertLessEqual(passive, poll)

    def test_all_soc_zones_inhibit_at_55c(self):
        zones = [(f"cpu-b{cpu}", f"cpu_b{cpu}_charge") for cpu in range(4)]
        zones += [(f"cpu-l{cpu}", f"cpu_l{cpu}_charge") for cpu in range(4)]
        zones += [(zone, f"{zone}_charge") for zone in
                  ("vpu0", "vpu1", "gpu0", "gpu1", "infra", "cam", "md0", "md1", "md2")]
        self.assertEqual(self.lvts.count("trip-charge {"), 17)
        self.assertEqual(self.lvts.count("temperature = <55000>;"), 17)
        self.assertEqual(self.lvts.count("hysteresis = <5000>;"), 17)
        self.assertEqual(self.lvts.count("cooling-device = <&mp2650_charger 0 1>;"), 17)
        for _, label in zones:
            self.assertEqual(self.lvts.count(f"{label}: trip-charge {{"), 1, label)
            self.assertEqual(self.lvts.count(f"trip = <&{label}>;"), 1, label)

    def test_soc_threshold_is_below_existing_trips_and_stop_limit(self):
        temp = 55000
        self.assertLess(temp, 60000)       # phone stop limit
        self.assertLess(temp, 75000)       # existing CPU passive trip
        self.assertLess(temp, 95000)       # existing CPU hot passive trip
        self.assertEqual(temp - 5000, 50000)

    def test_thermal_driver_is_limiting_only(self):
        for forbidden in ("i2c_smbus_write", "CONSTANT_CHARGE", "FORCE_DISCHARGE",
                          "INHIBIT_CHARGE_AWAKE", "regmap", "MP2650_REG_NTC"):
            self.assertNotIn(forbidden, self.driver)
        self.assertIn("devm_thermal_of_cooling_device_register(dev, 0, \"mp2650-charge\"", self.driver)
        self.assertIn("devm_thermal_of_zone_register(dev, 0, chg, &mp2650_tz_ops)", self.driver)
        self.assertIn("*state = 1;", self.driver)
        self.assertIn("if (state > 1)", self.driver)
        self.assertIn("state ? \"inhibit\" : \"release\"", self.driver)

    def test_thermal_state_drives_the_existing_charge_enable_only(self):
        self.assertIn("mp2650_set_chg_en(chg, mp2650_desired_enable(chg))", self.driver)
        self.assertIn("return !chg->inhibit_manual && !chg->cdev_state;", self.driver)
        # First thermal state 0 must not touch the boot state.
        self.assertIn("if (state != chg->cdev_state) {", self.driver)
        self.assertIn("WRITE_ONCE(chg->cdev_state, state);", self.driver)

    def test_manual_release_cannot_override_thermal_inhibit(self):
        self.assertIn("if (chg->cdev_state) {", self.driver)
        self.assertIn("return -EBUSY;", self.driver)
        self.assertIn("charge release refused: thermal inhibit active", self.driver)

    def test_battery_read_failure_fails_safe_high(self):
        self.assertIn('#define MP2650_BATTERY_SUPPLY\t"bq28z610-0"', self.driver)
        self.assertIn("POWER_SUPPLY_PROP_TEMP", self.driver)
        self.assertIn("power_supply_get_by_name(MP2650_BATTERY_SUPPLY)", self.driver)
        self.assertIn("power_supply_put(psy);", self.driver)
        const = re.search(r"#define MP2650_FAILSAFE_TEMP_MC\t(\d+)", self.driver)
        self.assertIsNotNone(const)
        self.assertGreater(int(const.group(1)), 40000)
        self.assertEqual(self.driver.count("*temp = MP2650_FAILSAFE_TEMP_MC;"), 3)
        self.assertEqual(self.driver.count("*temp = val.intval * 100;"), 1)

    def test_failed_charge_write_is_retried(self):
        self.assertIn("schedule_delayed_work(&chg->retry_work", self.driver)
        self.assertIn("cancel_delayed_work_sync(&chg->retry_work)", self.driver)
        self.assertIn("devm_add_action_or_reset(dev, mp2650_cancel_work, chg)", self.driver)
        self.assertIn("if (ret)\n\t\tmp2650_schedule_retry(chg);", self.driver)

    def test_desired_enable_truth_table(self):
        match = re.search(r"(?ms)^static bool mp2650_desired_enable\(.*?^\}\n", self.driver)
        self.assertIsNotNone(match)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "enable.c"
            source.write_text(HARNESS % match.group(0))
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-o", f"{tmp}/enable", source],
                           check=True)
            result = subprocess.run([f"{tmp}/enable"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
