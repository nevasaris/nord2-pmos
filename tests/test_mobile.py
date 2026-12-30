"""Offline tests of the R6 mobile image: usable panel area, safety tools and packaging (docs/R6-MOBILE.md)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

from nordbuild import apkbuild, config, remote_ops  # noqa: E402

TESTING = REPO / "device/testing"
MOBILE = TESTING / "oneplus-denniz-mobile"
AREA = TESTING / "linux-oneplus-denniz/denniz-usable-area.patch"
FIFO = TESTING / "linux-oneplus-denniz/denniz-display-fifo.patch"
SOC_ZONES = [f"{name}-thermal" for name in (
    "cpu-b0", "cpu-b1", "cpu-b2", "cpu-b3", "cpu-l0", "cpu-l1", "cpu-l2", "cpu-l3",
    "vpu0", "vpu1", "gpu0", "gpu1", "infra", "cam", "md0", "md1", "md2")]


def added(patch: Path) -> str:
    return "".join(line[1:] for line in patch.read_text().splitlines(True)
                   if line.startswith("+") and not line.startswith("+++"))


TOUCH_HARNESS = """
#include <stdbool.h>
#include <stdio.h>
#define BIT(n) (1UL << (n))
enum { TOUCH_EVENT_DOWN, TOUCH_EVENT_UP, TOUCH_EVENT_ON };
struct edt_ft5x06_ts_data { unsigned int usable_height; unsigned long ignored; };
%s
int main(void)
{
	static const struct { int id, type, y, want; } steps[] = {
		/* a finger inside, down to the last usable row, then beyond it and back: over until lifted */
		{0, TOUCH_EVENT_DOWN, 10, 1}, {0, TOUCH_EVENT_ON, 1679, 1}, {0, TOUCH_EVENT_ON, 1680, 0},
		{0, TOUCH_EVENT_ON, 1000, 0}, {0, TOUCH_EVENT_UP, 1000, 0}, {0, TOUCH_EVENT_DOWN, 1000, 1},
		/* a finger that lands in the damaged part never counts, even when it moves up */
		{1, TOUCH_EVENT_DOWN, 2399, 0}, {1, TOUCH_EVENT_ON, 100, 0},
		/* contacts are independent */
		{0, TOUCH_EVENT_ON, 900, 1}, {1, TOUCH_EVENT_UP, 100, 0}, {1, TOUCH_EVENT_DOWN, 100, 1},
		/* a lost lift does not block the slot: the next landing starts afresh */
		{2, TOUCH_EVENT_ON, 2000, 0}, {2, TOUCH_EVENT_DOWN, 50, 1},
	};
	struct edt_ft5x06_ts_data limited = { .usable_height = 1680 }, whole = { 0 };
	int bad = 0;

	for (unsigned int i = 0; i < sizeof(steps) / sizeof(steps[0]); i++) {
		int got = edt_ft5x06_contact_active(&limited, steps[i].id, steps[i].type, steps[i].y);

		if (got != steps[i].want)
			bad += printf("step %%u: got %%d\\n", i, got);
	}
	if (!edt_ft5x06_contact_active(&whole, 0, TOUCH_EVENT_DOWN, 2399))
		bad += printf("without a limit the whole panel must work\\n");
	return bad != 0;
}
"""


FIFO_HARNESS = """
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint16_t u16;
#define __init
#define __iomem
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define readl(p) (*(volatile uint32_t *)(p))
#define writel(v, p) (*(volatile uint32_t *)(p) = (v))
%s
static uint32_t left[64], right[64];
#define L(o) left[(o) / 4]
#define R(o) right[(o) / 4]
static void phone(void)	/* as read from the phone on 2026-12-28 */
{
	memset(left, 0, sizeof(left)); memset(right, 0, sizeof(right));
	L(0x04) = 0x26; L(0x10) = 0x101; L(0x14) = 0x21c; L(0x18) = 0x960;
	R(0x04) = 0x76; R(0x10) = 0x101; R(0x14) = 0x21c; R(0x18) = 0x960;
	L(0x30) = 0x41d001be; L(0x34) = 0x41be01a3; L(0x3c) = 0x702; L(0x40) = 0x88c001be; L(0x44) = 0x3fff;
	R(0x30) = 0x80600040; R(0x34) = 0x80400020; R(0x3c) = 0x80020; R(0x40) = 0x80c00020; R(0xc8) = 0x4200140;
}
static int refused(void)
{
	uint32_t before[64];

	memcpy(before, right, sizeof(right));
	return !lkfb_copy_fifo_levels(left, right) && !memcmp(before, right, sizeof(right));
}
int main(void)
{
	uint32_t before[64];
	int bad = 0;

	phone();
	memcpy(before, left, sizeof(left));
	if (!lkfb_copy_fifo_levels(left, right) || R(0x40) != 0x88c001be || R(0x30) != 0x41d001be ||
	    R(0x34) != 0x41be01a3 || R(0x3c) != 0x702 || R(0x04))
		bad += printf("levels not copied\\n");
	if (R(0x44) || R(0xc8) != 0x4200140 || R(0x10) != 0x101 || memcmp(before, left, sizeof(left)))
		bad += printf("wrote more than the levels\\n");
	if (!refused())
		bad += printf("must leave equal halves alone\\n");
	phone(); L(0x10) = R(0x10) = 0x100;
	if (!refused())
		bad += printf("must leave stopped halves alone\\n");
	phone(); R(0x14) = 0x438;
	if (!refused())
		bad += printf("must leave unequal halves alone\\n");
	return bad != 0;
}
"""


class DisplayFifoTests(unittest.TestCase):
    def test_right_half_gets_the_levels_of_the_left_half(self):
        text = added(FIFO)
        defines = "".join(re.findall(r"#define RDMA_.*\n", text))
        table = re.search(r"static const u16 lkfb_fifo_regs.*?\n};\n", text, re.S).group(0)
        copy = re.search(r"static bool __init lkfb_copy_fifo_levels\(.*?\n}\n", text, re.S).group(0)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "fifo.c"
            source.write_text(FIFO_HARNESS % (defines + table + copy))
            subprocess.run(["cc", "-Wall", "-Wextra", "-Wno-pointer-arith", "-Werror", "-o", f"{tmp}/fifo", source],
                           check=True)
            result = subprocess.run([f"{tmp}/fifo"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)


class UsableAreaTests(unittest.TestCase):
    def test_contacts_below_the_usable_rows(self):
        match = re.search(r"static bool edt_ft5x06_contact_active\(.*?\n}\n", added(AREA), re.S)
        self.assertIsNotNone(match)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "touch.c"
            source.write_text(TOUCH_HARNESS % match.group(0))
            subprocess.run(["cc", "-Wall", "-Wextra", "-Wno-sign-compare", "-Werror", "-o", f"{tmp}/touch", source],
                           check=True)
            result = subprocess.run([f"{tmp}/touch"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_picture_and_touch_use_the_same_rows(self):
        text = added(AREA)
        self.assertEqual(re.findall(r"denniz,usable-height = <(\d+)>", text), ["1680", "1680"])
        self.assertIn("USABLE_HEIGHT=1680\n", (MOBILE / "mobile.conf").read_text())
        self.assertEqual(1680 * 10, 2400 * 7)


class RecipeTests(unittest.TestCase):
    def test_kernel_patch_order(self):
        recipe = apkbuild.parse(TESTING / "linux-oneplus-denniz/APKBUILD")
        patches = [s.name for s in recipe.sources if s.name.endswith(".patch")]
        self.assertEqual(patches, ["denniz.patch", "denniz-volume-keys.patch", "denniz-lvts-confirm.patch",
                                   "denniz-touch.patch", "denniz-usable-area.patch", "denniz-ft3518-packets.patch",
                                   "denniz-ft3518-identify.patch", "denniz-display-fifo.patch",
                                   "denniz-display-connector.patch", "denniz-charge-limit.patch",
                                   "denniz-charge-thermal.patch", "denniz-audio-dt.patch",
                                   "denniz-audio-card.patch", "denniz-audio-pcm.patch",
                                   "denniz-audio-mic.patch", "denniz-audio-amp.patch",
                                   "denniz-audio-speaker.patch", "denniz-audio-i2s3-clk.patch",
                                   "denniz-audio-micbias.patch", "denniz-i2c8-ap.patch"])

    def test_touch_driver_is_blocked_by_default(self):
        text = (TESTING / "device-oneplus-denniz/modprobe.conf").read_text()
        self.assertIn("\nblacklist edt_ft5x06\n", text)
        self.assertIn("\ninstall edt_ft5x06 /bin/false\n", text)
        self.assertIn("options lvts_thermal hw_reset_mode=3\n", text)

    def test_mesa_is_pinned_to_the_patched_build(self):
        mesa = (TESTING / "mesa/APKBUILD").read_text()
        version = re.search(r"^pkgver=(.*)$", mesa, re.M).group(1) + "-r" + re.search(r"^pkgrel=(.*)$", mesa, re.M).group(1)
        mobile = (MOBILE / "APKBUILD").read_text()
        self.assertIn(f"_mesa={version}\n", mobile)
        for package in ("mesa", "mesa-dri-gallium", "mesa-egl", "mesa-gbm", "mesa-gl", "mesa-gles"):
            self.assertIn(f"\t{package}=$_mesa\n", mobile)
        self.assertTrue(version.startswith("9999"))
        self.assertIn('PAN_PROD_ID(9, 0, 0), 0, "G77"', (TESTING / "mesa/denniz-g77.patch").read_text())

    def test_variant_needs_its_own_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "pipeline.conf").write_text("variant = mobile\n")
            with self.assertRaises(config.ConfigError):
                config.load(Path(tmp))


class RootlessTests(unittest.TestCase):
    def context(self, tmp: str, **settings) -> remote_ops.Context:
        values = {"manual_root": f"{tmp}/manual", "pmbootstrap_script": f"{tmp}/manual/pmbootstrap.py", "jobs": 0}
        Path(tmp, "remote.json").write_text(json.dumps(values | settings))
        return remote_ops.Context(Path(tmp))

    def test_container_is_used_only_when_asked(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertNotIn("--as-root", self.context(tmp).pmb_cmd("zap"))
            command = self.context(tmp, rootless=True).pmb_cmd("zap")
            self.assertTrue(command[0].endswith("/tools/rootless/run.sh"))
            self.assertIn("--as-root", command)


class ToolTests(unittest.TestCase):
    """The shell tools against a fake /sys."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.sys = self.tmp / "sys"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.calls = self.tmp / "calls"
        for tool in ("systemctl", "modprobe"):
            self.command(tool, f'echo "{tool} $*" >> {self.calls}')
        self.command("id", "echo 0")
        for i, name in enumerate(SOC_ZONES):
            self.zone(i, name, 31000)
        self.zone(17, "bq28z610-0", 26000)
        self.zone(18, "battery-thermal", 26000)
        self.lvts([3, 4])
        hz = self.sys / "module/denniz_lkfb/parameters/hz"
        hz.parent.mkdir(parents=True)
        hz.write_text("2\n")
        self.hz = hz

    def command(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def zone(self, index: int, name: str, value: object) -> None:
        directory = self.sys / f"class/thermal/thermal_zone{index}"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "type").write_text(name + "\n")
        (directory / "temp").write_text(f"{value}\n")

    def lvts(self, counts: list[int], flags: str = "armed=1 checking=0 degraded=0 polled=0") -> None:
        for number, count in enumerate(counts):
            directory = self.sys / f"devices/platform/lvts{number}"
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "hwp_status").write_text(
                "".join(f"ctrl{i} {flags} false_alarms=0 setup_failed=0 rc_ref=2750\n" for i in range(count)))

    def run_tool(self, name: str, *args: str, **env: str) -> subprocess.CompletedProcess:
        environment = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}", DENNIZ_SYS=str(self.sys),
                           DENNIZ_STATE=str(self.tmp / "state"), DENNIZ_CONF=str(self.tmp / "mobile.conf"),
                           DENNIZ_LIB=str(MOBILE / "denniz-lib.sh"), **env)
        (self.tmp / "mobile.conf").exists() or shutil.copy(MOBILE / "mobile.conf", self.tmp / "mobile.conf")
        return subprocess.run(["sh", str(MOBILE / name), *args], capture_output=True, text=True,
                              env=environment, timeout=30)

    def called(self) -> str:
        return self.calls.read_text() if self.calls.exists() else ""

    def test_scripts_parse(self):
        for path in MOBILE.glob("denniz-*"):
            if path.suffix in ("", ".sh"):
                subprocess.run(["sh", "-n", path], check=True)

    def test_session_names_the_output_and_the_panel(self):
        run = self.tmp / "run"
        driver = self.sys / "bus/platform/drivers/simple-framebuffer"
        driver.mkdir(parents=True)
        (self.sys / "class/drm/card0/device").mkdir(parents=True)
        (self.sys / "class/drm/card0/device/driver").symlink_to(driver)
        connector = self.sys / "class/drm/card0-DSI-1"
        connector.mkdir()
        script = self.tmp / "session"
        script.write_text((MOBILE / "denniz-ui-session").read_text().replace("exec /usr/bin/phoc", "env; : phoc"))
        def launch():
            return subprocess.run(["sh", script], capture_output=True, text=True, timeout=30, env=dict(
                os.environ, DENNIZ_SYS=str(self.sys), DENNIZ_LIB=str(MOBILE / "denniz-lib.sh"),
                DENNIZ_CONF=str(MOBILE / "mobile.conf"), XDG_RUNTIME_DIR=str(run),
                XDG_CONFIG_DIRS="/custom:/etc/xdg", XDG_CONFIG_HOME=str(self.tmp / "config")))

        personal = self.tmp / "config/autostart/libcanberra-login-sound.desktop"
        for name in ("DSI-1", "Unknown-1"):
            connector = connector.rename(connector.with_name(f"card0-{name}"))
            result = launch()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"[output:{name}]\nscale = 2\n", (run / "denniz/phoc.ini").read_text())
            self.assertFalse(personal.exists())
            self.assertIn(f"XDG_CONFIG_DIRS={run}/denniz/config:/custom:/etc/xdg", result.stdout)
            mask = run / "denniz/config/autostart/libcanberra-login-sound.desktop"
            self.assertIn("Hidden=true\n", mask.read_text())
        folder = re.search(r"^G_RESOURCE_OVERLAYS=/mobi/phosh/gmobile/devices/display-panels=(.*)$",
                           result.stdout, re.M).group(1)
        self.assertIn(f'"$pkgdir{folder}/oneplus,denniz.json"', (MOBILE / "APKBUILD").read_text())
        panel = json.loads((MOBILE / "oneplus-denniz-panel.json").read_text())
        self.assertEqual((panel["x-res"], panel["y-res"], panel["border-radius"]), (1080, 1680, 115))

        personal.parent.mkdir(parents=True)
        for hidden, expected in (("true", 0), ("false", 1)):
            original = f"[Desktop Entry]\nName=Personal\nHidden={hidden}\n"
            personal.write_text(original)
            result = launch()
            self.assertEqual(result.returncode, expected, result.stderr)
            self.assertEqual(personal.read_text(), original)
            if expected:
                self.assertIn("login sound is not masked", result.stderr)

    def test_guard_leaves_a_cool_phone_alone(self):
        result = self.run_tool("denniz-guard", DENNIZ_ONCE="1")
        self.assertEqual((result.returncode, self.called()), (0, ""), result.stderr)
        self.assertEqual(self.hz.read_text(), "30\n")

    def test_guard_lowers_the_panel_rate_while_blank(self):
        connector = self.sys / "class/drm/card0-Unknown-1"
        connector.mkdir(parents=True)
        (connector / "dpms").write_text("Off\n")
        self.hz.write_text("30\n")
        self.run_tool("denniz-guard", DENNIZ_ONCE="1")
        self.assertEqual(self.hz.read_text(), "2\n")

    def test_guard_stops_at_the_limits(self):
        for index, name, value in ((3, SOC_ZONES[3], 60000), (17, "bq28z610-0", 42000)):
            with self.subTest(name):
                self.calls.unlink(missing_ok=True)
                self.zone(index, name, value)
                result = self.run_tool("denniz-guard")
                self.assertEqual(result.returncode, 1)
                self.assertIn("systemctl stop --no-block denniz-ui.service", self.called())
                self.zone(index, name, 30000)

    def test_guard_stops_when_it_cannot_see(self):
        self.command("sleep", "exit 0")
        shutil.rmtree(self.sys / "class/thermal/thermal_zone17")
        result = self.run_tool("denniz-guard")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.count("battery temperature unreadable"), 5)
        self.assertIn("stop --no-block", self.called())

    def test_soc_zone_names_match_the_device_tree(self):
        text = added(TESTING / "linux-oneplus-denniz/denniz.patch")
        zones = re.findall(r"^\t\t([\w-]+) \{\n(?:\t\t\t.*\n|\n)*?\t\t\tthermal-sensors = <&lvts_(?:mcu|ap) ", text, re.M)
        self.assertEqual(sorted(zones), sorted(SOC_ZONES))
        result = self.run_tool("denniz-guard", DENNIZ_ONCE="1")
        self.assertIn("(cpu-b0-thermal, 17 zones), battery 26000 mC", result.stdout)

    def test_only_soc_zones_count_towards_the_minimum(self):
        self.command("sleep", "exit 0")
        # Hot, so that using one as a SoC temperature would show too.
        for index, name in enumerate(("pmic-thermal", "wifi-thermal", "gpu2-thermal", "cpu-b4-thermal", ""), 19):
            self.zone(index, name, 90000)
        thermal = self.sys / "class/thermal"
        (thermal / "thermal_zone15/temp").unlink()
        self.zone(16, SOC_ZONES[16], "")
        result = self.run_tool("denniz-guard", DENNIZ_ONCE="1")
        self.assertEqual((result.returncode, self.called()), (0, ""), result.stderr)
        self.assertEqual(result.stdout, "SoC 31000 mC (cpu-b0-thermal, 15 zones), battery 26000 mC\n")

        (thermal / "thermal_zone14/temp").unlink()
        result = self.run_tool("denniz-guard")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.count("only 14 SoC zones readable"), 5)
        self.assertIn("stop --no-block", self.called())

    def test_battery_zone_does_not_replace_the_gauge(self):
        (self.sys / "class/thermal/thermal_zone17/temp").unlink()
        result = self.run_tool("denniz-guard", DENNIZ_ONCE="1")
        self.assertIn("battery temperature unreadable", result.stdout)
        self.assertIn("17 zones), battery ? mC", result.stdout)

    def test_shell_start_is_gated(self):
        result = self.run_tool("denniz-ui", "start")
        self.assertIn("the GPU is untested", result.stderr)
        self.assertNotIn("systemctl start", self.called())
        (self.tmp / "state").mkdir()
        (self.tmp / "state/gpu-tested").touch()
        self.assertEqual(self.run_tool("denniz-ui", "start").returncode, 0)
        self.assertIn("systemctl start denniz-ui.service", self.called())

    def test_shell_start_needs_thermal_protection(self):
        for counts, flags, message in (
            ([3, 3], "armed=1 degraded=0 polled=0", "expected 7"),
            ([3, 4], "armed=0 degraded=0 polled=0", "not armed"),
            ([3, 4], "armed=1 degraded=1 polled=0", "unhealthy"),
            ([3, 4], "armed=1 degraded=0 polled=1", "unhealthy"),
        ):
            with self.subTest(message):
                self.lvts(counts, flags)
                result = self.run_tool("denniz-ui", "start")
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)

    def test_renderer_switch(self):
        self.assertEqual(self.run_tool("denniz-ui", "renderer", "software").returncode, 0)
        self.assertIn("\nRENDERER=software\n", (self.tmp / "mobile.conf").read_text())
        self.assertEqual(self.run_tool("denniz-ui", "renderer", "vulkan").returncode, 1)
        # Software rendering does not wait for the GPU test.
        self.assertEqual(self.run_tool("denniz-ui", "start").returncode, 0)

    def test_touch_check_stops_on_a_wrong_supply(self):
        self.command("dmesg", "exit 0")
        def regulator(number: int, name: str, state: str, value: int) -> None:
            directory = self.sys / f"class/regulator/regulator.{number}"
            directory.mkdir(parents=True, exist_ok=True)
            for key, text in (("name", name), ("state", state), ("microvolts", str(value))):
                (directory / key).write_text(text + "\n")
        regulator(1, "LDO1", "disabled", 1800000)
        regulator(2, "VTP", "disabled", 3000000)
        regulator(3, "LDO3", "enabled", 3000000)
        bus = self.sys / "devices/platform/11015000.i2c0/i2c-0"
        bus.mkdir(parents=True)
        (self.sys / "bus/i2c/devices").mkdir(parents=True)
        (self.sys / "bus/i2c/devices/i2c-0").symlink_to(bus)
        good = self.run_tool("denniz-touch", "check")
        self.assertEqual(good.returncode, 0, good.stderr)
        for change in ((2, "VTP", "disabled", 1800000), (2, "VTP", "enabled", 3000000), (3, "LDO3", "disabled", 3000000)):
            with self.subTest(change):
                regulator(*change)
                self.assertEqual(self.run_tool("denniz-touch", "probe").returncode, 1)
                regulator(2, "VTP", "disabled", 3000000)
                regulator(3, "LDO3", "enabled", 3000000)
        self.assertNotIn("modprobe", self.called())

    NOTE = bytes(range(16)) + b"build id of driver A"

    def touch_board(self) -> None:
        """A board on which inserting the driver succeeds, and does to the device what self.outcome says."""
        for number, name, state, value in ((1, "LDO1", "disabled", 1800000), (2, "VTP", "disabled", 3000000),
                                           (3, "LDO3", "enabled", 3000000)):
            directory = self.sys / f"class/regulator/regulator.{number}"
            directory.mkdir(parents=True)
            for key, text in (("name", name), ("state", state), ("microvolts", str(value))):
                (directory / key).write_text(text + "\n")
        bus = self.sys / "devices/platform/11015000.i2c0/i2c-0"
        self.chip = bus / "0-0038"
        self.chip.mkdir(parents=True)
        devices = self.sys / "bus/i2c/devices"
        devices.mkdir(parents=True)
        (devices / "i2c-0").symlink_to(bus)
        (devices / "0-0038").symlink_to(self.chip)
        (self.sys / "bus/i2c/drivers/edt_ft5x06").mkdir(parents=True)
        self.module = self.tmp / "edt-ft5x06.ko"
        self.module.write_bytes(b"ELF" + self.NOTE + b"rest")
        (self.tmp / "proc/sys/kernel/random").mkdir(parents=True)
        (self.tmp / "proc/interrupts").write_text(" 21: 0 0 0 0 0 0 0 0 mt6893 21 Edge 0-0038\n")
        self.state = self.tmp / "state"
        self.state.mkdir()
        self.command("modinfo", f"echo {self.module}")
        self.command("dmesg", "echo '[1.0] edt_ft5x06 0-0038: ft3518 id after reset, read 1: 00 01, error 0'")
        self.command("sleep", "exit 0")
        self.command("i2cget", f"echo i2cget >> {self.calls}; echo 0x54")
        self.boot(1)

    def boot(self, number: int, outcome: str = "on", note: bytes = NOTE) -> None:
        """Restart: nothing is inserted. The next insertion ends as described."""
        module = self.sys / "module/edt_ft5x06"
        shutil.rmtree(module, ignore_errors=True)
        (self.chip / "driver").unlink(missing_ok=True)
        (self.chip / "chip_id").unlink(missing_ok=True)
        (self.tmp / "proc/sys/kernel/random/boot_id").write_text(f"00000000-0000-4000-8000-00000000000{number}\n")
        (self.tmp / "note").write_bytes(note)
        body = [f"mkdir -p {module}/notes", f"cp {self.tmp}/note {module}/notes/.note.gnu.build-id"]
        if outcome in ("on", "unverified"):
            body.append(f"ln -s {self.sys}/bus/i2c/drivers/edt_ft5x06 {self.chip}/driver")
        if outcome == "on":
            body.append(f"echo 54 52 > {self.chip}/chip_id")
        if outcome == "error":
            body = ["exit 1"]
        for tool in ("modprobe", "insmod"):
            self.command(tool, "\n".join([f'echo "{tool} $*" >> {self.calls}', *body]))

    def touch(self, action: str, **env: str) -> subprocess.CompletedProcess:
        return self.run_tool("denniz-touch", action, DENNIZ_PROC=str(self.tmp / "proc"),
                             DENNIZ_RUN=str(self.tmp / "run"), **env)

    def probe_touch(self, **env: str) -> subprocess.CompletedProcess:
        environment = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}", DENNIZ_SYS=str(self.sys),
                           DENNIZ_STATE=str(self.state), DENNIZ_CONF="/nonexistent", DENNIZ_PROC=str(self.tmp / "proc"),
                           DENNIZ_RUN=str(self.tmp / "run"), DENNIZ_LIB=str(MOBILE / "denniz-lib.sh"), **env)
        return subprocess.run(["sh", str(MOBILE / "denniz-touch"), "probe"], input="yes\n", capture_output=True,
                              text=True, env=environment, timeout=30)

    def test_touch_needs_good_starts_in_three_boots(self):
        self.touch_board()
        digest = hashlib.sha256(self.module.read_bytes()).hexdigest()
        # Nothing, R6's date, R7's bare hash of this very file, another driver: none of them counts.
        for marker in (None, "2026-12-28T06:00:00Z\n", "", digest + "\n", "0" * 64 + " 00000000-0000-4000-8000-000000000001\n"):
            if marker is not None:
                (self.state / "touch-probed").write_text(marker)
            for action in ("load", "enable"):
                self.assertEqual(self.touch(action).returncode, 1)
        self.assertEqual(self.called(), "")

        result = self.probe_touch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.called(), "modprobe --ignore-install edt_ft5x06 usable_height=1680\n")
        self.assertEqual(self.touch("load").returncode, 0)  # the same boot counts once
        self.assertIn("1 good starts", self.touch("enable").stderr)
        self.boot(2)
        self.assertEqual(self.touch("load").returncode, 0)
        self.assertIn("2 good starts", self.touch("enable").stderr)
        self.boot(3)
        self.assertIn("not running, state: off", self.touch("enable").stderr)
        self.assertEqual(self.touch("load").returncode, 0)
        self.assertEqual(self.touch("enable").returncode, 0)
        self.assertTrue((self.state / "touch-enabled").exists())
        self.assertNotIn("i2cget", self.called())

        self.boot(4)
        self.module.write_bytes(b"ELF" + self.NOTE + b"another")
        self.assertEqual(self.touch("load").returncode, 1)
        self.assertEqual(self.touch("enable").returncode, 1)

    def test_an_inserted_driver_without_its_chip_is_a_failure(self):
        self.touch_board()
        digest = hashlib.sha256(self.module.read_bytes()).hexdigest()
        cases = (("unbound", self.NOTE, "state: unbound"), ("unverified", self.NOTE, "state: unverified"),
                 ("on", b"another build id", "another driver"), ("on", b"", "another driver"),
                 ("error", self.NOTE, "could not be inserted"))
        for outcome, note, message in cases:
            for action in ("probe", "load"):
                with self.subTest(outcome=outcome, message=message, action=action):
                    self.boot(5, outcome, note)
                    (self.state / "touch-probed").write_text(
                        "".join(f"{digest} 00000000-0000-4000-8000-00000000000{i}\n" for i in range(1, 5)))
                    (self.state / "touch-enabled").touch()
                    result = self.probe_touch() if action == "probe" else self.touch(action)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn(message, result.stderr)
                    # Neither this boot nor a later one may trust the old record.
                    self.assertEqual(list(self.state.iterdir()), [])
                    for later in ("load", "enable", "test"):
                        self.assertEqual(self.touch(later).returncode, 1)

    def test_a_trial_driver_leaves_no_lasting_trace(self):
        self.touch_board()
        self.command("modinfo", "exit 1")
        result = self.probe_touch(DENNIZ_TOUCH_KO=str(self.module))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.called(), f"insmod {self.module} usable_height=1680\n")
        self.assertEqual(self.touch("enable", DENNIZ_TOUCH_KO=str(self.module)).returncode, 1)
        self.assertEqual(list(self.state.iterdir()), [])

    def test_shell_names_the_touch_state(self):
        self.touch_board()
        self.assertEqual(self.run_tool("denniz-ui", "renderer", "software").returncode, 0)
        for outcome, state in (("unbound", "unbound"), ("unverified", "unverified"), ("on", "on")):
            self.boot(1, outcome)
            self.assertIn("driver state: off", self.run_tool("denniz-ui", "start").stdout)
            subprocess.run([self.bin / "insmod"], check=True)
            self.assertIn(f"touch: {state}\n", self.run_tool("denniz-ui", "status").stdout)
            note = f"driver state: {state}" in self.run_tool("denniz-ui", "start").stdout
            self.assertEqual(note, state != "on")

    def test_trial_script_refuses_the_wrong_place(self):
        script = REPO / "tools/touch-try/try.sh"
        result = subprocess.run(["sh", script, "probe"], capture_output=True, text=True,
                                env=dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("copy this directory to /run", result.stderr)
        self.assertEqual(subprocess.run(["sh", script, "enable"], capture_output=True).returncode, 2)


if __name__ == "__main__":
    unittest.main()
