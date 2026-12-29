# Audio bring-up on the OnePlus Nord 2 5G (DN2103, denniz)

Status: **R14 is installed and booted on the phone (2026-12-29): kernel
`7.3.3-r15`, mobile `0.1-r4`, `Playback_1`/`Capture_1` enumerate, UCM parses and
applies, and the 1 s mute-only playback opened cleanly with all output muxes
`Open`. The 1 s AIN0 mic capture exited 0 but returned an all-zero WAV, so the
capture path is not yet proven to carry microphone audio; speakers remain
unrouted and need the TFA9874 driver plus `tfa98xx.cnt`.** R12 had no sound
card; R13 added the card and codec modalias autoload. **R15 (offline only,
2026-12-29) adds the missing MTKAIF protocol 2 + MISO phase calibration in the
machine driver and selects the analog mic type (ACC) in DT (`denniz-audio-mic`
patch, linux `pkgrel=16`); phone not touched, non-zero capture still unproven.**
This note records the real hardware, what the mainline/fork kernel and packages
have, what was changed locally, and the supervised phone test results.

## 1. Hardware

Vendor evidence is from the pinned OnePlus open-source trees already used for
touch/display:

- **OP-R**: [OnePlusOSS/android_kernel_oneplus_mt6893][opr] at `LOCAL-ARTIFACT-DIGEST`
- **OP-T-mod**: [OnePlusOSS/android_vendor_mediatek_kernel_modules_mt6893][opt] at `LOCAL-ARTIFACT-DIGEST`

The board is project `20817` (match projects `20817 20827 20831`, OP-R
`arch/arm64/boot/dts/mediatek/oplus6893/20817/common/20817_common.dtsi:18`), and
`oplus6893_20817.dts:30` includes the audio overlay. The stock LK `stock.dtbtable`
only has the base DT (`speaker_amp@34` on i2c6, no TFA/FSA nodes); the overlay and
vendor driver are the authoritative board configuration.

| Part | Wiring and evidence |
| --- | --- |
| SoC audio | MT6893 AFE, `audio@11210000` / `mt6885-sound` (vendor), matched by mainline `mt8192-afe-pcm.c:2349` as `mediatek,mt6893-audio` (AFE driver is `CONFIG_SND_SOC_MT8192`) |
| PMIC codec | MT6359/MT6359P (`mt6893.dtsi:1794`, MFD cell `mt6359-sound` in `drivers/mfd/mt6397-core.c:247`). MT6360 is the charger/sub-PMIC, not the audio codec. MT6359 carries the ADCs/DACs, microphone bias, headphone/lineout and ACCDET; accdet defaults: mic-vol 8, mic-mode 2 (vendor `oplus6893_common.dtsi:482-509`) |
| Speaker amplifiers | Two **NXP TFA9874** on **i2c8**, both on **AFE I2S3** (`oplus,speaker-i2s-id = <3>`): `tfa98xx@34` at 0x34, reset GPIO 111, `tfa_channel = 1`, range 5000–8000 mΩ; `tfa98xx@37` at 0x37, reset GPIO 148, `tfa_channel = 0` (OP-R `oplus6893_20817_audio_extend.dtsi:2-32`). The vendor driver detects TFA9874 as ID `0x74` (OP-T-mod `.../audio/tfa98xx/tfa98xx.c:5092`) and builds with `CONFIG_TFA9874_NONDSP_STEREO` (`:41`) |
| Speakers / earpiece | Two amplifiers = stereo loudspeakers (earpiece/top and loudspeaker/bottom). Android policy lists `Speaker` and `Earpiece` with no separate codec path (`oneplus-denniz/.../audio_policy_configuration.xml:33,76-90`); the vendor sound card only attaches the two TFA98xx as the I2S3 speaker-codec pair (OP-T-mod `.../audio/driver/audio_extend_drv.c:216-237`, OP-R `sound/soc/mediatek/mt6885/mt6885-mt6359.c:1173-1242`) |
| Microphones | `Built-In Mic` and `Built-In Back Mic` in the same audio policy (`:33-35,116-125`); bias/ADC through MT6359 (`mt6359_snd` has micbias0/2 = 2500 mV in `stock0.dts`; mainline codec DT child is `sound/soc/codecs/mt6359.c:2868`) |
| Headset | **No 3.5 mm jack** (GSMArena/Wikipedia spec for Nord 2 5G). Wired headsets are USB-C analog through **FSA4480** on **i2c8@42**, `hs-det-gpio` GPIO 54 (`oplus6893_20817_audio_extend.dtsi:40-51`, replacing the i2c6 node in `oplus6893_common.dtsi:372-387`). Mainline has a Type-C mux driver, compatible `fcs,fsa4480` (`drivers/usb/typec/mux/fsa4480.c:345`), not the vendor `qcom,fsa4480-i2c` codec-switch driver; no Type-C role/analog-audio path is configured in this port |

## 2. What mainline 7.x / this fork supports

Kernel base: MT6891-Mainline `LOCAL-ARTIFACT-DIGEST`, version 7.3.3
(`device/testing/linux-oneplus-denniz/APKBUILD`).

