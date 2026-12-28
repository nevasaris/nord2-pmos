"""Offline checks for the MT6893 CPU idle-injection cooling setup."""

from __future__ import annotations

import re
from pathlib import Path
import unittest

REPO = Path(__file__).resolve().parents[1]
PATCH = REPO / "device/testing/linux-oneplus-denniz/denniz.patch"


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


class ThermalIdleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dtsi = added_file("arch/arm64/boot/dts/mediatek/mt6893-lvts.dtsi")
        cls.config = added_file("arch/arm64/configs/denniz_defconfig")

    def test_kernel_features_are_built_in(self):
        self.assertIn("CONFIG_IDLE_INJECT=y\n", self.config)
        self.assertIn("CONFIG_CPU_IDLE_THERMAL=y\n", self.config)

    def test_every_cpu_has_one_idle_cooling_device(self):
        for cpu in range(8):
            label = f"cpu{cpu}_thermal_idle: thermal-idle"
            self.assertEqual(self.dtsi.count(label), 1, label)
        self.assertEqual(self.dtsi.count("duration-us = <10000>;"), 8)
        self.assertEqual(self.dtsi.count("exit-latency-us = <500>;"), 8)

    def test_each_cpu_zone_uses_its_own_idle_device(self):
        zones = [(f"cpu-l{cpu}", cpu) for cpu in range(4)] + [
            (f"cpu-b{cpu - 4}", cpu) for cpu in range(4, 8)
        ]
        for zone, cpu in zones:
            match = re.search(
                rf"{zone}-thermal \{{(?P<body>.*?)\n\t\t\}};", self.dtsi, re.DOTALL
            )
            self.assertIsNotNone(match, zone)
            body = match.group("body")
            self.assertIn(f"<&cpu{cpu}_thermal_idle 0 75>", body)
            self.assertIn(f"<&cpu{cpu}_thermal_idle 75 100>", body)

    def test_existing_trip_temperatures_and_reset_remain(self):
        self.assertEqual(self.dtsi.count("temperature = <75000>;"), 8)
        self.assertEqual(self.dtsi.count("temperature = <95000>;"), 8)
        self.assertEqual(self.dtsi.count("temperature = <115000>;"), 17)
        self.assertEqual(
            self.dtsi.count("mediatek,hw-reset-temp-millicelsius = <117000>;"), 2
        )

    def test_no_unproven_gpu_cooling_map(self):
        for zone in ("gpu0-thermal", "gpu1-thermal"):
            match = re.search(
                rf"{zone} \{{(?P<body>.*?)\n\t\t\}};", self.dtsi, re.DOTALL
            )
            self.assertIsNotNone(match, zone)
            self.assertNotIn("cooling-maps", match.group("body"))


if __name__ == "__main__":
    unittest.main()
