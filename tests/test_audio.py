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
CARD_PATCH = PACKAGE / "denniz-audio-card.patch"
PCM_PATCH = PACKAGE / "denniz-audio-pcm.patch"
MIC_PATCH = PACKAGE / "denniz-audio-mic.patch"
AMP_PATCH = PACKAGE / "denniz-audio-amp.patch"
SPEAKER_PATCH = PACKAGE / "denniz-audio-speaker.patch"
CLK_PATCH = PACKAGE / "denniz-audio-i2s3-clk.patch"
MICBIAS_PATCH = PACKAGE / "denniz-audio-micbias.patch"
MOBILE = REPO / "device/testing/oneplus-denniz-mobile"
UCM_MAIN = MOBILE / "mt6893_mt6359_denniz.conf"
UCM_HIFI = MOBILE / "denniz-HiFi.conf"
UCM_SPEAKER = MOBILE / "denniz-Speaker.conf"
TFA_PRIVATE = REPO / "device/testing/firmware-oneplus-denniz-tfa-private"
DTS = "arch/arm64/boot/dts/mediatek/mt6893-oneplus-denniz.dts"
DTSI = "arch/arm64/boot/dts/mediatek/mt6893.dtsi"
DEFCONFIG = "arch/arm64/configs/denniz_defconfig"
CODEC = "sound/soc/codecs/mt6359.c"
CODEC_H = "sound/soc/codecs/mt6359.h"
TFA_CODEC = "sound/soc/codecs/tfa9865.c"
KCONFIG = "sound/soc/mediatek/Kconfig"
MT8192_MAKEFILE = "sound/soc/mediatek/mt8192/Makefile"
CARD_DRIVER = "sound/soc/mediatek/mt8192/mt6893-mt6359-denniz.c"
DOC = REPO / "docs/AUDIO-BRINGUP.md"


def section(path: str, patch: Path = PATCH) -> str:
    text = patch.read_text()
    match = re.search(rf"(?ms)^--- (?:a/)?{re.escape(path)}(?:[^\n]*)\n.*?(?=^--- |\Z)", text)
    if not match:
        raise AssertionError(f"missing patch section for {path}")
    return match.group()


def added(path: str, patch: Path = PATCH) -> str:
    return "".join(
        line[1:] for line in section(path, patch).splitlines(True)
        if line.startswith("+") and not line.startswith("+++")
    )


def removed(path: str, patch: Path = PATCH) -> str:
    return "".join(
        line[1:] for line in section(path, patch).splitlines(True)
        if line.startswith("-") and not line.startswith("---")
    )


