"""Offline checks of the safe audio first step (docs/AUDIO-BRINGUP.md).

The phone was not touched. These tests only inspect the packaged DT/defconfig patch
and the written bring-up note.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import unittest

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "device/testing/linux-oneplus-denniz"
PATCH = PACKAGE / "denniz-audio-dt.patch"
DTS = "arch/arm64/boot/dts/mediatek/mt6893-oneplus-denniz.dts"
DEFCONFIG = "arch/arm64/configs/denniz_defconfig"
DOC = REPO / "docs/AUDIO-BRINGUP.md"


def section(path: str) -> str:
    text = PATCH.read_text()
    match = re.search(rf"(?ms)^--- a/{re.escape(path)}(?:[^\n]*)\n.*?(?=^--- a/|\Z)", text)
    if not match:
        raise AssertionError(f"missing patch section for {path}")
    return match.group()


def added(path: str) -> str:
    return "".join(
        line[1:] for line in section(path).splitlines(True)
        if line.startswith("+") and not line.startswith("+++")
    )


def removed(path: str) -> str:
    return "".join(
        line[1:] for line in section(path).splitlines(True)
        if line.startswith("-") and not line.startswith("---")
    )


class AudioPatchTests(unittest.TestCase):
    def test_patch_is_packaged_and_checksummed(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn("\tdenniz-audio-dt.patch\n", recipe)
        digest = hashlib.sha512(PATCH.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  denniz-audio-dt.patch\n", recipe)
        self.assertLess(recipe.index("denniz-charge-thermal.patch\n"),
                        recipe.index("denniz-audio-dt.patch\n"))
        self.assertIn("pkgrel=13\n", recipe)

    def test_patch_touches_only_board_dts_and_defconfig(self):
        headers = re.findall(r"^--- a/([^\t\n]+)", PATCH.read_text(), re.MULTILINE)
        self.assertEqual(headers, [DTS, DEFCONFIG])

    def test_borrowed_chopin_audio_nodes_are_removed(self):
        board_removed = removed(DTS)
        for marker in (
            "sound: sound {",
            'compatible = "mediatek,mt6893-mt6359";',
            "speaker_amp: speaker_amp@34 {",
            'compatible = "mediatek,speaker_amp";',
            "cs35l41@40 {",
            "cs35l41@42 {",
            'compatible = "cirrus,cs35l41";',
            "et7480@42 {",
            'compatible = "mediatek,et7480-audioswitch";',
            "et7480-i2c-handle = <0x1e2>;",
            "accdet: accdet {",
            "camera_main_two@37 {",
            'compatible = "mediatek,camera_main_two";',
        ):
            self.assertIn(marker, board_removed)
        board_added = added(DTS)
        for forbidden in ("cs35l41", "speaker_amp", "mt6893-mt6359", "et7480", "sound: sound"):
            self.assertNotIn(forbidden, board_added)

    def test_camera_at_37_conflict_with_tfa9874_is_removed(self):
        # The copied chopin camera_main_two@37 node collides with the real
        # TFA9874 left amplifier at 0x37 on i2c8 (docs/AUDIO-BRINGUP.md).
        self.assertIn("camera_main_two@37 {", removed(DTS))
        self.assertNotIn("camera_main_two@37", added(DTS))
        self.assertNotIn("mediatek,camera_main_two", added(DTS))

    def test_mainline_mt6359_codec_child_is_added_only(self):
        board_added = added(DTS)
        self.assertIn("&main_pmic {", board_added)
        self.assertIn("audio-codec {", board_added)
        # No amplifier, I2S or machine-card node is enabled by this step.
        self.assertNotIn("sound-dai", board_added)
        self.assertNotIn("mediatek,speaker", board_added)
        self.assertNotIn("i2c8", board_added)

    def test_defconfig_only_enables_the_existing_mt6359_codec(self):
        cfg_added = added(DEFCONFIG)
        self.assertEqual(cfg_added.strip(), "CONFIG_SND_SOC_MT6359=m")
        self.assertNotIn("MT6893_MT6359", cfg_added)
        self.assertNotIn("CS35L41", cfg_added)
        self.assertNotIn("TFA98", cfg_added)
        self.assertNotIn("MT6359_ACCDET", cfg_added)


class AudioDocTests(unittest.TestCase):
    def test_document_has_hardware_evidence_and_limits(self):
        text = DOC.read_text()
        for marker in (
            "TFA9874",
            "MT6359",
            "FSA4480",
            "i2c8",
            "0x34",
            "0x37",
            "tfa98xx.cnt",
            "oplus6893_20817_audio_extend.dtsi",
            "camera_main_two@37",
            "removed",
            "60 °C",
            "42 °C",
        ):
            self.assertIn(marker, text)

    def test_probe_plan_is_read_only_first(self):
        text = DOC.read_text()
        for marker in (
            "/proc/asound/cards",
            "/proc/asound/pcm",
            "aplay -l",
            "arecord -l",
            "dmesg",
            "amixer -c 0 contents",
            "wpctl status",
            "Undo",
            "read-only",
            "Phone not touched",
        ):
            self.assertIn(marker, text)
        # The first probe must not ask for writes, flashes or reboots.
        first = text.split("### Step 2", 1)[0]
        for dangerous in ("apk add", "fastboot flash", "systemctl reboot", "modprobe", "i2cdetect"):
            self.assertNotIn(dangerous, first)


if __name__ == "__main__":
    unittest.main()