| Item | State | Evidence |
| --- | --- | --- |
| MT6893 AFE platform | Present; compatible `mediatek,mt6893-audio` | `sound/soc/mediatek/mt8192/mt8192-afe-pcm.c:2348-2349` |
| MT6359 codec | Present and enabled only when `CONFIG_SND_SOC_MT6359` is set; depends on `MTK_PMIC_WRAP`; needs an `audio-codec` child under the PMIC node | `sound/soc/codecs/mt6359.c:2862-2915`, `sound/soc/codecs/Kconfig:2849`, `drivers/mfd/mt6397-core.c:247` |
| MT6359 accdet | Present (`SND_SOC_MT6359_ACCDET`), defaults match the vendor ACCDET values | `sound/soc/codecs/mt6359-accdet.c:543-670`, `Kconfig:2856` |
| MT6893 machine card | **Only the Xiaomi chopin card**: `mediatek,mt6893-mt6359` → two CS35L41 on i2c6 0x40/0x42, Kconfig selects `SND_SOC_CS35L41_I2C`; MT6359 mic path not wired | `sound/soc/mediatek/mt8192/mt6893-mt6359.c:3-12,355-357`; `sound/soc/mediatek/Kconfig:300-310` |
| TFA9874 | **No mainline driver.** `tfa989x` only matches TFA9890/9895/9897 (`tfa989x.c:406-409`, revisions `:50-52`); `tfa9879` is another part; current mainline `tfa9865.c` requires family `0x98`/revision `0x66` (`:52-53,384`), not TFA9874 (`0x74`). Vendor driver needs the calibration/DSP container `/odm/firmware/tfa98xx.cnt` (`tfa98xx.c:112-117`, `tfa_init.c:887-970`) which is not in the pmOS firmware package | `sound/soc/codecs/tfa989x.c`, `tfa9879.c`; OP-T-mod paths above |
| Speaker amp init | **Risky without vendor firmware/calibration.** The chopin card uses Cirrus boost/register settings; TFA9874 init and speaker calibration are vendor-specific. Writing wrong boost/DSP values can damage a speaker | `docs/R6-MOBILE.md:77`; `tfa_init.c:887-970`; `tfa98xx.c:3770-3784` |

## 3. What this port has today

- `docs/R6-MOBILE.md:23,70,77,171`: PipeWire/WirePlumber are installed for Bluetooth
  and USB audio only; **no internal speaker or microphone**; the chopin card is not
  built; `aplay -l` normally shows no card.
- `docs/DEVICE-WIKI.md:59`: no usable ALSA card or audio endpoint.
- `device/testing/linux-oneplus-denniz/denniz_defconfig`: `CONFIG_SND_SOC=m`,
  `CONFIG_SND_SOC_MT8192=m`, USB audio modules; **no** `CONFIG_SND_SOC_MT6359`,
  `SND_SOC_MT6359_ACCDET`, `SND_SOC_MT6893_MT6359`, CS35L41 or TFA driver.
- `device/testing/linux-oneplus-denniz/denniz.patch`'s board DTS was generated from
  chopin and contains the **wrong** audio hardware: a `sound` node with
  `mediatek,mt6893-mt6359`, `speaker_amp@34`, `cs35l41@40/@42` on i2c6,
  `et7480@42` on i2c9, and a legacy root `accdet` with `et7480-i2c-handle`; i2c6,
  i2c8 and i2c9 are all `status = "disabled"`. The real TFA9874/FSA4480 are on i2c8.
- `device/testing/oneplus-denniz-mobile/APKBUILD` has `alsa-utils`, PipeWire and
  `postmarketos-base-ui-audio`; no ALSA UCM package/config for denniz.

## 4. Smallest safe first step (implemented locally)

**Do not enable the chopin card or any TFA9874/I2S output.** It selects the wrong
amplifier driver, uses the wrong I2C bus and cannot work without the NXP driver and
its firmware container.

The first step is only the parts that are confidently correct from the vendor and
mainline sources:

1. Remove the borrowed chopin audio nodes from `mt6893-oneplus-denniz.dts`: the
   `sound` card, `speaker_amp@34`, both `cs35l41` nodes, `et7480@42`, the root
   vendor-style `accdet` node with its `et7480-i2c-handle`, and the copied
   `camera_main_two@37` that collides with TFA9874 at 0x37 on i2c8 (i2c8 stays
   disabled).
2. Add the empty `audio-codec` child under `&main_pmic`, which the mainline MT6359
   codec driver requires (`mt6359.c:2868`); mic types stay at their defaults (IDLE)
   until a card and UCM set them.
3. Enable `CONFIG_SND_SOC_MT6359=m` in `denniz_defconfig`. This probes the PMIC codec
   component but creates **no sound card yet** and drives no speaker. It keeps the
   wrong amplifier nodes out of the tree while the real work is designed.

Why this is the smallest safe step: it is a DT/defconfig correction validated by
compiling the DTB, touches no bus or amplifier, and removes a real hazard (a future
enable of the chopin card would program absent/incorrect CS35L41 settings).

### R13: minimal MT6359 card and codec autoload (installed and tested on the phone 2026-12-29)

`denniz-audio-card.patch` adds the smallest card that can bind the MT6893 AFE to
the MT6359 codec without touching any amplifier or audio pin:

- **Machine driver** `sound/soc/mediatek/mt8192/mt6893-mt6359-denniz.c`
  (`CONFIG_SND_SOC_MT6893_MT6359_DENNIZ=m`, depends on `SND_SOC_MT8192 &&
  MTK_PMIC_WRAP`, selects `SND_SOC_MT6359`): one backend DAI link `Primary Codec`
  with CPU DAI `ADDA` and codec `mt6359-sound` DAI `mt6359-snd-codec-aif1`.
  It reuses `mtk_soundcard_common_probe` and the MT8192 card pattern, but defines
  no front-end PCM, no DAPM routes, no jack, no I2S3/TFA9874/FSA4480 node, no
  pinctrl changes and no codec or AFE register accesses. There is **no user PCM**
  in this step; the BE-only link is an internal PCM, so userspace cannot start
  playback.
- **DT** (`mt6893-oneplus-denniz.dts` and the `afe: audio-controller` label in
  `mt6893.dtsi`): root `sound` node with compatible
  `mediatek,mt6893-mt6359-denniz`, `model = "mt6893_mt6359_denniz"` and
  `mediatek,platform = <&afe>`. The AFE node already owns the MT6893 audsys
  clock list (`aud_afe_clk`, `aud_dac_clk`, `aud_adc_clk`, `aud_adda6_adc_clk`,
  `top_mux_audio*`, `apll*`); the sound node adds no clocks and no pinctrl states.
  The existing PMIC `audio-codec` child stays, and i2c8 stays disabled.