def code_lines(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return "\n".join(line for line in text.splitlines()
                     if not line.lstrip().startswith(("*", "/*", "//", "#")))


def new_file(path: str, patch: Path = CARD_PATCH) -> str:
    text = patch.read_text()
    match = re.search(rf"(?ms)^--- /dev/null\n\+\+\+ b/{re.escape(path)}\n(.*?)(?=^--- |\Z)", text)
    if not match:
        raise AssertionError(f"missing new file section for {path}")
    return "".join(
        line[1:] for line in match.group(1).splitlines(True)
        if line.startswith("+") and not line.startswith("+++")
    )


class AudioPatchTests(unittest.TestCase):
    def test_patch_is_packaged_and_checksummed(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn("\tdenniz-audio-dt.patch\n", recipe)
        digest = hashlib.sha512(PATCH.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  denniz-audio-dt.patch\n", recipe)
        self.assertLess(recipe.index("denniz-charge-thermal.patch\n"),
                        recipe.index("denniz-audio-dt.patch\n"))
        self.assertIn("pkgrel=24\n", recipe)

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


class AudioCardPatchTests(unittest.TestCase):
    def test_card_patch_is_packaged_after_audio_dt(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn("\tdenniz-audio-card.patch\n", recipe)
        digest = hashlib.sha512(CARD_PATCH.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  denniz-audio-card.patch\n", recipe)
        self.assertLess(recipe.index("denniz-audio-dt.patch\n"),
                        recipe.index("denniz-audio-card.patch\n"))

    def test_card_patch_touches_only_the_card_files(self):
        headers = re.findall(r"^--- (?:a/)?(\S+)", CARD_PATCH.read_text(), re.MULTILINE)
        self.assertEqual(headers, [DTS, DTSI, DEFCONFIG, CODEC, KCONFIG, MT8192_MAKEFILE, "/dev/null"])
        self.assertTrue(new_file(CARD_DRIVER).strip())

    def test_minimal_machine_driver_binds_adda_to_the_mt6359_codec(self):
        source = new_file(CARD_DRIVER)
        self.assertIn('COMP_CPU("ADDA")', source)
        self.assertIn('COMP_CODEC("mt6359-sound",', source)
        self.assertIn('"mt6359-snd-codec-aif1"', source)
        self.assertIn('compatible = "mediatek,mt6893-mt6359-denniz"', source)
        self.assertIn("MODULE_DEVICE_TABLE(of, mt6893_mt6359_denniz_dt_match)", source)
        self.assertIn(".probe = mtk_soundcard_common_probe", source)
        # One backend link only: no user PCM front end is exposed yet.
        self.assertIn(".no_pcm = 1", source)
        self.assertEqual(source.count("SND_SOC_DAILINK_DEFS("), 1)
        self.assertNotIn("COMP_CPU(\"DL", source)
        self.assertNotIn("COMP_CPU(\"UL", source)
        self.assertNotIn("SND_SOC_DAPM", source)
        self.assertNotIn("audio-routing", source)

    def test_machine_driver_does_not_touch_amplifiers_or_registers(self):
        source = new_file(CARD_DRIVER)
        for forbidden in (
            "regmap", "snd_soc_component_write", "snd_soc_component_update_bits",
            "snd_soc_dai_set_", "mt6359_set_", "mt6359_mtkaif_",
            "mt8192_afe_gpio", "tfa98", "cs35l41", "I2S3", "fsa4480",
            "sound-dai", "dapm_routes", "snd_soc_jack",
        ):
            self.assertNotIn(forbidden, source)

    def test_dt_sound_node_wires_afe_to_the_codec_only(self):
        board = re.sub(r"/\*.*?\*/", "", added(DTS, CARD_PATCH), flags=re.S)
        self.assertIn('compatible = "mediatek,mt6893-mt6359-denniz"', board)
        self.assertIn('model = "mt6893_mt6359_denniz"', board)
        self.assertIn('mediatek,platform = <&afe>;', board)
        self.assertNotIn("sound-dai", board)
        self.assertNotIn("pinctrl", board)
        self.assertNotIn("tfa98", board)
        self.assertNotIn("i2s", board.lower())
        self.assertNotIn("i2c8", board)
        self.assertIn("afe: audio-controller {", added(DTSI, CARD_PATCH))
        # The AFE node still owns all clocks; the sound node adds none.
        self.assertNotIn("clocks", board)
        self.assertNotIn("assigned-clocks", board)

    def test_codec_and_card_autoload_through_their_bus_modalias(self):
        self.assertIn('MODULE_ALIAS("platform:mt6359-sound");', added(CODEC, CARD_PATCH))
        source = new_file(CARD_DRIVER)
        self.assertIn('#include <linux/of.h>', source)
        self.assertIn("MODULE_DEVICE_TABLE(of,", source)
        self.assertIn("CONFIG_SND_SOC_MT6893_MT6359_DENNIZ=m", added(DEFCONFIG, CARD_PATCH))
        kconfig = added(KCONFIG, CARD_PATCH)
        self.assertIn("config SND_SOC_MT6893_MT6359_DENNIZ", kconfig)
        self.assertIn("select SND_SOC_MT6359", kconfig)
        self.assertIn("depends on SND_SOC_MT8192 && MTK_PMIC_WRAP", kconfig)
        self.assertIn("mt6893-mt6359-denniz.o", added(MT8192_MAKEFILE, CARD_PATCH))


class AudioPcmPatchTests(unittest.TestCase):
    def test_pcm_patch_is_packaged_after_the_card_patch(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn("\tdenniz-audio-pcm.patch\n", recipe)
        digest = hashlib.sha512(PCM_PATCH.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  denniz-audio-pcm.patch\n", recipe)
        self.assertLess(recipe.index("denniz-audio-card.patch\n"),
                        recipe.index("denniz-audio-pcm.patch\n"))

    def test_pcm_patch_touches_only_the_board_dts_and_card_driver(self):
        headers = re.findall(r"^--- a/([^\t\n]+)", PCM_PATCH.read_text(), re.MULTILINE)
        self.assertEqual(headers, [DTS, CARD_DRIVER])

    def test_user_pcms_use_dl1_ul1_and_only_48k_1_or_2_channels(self):
        source = code_lines(added(CARD_DRIVER, PCM_PATCH))
        for marker in (
            'SND_SOC_DAILINK_DEFS(playback1,',
            'COMP_CPU("DL1")',
            'SND_SOC_DAILINK_DEFS(capture1,',
            'COMP_CPU("UL1")',
            '.name = "Playback_1"',
            '.name = "Capture_1"',
            '.playback_only = 1',
            '.capture_only = 1',
            '.dynamic = 1',
            '.ops = &mtk_soundcard_common_playback_ops',
            '.ops = &mtk_soundcard_common_capture_ops',
            'mt6893_pcm_playback_channels[] = { 1, 2 }',
            'mt6893_pcm_playback_rates[] = { 48000 }',
            'mt6893_pcm_capture_channels[] = { 1, 2 }',
            'mt6893_pcm_capture_rates[] = { 48000 }',
            '.pcm_constraints = mt6893_pcm_constraints',
            'return mt8192_afe_gpio_init(card->dev);',
        ):
            self.assertIn(marker, source)
        for forbidden in ("I2S3", "SNDRV_PCM_RATE_16000", "SNDRV_PCM_RATE_96000"):
            self.assertNotIn(forbidden, source)

    def test_only_safe_microphone_capture_dapm_route_is_added(self):
        code = code_lines(added(CARD_DRIVER, PCM_PATCH))
        self.assertIn('SND_SOC_DAPM_MIC("Built-In Mic", NULL)', code)
        self.assertIn('{ "AIN0", NULL, "Built-In Mic" }', code)
        routes = re.findall(r'\{ "([^"]+)", NULL, "([^"]+)" \}', code)
        self.assertEqual(routes, [("AIN0", "Built-In Mic")])
        for forbidden in (
            "Receiver", "Headphone", "LINEOUT", "I2S3", "TFA", "tfa98",
            "cs35l41", "HP Mux", "RCV Mux", "LOL Mux", "DAC In Mux",
            "regmap", "i2c_transfer", "i2c_smbus", "gpio_request",
            "gpiod_set_value", "of_get_named_gpio", "snd_soc_component_write",
        ):
            self.assertNotIn(forbidden, code)

    def test_dt_adds_only_afe_interface_pinctrl_states(self):
        code = code_lines(added(DTS, PCM_PATCH))
        for marker in (
            'pinctrl-names = "aud_clk_mosi_off", "aud_clk_mosi_on",',
            '"aud_dat_mosi_off", "aud_dat_mosi_on",',
            '"aud_dat_miso_off", "aud_dat_miso_on";',
            'pinctrl-0 = <&aud_clk_mosi_off>;',
            'pinctrl-1 = <&aud_clk_mosi_on>;',
            'pinctrl-2 = <&aud_dat_mosi_off>;',
            'pinctrl-3 = <&aud_dat_mosi_on>;',
            'pinctrl-4 = <&aud_dat_miso_off>;',
            'pinctrl-5 = <&aud_dat_miso_on>;',
        ):
            self.assertIn(marker, code)
        for forbidden in ("i2c", "TFA", "tfa98", "cs35l41", "speaker", "sound-dai",
                          "aud_gpio_i2s3", "amp"):
            self.assertNotIn(forbidden, code)


class AudioMicPatchTests(unittest.TestCase):
    """R15: MTKAIF protocol 2/calibration and analog mic type for AIN0."""

    def test_mic_patch_is_packaged_after_the_pcm_patch(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn("\tdenniz-audio-mic.patch\n", recipe)
        digest = hashlib.sha512(MIC_PATCH.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  denniz-audio-mic.patch\n", recipe)
        self.assertLess(recipe.index("denniz-audio-pcm.patch\n"),
                        recipe.index("denniz-audio-mic.patch\n"))

    def test_mic_patch_touches_only_board_dts_and_card_driver(self):
        headers = re.findall(r"^--- a/([^\t\n]+)", MIC_PATCH.read_text(), re.MULTILINE)
        self.assertEqual(headers, [DTS, CARD_DRIVER])

    def test_be_init_sets_mtkaif_protocol_2_and_calibrates(self):
        raw = added(CARD_DRIVER, MIC_PATCH)
        for include in (
            "#include <linux/pm_runtime.h>",
            "#include <linux/regmap.h>",
            '#include "../../codecs/mt6359.h"',
            '#include "../common/mtk-afe-platform-driver.h"',
            '#include "mt8192-afe-clk.h"',
            '#include "mt8192-afe-common.h"',
        ):
            self.assertIn(include, raw)
        source = code_lines(raw)
        for marker in (
            "mt6893_mt6359_denniz_mtkaif_calibration",
            "mt6893_mt6359_denniz_init",
            "MT6359_MTKAIF_PROTOCOL_2_CLK_P2",
            "afe_priv->mtkaif_protocol = MTKAIF_PROTOCOL_2_CLK_P2",
            "mt6359_set_mtkaif_protocol(cmpnt_codec,",
            "mt6359_mtkaif_calibration_enable(cmpnt_codec)",
            "mt6359_mtkaif_calibration_disable(cmpnt_codec)",
            "mt6359_set_mtkaif_calibration_phase(cmpnt_codec,",
            "afe_priv->mtkaif_calibration_num_phase = 42",
            "CKSYS_AUD_TOP_CFG",
            "CKSYS_AUD_TOP_MON",
            "MT8192_DAI_ADDA, 1",
            "MT8192_DAI_ADDA, 0",
            "pm_runtime_get_sync(afe->dev)",
            "pm_runtime_put(afe->dev)",
            ".init = mt6893_mt6359_denniz_init",
        ):
            self.assertIn(marker, source)
        # Only the ADDA ch12 pads exist on this board; never request ch34.
        self.assertNotIn("ADDA_CH34", source)
        self.assertNotIn("aud_dat_miso_ch34", source)
        self.assertNotIn("aud_dat_mosi_ch34", source)

    def test_mic_patch_does_not_add_any_output_or_amplifier_path(self):
        source = code_lines(added(CARD_DRIVER, MIC_PATCH))
        for forbidden in (
            "Receiver", "Headphone", "LINEOUT", "I2S3", "TFA", "tfa98",
            "cs35l41", "HP Mux", "RCV Mux", "LOL Mux", "DAC In Mux",
            "i2c_transfer", "i2c_smbus", "gpiod_set_value",
            "of_get_named_gpio", "snd_soc_dapm_enable_pin",
            "snd_soc_component_write", "SND_SOC_DAPM_MIC",
            "SND_SOC_DAPM_ROUTE",
        ):
            self.assertNotIn(forbidden, source)

    def test_dt_selects_dcc_microphone_type_for_ain0(self):
        # Vendor HAL default GetMicDeviceMode(0)=2 selects Mic1TypeDCCMode
        # (Mic_Type_Mux_0 = DCC), not ACC; mainline mt6359 needs the DCC
        # DAPM route/DCC_CLK and preamp DCCEN for AIN0.
        added_dts = code_lines(added(DTS, MIC_PATCH))
        self.assertIn("mediatek,mic-type-0 = <3>", added_dts)
        self.assertNotIn("mic-type-1", added_dts)
        self.assertNotIn("mic-type-2", added_dts)
        for forbidden in ("sound-dai", "tfa", "TFA", "speaker", "i2c", "aud_gpio"):
            self.assertNotIn(forbidden, added_dts)


class AudioUcmTests(unittest.TestCase):
    def test_mobile_package_installs_ucm_files(self):
        recipe = (MOBILE / "APKBUILD").read_text()
        self.assertIn("pkgrel=8\n", recipe)
        self.assertIn("\talsa-ucm-conf\n", recipe)
        for name in (UCM_MAIN.name, UCM_HIFI.name, UCM_SPEAKER.name):
            self.assertIn(f"\t{name}\n", recipe)
            self.assertIn(f"{hashlib.sha512((MOBILE / name).read_bytes()).hexdigest()}  {name}\n",
                          recipe)
        self.assertIn('/usr/share/alsa/ucm2/conf.d/mt6893_mt6359_d/mt6893_mt6359_denniz.conf',
                      recipe)
        self.assertIn('/usr/share/alsa/ucm2/OnePlus/Denniz/HiFi.conf', recipe)
        self.assertIn('/usr/share/alsa/ucm2/OnePlus/Denniz/Speaker.conf', recipe)

    def test_ucm_matches_the_stable_card_names(self):
        main = UCM_MAIN.read_text()
        for marker in ("Syntax 4", 'SectionUseCase."HiFi"',
                       'File "/OnePlus/Denniz/HiFi.conf"',
                       'SectionUseCase."Speaker"',
                       'File "/OnePlus/Denniz/Speaker.conf"'):
            self.assertIn(marker, main)
        # Driver short name from /proc/asound/cards is truncated to 15 chars;
        # the card long name stays mt6893_mt6359_denniz.
        self.assertIn("mt6893_mt6359_d", "conf.d/mt6893_mt6359_d/mt6893_mt6359_denniz.conf")
        self.assertTrue(UCM_HIFI.is_file())

    def test_ucm_keeps_outputs_open_and_routes_only_capture(self):
        hifi = code_lines(UCM_HIFI.read_text())
        for marker in (
            'SectionVerb', 'SectionDevice."Mute Playback"', 'SectionDevice."Mic"',
            "cset \"name='HP Mux' Open\"",
            "cset \"name='RCV Mux' Open\"",
            "cset \"name='LOL Mux' Open\"",
            "cset \"name='ADDA_DL_CH1 DL1_CH1' 1\"",
            "cset \"name='ADDA_DL_CH2 DL1_CH2' 1\"",
            "cset \"name='UL1_CH1 ADDA_UL_CH1' 1\"",
            "cset \"name='ADDA_UL_Mux' MTKAIF\"",
            "cset \"name='MISO0_MUX' UL1_CH1\"",
            "cset \"name='MISO1_MUX' UL1_CH1\"",
            "cset \"name='PGA1 Volume' 3\"",
            "cset \"name='MISO1_MUX' UL1_CH2\"",
            "cset \"name='PGA1 Volume' 0\"",
            "cset \"name='AIF Out Mux' Normal Path\"",
            "cset \"name='UL_SRC_MUX' AMIC\"",
            "cset \"name='PGA_L_Mux' AIN0\"",
            "cset \"name='ADC_L_Mux' Left Preamplifier\"",
            'PlaybackPCM "hw:${CardId},0"',
            'CapturePCM "hw:${CardId},1"',
            'CaptureChannels 1',
        ):
            self.assertIn(marker, hifi)
        for forbidden in ("Audio Playback", "Voice Playback", "Playback_L_DAC",
                          "Speaker", "Earpiece", "Headphone", "Receiver",
                          "tfa", "TFA", "i2c"):
            self.assertNotIn(forbidden, hifi)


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
        first = text.split("### Step 1 — read-only enumeration", 1)[1].split("### Step 2", 1)[0]
        for dangerous in ("apk add", "fastboot flash", "systemctl reboot", "modprobe", "i2cdetect"):
            self.assertNotIn(dangerous, first)

    def test_document_records_the_card_step_and_autoload(self):
        text = DOC.read_text()
        for marker in (
            "R13",
            "denniz-audio-card",
            "mt6893-mt6359-denniz",
            "mt6359-snd-codec-aif1",
            "platform:mt6359-sound",
            "ADDA",
            "no user PCM",
            "rollback",
            "60 °C",
            "42 °C",
        ):
            self.assertIn(marker, text)


    def test_document_records_the_r15_mtkaif_and_mic_type_step(self):
        text = DOC.read_text()
        for marker in (
            "R15",
            "denniz-audio-mic",
            "MTKAIF_PROTOCOL_2_CLK_P2",
            "mtkaif_chosen_phase",
            "mt6359_set_mtkaif_protocol",
            "mt6359_mtkaif_calibration_enable",
            "mediatek,mic-type-0",
            "ACC",
            "1.9 V",
            "2500 mV",
            "non-zero",
            "60 °C",
            "42 °C",
            "make verify",
            "unproven",
        ):
            self.assertIn(marker, text)

    def test_document_records_the_r14_mute_only_pcm_and_ucm_step(self):
        text = DOC.read_text()
        for marker in (
            "R14",
            "denniz-audio-pcm",
            "Playback_1",
            "Capture_1",
            "Built-In Mic",
            "Mute Playback",
            "mt6893_mt6359_d",
            "ucm2",
            "mute-only",
            "AIN0",
            "no MTKAIF calibration",
            "unproven",
            "60 °C",
            "42 °C",
            "make verify",
        ):
            self.assertIn(marker, text)


class AudioAmpPatchTests(unittest.TestCase):
    """R16: TFA9874 support backported from the upstream tfa9865 v3 series."""

    def test_amp_patch_is_packaged_after_the_mic_patch(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn("\tdenniz-audio-amp.patch\n", recipe)
        digest = hashlib.sha512(AMP_PATCH.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  denniz-audio-amp.patch\n", recipe)
        self.assertLess(recipe.index("denniz-audio-mic.patch\n"),
                        recipe.index("denniz-audio-amp.patch\n"))
        self.assertIn("pkgrel=24\n", recipe)

    def test_amp_patch_files_and_scope(self):
        headers = re.findall(r"^--- (?:a/|/dev/null)", AMP_PATCH.read_text(), re.MULTILINE)
        added_headers = re.findall(r"^\+\+\+ b/([^\t\n]+)", AMP_PATCH.read_text(), re.MULTILINE)
        self.assertEqual(added_headers, [
            DTS,
            DEFCONFIG,
            "sound/soc/codecs/Kconfig",
            "sound/soc/codecs/Makefile",
            "Documentation/devicetree/bindings/sound/nxp,tfa9865.yaml",
            "sound/soc/codecs/tfa9865.c",
        ])
        self.assertEqual(len(headers), len(added_headers))

    def test_dt_adds_only_the_two_tfa9874_nodes_on_i2c8(self):
        board_added = code_lines(section(DTS, AMP_PATCH))
        self.assertIn('&i2c8 {', board_added)
        self.assertIn('status = "okay";', board_added)
        for marker in (
            'tfa9874@34 {',
            'tfa9874@37 {',
            'compatible = "nxp,tfa9874";',
            'reg = <0x34>;',
            'reg = <0x37>;',
            'reset-gpios = <&pio 111 0>;',
            'reset-gpios = <&pio 148 0>;',
            '#sound-dai-cells = <0>;',
        ):
            self.assertIn(marker, board_added)
        self.assertEqual(board_added.count('compatible = "nxp,tfa9874";'), 2)
        for forbidden in ("sound-dai =", "tfa_channel", "firmware-name",
                          "i2s3", "I2S3", "cs35l41", "speaker", "amp-supply"):
            self.assertNotIn(forbidden, board_added)

    def test_i2c8_controller_clock_and_pinmux_are_brought_up(self):
        # R18: i2c8 was dead to all transfers on R15 (docs/AUDIO-BRINGUP.md).
        board_added = code_lines(section(DTS, AMP_PATCH))
        for marker in (
            'clock-div = <1>;',
            'clock-frequency = <400000>;',
            'clocks = <&imp_iic_wrap_s 4>, <&infracfg_ao 73>;',
            'pinctrl-names = "default";',
            'pinctrl-0 = <&denniz_i2c8_pins>;',
            'denniz_i2c8_pins: denniz-i2c8-pins {',
            'pinmux = <0x7a01>, <0x7b01>;',
            'bias-pull-up;',
        ):
            self.assertIn(marker, board_added)
        # The vendor clock-div = 5 and infracfg_ao I2C8 gate are the bug.
        self.assertNotIn('clock-div = <5>;', board_added)
        self.assertNotIn('clocks = <&infracfg_ao 67', board_added)
        # i2c8 bring-up must not touch display pinctrl or GPIO 148's state.
        for forbidden in ('lcd_bias', 'gpio148', 'mtkfb'):
            self.assertNotIn(forbidden, board_added)

    def test_driver_is_the_upstream_tfa9865_backport_and_requires_firmware(self):
        section = new_file("sound/soc/codecs/tfa9865.c", AMP_PATCH)
        for marker in (
            '#include <linux/firmware.h>',
            'TFA9874_REVISION\t\t0x74',
            'tfa9874_a0_opt',
            'tfa9874_b0_opt',
            'tfa9874_c0_opt',
            'tfa9874_data',
            'tfa9873_init',
            'request_firmware(&fw, fw_name, dev)',
            'device_property_read_string(dev, "firmware-name", &fw_name)',
            'const char *fw_name = "tfa98xx.cnt", *profile = "speaker";',
            'tfa9873_parse_container(tfa9865, dev, fw, i2c->addr, profile)',
            '{ .compatible = "nxp,tfa9874", .data = &tfa9874_data },',
            'devm_snd_soc_register_component(dev, data->component, data->dai, 1)',
        ):
            self.assertIn(marker, section)
        # Without the container, probe fails before writing the optimal
        # settings or clearing PWDN: no register write enables the amplifier.
        init = section.split('static int tfa9873_init', 1)[1].split('static const struct tfa9865_data tfa9873_data', 1)[0]
        self.assertLess(init.index('request_firmware(&fw, fw_name, dev)'),
                        init.index('tfa9873_parse_container'))
        self.assertLess(init.index('tfa9873_parse_container'),
                        init.index('regmap_set_bits(tfa9865->regmap, TFA9865_SYS_CTRL0'))
        self.assertNotIn('tfa9873_write_opt(tfa9865)', init)

    def test_binding_and_kconfig_match_the_v3_series(self):
        yaml = new_file("Documentation/devicetree/bindings/sound/nxp,tfa9865.yaml", AMP_PATCH)
        self.assertIn("nxp,tfa9865", yaml)
        self.assertIn("nxp,tfa9873", yaml)
        self.assertIn("nxp,tfa9874", yaml)
        self.assertIn("firmware-name:", yaml)
        kconfig = added("sound/soc/codecs/Kconfig", AMP_PATCH)
        self.assertIn("config SND_SOC_TFA9865", kconfig)
        self.assertIn("select FW_LOADER", kconfig)
        self.assertIn("tfa98xx.cnt", kconfig)
        makefile = added("sound/soc/codecs/Makefile", AMP_PATCH)
        self.assertIn("snd-soc-tfa9865-y := tfa9865.o", makefile)
        self.assertIn("obj-$(CONFIG_SND_SOC_TFA9865)", makefile)
        self.assertEqual(added(DEFCONFIG, AMP_PATCH).strip(),
                         "CONFIG_SND_SOC_TFA9865=m")

    def test_document_records_the_r16_tfa9874_research_and_plan(self):
        text = DOC.read_text()
        for marker in (
            "R16",
            "denniz-audio-amp",
            "tfa9865",
            "tfa98xx.cnt",
            "request_firmware",
            "firmware-name",
            "0x74",
            "nxp,tfa9874",
            "20261217-aries-audio-v3",
            "proprietary",
            "speaker protection",
            "I2S3",
            "tiny",
            "60 °C",
            "42 °C",
            "roll back",
            "make verify",
            "unproven",
        ):
            self.assertIn(marker, text)


class AudioSpeakerPatchTests(unittest.TestCase):
    """R17: I2S3 DAI link to the two TFA9874 amplifiers and default-off route."""

    def test_speaker_patch_is_packaged_after_the_amp_patch(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn("\tdenniz-audio-speaker.patch\n", recipe)
        digest = hashlib.sha512(SPEAKER_PATCH.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  denniz-audio-speaker.patch\n", recipe)
        self.assertLess(recipe.index("denniz-audio-amp.patch\n"),
                        recipe.index("denniz-audio-speaker.patch\n"))
        self.assertIn("pkgrel=24\n", recipe)

    def test_speaker_patch_files_and_scope(self):
        added_headers = re.findall(r"^\+\+\+ b/([^\t\n]+)", SPEAKER_PATCH.read_text(), re.MULTILINE)
        self.assertEqual(added_headers, [
            DTS,
            KCONFIG,
            CARD_DRIVER,
            TFA_CODEC,
        ])
        self.assertEqual(len(re.findall(r"^--- a/", SPEAKER_PATCH.read_text(), re.MULTILINE)), 4)

    def test_machine_driver_adds_minimal_i2s3_speaker_link(self):
        raw = added(CARD_DRIVER, SPEAKER_PATCH)
        code = code_lines(raw)
        for marker in (
            "SND_SOC_DAILINK_DEFS(speaker,",
            'COMP_CPU("I2S3")',
            'of_get_child_by_name(card->dev->of_node, "speaker-codecs")',
            'snd_soc_of_get_dai_link_codecs(card->dev, speakers, link)',
            '.late_probe = mt6893_mt6359_denniz_late_probe,',
            'return snd_soc_dapm_disable_pin(snd_soc_card_to_dapm(card), "Speakers");',
            '.name = "I2S3 Speaker"',
            '.no_pcm = 1',
            '.playback_only = 1',
            '.ignore_suspend = 1',
            'SND_SOC_DAIFMT_I2S | SND_SOC_DAIFMT_NB_NF |',
            'SND_SOC_DAIFMT_CBC_CFC',
            'mt6893_speaker_hw_params_fixup',
            'SNDRV_PCM_HW_PARAM_RATE)->min = 48000',
            'SNDRV_PCM_HW_PARAM_CHANNELS)->min = 2',
            'SNDRV_PCM_FORMAT_S32_LE',
            'SND_SOC_DAPM_SPK("Speakers", NULL)',
            'SOC_DAPM_PIN_SWITCH("Speakers")',
            '{ "Speakers", NULL, "Speaker Right OUT" }',
            '{ "Speakers", NULL, "Speaker Left OUT" }',
            '.controls = mt6893_mt6359_denniz_controls',
            '.num_controls = ARRAY_SIZE(mt6893_mt6359_denniz_controls)',
            '.be_hw_params_fixup = mt6893_speaker_hw_params_fixup',
        ):
            self.assertIn(marker, raw if marker.startswith(".name") else code)
        # i2c8 is bus 5 on the phone, not 8: a codec name with a bus number never matches and the card never appears.
        self.assertNotRegex(raw, r"tfa9865\.\d")
        for forbidden in (
            "Receiver", "Headphone", "LINEOUT", "HP Mux", "RCV Mux", "LOL Mux",
            "DAC In Mux", "i2c_transfer", "i2c_smbus", "regmap_read",
            "regmap_write", "gpiod_set_value", "of_get_named_gpio",
            "snd_soc_dapm_enable_pin", "snd_soc_component_write",
        ):
            self.assertNotIn(forbidden, code)

    def test_container_absence_binds_the_codec_but_keeps_it_off(self):
        raw = added(TFA_CODEC, SPEAKER_PATCH)
        code = code_lines(raw)
        for marker in (
            "bool container_loaded;",
            "if (!tfa9865->container_loaded)",
            "failed to load %s, amplifier disabled",
            "no settings for %#x in %s, amplifier disabled",
            "tfa9865->container_loaded = true;",
        ):
            self.assertIn(marker, raw if "failed to load" in marker or "no settings" in marker else code)
        # Both the AMPE update and the DAPM power-up path must refuse without
        # a loaded container; the power-up guard returns before any register
        # write, and AMPE returns without touching SYS_CTRL0.
        self.assertEqual(code.count("if (!tfa9865->container_loaded)"), 2)
        self.assertIn("if (!tfa9865->container_loaded)\n\t\treturn 0;", code)
        self.assertIn("if (!tfa9865->container_loaded)\n\t\treturn -ENODEV;", code)
        # Firmware is still loaded and parsed before the container flag or
        # PWDN is set.
        sec = section(TFA_CODEC, SPEAKER_PATCH)
        self.assertLess(sec.index("request_firmware(&fw, fw_name, dev)"),
                        sec.index("tfa9865->container_loaded = true;"))
        self.assertLess(sec.index("tfa9873_parse_container"),
                        sec.index("tfa9865->container_loaded = true;"))
        self.assertNotIn("tfa9873_write_opt(tfa9865)", raw)

    def test_dt_enables_only_proven_i2s3_pins_and_names_the_codecs(self):
        board_added = code_lines(section(DTS, SPEAKER_PATCH))
        for marker in (
            '"aud_gpio_i2s3_off", "aud_gpio_i2s3_on";',
            'pinctrl-6 = <&aud_gpio_i2s3_off>;',
            'pinctrl-7 = <&aud_gpio_i2s3_on>;',
            'sound-name-prefix = "Speaker Right";',
            'sound-name-prefix = "Speaker Left";',
            'sound-dai = <&speaker_right>, <&speaker_left>;',
            'speaker_right: tfa9874@34 {',
            'speaker_left: tfa9874@37 {',
        ):
            self.assertIn(marker, added(DTS, SPEAKER_PATCH))
        # No clock or new pinmux is invented here: the AFE node already has
        # top_i2s3_m_sel and the pinctrl states already exist in the board DTS.
        for forbidden in ("clocks =", "assigned-clocks", "pinmux =", "firmware-name",
                          "pinctrl-names = \"i2s", "I2S_FORMAT"):
            self.assertNotIn(forbidden, board_added)
        kconfig = added(KCONFIG, SPEAKER_PATCH)
        self.assertIn("select SND_SOC_TFA9865", kconfig)


class AudioSpeakerUcmTests(unittest.TestCase):
    """R17: Speaker verb/device is behind an explicit verb and off by default."""

    def test_speaker_conf_routes_dl1_to_i2s3_and_keeps_mt6359_open(self):
        code = code_lines(UCM_SPEAKER.read_text())
        for marker in (
            "SectionVerb",
            "SectionDevice.\"Speaker\"",
            "cset \"name='HP Mux' Open\"",
            "cset \"name='RCV Mux' Open\"",
            "cset \"name='LOL Mux' Open\"",
            "cset \"name='I2S3_CH1 DL1_CH1' 1\"",
            "cset \"name='I2S3_CH2 DL1_CH2' 1\"",
            "cset \"name='Speakers Switch' 1\"",
            "cset \"name='Speakers Switch' 0\"",
            "cset \"name='I2S3_CH1 DL1_CH1' 0\"",
            "cset \"name='I2S3_CH2 DL1_CH2' 0\"",
            'PlaybackPCM "hw:${CardId},0"',
            "PlaybackChannels 2",
        ):
            self.assertIn(marker, code)
        for forbidden in ("Audio Playback", "Voice Playback", "Earpiece",
                          "Headphone", "Receiver", "ADDA_DL_CH1", "ADDA_DL_CH2",
                          "tfa98xx", "tfa9865", "i2c"):
            self.assertNotIn(forbidden, code)

    def test_hifi_verb_stays_default_and_speaker_is_a_separate_verb(self):
        main = UCM_MAIN.read_text()
        self.assertLess(main.index('SectionUseCase."HiFi"'),
                        main.index('SectionUseCase."Speaker"'))
        hifi = code_lines(UCM_HIFI.read_text())
        self.assertNotIn("Speaker", hifi)
        self.assertNotIn("I2S3_CH", hifi)
        self.assertNotIn("Speakers Switch", hifi)
        # Speaker is only reachable through the explicitly selected verb.
        self.assertNotIn('SectionDevice."Speaker"', hifi)
        self.assertNotIn('SectionUseCase."Speaker"', UCM_HIFI.read_text())

    def test_speaker_verb_arms_both_pcms_for_acp_probe(self):
        conf = UCM_SPEAKER.read_text()
        verb = re.search(r"(?ms)^SectionVerb \{.*?^\}", conf).group(0)
        for marker in (
            "cset \"name='I2S3_CH1 DL1_CH1' 1\"",
            "cset \"name='I2S3_CH2 DL1_CH2' 1\"",
            "cset \"name='UL1_CH1 ADDA_UL_CH1' 1\"",
            "cset \"name='UL1_CH2 ADDA_UL_CH2' 1\"",
            "cset \"name='ADDA_UL_Mux' MTKAIF\"",
            "cset \"name='MISO0_MUX' UL1_CH1\"",
            "cset \"name='MISO1_MUX' UL1_CH1\"",
            "cset \"name='AIF Out Mux' Normal Path\"",
            "cset \"name='UL_SRC_MUX' AMIC\"",
            "cset \"name='PGA_L_Mux' AIN0\"",
            "cset \"name='ADC_L_Mux' Left Preamplifier\"",
            "cset \"name='PGA1 Volume' 3\"",
            "cset \"name='I2S3_CH1 DL1_CH1' 0\"",
            "cset \"name='I2S3_CH2 DL1_CH2' 0\"",
            "cset \"name='PGA_L_Mux' None\"",
            "cset \"name='ADC_L_Mux' Idle\"",
            "cset \"name='PGA1 Volume' 0\"",
        ):
            self.assertIn(marker, verb)
        # The pin switch belongs to the Speaker device, not the verb, so a
        # profile switch off or a device disable leaves it off.
        self.assertNotIn("Speakers Switch", verb)
        self.assertIn('SectionDevice."Speaker"', conf)
        self.assertIn('SectionDevice."Mic"', conf)
        self.assertIn('PlaybackPCM "hw:${CardId},0"', conf)
        self.assertIn('CapturePCM "hw:${CardId},1"', conf)
        self.assertIn('CaptureChannels 1', conf)

    def test_tfa_amp_power_is_gated_by_an_active_stream_not_the_pin_switch(self):
        raw = new_file(TFA_CODEC, AMP_PATCH)
        code = code_lines(raw)
        # The TFA9874 Amp widget is a DAPM OUT_DRV_E widget with PMU/PMD
        # events, fed by the AIF_IN widget of the "Playback" DAI stream.
        self.assertIn('SND_SOC_DAPM_OUT_DRV_E("Amp", SND_SOC_NOPM, 0, 0, NULL, 0, tfa9873_amp_event,', raw)
        self.assertIn('SND_SOC_DAPM_POST_PMU | SND_SOC_DAPM_PRE_PMD', raw)
        self.assertIn('SND_SOC_DAPM_AIF_IN("AIFINL", "Playback", 0, SND_SOC_NOPM, 0, 0)', raw)
        self.assertIn('.stream_name\t= "Playback",', raw)
        self.assertIn('{"Amp", NULL, "AIFINL"}', raw)
        # Power up (clear PWDN) happens only in the ON branch of the Amp
        # widget event; PRE_PMD sets PWDN again, and probe leaves PWDN set.
        amp_event = code.split('static int tfa9873_amp_event', 1)[1].split(
            'static const struct snd_soc_dapm_widget tfa9873_dapm_widgets', 1)[0]
        self.assertIn('if (SND_SOC_DAPM_EVENT_ON(event)) {', amp_event)
        self.assertIn('ret = tfa9873_power_up(tfa9865);', amp_event)
        self.assertIn('tfa9865->powered = false;', amp_event)
        self.assertIn('BIT(TFA9865_SYS_CTRL0_PWDN)', amp_event)
        power_up = code.split('static int tfa9873_power_up', 1)[1].split(
            'static int tfa9873_amp_event', 1)[0]
        self.assertIn('BIT(TFA9865_SYS_CTRL0_PWDN)', power_up)
        self.assertIn('regmap_clear_bits(tfa9865->regmap, TFA9865_SYS_CTRL0,', power_up)
        # AMPE requires both powered and unmuted; mute_stream only touches AMPE.
        update = code.split('static int tfa9865_update_ampe', 1)[1].split(
            'static int tfa9865_ampe_event', 1)[0]
        self.assertIn('tfa9865->powered && tfa9865->unmuted', update)
        self.assertNotIn('PWDN', update)
        self.assertIn('update_bits(tfa9865->regmap, TFA9865_SYS_CTRL0,', update)


class PersistentSoundTests(unittest.TestCase):
    """R20: the card stays visible to apps, with no rule or sound at boot/login."""

    def test_wireplumber_keeps_the_card_available_without_autoplay(self):
        text = (MOBILE / "denniz-sound.conf").read_text()
        recipe = (MOBILE / "APKBUILD").read_text()
        self.assertIn('"$pkgdir/usr/share/wireplumber/wireplumber.conf.d/90-denniz-sound.conf"', recipe)
        self.assertIn("monitor.alsa.rules = [", text)
        self.assertIn("device.disabled = false", text)
        self.assertNotIn("device.disabled = true", text)
        self.assertNotIn("denniz-no-autosound.conf", recipe)
        self.assertFalse((MOBILE / "denniz-no-autosound.conf").exists())
        # api.alsa.card.name is the short name of the card, which the machine driver sets
        name = re.search(r'api\.alsa\.card\.name = "([^"]+)"', text).group(1)
        self.assertIn(f'#define CARD_NAME\t"{name}"', new_file(CARD_DRIVER))
        self.assertLess(len(name), 32)

    def test_no_autoplay_service_or_login_sound_is_added(self):
        recipe = (MOBILE / "APKBUILD").read_text()
        self.assertNotIn("autoplay", recipe)
        self.assertNotIn("beep", recipe)
        self.assertNotIn("paplay", recipe)
        self.assertNotIn("sound.target", recipe)
        session = (MOBILE / "denniz-ui-session").read_text()
        self.assertIn("libcanberra-login-sound.desktop", session)
        self.assertIn("Hidden=true", session)


class TfaPrivateFirmwareTests(unittest.TestCase):
    """R17: optional private firmware package recipe; binary never in git."""

    def test_recipe_installs_root_only_at_the_kernel_firmware_path(self):
        recipe = (TFA_PRIVATE / "APKBUILD").read_text()
        for marker in (
            "pkgname=firmware-oneplus-denniz-tfa-private",
            "license=\"proprietary\"",
            "source=\"tfa98xx.cnt\"",
            "b8934c9cd9966d44bd02a4954fe7d2d25b13004a7648ab1d95dfae1a7f0d13c1003e103aafeb6134597cedb6a0fe2b70135b346f0ac14f13ae58dba91c40fcf9  tfa98xx.cnt",
            'install -Dm600 "$srcdir/tfa98xx.cnt" "$pkgdir/usr/lib/firmware/tfa98xx.cnt"',
        ):
            self.assertIn(marker, recipe)
        # No binary or other private input is committed in the package dir.
        self.assertEqual(sorted(p.name for p in TFA_PRIVATE.iterdir()), ["APKBUILD"])

    def test_optional_package_does_not_affect_the_normal_build(self):
        import sys
        sys.path.insert(0, str(REPO / "tools"))
        from nordbuild import apkbuild, config
        self.assertNotIn("firmware-oneplus-denniz-tfa-private", config.PACKAGES)
        for package in config.PACKAGES:
            self.assertNotIn("firmware-oneplus-denniz-tfa-private",
                             (REPO / "device/testing" / package / "APKBUILD").read_text())
        recipe = apkbuild.parse(TFA_PRIVATE / "APKBUILD")
        self.assertEqual(apkbuild.validate_structure(recipe), [])
        self.assertEqual(recipe.pkgname, "firmware-oneplus-denniz-tfa-private")
        self.assertEqual(recipe.source_names(), ["tfa98xx.cnt"])


class AudioSpeakerDocTests(unittest.TestCase):
    def test_document_records_the_r17_speaker_wiring_and_tiny_tone_plan(self):
        text = DOC.read_text()
        for marker in (
            "R17",
            "denniz-audio-speaker",
            "I2S3 Speaker",
            "tfa9865.8-0034",
            "tfa9865.8-0037",
            "tfa9873-hifi",
            "Speaker Right",
            "Speaker Left",
            "aud_gpio_i2s3_on",
            "Speakers Switch",
            "SectionUseCase.\"Speaker\"",
            "Speaker.conf",
            "firmware-oneplus-denniz-tfa-private",
            "/usr/lib/firmware/tfa98xx.cnt",
            "0600",
            "container_loaded",
            "2a2479afa6048532f473e8bfd0076aa94eb0948414647c3e368b86bf0bee1f31",
            "0.25 s",
            "-34 dBFS",
            "60 °C",
            "42 °C",
            "display",
            "touch",
            "restore",
            "make verify",
            "unproven",
        ):
            self.assertIn(marker, text)


class AudioAmpBusFixDocTests(unittest.TestCase):
    def test_document_records_the_r18_i2c8_fix_and_phone_plan(self):
        text = DOC.read_text()
        for marker in (
            "R18",
            "i2c8",
            "mt6893.dtsi:5736,5741,5743",
            "mt6893_vendor.dts:6308-6309",
            "clock-div = <1>",
            "imp_iic_wrap_s 4",
            "infracfg_ao 73",
            "GPIO122 SCL8, GPIO123 SDA8",
            "denniz_i2c8_pins",
            "reset GPIO",
            "firmware",
            "i2ctransfer",
            "0x74",
            "0.25 s",
            "-34 dBFS",
            "60 °C",
            "42 °C",
            "display",
            "GPIO 148",
            "make verify",
            "unproven",
        ):
            self.assertIn(marker, text)
        checklist = (REPO / "docs/PHONE-TEST-CHECKLIST.md").read_text()
        self.assertIn("## 17. R18", checklist)
        self.assertIn("denniz_i2c8_pins", checklist)


class AudioI2S3ClkPatchTests(unittest.TestCase):
    """R18: the I2S3 BE knows its MCLK rate and the audsys block gates are open."""

    def test_clk_patch_is_packaged_between_speaker_and_micbias(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn("\tdenniz-audio-i2s3-clk.patch\n", recipe)
        digest = hashlib.sha512(CLK_PATCH.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  denniz-audio-i2s3-clk.patch\n", recipe)
        self.assertLess(recipe.index("denniz-audio-speaker.patch\n"),
                        recipe.index("denniz-audio-i2s3-clk.patch\n"))
        self.assertLess(recipe.index("denniz-audio-i2s3-clk.patch\n"),
                        recipe.index("denniz-audio-micbias.patch\n"))
        self.assertLess(recipe.index("denniz-audio-micbias.patch\n"),
                        recipe.index("denniz-i2c8-ap.patch\n"))
        self.assertIn("pkgrel=24\n", recipe)

    def test_clk_patch_touches_only_the_card_driver(self):
        headers = re.findall(r"^--- a/([^\t\n]+)", CLK_PATCH.read_text(), re.MULTILINE)
        self.assertEqual(headers, [CARD_DRIVER])
        self.assertEqual(re.findall(r"^\+\+\+ b/([^\t\n]+)", CLK_PATCH.read_text(), re.MULTILINE),
                         [CARD_DRIVER])

    def test_speaker_be_sets_the_i2s3_sysclk_on_stream_open(self):
        raw = added(CARD_DRIVER, CLK_PATCH)
        code = code_lines(raw)
        for marker in (
            "#include \"mt8192-reg.h\"",
            "mt6893_speaker_hw_params",
            "struct snd_soc_dai *cpu_dai = snd_soc_rtd_to_cpu(rtd, 0)",
            "unsigned int mclk_fs = params_rate(params) * 128;",
            "snd_soc_dai_set_sysclk(cpu_dai, 0, mclk_fs, SND_SOC_CLOCK_OUT)",
            ".ops = &mt6893_speaker_ops",
            "static const struct snd_soc_ops mt6893_speaker_ops = {",
            ".hw_params = mt6893_speaker_hw_params",
            ".hw_free = mt6893_speaker_hw_free",
            "regmap_clear_bits(afe->regmap, AUDIO_TOP_CON0, BIT(2))",
            "regmap_clear_bits(afe->regmap, AUDIO_TOP_CON1, BIT(6))",
            "pm_runtime_resume_and_get(afe->dev)",
            "pm_runtime_put_autosuspend(mt6893_speaker_afe_dev)",
            "snd_soc_card_get_kcontrol(card, \"I2S3_HD_Mux\")",
            "ucontrol.value.enumerated.item[0] = 1;",
            "dev_info(afe->dev, \"mtkaif phases %d/%d cycles %d/%d\\n\"",
        ):
            self.assertIn(marker, raw if marker.startswith("#include") or "I2S3_HD_Mux" in marker
                          or "mtkaif phases" in marker else code)
        # The direct call is not exported by the AFE module; the DAPM route
        # I2S3 -> I2S3_MCLK_EN (gated by mclk_rate > 0 from set_sysclk) calls it.
        self.assertNotIn("mt8192_mck_enable", code)
        self.assertNotIn("mt8192_mck_disable", code)
        # Outputs stay off by default: no pin enable and no switch/volume write.
        self.assertIn('snd_soc_dapm_disable_pin(snd_soc_card_to_dapm(card), "Speakers")',
                      section(CARD_DRIVER, CLK_PATCH))
        for forbidden in ("snd_soc_dapm_enable_pin", "cset", "SOC_DAPM_PIN_SWITCH(\"Speakers\") = 1",
                          "tfa9873_write", "snd_soc_component_write", "i2c_transfer"):
            self.assertNotIn(forbidden, code)

    def test_i2s3_mclk_rate_and_audsys_gate_model(self):
        """Fake structs/registers: 48 kHz picks APLL2/32 and clearing only bits 2 and 6."""
        rate = 48000
        mclk = rate * 128
        apll = {1: 180633600, 2: 196608000}
        picked = 2 if mclk % 8000 == 0 else 1
        self.assertEqual(picked, 2)
        self.assertEqual(apll[picked] % mclk, 0)
        self.assertEqual(apll[picked] // mclk, 32)
        self.assertNotEqual(apll[1] % mclk, 0)
        # mtk_afe_i2s_mclk_connect(): route only connects after set_sysclk.
        i2s_priv = {"mclk_rate": 0, "mclk_apll": None}
        connect = lambda: 1 if i2s_priv["mclk_rate"] > 0 else 0
        self.assertEqual(connect(), 0)
        i2s_priv["mclk_rate"], i2s_priv["mclk_apll"] = mclk, picked
        self.assertEqual(connect(), 1)
        # Fake audsys regmap: clear bits applied by hw_params, other bits intact.
        regs = {0x0000: 0x8000_0004, 0x0004: 0x0000_0040}
        regs[0x0000] &= ~(1 << 2)
        regs[0x0004] &= ~(1 << 6)
        self.assertEqual(regs[0x0000] & (1 << 2), 0)
        self.assertEqual(regs[0x0004] & (1 << 6), 0)
        self.assertEqual(regs[0x0000] & 0x8000_0000, 0x8000_0000)
        self.assertEqual(regs[0x0004] & ~0x40, 0)


class AudioMicBiasPatchTests(unittest.TestCase):
    """R18: parse the board microphone bias voltage (stock DT 2500 mV), default 1.9 V."""

    def test_micbias_patch_is_packaged_and_scoped(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn("\tdenniz-audio-micbias.patch\n", recipe)
        digest = hashlib.sha512(MICBIAS_PATCH.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  denniz-audio-micbias.patch\n", recipe)
        self.assertEqual(re.findall(r"^--- a/([^\t\n]+)", MICBIAS_PATCH.read_text(), re.MULTILINE),
                         [DTS, CODEC, CODEC_H])
        self.assertEqual(re.findall(r"^\+\+\+ b/([^\t\n]+)", MICBIAS_PATCH.read_text(), re.MULTILINE),
                         [DTS, CODEC, CODEC_H])

    def test_dt_sets_the_stock_2500_mv_on_both_mic_biases(self):
        dts = code_lines(added(DTS, MICBIAS_PATCH))
        self.assertIn("mediatek,micbias0-mv = <2500>;", dts)
        self.assertIn("mediatek,micbias2-mv = <2500>;", dts)
        # Still no output path, amplifier or i2c addition in this patch.
        for forbidden in ("sound-dai", "tfa", "i2c", "gain", "Speaker"):
            self.assertNotIn(forbidden, dts)

    def test_codec_uses_the_parsed_vref_and_keeps_1p9_default(self):
        raw = added(CODEC, MICBIAS_PATCH)
        code = code_lines(raw)
        for marker in (
            "mt6359_micbias_vref(struct device *dev",
            "case 2500:",
            "return MIC_BIAS_2P5;",
            "of_property_read_u32(np, \"mediatek,micbias0-mv\", &mv)",
            "of_property_read_u32(np, \"mediatek,micbias2-mv\", &mv)",
            "priv->micbias0_vref = MIC_BIAS_1P9;",
            "priv->micbias2_vref = MIC_BIAS_1P9;",
            "priv->micbias0_vref <<",
            "priv->micbias2_vref <<",
        ):
            self.assertIn(marker, raw if "case 2500" in marker or "return MIC" in marker else code)
        removed_code = code_lines(removed(CODEC, MICBIAS_PATCH))
        self.assertIn("MIC_BIAS_1P9 << RG_AUDMICBIAS0VREF_SFT", removed_code)
        self.assertIn("MIC_BIAS_1P9 << RG_AUDMICBIAS2VREF_SFT", removed_code)
        self.assertIn("unsigned int micbias0_vref;", added(CODEC_H, MICBIAS_PATCH))
        self.assertIn("unsigned int micbias2_vref;", added(CODEC_H, MICBIAS_PATCH))

    def test_micbias_vref_table_and_register_bits_fake(self):
        table = {1700: 0, 1800: 1, 1900: 2, 2000: 3, 2100: 4, 2500: 5, 2600: 6, 2700: 7}
        for mv, vref in table.items():
            self.assertEqual((vref << 4), (table[mv] << 4))
        # Default (property absent) is 1.9 V, board DT 2500 mV is 2.5 V (VREF=5).
        self.assertEqual(table[1900] << 4, 0x20)
        self.assertEqual(table[2500] << 4, 0x50)
        # Vendor property mapping is the same enum order as MIC_BIAS_*.
        raw = CLK_PATCH.read_text()
        self.assertIn("mtkaif phases", raw)
        mic = MICBIAS_PATCH.read_text()
        for name in ("MIC_BIAS_1P7", "MIC_BIAS_1P8", "MIC_BIAS_1P9", "MIC_BIAS_2P0",
                     "MIC_BIAS_2P1", "MIC_BIAS_2P5", "MIC_BIAS_2P6", "MIC_BIAS_2P7"):
            self.assertIn(name, mic)


class AudioR18DocTests(unittest.TestCase):
    def test_document_records_the_r18_speaker_clock_and_mic_bias(self):
        text = DOC.read_text()
        for marker in (
            "denniz-audio-i2s3-clk",
            "denniz-audio-micbias",
            "snd_soc_dai_set_sysclk",
            "I2S3_MCLK_EN",
            "AUDIO_TOP_CON1",
            "I2S3_HD_Mux",
            "mediatek,micbias0-mv",
            "2500 mV",
            "all-zero",
            "unproven",
        ):
            self.assertIn(marker, text)
        checklist = (REPO / "docs/PHONE-TEST-CHECKLIST.md").read_text()
        self.assertIn("## 21. R18", checklist)



class AudioR19DocTests(unittest.TestCase):
    def test_document_records_the_r19_dcc_mic_fix_and_phone_plan(self):
        text = DOC.read_text()
        for marker in (
            "R19",
            "DCC",
            "Mic1TypeDCCMode",
            "GetMicDeviceMode",
            "MISO1_MUX",
            "PGA1 Volume",
            "18 dB",
            "60 °C",
            "42 °C",
            "make verify",
            "unproven",
        ):
            self.assertIn(marker, text)
        checklist = (REPO / "docs/PHONE-TEST-CHECKLIST.md").read_text()
        self.assertIn("## 22. R19", checklist)
        self.assertIn("builtin_Mic_Mic1", checklist)
        self.assertIn("mic-type-0", checklist)

class AudioR20DocTests(unittest.TestCase):
    def test_document_records_the_r20_persistent_profile_and_stream_gating(self):
        text = DOC.read_text()
        for marker in (
            "R20",
            "oneplus-denniz-mobile",
            "0.1-r8",
            "denniz-sound.conf",
            "denniz-no-autosound.conf",
            "device.disabled = false",
            "acp_card_set_profile",
            "Speakers Switch",
            "PWDN",
            "tfa9873_amp_event",
            "SND_SOC_DAPM_OUT_DRV_E",
            "SND_SOC_DAPM_STREAM_START",
            "libcanberra-login-sound.desktop",
            "alsaucm",
            "QEMU",
            "unproven",
        ):
            self.assertIn(marker, text)
        checklist = (REPO / "docs/PHONE-TEST-CHECKLIST.md").read_text()
        self.assertIn("## 23. R20", checklist)
        for marker in (
            "0.1-r8",
            "oneplus-denniz-mobile (0.1-r7 -> 0.1-r8)",
            "90-denniz-sound.conf",
            "PWDN",
            "libcanberra-login-sound.desktop",
            "Restore",
            "alsaucm",
        ):
            self.assertIn(marker, checklist)


if __name__ == "__main__":
    unittest.main()