- **Autoload by bus modalias**: `mt6359.c` gets
  `MODULE_ALIAS("platform:mt6359-sound")`, matching the platform modalias of the
  MT6359 MFD cell (`platform:mt6359-sound` on `/sys/bus/platform/devices/`); the
  card driver has an OF match table and `MODULE_DEVICE_TABLE(of, ...)` matching
  the DT compatible. No `/etc/modules-load.d` entry or package change is added.
  If coldplug does not load the modules on the phone, the next small change is a
  mobile-package `modules-load.d` entry; it is not claimed proven until tested.
- **Codec probe caveat**: binding the card runs the upstream
  `mt6359_codec_probe()` init sequence, which writes the codec's standard init
  registers (clock buffer, GPIO mode, short-circuit protection disable, ZCD) as
  on every MT6359 board. This card performs no register writes and sets no DAPM
  route, so DAC/HP/lineout outputs and all amplifiers remain off and silent.

Not reused: the chopin `mediatek,mt6893-mt6359` card (wrong CS35L41/i2c6
hardware), the MT8192/MT8195 RT/CS35L41 machine drivers (hardwired extra codecs),
and ASoC `simple-card`/`audio-graph-card` (MTK AFE cards use the
`mtk-soundcard-driver`/DPCM helpers and this keeps the first step minimal).

Offline checks done in a new build-host.example.invalid directory (`~/nord2-work/audio-card-build`): all
patches apply; `denniz_defconfig`, `olddefconfig`, `mt6893-mt6359-denniz.o`,
`mt6359.o` and the denniz DTB compile with no error and no new DT warning from
the sound node; the decompiled DTB sound node has the expected compatible/model
and `mediatek,platform = <0x282>` pointing at `/syscon@11210000/audio-controller`;
`mt6359.o` contains `alias=platform:mt6359-sound` and the card object contains
the compatible and codec DAI strings. `make test` passes. Not done: `make verify`,
QEMU, package build or any phone contact. `make verify` remains required before a
phone test because the kernel/DTB changed.

### R14: safe user PCM, AIN0 microphone capture route and UCM (installed and phone-tested 2026-12-29)

`denniz-audio-pcm.patch` (linux package `pkgrel=15`) extends the existing denniz
machine driver and board DTS; `oneplus-denniz-mobile` `pkgrel=4` adds the UCM
files and `alsa-ucm-conf` dependency. Card name stays
`mt6893_mt6359_denniz` with ALSA driver short name `mt6893_mt6359_d`.

**PCM design.** The machine driver keeps the one back end `Primary Codec`
(`ADDA` → `mt6359-sound`/`mt6359-snd-codec-aif1`) and adds two DPCM front ends:
`Playback_1` on AFE `DL1` and `Capture_1` on AFE `UL1` (both with the dummy FE
codec and `mtk_soundcard_common_{playback,capture}_ops`, `dynamic = 1`). PCM
constraints are 48 kHz and 1–2 channels; formats come from the existing AFE and
MT6359 DAI drivers (`S16_LE`/`S24_LE`/`S32_LE`). No extra back end, codec or
sample-rate matrix is added. `soc_probe` calls `mt8192_afe_gpio_init()` and the
sound node gains only the six SoC-to-PMIC audio interface pinctrl states
(`aud_clk_mosi_off/on`, `aud_dat_mosi_off/on`, `aud_dat_miso_off/on`). No
amplifier GPIO, I2C write, TFA9874/FSA4480 node or I2S3 link is enabled.

**Safe DAPM routes.** The only machine DAPM route is capture-only:
`SND_SOC_DAPM_MIC("Built-In Mic")` → `AIN0` (`{ "AIN0", NULL, "Built-In Mic" }`),
which uses MT6359 micbias0 (mainline event sets 1.9 V) and `PGA_L`/`ADC_L`.
There are deliberately **no** machine routes to `Receiver`, `Headphone`,
`LINEOUT`, `I2S3` or any speaker amp, and no output pin switches. The earpiece
and bottom loudspeaker are both driven by the two TFA9874 amplifiers on I2S3
(section 1), so the MT6359 internal receiver is not a safe wired earpiece path;
earpiece/downlink stays silent until the TFA9874 driver and container exist.
`Playback_1` is therefore a **mute-only** PCM: AFE `DL1` reaches the MT6359
digital AIF1 only when UCM enables the AFE matrix, and the codec's HP/RCV/LOL
muxes remain `Open`, so no analogue DAC/output buffer is routed; no MTKAIF calibration or protocol override is performed (both sides use the default
protocol 1); this is left for a measured step.

**ALSA UCM.** Installed by the mobile package as
`/usr/share/alsa/ucm2/conf.d/mt6893_mt6359_d/mt6893_mt6359_denniz.conf` with the
verb file at `/usr/share/alsa/ucm2/OnePlus/Denniz/HiFi.conf`. The directory uses
the ALSA driver short name `mt6893_mt6359_d` (the 15-character truncation of
`mt6893_mt6359_denniz`) and the file uses the stable card long name. Verb `HiFi`
keeps `HP Mux`, `RCV Mux` and `LOL Mux` at `Open`; device `Mute Playback`
(`hw:${CardId},0`) enables only `ADDA_DL_CH1 DL1_CH1` and
`ADDA_DL_CH2 DL1_CH2`; device `Mic` (`hw:${CardId},1`, 1 channel) enables
`UL1_CH1 ADDA_UL_CH1`, `ADDA_UL_Mux MTKAIF`, `MISO0_MUX UL1_CH1`,
`AIF Out Mux Normal Path`, `UL_SRC_MUX AMIC`, `PGA_L_Mux AIN0` and
`ADC_L_Mux Left Preamplifier`. No UCM sequence selects `Audio Playback`,
`Voice Playback` or any `Speaker`/`Earpiece` route.

**Offline checks (build-host.example.invalid, 2026-12-29).** Built in the new directory
`~/nord2-work/audio-pcm-build` reusing the existing `~/nord2-work/audio-card-build/linux`
tree and cross toolchain (no tree copy); the temporary tree edits were restored
and the build directory cleaned afterwards. The patch applies after
`denniz-audio-card.patch`; `mt6893-mt6359-denniz.o` and the denniz DTB compile
with no error and no new DT warning from the sound node; the decompiled DTB
sound node has the six pinctrl states with phandles `0xc7`–`0xcc` and the
unchanged compatible/model/platform. The object contains `Playback_1`,
`Capture_1`, `Built-In Mic` and `mt6359-snd-codec-aif1`. `make test` passes.
UCM files are checked structurally; `alsaucm` on build-host.example.invalid could not open a card to
prove the config on hardware. Not done: `make verify`, QEMU, package build,
install, flash or any phone contact. `make verify` and a QEMU package
upgrade/boot check remain required before the phone because kernel/DTB and the
mobile package changed.

**What is safe vs still silent.** Safe to try first under supervision: opening
the mute-only playback PCM (no sound expected) and the AIN0 microphone capture
path (short recording, expect some signal or noise). Still silent: speakers,
earpiece, headphone/lineout, USB-C analog headset; no TFA9874 driver,
`tfa98xx.cnt`, I2S3, amplifier GPIO or I2C access. `Mute Playback` must never
produce audible sound; any sound, pop, buzz, heat or I2C/asoc error is a stop.

**Supervised phone test plan (ran on 2026-12-29 under separate owner approvals;
result below).** Preconditions: owner present, phone out of case
on a non-flammable surface, cool start below 40 °C SoC and 35 °C battery, R13
rollback packages/recovery retained. **Stop limits: any SoC zone ≥ 60 °C or
battery ≥ 42 °C**, +10 °C from start, >5 °C/s rise, unreadable/frozen sensor,
SSH loss over 15 s, any kernel warning/oops, any I2C/PMIC/codec/ASoC error, log
flood, unexpected reset, swelling, smell or unusual heat. On any stop: do not
write, unplug USB first, use the established recovery route; never a plain
`reboot`.

1. **Read-only pass** after an owner-approved image (kernel `7.3.3-r15`,
   mobile `0.1-r4`): `cat /proc/asound/cards` (same `mt6893_mt6359_denniz` /
   `mt6893_mt6359_d`), `cat /proc/asound/pcm` and `aplay -l`/`arecord -l`
   (expect playback `hw:0,0` and capture `hw:0,1`), DT `sound` pinctrl-names,
   i2c8 still `disabled`, `lsmod`, dmesg (no error), `amixer -c 0 contents`
   (read-only; HP/RCV/LO muxes Open), thermal zones, and listen for complete
   silence. Do not write mixer controls, do not play audio; stop if any control
   or node differs.
2. **Tiny test** only with a separate explicit OK: keep `denniz-ui` and thermal
   status open, no USB role change. First test the mute-only PCM with a quiet
   1 s, 48 kHz 2-channel tone or silence via `hw:0,0` (or UCM `Mute Playback`)
   and confirm **no sound at all** from either speaker/earpiece; any sound is a
   stop and rollback. Only if that is silent and temperatures are flat, test
   the UCM `Mic` capture path with one 3 s `arecord -D hw:0,1 -f S16_LE -r 48000
   -c 1` recording to a temp file, inspect/record level on the phone without
   routing to speakers, and stop on noise-with-heat or any error. Never select
   `HP Mux`/`RCV Mux`/`LOL Mux` playback or any `Speaker`/`Earpiece` device;
   no `tfa98xx` or `i2c8` access, no module forcing. Total audible-risk test
   ≤10 s; rollback if limits are crossed.

**Still unproven risks.** The exact AIN0-to-main-mic/back-mic wiring, micbias voltage
(mainline `MIC_BIAS_0` event sets 1.9 V, while the vendor DT asks 2500 mV),
`mic-type-0/1/2` defaults (`IDLE`) and PGA/ADC gain are not measured; the back
mic (AIN2/AIN3, micbias2) is not routed. No MTKAIF calibration or protocol 2
setup is done, so capture may be silent, noisy or phase-wrong even if DAPM
powers the path. The phone test confirmed the whole capture chain opens but
returns zeros. `Playback_1` stays mute and the output muxes remained `Open` in
the phone test, but audible silence could not be listened to remotely. QEMU
and `make verify` passed; neither proves the phone audio hardware.

### Result of the R14 phone install, enumeration and tiny test, 2026-12-29

R14 build `EXAMPLE-BUILD-ID`, kernel build `Tue Dec 29 04:02:06 UTC 2026`,
packages `7.3.3-r15` / `0.1-r4`, phone recovery image `801ae24f…`; full session
table in [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 14.

- `/proc/asound/cards`: card 0 `[mt6893mt6359den]` `mt6893_mt6359_d -
  mt6893_mt6359_denniz`; `/proc/asound/pcm`: `00-00: Playback_1 (playback 1)`,
  `00-01: Capture_1 (capture 1)`; `aplay -l` shows card 0 device 0 and
  `arecord -l` card 0 device 1.
- `lsmod`: `mt6893_mt6359_denniz`, `snd_soc_mt8192_afe`, `snd_soc_mt6359`,
  `snd_soc_mtk_common` and core ALSA autoloaded. UCM files installed at
  `mt6893_mt6359_d/mt6893_mt6359_denniz.conf` and `OnePlus/Denniz/HiFi.conf`.
- DT `sound` has compatible `mediatek,mt6893-mt6359-denniz`, model
  `mt6893_mt6359_denniz` and six `pinctrl-names`; i2c8 `disabled`; no amplifier
  message in dmesg.
- Read-only mixer: outputs `Open`/off, including `ADDA_DL_CH1 DL1_CH1`,
  `ADDA_DL_CH2 DL1_CH2`, `UL1_CH1 ADDA_UL_CH1`, `PGA_L_Mux` `None` and
  `ADC_L_Mux` `Idle`.
- **Mute Playback**: `alsaucm -b` with `set _verb HiFi` + `set _enadev 'Mute
  Playback'` applied `ADDA_DL_CH1 DL1_CH1` and `ADDA_DL_CH2 DL1_CH2` on while
  `HP Mux`/`RCV Mux`/`LOL Mux` stayed `Open`; `aplay -D hw:0,0 -f S16_LE -r
  48000 -c 2 -d 1 /dev/zero` exited 0; no dmesg error. Output muxes and mux
  bits were restored off afterwards. Audible silence was not listened to
  remotely.
- **Mic**: UCM applied `UL1_CH1 ADDA_UL_CH1` on, `ADDA_UL_Mux MTKAIF`,
  `MISO0_MUX UL1_CH1`, `AIF Out Mux Normal Path`, `UL_SRC_MUX AMIC`, `PGA_L_Mux
  AIN0`, `ADC_L_Mux Left Preamplifier`; `arecord -D hw:0,1 -f S16_LE -r 48000 -c
  1 -d 1 /tmp/nord2-example-16` exited 0 and wrote 96044 bytes (48000 frames). All
  48000 samples are zero (min/max/dc 0, RMS 0): no microphone signal captured.
  No error or warning in dmesg. Mixer restored off after the test.
- **UCM quirk found:** separate `alsaucm -c mt6893_mt6359_d set _enadev ...`
  processes returned `No such file or directory` and changed nothing; batch
  mode with `set _verb HiFi` in the same process applied the sequences, and
  `_disdev` reverted the csets only in a process where the device had been
  enabled (enable+disable in one batch).
- Temps stayed 30.5 °C battery, 38.9–40.3 °C SoC peak; no kernel warning, oops,
  I2C/ASoC error, SSH loss or unexpected sound.

Next blocker after R14: find why AIN0 capture returned zero samples; R15 below
addresses it, then the TFA9874 speaker amplifier driver and `tfa98xx.cnt`. Do
not enable the chopin card or route speakers.

### R15: MTKAIF protocol 2/calibration and analog mic type for AIN0 (offline only, 2026-12-29)

`denniz-audio-mic.patch` (linux package `pkgrel=16`, applied after
`denniz-audio-pcm.patch`) changes only the board DTS and the denniz machine
driver. Mobile `0.1-r4`, the UCM files and every output/speaker path are
unchanged. **Phone not touched**: no install, flash, push, reboot or full build.

**Root cause of the all-zero R14 capture.** R14's card bound MT6359 AIF1 to AFE
ADDA but left the MTKAIF link at protocol 1 with no calibration:

- The mainline MT6359 codec defaults `mtkaif_protocol` to
  `MT6359_MTKAIF_PROTOCOL_1` (`sound/soc/codecs/mt6359.h:4037-4039`; struct
  field zeroed in probe); its MTKAIF TX enable for protocol 1 writes
  `MT6359_AFE_ADDA_MTKAIF_CFG0 = 0x0000` and `MT6359_AFE_AUD_PAD_TOP = 0x3100`
  (`mt6359.c:150-161`). The MT8192 AFE for protocol 1 writes
  `AFE_AUD_PAD_TOP = 0x30` and `AFE_ADDA_MTKAIF_CFG0 = 0x0`
  (`mt8192-dai-adda.c:323-327`, `mt8192-dai-adda.c:426-433`).
- Every working MT6359 machine driver instead sets `MT6359_MTKAIF_PROTOCOL_2_CLK_P2`,
  sets `afe_priv->mtkaif_protocol = MTKAIF_PROTOCOL_2_CLK_P2`, and runs the
  phase calibration loop (phases 0–42) at BE init: mainline
  `mt8192-mt6359-rt1015-rt5682.c:150-305,307-323`, `mt8188-mt6359.c:551-560`,
  `mt8195-mt6359.c:318-328`; vendor OP-R `mt6885-mt6359.c:321-327`. Protocol 2
  needs the calibrated `mtkaif_chosen_phase[]`/`mtkaif_phase_cycle[]` to program
  clock inversion and MISO delay in `mtk_adda_mtkaif_cfg_event`
  (`mt8192-dai-adda.c:346-425`; vendor `mt6885-dai-adda.c:453-553`). Without
  protocol 2 + phase calibration the AFE ADDA RX receives no valid MISO frames
  from the codec, so UL1 DMA fills zeros — matching R14's 48000 of 48000
  exactly-zero samples.
- The analog/DAPM path was already sound: the codec has
  `AIN0 -> PGA_L -> ADC_L -> UL_SRC_MUX -> MISO0_MUX -> AIF1TX`
  (`mt6359.c:2464-2620`), `MIC_BIAS_0` enable/1.9 V setup in
  `mt_mic_bias_0_event` (`mt6359.c:1340-1388`), ADC clock generator in
  `mt_adc_clk_gen_event` (`mt6359.c:1265-1335`), and the R14 UCM set the muxes;
  dmesg showed no `invalid pga mux` error from `mt_pga_l_event`
  (`mt6359.c:1679-1695`) and no "no backend DAIs enabled" for `Capture_1`. Mic
  type only selects DCC/ECM bias and precharge refinements in
  `mt_mic_bias_0_event`/`mt_pga_l_event`; the DT default is IDLE
  (`mt6359.c:2884-2910`), so the DT now names the analog type explicitly. The
  vendor DT asks 2500 mV for micbias0/2 (`mt6893_vendor.dts:7411-7412`), while
  mainline uses 1.9 V (`mt6359.c:1374-1377`); that voltage difference is left
  unchanged and remains unproven for capture level (it cannot explain exact
  digital zeros).

**Change.** (1) The `Primary Codec` BE link gets
`.init = mt6893_mt6359_denniz_init`; that init calls
`mt6359_set_mtkaif_protocol(cmpnt_codec, MT6359_MTKAIF_PROTOCOL_2_CLK_P2)`,
sets `afe_priv->mtkaif_protocol = MTKAIF_PROTOCOL_2_CLK_P2`, and runs a ported
ADDA ch12 MISO calibration loop (phases 0–42, `mtkaif_chosen_phase[0/1]`,
`mtkaif_phase_cycle[0/1]`) using `mt6359_mtkaif_calibration_enable`,
`mt6359_set_mtkaif_calibration_phase`, `mt6359_mtkaif_calibration_disable`, AFE
`AFE_AUD_PAD_TOP` 0x38/0x39 and topckgen `CKSYS_AUD_TOP_CFG/MON`. Only the two
ADDA pinctrl states this board has (`aud_dat_miso_on`/`aud_dat_mosi_on` via
`MT8192_DAI_ADDA`) are requested; no ADDA6/ch34 states or clocks are touched.
The calibration uses only the codec MISO loopback and AFE pads, then resets the
RX FIFO and pads; it adds no output route, DAC/HP/RCV/LO mux, I2C access or
amplifier GPIO. (2) The `audio-codec` child under `&main_pmic` gains
`mediatek,mic-type-0 = <1>; /* ACC */` (analog microphone), matching upstream
analog-mic MT6359 boards (`mt8390-genio-common.dtsi:725`). No other DT change:
the decompiled DTB diff against R14 is exactly that one property. UCM and the
`Mute Playback` path are unchanged.

**Offline verification (build-host.example.invalid, 2026-12-29, `~/nord2-work/audio-mic-build`).** A fresh
copy of `kernel-dev/pristine` (b47fa6cd) in a reused build directory (no full
build); all 15 patches applied cleanly; `denniz_defconfig` and `olddefconfig`
succeeded; `mt6893-mt6359-denniz.o` and `mediatek/mt6893-oneplus-denniz.dtb`
compiled with exit 0 and no warning from the changed file (only the pre-existing
DT warnings). `nm -u` on the object shows the new undefined refs
`mt6359_set_mtkaif_protocol`, `mt6359_mtkaif_calibration_enable`,
`mt6359_mtkaif_calibration_disable`, `mt6359_set_mtkaif_calibration_phase`,
`regmap_read`, `regmap_update_bits_base`; strings include the calibration
failure message, `MT6359_MTKAIF_PROTOCOL_2_CLK_P2` and
`MTKAIF_PROTOCOL_2_CLK_P2`; no `Speaker`/`Headphone`/`Receiver`/`tfa` strings.
The decompiled DTB has `audio-codec/mediatek,mic-type-0 = <0x01>` and an
unchanged sound node (six pinctrl states, same compatible/model/platform).
`make test` passes with the new offline checks. Not done: full kernel/Image
build, package build, `make verify`, QEMU, or any phone contact. `make verify`
and a QEMU package-upgrade/boot check remain required before the phone because
the kernel module/DTB and linux package changed (AGENTS.md).

**Phone test plan (requires separate owner OK; phone not touched in this
change).** Preconditions and stop limits as in R14: owner present, phone out of
its case on a non-flammable surface, cool start below 40 °C SoC / 35 °C battery,
R14 rollback packages and recovery image (`r14-boot.img` `801ae24f…`, section
14) retained. **Stop limits: any SoC zone ≥ 60 °C or battery ≥ 42 °C**, +10 °C
from start, >5 °C/s rise, unreadable/frozen sensor for 10 s, SSH loss over 15 s,
any kernel warning/oops, any I2C/PMIC/codec/ASoC error, log flood, unexpected
reset, swelling, smell or unusual heat. On any stop: do not write, unplug USB
first, use the established recovery route; never a plain `reboot`.

1. **Read-only pass** after an owner-approved R15 image (kernel `7.3.3-r16`,
   mobile `0.1-r4`): `cat /proc/asound/cards`, `/proc/asound/pcm`,
   `aplay -l`/`arecord -l`, `lsmod`, `amixer -c 0 contents` (read-only; all
   output muxes still `Open`/off), thermal zones, and dmesg. Expect the same
   card and PCMs, `mt6359`/`mt6893_mt6359_denniz` loaded, the MTKAIF calibration
   at card bind with **no** `test fail`/`invalid pga mux`/ASoC error line, no
   I2C/PMIC error, and `audio-codec/mediatek,mic-type-0` present in the DT
   (e.g. `od -An -tx1 /sys/firmware/devicetree/base/.../audio-codec/mediatek,mic-type-0`
   shows `00 00 00 01`). Listen for complete silence; stop if any node, mixer
   control or error differs. No mixer writes or playback in this pass.
2. **Tiny capture test** only with a separate explicit OK: keep `denniz-ui` and
   thermal status open; use the same batch UCM enable as R14 (`alsaucm -b` with
   `set _verb HiFi` and `set _enadev 'Mic'`) and record one 1 s mono 48 kHz file
   with `timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-19`.
   Inspect the level on the phone without routing to any speaker: count
   non-zero samples and min/max/dc (for example
   `od -An -v -t d2 -j 44 /tmp/nord2-example-19 | awk '{for(i=1;i<=NF;i++){if($i!=0)n++; if($i<mn||!c){mn=$i;mx=$i;c=1} if($i>mx)mx=$i}} END{print "nonzero="n,"min="mn,"max="mx}'`).
   Expected: non-zero samples with plausible quiet-room levels (not all zeros);
   if still all-zero, stop, keep the dmesg and mixer dump, and do not guess
   more. Restore the UCM device off and the mixer state afterwards. Never
   select `HP Mux`/`RCV Mux`/`LOL Mux` playback, any `Speaker`/`Earpiece`
   device, `tfa98xx`/`i2c8`, or play the recording to a speaker. Rollback if
   limits are crossed: apk downgrade linux to `7.3.3-r15` (mobile stays
   `0.1-r4`) and restore the R14 recovery image if needed.

**What remains unproven.** That the MTKAIF calibration converges on this board
and that `Capture_1` now returns non-zero microphone audio (only a phone test
proves it; offline proves compile/DT only). Hardware micbias at 1.9 V versus
the vendor's 2500 mV request, ACC versus an ECM/DCC mic type, the default
0 dB PGA gain (`PGA1 Volume`), mic quality/noise, and back-mic AIN2/AIN3 are
not measured. Audible silence of `Mute Playback` was not listened to remotely.
Speakers/earpiece/headphone/USB-C headset remain silent; no TFA9874 driver or
`tfa98xx.cnt`. No QEMU boot, `make verify`, full kernel build, package build,
install or phone contact was done. Stop and rollback on any unexpected sound,
error, warning or thermal rise.

### Next steps after R13 (R14 adds the user PCMs and UCM; this list is still open)

1. TFA9874 speakers/earpiece: obtain the handset's own `tfa98xx.cnt` container
   (owner-approved, read-only) and port the vendor NXP driver or find upstream
   support. This is the only path to internal playback; do not guess register values.
   The copied `camera_main_two@37` node on i2c8 is removed in this change, offline,
   because the real TFA9874 left amplifier is also at 0x37 (vendor overlay `:23-31`);
   i2c8 stays disabled and no amplifier node is added.
2. MT6359 microphone work beyond the R14 safe AIN0 path: verify micbias/mic-type,
   back mic AIN2/AIN3, gains and MTKAIF protocol/calibration.
3. USB-C analog headset via FSA4480 only after Type-C/analog-audio support exists.

## 5. Supervised phone test plan (read-only first)

**Step 1 ran read-only on R12 on 2026-12-29 (result below); steps 2 and 3 not run.** Do not touch/flash/reboot/install without the owner's
explicit OK. Build and flash are separate approvals; this repo change only builds a
DTB locally and on build-host.example.invalid.

### Preconditions

- Owner present; phone out of its case on a non-flammable surface; cool start below
  40 °C SoC and 35 °C battery.
- Known-good R11 image/recovery retained for undo; USB connected for SSH (Wi-Fi SSH
  preferred for any later USB role test).
- **Stop limits: any SoC zone ≥ 60 °C or battery ≥ 42 °C**, a lost SSH session, any
  kernel warning/oops, any I2C error, log flood, swelling, smell or unusual heat.
  On heat/smell: unplug USB first; poweroff does not cut power on this phone. Never run
  a plain `reboot`. Keep sessions short and attended.

### Step 1 — read-only enumeration (no writes, no module loads, no reboot)

Run on the phone after an owner-approved image with this change (and as a baseline on
current R11, where no card is expected):

```sh
uname -r
apk info -v 2>/dev/null | grep -E 'linux-oneplus-denniz|oneplus-denniz-mobile'
cat /proc/asound/cards
cat /proc/asound/pcm
aplay -l
arecord -l
dmesg | grep -iE 'snd|sound|audio|mt6359|mt6893-mt6359|afe'
ls -l /sys/bus/platform/drivers/mt6359-sound 2>&1
ls /sys/firmware/devicetree/base/sound 2>&1
ls /sys/firmware/devicetree/base/pwrap@10026000/mt6359-pmic/audio-codec 2>&1
lsmod | grep -E 'snd|mt6359'
wpctl status 2>&1 | head -30
```

Expected on an r13-style build: `/proc/asound/cards` reports **no soundcards**
(that is correct until a machine driver lands); the DT `sound` node must be absent,
`audio-codec` must be present; no TFA/CS35L41 node; `dmesg` has no I2C or amplifier
errors. Record output and temperatures; do not proceed to any playback test if
anything is unexpected.

### Step 2 — mixer state (only if a card appears in a later step)

```sh
amixer -c 0 contents
amixer -c 0 sget '...'
```

For this first step there is no card, so mixer enumeration is expected to fail with
"No such device". Do not force a card or write controls.

### Step 3 — future playback/microphone test (superseded for R14)

R14 uses the supervised plan in the R14 section above: the only playback PCM is
mute-only (no output routed) and the first tiny test must be silent; speakers stay
unrouted. Do not expect a tone from the loudspeaker or earpiece until the TFA9874
driver and container exist. Only with separate owner OK, keep the session ≤10 s,
`denniz-ui`/thermal status open, and stop immediately on any unexpected sound,
smell, thermal rise or error. For microphone capture, record 3 s with `arecord` to
a temp file, inspect the level on the phone without speaker routing, and stop on
noise-with-heat or errors.

### Result of the R13 read-only card enumeration, 2026-12-29

R13 `7.3.3-oneplus-denniz` (kernel build `Tue Dec 29 02:31:21 UTC 2026`), packages
`7.3.3-r14` / `0.1-r3`; full session table in
[PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 13.

- `/proc/asound/cards`: card 0 `[mt6893mt6359den]` `mt6893_mt6359_d -
  mt6893_mt6359_denniz`; `/proc/asound/pcm` empty; `aplay -l` and `arecord -l` show
  no playback/capture devices (no user PCM).
- `lsmod`: `mt6893_mt6359_denniz`, `snd_soc_mt6359`, `snd_soc_mt8192_afe`,
  `snd_soc_mtk_common` and core ALSA loaded through bus modalias, with no forced
  module load.
- `/sys/bus/platform/devices/mt6359-sound/modalias` is `platform:mt6359-sound`;
  both `mt6359-sound` and `mt6893_mt6359_denniz` platform drivers are bound.
- DT `sound` exists with compatible `mediatek,mt6893-mt6359-denniz`, model
  `mt6893_mt6359_denniz` and `mediatek,platform` phandle; `audio-codec` exists;
  i2c8 `disabled`; no TFA9874 or CS35L41 node.
- dmesg: no I2C/PMIC/codec/ASoC error and no amplifier message; only MT6359
  parse-dt defaults (`dmic-mode`, `mic-type-0/1/2`), `audio-routing not found:
  using legacy probe` and the driver-name truncation `mt6893_mt6359_denniz` →
  `mt6893_mt6359_d` (the ALSA id).
- `amixer -c 0 contents` read only: output switches off, HP/RCV muxes Open; no
  mixer write, no register write, no playback. Audible silence was not verified
  remotely.

Next blocker: user PCM/DAPM route and ALSA UCM, then the TFA9874 amplifier driver
plus `tfa98xx.cnt` container for speakers. Do not enable the chopin card or route
speakers.

### Result of the R12 read-only enumeration, 2026-12-29

R12 `7.3.3-oneplus-denniz`, kernel build `Mon Dec 28 23:01:52 UTC 2026`, packages
`7.3.3-r13` / `0.1-r3`; full session table in
[PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 12.

- `/proc/asound/cards`: `no soundcards`; `/proc/asound/pcm`: empty; `aplay -l` and
  `arecord -l`: `no soundcards found`; `wpctl` shows only `Dummy Output`.
- `lsmod`: `snd_soc_mt8192_afe` and core ALSA loaded; no `snd_soc_mt6359`.
- dmesg: `mt8192-audio` at `11210000.syscon:audio-controller` probed (`39` DAIs, no
  reserved memory, pre-allocating buffers); no MT6359/codec, ALSA or I2C error.
- `/sys/bus/platform/devices/mt6359-sound` exists but is unbound;
  `/sys/bus/platform/drivers/mt6359-sound` is absent. `snd-soc-mt6359.ko` is
  installed with matching vermagic but was not loaded: section 12 allows no module
  load and no `modprobe`.
- DT `sound` absent, `pwrap@10026000/mt6359-pmic/audio-codec` present, i2c8 `disabled`.
  No TFA9874 or CS35L41 node.

Next blocker: a denniz machine card driver binding MT6893 AFE and MT6359 codec (and
autoloading the codec), then ALSA UCM, then the TFA9874 amplifier driver plus its
`tfa98xx.cnt` container for speakers. Do not enable the chopin card or route
speakers.

### Undo

- If the new image does not boot or misbehaves: restore the saved R12/R11
  `recovery`/boot image using the existing rollback procedure; do not rely on a plain
  reboot.
- If a later package change is the cause: use the existing package rollback (R12
  `linux-oneplus-denniz=7.3.3-r13`, mobile `0.1-r3`; or R11
  `linux-oneplus-denniz=7.3.3-r12`), then flash the saved recovery/boot image if the
  DT was changed. Keep the phone attended and cool.

## 6. R13 candidate supervised phone test plan (read-only card enumeration)

**This plan ran on the phone on 2026-12-29 for R13; see the R13 result above.** It
still needs separate owner OK for any later change. Start cool (< 40 °C SoC,
< 35 °C battery), out of its case, attended, on a non-flammable surface.

**Stop limits: any SoC zone ≥ 60 °C or battery ≥ 42 °C**, +10 °C from start,
> 5 °C/s rise, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel
warning/oops, any I2C/PMIC/codec error, log flood, unexpected reset, or swelling,
smell or unusual heat. On any stop: **do not write**, unplug USB first (poweroff does
not cut power on this phone), and use the established bootloader/recovery route;
never a plain `reboot`.

### 6a. Read-only card, module and DT enumeration (no writes, no module load)

After boot of an owner-approved image with `denniz-audio-card.patch`:

```sh
uname -r
apk info -v 2>/dev/null | grep -E 'linux-oneplus-denniz|oneplus-denniz-mobile'
cat /proc/asound/cards
cat /proc/asound/pcm
aplay -l
arecord -l
lsmod | grep -E 'snd|mt6359|mt6893'
cat /sys/bus/platform/devices/mt6359-sound/modalias 2>&1
ls -l /sys/bus/platform/drivers/mt6359-sound 2>&1
ls -l /sys/bus/platform/drivers/mt6893_mt6359_denniz 2>&1
ls /sys/firmware/devicetree/base/sound 2>&1
cat /sys/firmware/devicetree/base/sound/compatible 2>&1; echo
ls /sys/firmware/devicetree/base/pwrap@10026000/mt6359-pmic/audio-codec 2>&1
cat /sys/firmware/devicetree/base/i2c8@11D04000/status 2>&1; echo
dmesg | grep -iE 'snd|sound|audio|mt6359|mt6893|afe|asoc'
for z in /sys/class/thermal/thermal_zone*; do
    printf '%s %s temp=' "$z" "$(cat "$z/type")"; cat "$z/temp"
done
```

Expected: kernel `7.3.3-oneplus-denniz` package `7.3.3-r14` (mobile `0.1-r3`);
`/proc/asound/cards` lists `mt6893_mt6359_d` (or the card name
`mt6893_mt6359_denniz`); `/proc/asound/pcm` has no user playback/capture entry and
`aplay -l`/`arecord -l` show no playback/capture devices (only the internal BE
link exists); `lsmod` has `snd_soc_mt6359` and `mt6893_mt6359_denniz` (along with
`mt8192_afe`/core ALSA) loaded through their bus modalias without a forced module
load; `modalias` reads `platform:mt6359-sound`; both platform drivers are bound;
DT `sound` exists with compatible `mediatek,mt6893-mt6359-denniz` and the
`audio-codec` child exists; i2c8 is `disabled`; dmesg has no I2C/PMIC/codec/ASoC
error and no amplifier message. If the modules did not autoload, record the modalias
and `dmesg` and stop; do not force-load anything in this pass. Record temperatures
throughout and stop at 60 °C SoC / 42 °C battery.

### 6b. Mixer read only (if the card exists)

```sh
amixer -c 0 contents
```

Only read controls; do not change any mixer value and do not start playback. With no
user PCM no stream can be started in this step.

### 6c. Not in this pass

No speaker, headphone, microphone, `aplay`, `arecord`, I2C bus enable, TFA9874 or
FSA4480 test. The TFA9874 needs its vendor driver plus `tfa98xx.cnt` container; the
MTKAIF protocol/calibration and ALSA UCM are later steps. If any write, module load,
reboot or flash is needed, stop and get separate owner approval.

### 6d. Rollback

- Package rollback: restore `linux-oneplus-denniz=7.3.3-r13` (R12) and
  `oneplus-denniz-mobile=0.1-r3` using the existing apk rollback procedure; keep the
  R12 package/recovery hashes from
  [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 12.
- If boot fails, restore the saved R12/R11 recovery image with the existing
  fastboot/recovery procedure; never a plain `reboot`. Keep the phone cool and
  attended.

[opr]: https://github.com/OnePlusOSS/android_kernel_oneplus_mt6893/tree/LOCAL-ARTIFACT-DIGEST
[opt]: https://github.com/OnePlusOSS/android_vendor_mediatek_kernel_modules_mt6893/tree/LOCAL-ARTIFACT-DIGEST
