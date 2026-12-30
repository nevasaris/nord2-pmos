# Audio bring-up on the OnePlus Nord 2 5G (DN2103, denniz)

## R21 audio recovery — offline development

The last [phone trial](PHONE-TEST-CHECKLIST.md#L2649) ran R20. The staged
`oneplus-denniz-mobile 0.1-r9` adds `denniz-audio` for the desktop user.
It plays no sound. Close playback and recording apps first. Neither command
runs at login. There is no background enforcement of a volume limit.

| Command | When to use it |
| --- | --- |
| `denniz-audio migrate` | Only if the R19 test left the built-in card on `off` and you want to enable it. Selects the available `Speaker` profile, checks it stays selected at idle, then runs the volume check. An already selected `Speaker` is left alone. |
| `denniz-audio volume` | After playback, or before using an already active Speaker profile. Waits for the named sink to suspend, lowers equal stereo levels above 26214 (40%) and leaves quieter levels alone. |

The volume check samples five times at two-second intervals and allows up to
three attempts if the reading drifts. Stop on any error. Inspect the profile,
sink state and both channels before further playback. A profile change can
succeed even if a later check fails. The checks and writes are separate
operations, so avoid concurrent volume changes. The cause of the [R20 jump
to 100%](PHONE-TEST-CHECKLIST.md#L2676) remains unresolved.

The Phosh session uses a runtime autostart mask when no personal login-sound
entry exists. It preserves an existing mask, including R20's. A personal
entry without `Hidden=true` in its Desktop Entry section blocks Phosh startup
with a diagnostic. Check the file before upgrading. No personal file is
rewritten or removed.

**Evidence and remaining checks.** The profile parser recognized the archived
R20 off and Speaker card reports. With a simulated card and a real isolated
PipeWire null sink, the volume command lowered 65536 to 26214 and verified
idle readback. Before phone use, build the package and run the QEMU upgrade
and boot checks. A separately approved phone test must confirm silent login,
the expected Speaker/Mic defaults after a restart, volume after idle and both
amplifiers powered down. Avoid the old 100% test sequence.

## Earlier bring-up records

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
**R16 (offline only, 2026-12-29) backports the accepted mainline TFA9865 driver
plus the pending v3 TFA9873/TFA9874 support (`denniz-audio-amp` patch, linux
`pkgrel=17`) and describes the two TFA9874s on i2c8, without an I2S3 link or
speaker route; the proprietary `tfa98xx.cnt` container is still required and
not yet in the package (a read-only copy from the phone is now staged locally,
see R16a), so the speakers stay silent and unproven.**
**R17 (offline only, 2026-12-29) adds the AFE I2S3 DAI link to the two TFA9874s
(`denniz-audio-speaker` patch, linux `pkgrel=18`), the `Speaker` UCM verb/device
on the mobile package (`pkgrel=5`), and an optional private firmware package
recipe for `/usr/lib/firmware/tfa98xx.cnt`; the speaker route is off by default,
`Mute Playback`/`Mic` stay intact without the container, and the small audible
tone test still needs a separately approved phone run and the optional APK.**
This note records the real hardware, what the mainline/fork kernel and packages
have, what was changed locally, and the supervised phone test results.

**R15 phone result, 2026-12-29:** build `EXAMPLE-BUILD-ID` (kernel `7.3.3-r18`, mobile `0.1-r5`, `firmware-oneplus-denniz-tfa-private-1-r0`) was installed, its phone-built boot image `78f28d28…` hash-verified and flashed to `recovery` only, and the phone booted R15 with Phosh on the GPU, touch on, charge policy `[auto] inhibit-charge` and temps ≤ 39.5 °C SoC / 29.7 °C battery. The 15c read-only audio pass **failed**: both `tfa9865` probes timed out reading the revision (`5-0034`/`5-0037`, `-ETIMEDOUT`/`-110`), the card never registered (`--- no soundcards ---`), and per the checklist the session stopped before any mixer write, mic capture or speaker tone. R15 is left installed, amp route off; see [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) step 15.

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
| TFA9874 | **No merged mainline/fork driver.** `tfa989x` only matches TFA9890/9895/9897 (`tfa989x.c:406-409`, revisions `:50-52`); `tfa9879` is another part; mainline `tfa9865.c` as shipped in 7.3.3 only supports TFA9865 family `0x98`/revision `0x66` (`:52-53,384`), not TFA9874 (`0x74`). **Update R16:** the public v3 series *ASoC: mediatek: Add MT6983 audio* (2026-12-16, patches 7, 14, 15; `20261217-aries-audio-v3-0-d756b6ec56c3@yahoo.com`, still unmerged) adds TFA9873/TFA9874 to `tfa9865.c` and is backported here. It still needs the proprietary container `/odm/firmware/tfa98xx.cnt` (`tfa98xx.c:112-117`, `tfa_init.c:887-970`), which is not in the pmOS firmware package | `sound/soc/codecs/tfa989x.c`, `tfa9879.c`; OP-T-mod paths above; v3 series |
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

**What remains unproven (R15 mic step).** That the MTKAIF calibration converges
on this board and that `Capture_1` now returns non-zero microphone audio (only a
phone test proves it; offline proves compile/DT only). Hardware micbias at 1.9 V
versus the vendor's 2500 mV request, ACC versus an ECM/DCC mic type, the default
0 dB PGA gain (`PGA1 Volume`), mic quality/noise, and back-mic AIN2/AIN3 are
not measured. Audible silence of `Mute Playback` was not listened to remotely.
Speakers/earpiece/headphone/USB-C headset remain silent; no TFA9874 driver or
`tfa98xx.cnt`. No QEMU boot, `make verify`, full kernel build, package build,
install or phone contact was done. Stop and rollback on any unexpected sound,
error, warning or thermal rise.

### R16: TFA9874 amplifier support backported from the upstream tfa9865 v3 series (offline only, 2026-12-29)

`denniz-audio-amp.patch` (linux package `pkgrel=17`, applied after
`denniz-audio-mic.patch`) adds the upstream TFA98xx no-DSP amplifier driver and
its binding, and describes the two TFA9874s on i2c8. **Phone not touched**: no
install, flash, push, reboot or full build. The proprietary `tfa98xx.cnt`
container is still not available, so the speakers/earpiece stay silent.

**What the TFA9874 needs (upstream sources and datasheet-level headers).**
Research checked our 7.3.3 fork (`b47fa6cd`), current Linux master, the GPL-2.0
NXP driver (`nxpsw/tfa98xx`) and the OnePlus/OP-T-mod vendor driver:

- **No merged mainline driver for TFA9874.** `tfa989x` handles TFA9890/9895/
  9897 (TFA1 family); `tfa9879` is an older part with a different register
  map; `tfa9865.c` as merged only handles TFA9865 family `0x98`/rev `0x66`.
- **Pending v3 series adds TFA9874.** *ASoC: mediatek: Add MT6983 audio* by
  Venkat Yadlapati, v3 2026-12-16 (`20261217-aries-audio-v3-0-d756b6ec56c3@
  yahoo.com`, patchwork series 1245962, patches 7/14/15), extends `tfa9865.c`
  with `nxp,tfa9873` and `nxp,tfa9874` (`tfa9873_data`/`tfa9874_data`,
  `tfa9873_init`). It uses the TFA9865 control register set and reports the
  TFA9874 revision low byte `0x74`, with MTP revisions `0xa`/`0xb`/`0xc`
  selecting the same NXP "optimal settings" tables as `tfa_init.c:887-970`
  (`tfa9874_a0/b0/c0_opt`). At research time patchwork marked the series
  `new`, not merged; it is the best available backport candidate and is what
  this patch backports (mainline `tfa9865.c` base from the accepted v3 series
  of 2026-11-19, plus v3 patches 7/14/15).
- **No internal DSP; container firmware is required.** TFA9874 is a DSP-less
  ("probus"/host-DSP) amplifier. The pending driver has no fixed TFA9874
  initialization sequence: `tfa9873_init()` calls
  `request_firmware("tfa98xx.cnt")` (overridable by DT `firmware-name`), parses
  the NXP container's device entry for that I2C address and its `speaker`
  profile, and powers up only after both are found. The container supplies the
  board settings: TDM slot mapping, boost converter trip levels, gain and
  protection limits (bitfield writes, format undocumented; parser bounds-checks
  each offset and field). Without the file, probe fails before any register
  write and the amplifier stays in its POR power-down state. Speaker
  protection runs on the external host DSP and is explicitly **not supported**
  by this driver; it relies on the container's hardware protection values, so
  guessing boost/protection registers is not safe.
- **Power/reset.** Both amplifiers are on i2c8 at 0x34 and 0x37; reset lines are
  GPIO 111 (right/bottom amplifier, vendor `tfa_channel = 1`) and GPIO 148
  (left/top, `tfa_channel = 0`), active high in the vendor overlay (`reset-gpio =
  <&pio 111 0>` / `<&pio 148 0>`). The backported driver requests reset with
  `GPIOD_OUT_HIGH`, pulses it and releases to low, then waits 5 ms for TFA9874
  (vendor driver pulses 5 ms high then 5 ms low); it does not enable the
  amplifier until DAPM powers it up, which requires a machine-driver DAI link.
  The vendor driver also requests a 1.8 V `tfa98xx_vdd` regulator; the vendor
  DT node has no supply property and this backport leaves `vddd-supply` unset
  (optional in the driver/binding) until the board rail is verified.
- **Legal source of `tfa98xx.cnt`.** The NXP driver source and the pending
  series are GPL-2.0/public, but the container is proprietary NXP/device-vendor
  firmware; it is not in linux-firmware, the postmarketOS firmware package or
  the public repositories searched. The only known legal source for this
  handset's own tuning is a read-only copy from the phone's vendor partition
  `/odm/firmware/tfa98xx.cnt` (vendor driver path `../../odm/firmware/
  tfa98xx.cnt`), which is a phone action requiring explicit owner approval and
  was **not** performed; alternatively obtain a licensed container for project
  20817 from NXP/OnePlus. Keep any such file only in the local
  `firmware-oneplus-denniz-private` package (proprietary, never publish).

**What is implemented.** `denniz-audio-amp.patch` changes: board DTS (i2c8
`status = "okay"`, `tfa9874@34`/`tfa9874@37` with `compatible = "nxp,tfa9874"`,
`reset-gpios = <&pio 111 0>`/`<&pio 148 0>`, `#sound-dai-cells = <0>`, no
`firmware-name` so the default `tfa98xx.cnt` is used); defconfig
`CONFIG_SND_SOC_TFA9865=m`; `sound/soc/codecs/Kconfig` (`SND_SOC_TFA9865`,
selects `FW_LOADER`) and `Makefile`; new `sound/soc/codecs/tfa9865.c`
(TFA9865/TFA9873/TFA9874 support from the v3 series); and new
`Documentation/devicetree/bindings/sound/nxp,tfa9865.yaml` (v3 patch 7). There
is deliberately **no machine-driver I2S3 DAI link, no DAPM route, no
Speaker/Earpiece UCM device and no speaker output path**: playback remains
mute-only on `Playback_1`, all MT6359 output muxes stay `Open`, and the codecs
cannot be powered up by a stream. The driver only resets/identifies the chips
and attempts to load `tfa98xx.cnt`; with no container its probe returns an
error before writing any register, so both amplifiers stay in POR power-down
and silent.

**Plan to audible output after the container is obtained (separate change,
output muted/disabled by default until the phone test).** (1) Stage the
verified handset container in the private firmware package as
`/usr/lib/firmware/tfa98xx.cnt` (or DT `firmware-name`) and confirm both I2C
addresses and the `speaker` profile parse. (2) Add a machine-driver BE DAI link
`I2S3` on CPU DAI `I2S3` with the two codec DAIs `tfa9865.8-0034` and
`tfa9865.8-0037` (`tfa9873-hifi`), TDM/I2S format and slot mapping taken from
the container, the existing `aud_gpio_i2s3_off/on` pinctrl states, AFE
`DL1 -> I2S3_CH1/CH2` matrix routing and a UCM `Speaker` device; keep the
default unmuted state off and expose only a conservative low-volume path until
the phone test passes. Do not copy the chopin CS35L41 card or its boost values.
(3) Verify with the vendor tuning that both amplifier addresses are present in
the container, the speaker impedance range is 5000–8000 mΩ and the protection
limits are present; never bypass the driver's container requirement.

**Risks.** Wrong, corrupt, missing or different-board `tfa98xx.cnt` could set
wrong boost/current/protection limits (speaker overdrive, heat or damage);
container format is undocumented and the parser is best-effort validation, not
cryptographic authenticity; external-DSP speaker protection (phase/DC/temperature
limiting) is not implemented by this driver, so only the container's hardware
settings protect the speakers; the reset GPIO 148 also appears as legacy
`lcd_bias_enn0_gpio` in the unused vendor `mtkfb` pinctrl state, so a display
flicker during probe is a stop signal; i2c8 is shared with the FSA4480 at 0x42
(not instantiated); the 1.8 V amplifier rail (`tfa98xx_vdd`) is not modelled;
AIN0 capture from R15 remains unproven; and the container is proprietary
firmware with redistribution limits.

**Offline checks (build-host.example.invalid, 2026-12-29, `~/nord2-work/tfa-research-build`).** Fresh copy
of the pinned `kernel-dev/pristine` tree in a reused build directory; all 15
prior patches (through `denniz-audio-mic.patch`) plus the new
`denniz-audio-amp.patch` applied cleanly; `denniz_defconfig` + `olddefconfig`
produced `CONFIG_SND_SOC_TFA9865=m`; `sound/soc/codecs/tfa9865.o`,
`mt6893-mt6359-denniz.o` and `mediatek/mt6893-oneplus-denniz.dtb` compiled with
exit 0 and no new warning; the object contains `tfa9874_data`, `tfa9873_data`,
`tfa9873_init` and `request_firmware`; the decompiled DTB has i2c8 `okay` and
`tfa9874@34`/`@37` with reset cells `0x6f`/`0x94` and `#sound-dai-cells = 0`;
DT warnings stayed at the 59 pre-existing ones (same set as R14). `make test`
passes with the new offline checks. Not done: full kernel/Image build, package
build, `make verify`, QEMU, or any phone contact. `make verify` and a QEMU
package-upgrade/boot check remain required before the phone because the kernel
module and DTB changed (AGENTS.md).

**Supervised phone test plan (requires separate owner OK; phone not touched in
this change).** Preconditions: owner present, phone out of its case on a
non-flammable surface, cool start below 40 °C SoC and 35 °C battery, known-good
R15/R14 rollback packages (`linux-oneplus-denniz=7.3.3-r16`/`r15`, mobile
`0.1-r4`) and R14 recovery image (`r14-boot.img` `801ae24f…`) retained.
**Stop limits: any SoC zone ≥ 60 °C or battery ≥ 42 °C**, +10 °C from start,
>5 °C/s rise, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel
warning/oops, any I2C/PMIC/codec/ASoC error, log flood, unexpected reset,
swelling, smell or unusual heat. On any stop: do not write, unplug USB first,
use the established recovery route; never a plain `reboot`.

1. **Safe driver probe pass (no container yet, no audio, read-only).** After an
owner-approved R16 image (kernel `7.3.3-r17`, mobile `0.1-r4`): keep
`denniz-ui`/thermal status open and listen from 20 cm. Check dmesg for
`tfa9865 8-0034`/`8-0037` revision reads and the expected `failed to load
tfa98xx.cnt` probe error when the file is absent, with no I2C/ASoC error;
confirm i2c8 is enabled in DT, both `tfa9874` nodes exist, `Playback_1` is
still mute-only, all output muxes are `Open`, display/touch/Phy stay normal
(GPIO 148 overlap check), and temps stay flat. Expected: complete silence and
no amplifier power-up. Any sound, display flicker, error or temperature rise:
stop and roll back. Do not write mixer controls or start playback in this pass.
2. **Tiny tone (only after the container is obtained, staged and the I2S3 link
patch is separately reviewed and approved).** With `denniz-ui` and thermal
status open, verify both amps bound and the container parsed; enable only the
new `Speaker` UCM device and play a 0.2–0.3 s, 48 kHz, very low-level 440 Hz
tone (`-40` to `-30 dBFS`, stereo) through the new path, never full scale and
never `/dev/urandom` or a music file. Listen from 20 cm for a quiet tone; any
pop, buzz, rattle, hiss, DC click, unusual voice-coil travel, error or >10 °C
rise is a stop. Total audible-risk time ≤5 s per attempt and ≤10 s per session;
re-check temperatures and dmesg after each 0.3 s burst; keep the phone attended.
3. **Restore.** Stop playback, run `alsaucm -b -c mt6893_mt6359_d set _verb
HiFi` and disable the `Speaker` device (or power off), confirm all output
muxes/`HP Mux`/`RCV Mux`/`LOL Mux` are `Open`/off and the amp returns to
power-down without sound, verify no dmesg error, and only then close the
session. If anything is wrong, disconnect USB, do not write, and roll back via
the retained package set and recovery image; never a plain `reboot`. Do not
leave speakers routed or the amplifier powered between tests.

**Still unproven.** That the backported driver compiles into the full kernel
image and package, that both TFA9874 chips respond at 0x34/0x37 after reset,
that GPIO 148 does not disturb the display, that the container parser accepts
this handset's container, and that I2S3/TDM routing and audible output work
safely with the container's boost/protection settings. Only a supervised phone
test with the owner's own container can prove those; without the container the
speakers remain silent by design. No full kernel/image build, `make verify`,
QEMU boot, package build, install, flash or phone contact was done.

### R16a: vendor `tfa98xx.cnt` located on the phone and staged read-only (2026-12-29)

Owner approved a read-only look at the phone for the vendor container. **No
phone writes, mounts, flashes, installs or reboots**; the phone stayed on the R14
image (kernel `7.3.3-oneplus-denniz #1`, up 22 min, USB/SSH on 172.16.42.1,
`bq28z610` 29.0 °C / 98% Not charging, SoC zones 33.5–38.0 °C, limit 60 °C).

- **`/odm` is absent on the pmOS root.** `ls /odm` fails and the mounted root
  (`/dev/loop0p2`, ext4) has no `odm`; `find / -name "tfa98xx*.cnt"` returns
  nothing. The vendor partitions are not mounted.
- **Found in the unmounted `super` partition.** `/dev/disk/by-partlabel/super`
  is `/dev/sdc55` (10.2 GiB raw GPT `super` partition, not an LP block device
  node). Its first 4 KiB are reserved; the LP geometry magic is at 0x1000 and
  the primary LP metadata header (`0PLA`, major 10, header size 0x80, valid
  header and tables SHA-256) is at 0x3000. Parsed metadata lists 13 logical
  partitions, including `odm` (attributes 0x1, 3456416 sectors = 1769684992
  bytes, one linear extent at sector 5794816 of `/dev/sdc55`). `odm` is ext4.
- **Read-only access only.** A loop device was attached read-only with
  `--offset 2966945792 --sizelimit 1769684992` and inspected with `debugfs`
  (no mount, no writes to the phone); the loop device was detached afterwards
  and `losetup -a` shows only the rootfs loop.
- **File:** `/odm/firmware/tfa98xx.cnt` (in the `odm` ext4; inode 2929, mode
  0644, size **4163 bytes**, mtime 2022-04-13). Copied by streaming `debugfs
  cat` over SSH to the PC staging directory
  `~/nord2-work/private-inputs` (0700) as `tfa98xx.cnt` (0600).
  **sha256 `LOCAL-ARTIFACT-DIGEST`**.
  Not committed to git and not in any package.
- **Container sanity:** starts with ASCII `PM` / header `PM3_01C`; 2 device
  entries (`ndev=2` at offset 40), device addresses `0x34` and `0x37` matching
  the two TFA9874 nodes on i2c8, each with 56 items, 47 init bitfields and a
  `speaker` profile (6 items, 5 bitfields; also `receiver`, `MMI_Test`/
  `MMI_Test_Q`, `MMI_Rec`, `calibrate.cal`). Re-implementing the `tfa9865.c`
  `tfa9873_parse_container`/`tfa9873_cnt_collect` bounds and field-range checks
  passes for both addresses with no out-of-range offsets or fields; the
  `speaker` profile is present for both. Only short structural metadata was
  read; no proprietary register values were printed or recorded.
- **Other firmware present (not copied):** `/firmware/tfa98xx_t0.cnt`
  (inode 2930, 4171 bytes, alternate variant) and `/firmware/tfa98xx/` with
  379 `tfa98xx_*_RTP_*.bin` effect files (e.g. ringtones/notifications, up to
  ~5.6 MB each). The mainline no-DSP tfa9865 driver needs only `tfa98xx.cnt`.

Next step (separate change/approval): stage the container in the private
`firmware-oneplus-denniz-private` package as `/usr/lib/firmware/tfa98xx.cnt`,
then add the I2S3 DAI link and UCM `Speaker` path per the R16 plan. Still
unproven: both amplifiers binding and parsing this exact container on hardware,
and the container's boost/protection limits for this board.

### R17: I2S3 speaker DAI link, optional private container package and Speaker UCM verb (offline only, 2026-12-29)

`denniz-audio-speaker.patch` (linux package `pkgrel=18`, applied after
`denniz-audio-amp.patch`) completes the offline wiring for a minimal audible
speaker test; `oneplus-denniz-mobile` `pkgrel=5` installs the new
`/usr/share/alsa/ucm2/OnePlus/Denniz/Speaker.conf`. **Phone not touched**: no
install, flash, push, reboot or full image build.

**I2S3 DAI link and DT.** The denniz machine driver gains a playback-only back
end `I2S3 Speaker`: CPU DAI `I2S3`, codecs `tfa9865.8-0034` and
`tfa9865.8-0037` (DAI `tfa9873-hifi`), `SND_SOC_DAIFMT_I2S | NB_NF | CBC_CFC`
(AFE supplies clocks), and a `be_hw_params_fixup` forcing 48 kHz, 2 channels and
`S32_LE` (32-bit slots) as the TFA9874 and the vendor `mt6885-mt6359` fixup
require. The standard MT8192/MT6893 AFE `I2S3` DAI is used; there is no ETDM
TDM extension on this SoC and no guess at register-level TDM setup (the
container holds those fields). The two TFA9874 DT nodes get distinct
`sound-name-prefix` (`Speaker Right` on 0x34, `Speaker Left` on 0x37) so their
DAPM widgets are unique. The `sound` node adds only the existing
vendor-proven `aud_gpio_i2s3_off`/`aud_gpio_i2s3_on` pinctrl states (GPIO 32/33/35, already
defined in the board pinctrl node with the vendor pinmux values); the AFE node
already owns `top_i2s3_m_sel` and `MT8192_I2S3_MCK` in its clock list, so no
clock is added. `SND_SOC_MT6893_MT6359_DENNIZ` also `select SND_SOC_TFA9865`.

**Default-off speaker routing and missing-container safety.** The machine card
adds a `Speakers` DAPM pin with `SOC_DAPM_PIN_SWITCH("Speakers")` (default off)
and routes it from `Speaker Right OUT` and `Speaker Left OUT`; all MT6359
analogue outputs stay `Open`. Speaker playback is wired only when the UCM
`Speaker` verb/device sets `I2S3_CH1 DL1_CH1`, `I2S3_CH2 DL1_CH2` and
`Speakers Switch`; the default `HiFi` verb, `Mute Playback` and `Mic` are
unchanged. Because the two TFA codecs are now part of the card, the codec
component must register even when the optional container is absent: the local
patch makes `tfa9873_init()` return success with `container_loaded = false`
after the existing reset/revision read (warning instead of probe failure),
refuses DAPM power-up (`-ENODEV` in `tfa9873_power_up`) and makes
`tfa9865_update_ampe()` a no-op, so no register is written and the amplifier
stays in POR power-down; the card still binds and `Mute Playback`/`Mic` work
without the container. With a valid container the driver behavior is unchanged
(container parsed, `PWDN` cleared at probe, `AMPE` only on DAPM power-up +
unmute).

**Optional private container package.** The binary is not committed. A separate
optional recipe `device/testing/firmware-oneplus-denniz-tfa-private/APKBUILD`
(not in the pipeline `PACKAGES` list and not a dependency of device/mobile,
so the normal repository build still works without the file) lists
`tfa98xx.cnt` with sha512
`LOCAL-ARTIFACT-DIGEST`
and installs it root-only (`0600`) as `/usr/lib/firmware/tfa98xx.cnt`
(`/lib/firmware/tfa98xx.cnt` on the usrmerged rootfs, which is what
`request_firmware("tfa98xx.cnt")` opens; the mainline driver does not look in
`/odm/firmware`). The staged copy from R16a stays only in the private build
area on the build host (not in the repo or any snapshot). Build it separately
on build-host.example.invalid with `pmbootstrap ... build --force firmware-oneplus-denniz-tfa-private`
using a private pmaports copy containing the APKBUILD and `tfa98xx.cnt`, then
install the APK only for the approved phone test; the existing
`firmware-oneplus-denniz-private` package (Wi-Fi/BT) is unchanged.

**UCM Speaker verb/device.** The card config adds `SectionUseCase."Speaker"`
pointing at `Speaker.conf`. `SectionVerb` keeps `HP Mux`/`RCV Mux`/`LOL Mux`
`Open`; `SectionDevice."Speaker"` enables `I2S3_CH1 DL1_CH1`,
`I2S3_CH2 DL1_CH2` and `Speakers Switch`, uses `PlaybackPCM "hw:${CardId},0"`,
2 channels, and disables the pin switch and both mixers in
`DisableSequence`. The verb is never selected by the default `HiFi` verb, so
the speakers remain unrouted and the amplifier off at boot and by default.

**Offline checks (build-host.example.invalid, 2026-12-29, reused `~/nord2-work/tfa-research-build/tree`
and `out`).** All patches through `denniz-audio-speaker.patch` apply cleanly;
`olddefconfig`, `mt6893-mt6359-denniz.o`, `tfa9865.o` and
`mediatek/mt6893-oneplus-denniz.dtb` compile with exit 0 and the same 59
pre-existing DT warnings (no new warning). The machine object contains
`I2S3 Speaker`, `tfa9865.8-0034`/`-0037`, `tfa9873-hifi`, `Speaker Right OUT`,
`Speaker Left OUT` and `Speakers Switch`; the codec object contains the
`amplifier disabled` messages; the decompiled DTB has the two extra `sound`
pinctrl names `aud_gpio_i2s3_off`/`aud_gpio_i2s3_on` (phandles `0xdb`/`0xdc`) and the
`sound-name-prefix` properties on `tfa9874@34`/`@37`. The optional
firmware recipe was parsed and its checksum checked against the staged file;
it was not built on build-host.example.invalid and no package was installed. `make test` passes
with the new offline checks. Not done: full kernel/Image build, package build,
`make verify`, QEMU, or any phone contact. `make verify` and a QEMU
package-upgrade/boot check remain required before the phone because kernel
module, DTB, mobile package contents and the optional firmware package changed
(AGENTS.md).

**Minimal supervised tiny-tone phone test plan (requires separate owner OK;
phone not touched in this change).** Preconditions: owner present, phone out of
its case on a non-flammable surface, cool start below 40 °C SoC and 35 °C
battery; rollback R14 packages (`linux-oneplus-denniz=7.3.3-r15`, mobile
`0.1-r4`) and R14 recovery image (`r14-boot.img` `801ae24f…`) retained; the
optional `firmware-oneplus-denniz-tfa-private` APK installed and
`/lib/firmware/tfa98xx.cnt` present mode 600. **Stop limits: any SoC zone
≥ 60 °C or battery ≥ 42 °C**, +10 °C from start, >5 °C/s rise,
unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel
warning/oops, any I2C/PMIC/codec/ASoC error, log flood, unexpected reset,
swelling, smell, unusual heat, or any display flicker/touch loss. On any stop:
do not write, unplug USB first, use the established recovery route; never a
plain `reboot`.

1. **Read-only pass** after an owner-approved R17 image (kernel
   `7.3.3-r18`, mobile `0.1-r5`, optional firmware APK installed): keep
   `denniz-ui` and thermal status open. Check `cat /proc/asound/cards`,
   `cat /proc/asound/pcm`, `aplay -l`, `lsmod | grep -E 'tfa|mt6893|mt6359'`,
   `dmesg | grep -iE 'tfa|i2s3|speaker|asoc|snd'`; expect both `tfa9865`
   addresses bound (8-0034/8-0037) and no error, `amixer -c 0 contents`
   (read-only) showing `Speakers Switch` off, `I2S3_CH1 DL1_CH1` off,
   `I2S3_CH2 DL1_CH2` off and `HP Mux`/`RCV Mux`/`LOL Mux` `Open`, and DT
   `i2c8`/`tfa9874` nodes with `sound-name-prefix`, `sound` pinctrl-names with
   `aud_gpio_i2s3_off/on`. Listen for complete silence; no writes/playback in
   this pass. Stop if any node, control or error differs.
2. **Tiny tone** only with a separate explicit OK: on the PC generate a
   0.25 s, 48 kHz, stereo S16_LE 440 Hz tone at about -34 dBFS peak with 5 ms
   fades (12000 frames, peak 655, sha256
   `2a2479afa6048532f473e8bfd0076aa94eb0948414647c3e368b86bf0bee1f31`), copy
   it to `/tmp/nord2-example-21.raw` on the phone (never into the repo) and verify
   `sha256sum` on both. Keep `denniz-ui`
   and thermal status open. Enable the speaker verb/device in a batch (same
   UCM process caveat as R14), e.g.
   `printf 'set _verb Speaker\nset _enadev Speaker\n' | alsaucm -b -c mt6893_mt6359_d`,
   confirm with read-only `amixer -c 0 contents` that only
   `I2S3_CH1 DL1_CH1`, `I2S3_CH2 DL1_CH2` and `Speakers Switch` changed and
   all MT6359 outputs remain `Open`. Play exactly one burst:
   `timeout 2 aplay -D hw:0,0 -t raw -f S16_LE -r 48000 -c 2 /tmp/nord2-example-21.raw`.
   Listen from 20 cm for a quiet 440 Hz tone; any pop, click, buzz, rattle,
   hiss, DC thump, unusual voice-coil travel, error or >10 °C rise is a stop.
   Total audible-risk time ≤5 s per attempt and ≤10 s per session; re-check
   temperatures, `dmesg`, display and touch (`denniz-ui status`, tap/slide
   check) immediately after the burst.
3. **Restore** explicitly (do not rely on `_disdev` in a new process):
   `amixer -c 0 cset name='Speakers Switch' 0`;
   `amixer -c 0 cset name='I2S3_CH1 DL1_CH1' 0`;
   `amixer -c 0 cset name='I2S3_CH2 DL1_CH2' 0`;
   `amixer -c 0 cset name='HP Mux' Open`; `RCV Mux`; `LOL Mux`; confirm no
   dmesg error, `Speakers Switch`/`I2S3_CH*` off, `HP/RCV/LOL` `Open`, and
   display/touch/temperatures normal; then only close the session. If anything
   is wrong, disconnect USB, do not write, and roll back via the retained
   package set and recovery image; never a plain `reboot`.

**What remains unproven / risks.** Both TFA9874 chips responding at 0x34/0x37
after reset, the container's boost/current/temperature limits protecting these
speakers (the driver has no host-DSP protection), the per-address TDM slot
selection from the container matching the I2S3 stereo slots, the UCM control
names on hardware, and that GPIO 148 (legacy `lcd_bias_enn0_gpio` overlap)
does not disturb the display. A wrong/corrupt/other-board container could set
wrong protection limits; the optional APK was not built or installed; `make
verify`, QEMU and the full kernel/package build were not run. Speakers remain
silent and unrouted by default until the supervised test passes.

### Result of the R15 phone install and read-only audio pass, 2026-12-29

R15 build `EXAMPLE-BUILD-ID` was installed on the phone on 2026-12-29
from `build-host.example.invalid:~/nord2-work/denniz-pipeline-r15/upgrade-from-r14` after checking
`SHA256SUMS` `bfca4926…` on both the PC and the phone (`KEY OK`, `/root/nord2-example-17`
copy, R14 rollback `6e73794e…`/`e8a6ce56…` kept, `/root/nord2-example-14` kept). Pre-state
was R14 kernel `7.3.3-r15`, mobile `0.1-r4`, `/boot/boot.img` `801ae24f…`, no
tfa package or `/usr/lib/firmware/tfa98xx.cnt`, SoC ≤ 38.0 °C, battery 29.3 °C.
The upgrade matched the simulation (`7.3.3-r15 -> 7.3.3-r18`, `0.1-r4 ->
0.1-r5`) and installed the firmware package; `/usr/lib/firmware/tfa98xx.cnt`
is `600 root:root`, 4163 bytes, SHA-256 `635300fb…`. The phone-built
`/boot/boot.img` `LOCAL-ARTIFACT-DIGEST`
matched the PC copy, passed `verify-recovery-image.py`, kept the same partition
UUIDs as R14 and carried kernel `6ff2f6d0…`. `fastboot flash recovery` only was
used (`partition-size:recovery` `8000000`, no `userdata`); the phone booted
R15 `#1 SMP PREEMPT Tue Dec 29 08:03:52 UTC 2026` with `denniz-lkfb` OK,
`card0-DSI-1`, shell active/enabled on GPU, `panfrost-job`, touch on with 7
controllers armed, 18 thermal zones, cooling devices idle at 0 and
`charge_behaviour` `[auto] inhibit-charge`.

**Read-only audio failed.** All modules autoloaded (`mt6893_mt6359_denniz`,
`snd_soc_tfa9865`, `snd_soc_mt8192_afe`, `snd_soc_mt6359`,
`snd_soc_mtk_common`), the UCM `conf.d`/`HiFi.conf`/`Speaker.conf` files are
installed, the DT has `sound` compatible/model, 8 pinctrl-names including
`aud_gpio_i2s3_off/on`, `audio-codec/mediatek,mic-type-0 = 01`, i2c8 `okay`
and `tfa9874@34`/`tfa9874@37` nodes. But dmesg shows
`tfa9865 5-0034: error -ETIMEDOUT: failed to read revision number` / `probe
with driver tfa9865 failed with error -110` and the same for `5-0037` (i2c
bus 5 carries i2c8@11D04000), plus `mt6893_mt6359_denniz sound:
audio-routing not found: using legacy probe`. No sound card registered:
`/proc/asound/cards` is empty, `aplay -l`/`arecord -l` find no cards and
`amixer -c 0` fails. Per 15c the session stopped without any mixer write, UCM
set, module load, playback or capture, so the mic MTKAIF fix, nonzero capture,
the Speaker verb and the 0.25 s -34 dBFS tone remain unproven; GPIO 148 /
display coexistence was not exercised. The charger readback `i2ctransfer -f -y
6 w1@0x5c 0x08 r1` also timed out three times (expected `0x16`, boot dmesg
read `reg 0x08=0x16 charging=enabled`), and `bq28z610-0` reported `Charging`
57000 µA while charging is inhibited. R15 remained installed with the amp
route off and settings untouched; no rollback flash.

**Follow-up i2c8 finding (2026-12-29, read-only):** the timeouts are not
limited to the amplifier. On R15, i2c8 is Linux `i2c-5` (DT
`i2c8@11D04000`), and every transfer on it times out: the TFA9874 revision
read at 0x34 and a read of the camera EEPROM at 0x50 both return `Operation
timed out`, with no driver bound to `5-0034`/`5-0037` and no i2c bus-recovery
message in dmesg. The whole controller is unusable with i2c8 enabled for the
first time, so check its pinmux/pinctrl (including the new
`aud_gpio_i2s3_off/on` states), controller clock or bus power before
blaming the TFA chips' reset GPIOs 111/148. The charger bus is separate and
healthy: the R15 adapter numbering moved it to `i2c-7` (`7-005c`, `0x08`
reads `0x16`, `0x16`/`0x06` inhibit/restore round-trip works; the earlier
bus-6 timeout was the stale R14 bus number).

**Next blocker:** make both TFA9874 chips answer on i2c8 (reset GPIOs 111/148,
power/regulator, bus timing) so `tfa9865` probe succeeds and card 0 registers;
then rerun the read-only pass and only then the supervised 15d tests.

### R18: i2c8 controller bring-up fix for the TFA9874 bus (offline only, 2026-12-29)

`denniz-audio-amp.patch` (linux package `pkgrel=19`) now also brings up the i2c8
controller; no C driver change, the TFA9874 nodes and the default-off speaker
route are unchanged. **Phone not touched**: no install, flash, push, reboot or
full build.

**Root cause.** The R15 timeouts are the i2c8 bus, not the amplifier chips: on
R15 every transfer on `i2c-5` timed out, including the camera EEPROM at 0x50
(section 16), while the charger on separate i2c11/i2c-7 was healthy. In the
pinned tree the vendor-style i2c8 node is still unusable under mainline:

- **Wrong main clock and divider.** `mt6893.dtsi:5736,5741,5743` gives i2c8
  `clocks = <&infracfg_ao 0x43 &infracfg_ao 0x49>` and `clock-div = <5>`. The
  vendor source `mt6893_vendor.dts:6308-6309` and decompiled stock DT
  `stock0.dts:6296,6301` show the main clock is `imp_iic_wrap_s`
  `AP_I2C8_CG_RO`, with only APDMA from `infracfg_ao`; mainline
  `mediatek,mt6893-clk.h:254,260,300` maps `AP_I2C8` = 4, `APDMA` = 73 and
  `I2C8` = 67 (the gate the vendor dtsi named). `clock-div = 5` is the same
  mainline mistake already fixed for i2c0 in `denniz-touch.patch:57`
  (`docs/TOUCHSCREEN.md:627-635`: mainline writes 0 to `CLOCK_DIV`, so the bus
  runs about 5x the intended speed).
- **No pinmux for the bus.** Mainline `i2c-mt65xx.c` has no pinctrl code and
  ignores the vendor `scl-gpio-id`/`sda-gpio-id` (`mtk_i2c_parse_dt`,
  `i2c-mt65xx.c:1350-1378`); `denniz-touch.patch:31-35,55-61` added the
  equivalent `denniz_i2c0_pins` state for i2c0, but i2c8 was disabled until R16
  and never got one. GPIO122/123 stayed unmuxed instead of func 1 SCL8/SDA8
  (`mt6893-pinfunc.h:793,796`), which matches timeouts on every i2c8 transfer.
- **Other candidates checked.** Reset polarity/timing already matches the vendor
  (`oplus_audio_extend.dtsi:16,26` uses GPIO 111/148 active-high flags 0;
  `op_r_tfa98xx.c:4130-4139` pulses high 1 ms then low 1 ms; `tfa9865.c:873-880`
  drives `GPIOD_OUT_HIGH`, waits 1 ms, drives low and waits 5 ms for TFA9874).
  `tfa9873_init` reads the same revision register (`tfa9865.c:771-772`) and the
  firmware path is the installed `/usr/lib/firmware/tfa98xx.cnt`
  (`tfa9865.c:806`, default `tfa98xx.cnt`). The optional 1.8 V `vddd-supply`
  remains unmodelled and is **not** changed (vendor `tfa98xx_vdd`,
  `op_r_tfa98xx.c:4359-4389`); it cannot explain timeouts on the camera EEPROM.

**Change.** In `denniz-audio-amp.patch` the `&i2c8` node now sets
`clock-div = <1>;`, `clock-frequency = <400000>;`,
`clocks = <&imp_iic_wrap_s 4>, <&infracfg_ao 73>;` and
`pinctrl-names = "default"; pinctrl-0 = <&denniz_i2c8_pins>;`. A `&pio` node
`denniz_i2c8_pins` muxes `<0x7a01>, <0x7b01>` (GPIO122 SCL8, GPIO123 SDA8) with
`bias-pull-up`. No display/mtkfb pinctrl, power rail, reset GPIO, GPIO 148
state, firmware path, driver code or speaker route is changed; the amplifier
stays off by default and without the container.

**Offline verification (build-host.example.invalid, 2026-12-29, reused
`~/charge-limit-build/tree` and `out`, logs in `~/nord2-work/amp-fix-build`).** Pristine
tree resynced and all 17 patches applied cleanly; `denniz_defconfig` and
`olddefconfig` succeeded; `mediatek/mt6893-oneplus-denniz.dtb`,
`sound/soc/codecs/tfa9865.o`, `sound/soc/mediatek/mt8192/mt6893-mt6359-denniz.o`
and `sound/soc/codecs/mt6359.o` compiled with exit 0 and the same 59
pre-existing DT warnings (no new warning). Decompiled DTB: i2c8 `status =
"okay"`, `clock-div = <0x01>`, `clock-frequency = <0x61a80>`, clocks
`<0xb6 0x04 0x3c 0x49>` (phandle 0xb6 = `imp_iic_wrap_s`), `pinctrl-names =
"default"`, `pinctrl-0 = <0x99>`, pinmux `<0x7a01 0x7b01>` with `bias-pull-up`,
both `tfa9874@34`/`@37` nodes and prefixes intact. `make test` passes with the
new offline check. Not done: full kernel/Image build, package build, `make
verify`, QEMU, or any phone contact. Because the kernel package/DTB changed,
`make verify` and a QEMU package-upgrade/boot check remain required before the
phone (AGENTS.md).

**Phone test plan (requires separate owner OK; phone not touched in this
change).** Preconditions and stop limits as in 15c/15d: owner present, phone out
of its case on a non-flammable surface, cool start below 40 °C SoC / 35 °C
battery; rollback set `linux-oneplus-denniz=7.3.3-r18`/`r15`, mobile `0.1-r5`/
`r4` and R14 recovery image (`r14-boot.img` `801ae24f…`) retained. **Stop
limits: any SoC zone ≥ 60 °C or battery ≥ 42 °C**, +10 °C from start, >5 °C/s
rise, unreadable/frozen sensor 10 s, SSH loss 15 s, any kernel warning/oops,
any I2C/PMIC/codec/ASoC/tfa error, log flood, reset, swelling/smell/hiss,
display flicker or touch loss. On any stop: do not write, unplug USB first, use
the recovery route; never a plain `reboot`.

1. **Read-only i2c probe first** after an owner-approved R18 image (kernel
   `7.3.3-r19`, mobile `0.1-r5`, optional firmware APK installed): keep
   `denniz-ui` and thermal status open. Check `ls /dev/i2c-*`, `dmesg | grep -iE
   'tfa|i2c-?5|i2c8|asoc|snd'`, `/proc/asound/cards`, `/proc/asound/pcm`,
   `aplay -l`, `lsmod | grep -E 'tfa|mt6893|mt6359'`, read-only `amixer -c 0
   contents` (`Speakers Switch`, `I2S3_CH1/CH2 DL1_CH1/2` off, `HP Mux`/`RCV
   Mux`/`LOL Mux` `Open`), and a read-only i2c probe of each TFA9874 address
   (e.g. `i2ctransfer -f -y 5 w1@0x34 0x03 r2` and `w1@0x37 0x03 r2`; expect a
   reply with low byte `0x74`, not `Operation timed out`). Confirm i2c8 is
   `okay`, both nodes and pinctrl exist in the DT, the card registers and both
   `tfa9865` probes bind with the container loaded or a clean no-container
   warning. Display/touch/Phy normal (GPIO 148 check), temps flat. No mixer
   writes, UCM set or playback in this pass; listen for silence. Stop on any
   node/control/error difference or display/touch change.
2. **Tiny tone** only with a separate explicit OK and only if the read-only
   pass is clean: use the 15d 0.25 s, 48 kHz stereo S16_LE, 440 Hz, -34 dBFS
   tone (`sha256 2a2479af…`), enable only the UCM `Speaker` verb/device, play
   one burst via `hw:0,0`, listen from 20 cm, and restore explicitly as in 15d.
   Total audible-risk time ≤5 s per attempt and ≤10 s per session; any pop,
   click, buzz, rattle, hiss, DC thump, voice-coil oddity, error or >10 °C rise
   is a stop.
3. **Restore** as in 15d/15e; if anything is wrong, disconnect USB, do not
   write, and roll back via 15e and the retained recovery image.

**Risks / still unproven.** Whether the clock/pinmux fix makes both TFA9874s
answer at 0x34/0x37 and the container parse; GPIO 148 is still the legacy
`lcd_bias_enn0_gpio` in the unused vendor mtkfb pinctrl, so display flicker on
probe is a stop; i2c8 is shared with camera EEPROMs (no camera driver is bound
and no camera is accessed by this change); the 1.8 V `vddd-supply` is not
modelled; `bias-pull-up` is added to complement the board pull-ups; the actual
bus speed is computed, not measured; and the I2S3/TDM audible path and
speaker-protection container limits remain unproven until the supervised tone
test. Only the offline build and `make test` prove this change; `make verify`,
QEMU and the phone test remain.

**R16 build result (offline, 2026-12-29, phone not touched):** fresh pipeline
`build-host.example.invalid:~/nord2-work/denniz-pipeline-r16` built image `EXAMPLE-BUILD-ID` from
clean commit `REWRITTEN-COMMIT`: `linux-oneplus-denniz-7.3.3-r19`
(`b0d522a3…`), mobile `0.1-r5` (`f2dd7cf8…`) and device `0.5-r0`
(`535c8edc…`), with `firmware-oneplus-denniz-private-1-r1` and `mesa` reused
from R15 with matching input/toolchain digest. `make verify` passed; the built
DTB `1b033096…` has i2c8 `clock-div = 1`, 400 kHz, clocks
`<imp_iic_wrap_s 4>, <infracfg_ao 73>` (`0xb6 0x04 0x3c 0x49`), pinctrl
`denniz_i2c8_pins` (`0x99`) with pinmux `0x7a01 0x7b01` and `bias-pull-up`;
touch `i2c0` `clock-div = 1`, display connector/FIFO, charging thermal policy
and all 112 audio/DT/module/UCM/container checks pass (`check_r16.py` 74/74,
`check_audio.py` 112/112). Signed bundle `build-host.example.invalid:~/nord2-work/denniz-pipeline-r16/upgrade-from-r15`
(`SHA256SUMS` `40936f40…`) upgrades only linux `7.3.3-r18 -> 7.3.3-r19`
and keeps mobile `0.1-r5` and the optional tfa container; QEMU R15→R16 upgrade,
R16 boot, rollback to R15 and R15 boot all pass (`vm-upgrade-r15r16/upgrade-test.log`;
QEMU uses a plain kernel with no modules and proves package upgrade/rollback
only). R15 artifacts and `upgrade-from-r14` (`bfca4926…`) are untouched. Phone
read-only first checks (adapter identified by DT path, not Linux bus number)
and rollback are documented in [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md)
section 18; TFA9874 replies, audio, display/touch and charging remain unproven
until the owner runs those checks on the phone.

### Next steps after R13 (R14 adds the user PCMs and UCM; this list is still open)

1. TFA9874 speakers/earpiece: R16 backported the upstream tfa9865 v3 TFA9874
   driver and added the i2c8 nodes (no output path). Obtain the handset's own
   `tfa98xx.cnt` container (owner-approved, read-only) in the private firmware
   package, then add the I2S3 DAI link/UCM Speaker path per the R16 plan. This
   is the only path to internal playback; do not guess register values. The
   copied `camera_main_two@37` node on i2c8 was removed in the earlier DT change
   because the real TFA9874 left amplifier is also at 0x37 (vendor overlay
   `:23-31`).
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


### R18 (linux `7.3.3-r23`): I2S3 speaker MCLK and board microphone bias (offline only, 2026-12-29)

Two small kernel patches after `denniz-audio-speaker.patch`, built as `linux-oneplus-denniz-7.3.3-r23` (R18); the mobile, device and optional firmware packages are unchanged.

**`denniz-audio-i2s3-clk.patch` (speaker clock).** The `I2S3 Speaker` BE link now has `.ops` whose `hw_params` calls `snd_soc_dai_set_sysclk(cpu_dai, 0, params_rate(params) * 128, SND_SOC_CLOCK_OUT)` (48 kHz -> 6.144 MHz), exactly what the vendor `mt6885-mt6359.c` BE `mt6885_mt6359_i2s_hw_params` and the upstream MT8192 RT1015/RT5682 card do, and what `docs/PHONE-TEST-CHECKLIST.md` 20f diagnosed as missing. `mtk_dai_i2s_set_sysclk` accepts 6144000 Hz because `196608000 % 6144000 == 0` (APLL2 / 32; APLL1 180633600 is not divisible), stores it in `i2s_priv->mclk_rate` and `mclk_apll = APLL2`, so the existing AFE DAPM route `I2S3 -> I2S3_MCLK_EN` (`mtk_afe_i2s_mclk_connect` returns 1 only when `mclk_rate > 0`) and `I2S3_MCLK_EN -> APLL2` now connect. `mtk_mclk_en_event()` then calls `mt8192_mck_enable()`/`mt8192_mck_disable()` inside the AFE module (no export needed): `top_i2s3_m_sel` (DT `topckgen 0x99` = `CLK_TOP_APLL_I2S3_MCK_SEL`) is parented to `aud_2_sel` (`0x88` = `CLK_TOP_AUD_2_SEL`, which `apll2_mux_setting` parents to APLL2), and `top_apll12_div3` (`0xa5` = `CLK_TOP_APLL12_CK_DIV3`) gets rate 6144000. Pinctrl `aud_gpio_i2s3_off`/`on` already exists on the card's sound node and `I2S3_EN` selects it through `mt8192_afe_gpio_request(MT8192_DAI_I2S_3)`. The base kernel's own MT6893 `mt6893-mt6359.c` (chopin) card in this tree documents two board hardware facts that the clock framework cannot resolve because the audsys gates share the AFE regmap: `AUDIO_TOP_CON0` bit 2 (`aud_afe`) and `AUDIO_TOP_CON1` bit 6 (`I2S3_B`) can stay power-down while the regmap is cache-only. The BE `hw_params` therefore also resumes the AFE and clears those two bits (only on playback stream open); it sets `I2S3_HD_Mux` to `Low_Jitter` in `late_probe` as the chopin card does so `I2S3_HD_EN` can set `AFE_I2S_CON3` bit 12 for the 32-bit TFA9874 slots. The `Speakers` pin switch is still disabled in `late_probe`; outputs stay off by default and no TFA/protection code changed. Offline tests: `tests/test_audio.py` `AudioI2S3ClkPatchTests` (patch packaging/scope, set_sysclk/ops markers, no direct `mt8192_mck_enable` call, no default-on switch) plus a fake-register/clock model checking the APLL2/32 arithmetic, the DAPM connect condition (`mclk_rate > 0`) and the two gate bits.

**`denniz-audio-micbias.patch` (microphone bias and calibration visibility).** The vendor codec and board stock DT set 2500 mV for both microphone biases (`stock0.dts:6979-6980`, `mt6893_vendor.dts:7411-7412`, vendor `micb0_val = MIC_BIAS_2P5`), while mainline `mt6359.c` hardcoded 1900 mV (`MIC_BIAS_1P9`). The codec now parses the vendor property names `mediatek,micbias0-mv` and `mediatek,micbias2-mv` (1700..2700 mV mapping to the vendor `MIC_BIAS_*` enum, default stays 1900 mV when absent) and the board `audio-codec` node sets both to `<2500>`. The machine driver also logs `mtkaif phases %d/%d cycles %d/%d` at card bind so the supervised test can see whether the phase calibration found a valid phase or left `-1` (the AFE `ADDA_MTKAIF_CFG` event skips clock inversion/delay when `mtkaif_chosen_phase[] < 0`). Offline tests: `AudioMicBiasPatchTests` (DT 2500 mV, scope, property parsing, default 1.9 V, VREF register bits).

**AIN0 all-zero ranking (offline evidence, no phone test yet).**
1. *Capture path actually opened*: after UCM was applied, R17 `arecord` returned 48000 frames and only the pre-UCM attempt failed with `no backend DAIs enabled`, so the FE `UL1 -> ADDA_UL_Mux -> ADDA Capture` DAPM path and the DPCM BE did start; `mt6359_codec_dai_startup` sets the codec MISO pads for capture. The codec graph `AIN0 -> PGA_L_Mux -> PGA_L -> ADC_L_Mux -> ADC_L -> UL_SRC_MUX -> MISO0_MUX -> AIF Out Mux -> AIF1TX` is present and matches the vendor codec route; R17 did not read the codec DAPM debugfs while the stream was open, so individual widget power during capture is still unmeasured.
2. *MTKAIF calibration*: it runs at BE `.init` (card probe) exactly like vendor `mt6885-mt6359.c`/upstream MT8192, not at capture start. R17 boot dmesg had no `test fail` timeout line, but the chosen phases were only `dev_dbg` and unseen; if the loop finished with `-1` phases the AFE event would log `mtkaif_chosen_phase...` at capture and skip RX delay/clock inversion. R18 logs the phases at boot; this is a diagnostic, not a fix.
3. *Microphone bias*: board stock DT asks 2500 mV, mainline forced 1900 mV (`mediatek,micbias0-mv` was ignored). R18 applies 2500 mV. This is the only actual mic behaviour change; whether 1.9 V alone explains exact zeros (an idle ADC would normally give some noise) is unproven.
4. *PGA/ADC gain and mux*: UCM sets `PGA_L_Mux AIN0`, `ADC_L_Mux Left Preamplifier`, `UL_SRC_MUX AMIC`, `MISO0_MUX UL1_CH1`, `AIF Out Mux Normal Path` and the vendor property `mic-type-0 = <1>` (ACC) is parsed; `PGA1 Volume` stays at its default 0 dB while the vendor phone-mic sequence uses 18 dB. Left unchanged in R18 to keep one variable; if the mic becomes nonzero but very quiet, set `PGA1 Volume` in the UCM `Mic` device.
5. *TDM slot / MTKAIF protocol*: MT6359 AIF1 is fixed I2S/MTKAIF, no `set_tdm_slot` is used by mainline or vendor for the ADDA link; protocol 2 + calibrated phase is set as on R17.
6. *Speaker PCM open*: not required; the capture FE/BE path is independent of the I2S3 playback BE.
*Evidence gap*: no schematic/vendor mixer dump proving AIN0 is the main handset microphone (vendor HAL sets `Mic_Type_Mux_0` at runtime and the stock DT does not set mic types), and exact all-zero samples may still be an MTKAIF/data-path rather than analog-bias symptom; R18's mic capture result will distinguish the bias hypothesis.

### R19 (linux `7.3.3-r24`, mobile `0.1-r7`): DCC microphone type and vendor UCM gain/route (built and QEMU-tested offline, 2026-12-29)

**Root cause of the all-zero AIN0 capture (offline evidence, no phone test yet).** R14–R18 connected the MT6359 analog capture path and left the microphone type at ACC (`mediatek,mic-type-0 = <1>`, R15/R18), but the handset's own vendor audio stack selects **DCC** for Mic1. The board's ODM audio config in the stock `super` image (`/odm/etc/audio/audio_device/audio_device.xml`, `builtin_Mic_Mic1`) and the vendor HAL binary (`/vendor/lib64/hw/audio.primary.mt6893.so`) show: `GetMicDeviceMode(0)`/`(1)` default to `2`, and `setMIC1Mode`/`setMIC2Mode` map `2` to `Mic1TypeDCCMode`/`Mic2TypeDCCMode` (`Mic_Type_Mux_0 = DCC`, value 3 in the MT6359 enum); `IsAudioSupportFeature(1)` is false on this board (`MTK_PLATFORM = MT6889`, debug props unset), so `getMicInfo()` selects `amic_proj` (Knowles SPH1642 analog mic), not `dmic_proj`. The vendor DTS only lists `micbias0/2-mv = <2500>` and no `mic-type`; the vendor codec defaults `mux_select` to IDLE until the HAL sets DCC. In mainline `mt6359.c`, ACC leaves `IS_DCC_BASE()` false: `mt_pga_l_event` never sets `RG_AUDPREAMPLDCCEN` (no precharge/DCC enable) and `mt_dcc_clk_connect` returns 0 so the `DCC_CLK` 50 kHz widget and its `MT6359_AFE_DCCLK_CFG0/1` clock are never powered. DCC is the only type that turns those on for AIN0. This matches the vendor HAL and explains why changing micbias to 2500 mV alone (R18) did not lift the exact digital zeros. The vendor ODM `builtin_Mic_Mic1` path also sets both `MISO0_MUX` and `MISO1_MUX` to `UL1_CH1`, and the vendor codec probe sets `ana_gain[AUDIO_ANALOG_VOLUME_MICAMP1] = 3` (18 dB, 6 dB/step); R19 sets the DCC type in DT and aligns the UCM `Mic` device with both board settings.

**Changes.** (1) `denniz-audio-mic.patch` board DTS: `mediatek,mic-type-0 = <3>` (DCC) replacing `<1>` (ACC); `denniz-audio-micbias.patch` context updated for the same line. No codec C code change: mainline `mt6359.c` already handles `MIC_TYPE_MUX_DCC`, `DCC_CLK`/`mt_dcc_clk_connect`, `RG_AUDPREAMPLDCPRECHARGE` and `RG_AUDPREAMPLDCCEN`. (2) `oneplus-denniz-mobile` `denniz-HiFi.conf` `Mic` device now sets `MISO1_MUX UL1_CH1` and `PGA1 Volume 3` (18 dB) on enable, and restores `MISO1_MUX UL1_CH2` and `PGA1 Volume 0` on disable; no output route, default verb or speaker path changes. Offline tests: `tests/test_audio.py` expects `mic-type-0 = <3>` and the new UCM fields; `make check` and `make test` pass. No phone contact in this worker.

**R19 offline build and verification.** Fresh pipeline root `build-host.example.invalid:~/nord2-work/denniz-pipeline-r19` built from clean committed HEAD `REWRITTEN-COMMIT`; the old R18 key was pre-seeded into the new root's `config_abuild`/`config_apk_keys` so all packages and the local APKINDEX are signed with the phone-trusted `builder@local-example.rsa`. Build ID `EXAMPLE-BUILD-ID` (`make image`): `linux-oneplus-denniz-7.3.3-r24` (`LOCAL-ARTIFACT-DIGEST`), `oneplus-denniz-mobile-0.1-r7` (`LOCAL-ARTIFACT-DIGEST`), `device-oneplus-denniz-0.5-r0` (`LOCAL-ARTIFACT-DIGEST`), `mesa-999926.3.3-r0` (`LOCAL-ARTIFACT-DIGEST`), `firmware-oneplus-denniz-private-1-r1` (`LOCAL-ARTIFACT-DIGEST`); artifact `boot.img` `LOCAL-ARTIFACT-DIGEST`, `oneplus-denniz.img` `LOCAL-ARTIFACT-DIGEST`, `kernel.config` `LOCAL-ARTIFACT-DIGEST`. `make verify BUILD=EXAMPLE-BUILD-ID` PASS; `check/check_r19.py` `83/83` PASS and `check/r19_audio.py` `128/128` PASS (DT `mic-type-0 = <3>`, DTB `LOCAL-ARTIFACT-DIGEST`, UCM `MISO1_MUX`/`PGA1 Volume`, modules signed, container unchanged). `compare.py` vs R18 `7.3.3-r23` shows only `.PKGINFO`/signature, `boot/vmlinuz` and `boot/dtbs/mediatek/mt6893-oneplus-denniz.dtb` (no kernel module changed; the fix is DT/UCM only); mobile differs only `HiFi.conf`, `.PKGINFO` and signature. Signed upgrade bundle `build-host.example.invalid:~/nord2-work/denniz-pipeline-r19/upgrade-from-r18` (`SHA256SUMS` `LOCAL-ARTIFACT-DIGEST`) upgrades `7.3.3-r23 -> 7.3.3-r24` and mobile `0.1-r6 -> 0.1-r7`; rollback restores both. QEMU R18 base -> upgrade -> R19 boot -> rollback -> R18 boot PASS (`vm-upgrade-r19/upgrade-test.log`, `LOCAL-ARTIFACT-DIGEST`); QEMU uses a plain kernel with no modules and proves package upgrade/rollback/boot only.

**Phone test plan (requires separate owner OK; phone not touched here).** Preconditions: phone on R18 (`linux-oneplus-denniz 7.3.3-r23`, mobile `0.1-r6`, device `0.5-r0`, optional `firmware-oneplus-denniz-tfa-private 1-r0`, container `600 root:root` `635300fb…`), cool start below 40 °C SoC / 35 °C battery, out of case on a non-flammable surface; keep `/root/nord2-example-44`, `/root/nord2-example-41`, `/root/nord2-example-39`, `/root/nord2-example-17`, `/root/nord2-example-14`, `r14-boot.img` `801ae24f…`, `r15-boot.img` `78f28d28…`, `r16-boot.img` `3193dd8f…`, `r17-boot.img`, `r18-boot.img` retained. **Stop limits: any SoC zone ≥ 60 °C or battery ≥ 42 °C**, +10 °C from start, >5 °C/s rise, unreadable/frozen sensor for 10 s, SSH loss over 15 s, any kernel warning/oops, any I2C/PMIC/codec/ASoC/tfa error, log flood, unexpected reset, swelling, smell, unusual heat, display flicker, touch loss or any unexpected sound. On any stop: do not write, unplug USB first, use the established bootloader/recovery route; never a plain `reboot` or a `userdata` flash.

1. **Install (OWNER OK)**: copy `r19/` bundle from PC, verify `SHA256SUMS` (`LOCAL-ARTIFACT-DIGEST`) on PC and phone, verify `KEY-OK`, dry-run `apk upgrade --repositories-file /dev/null -X /root/nord2-example-49/upgrade linux-oneplus-denniz oneplus-denniz-mobile` must list exactly `Upgrading linux-oneplus-denniz (7.3.3-r23 -> 7.3.3-r24)` and `Upgrading oneplus-denniz-mobile (0.1-r6 -> 0.1-r7)`; stop `denniz-ui`, apply, `sync`, record `/boot/boot.img` hash; check on PC with `verify-recovery-image.py`, equal hash, same partition UUIDs as `r18-boot.img`, unpacked kernel `LOCAL-ARTIFACT-DIGEST` matches artifact; flash `recovery` only, `fastboot reboot recovery`.
2. **Read-only first pass (no mixer writes, no capture/playback yet)**: confirm packages (`7.3.3-r24`, mobile `0.1-r7`, device `0.5-r0`, firmware `1-r0`), card 0 `mt6893_mt6359_denniz`, `Playback_1 hw:0,0`, `Capture_1 hw:0,1`, both `tfa9865` at `5-0034`/`5-0037` bound, one non-negative `mtkaif phases X/Y cycles X/Y` line, no kernel error/warning, `amixer -c 0 contents` `Speakers Switch` off, `I2S3_CH*` off, `HP/RCV/LOL` `Open`, `PGA_L_Mux None`, `ADC_L_Mux Idle`, `I2S3_HD_Mux Low_Jitter`, DT `audio-codec/mediatek,mic-type-0` = `00 00 00 03` (DCC), display `denniz-lkfb`/`card0-DSI-1`, Phosh renderer `gpu`, touch on, charger `[auto] inhibit-charge`, 18 thermal zones, temps far below limits; complete silence. If `mic-type-0` is not `03`, any node/control/error differs, or display/touch/thermal changes: stop and roll back.
3. **Supervised 1 s mic capture (OWNER OK, separate step)**: apply only `set _verb HiFi` + `set _enadev Mic` via batch (`alsaucm -b /tmp/nord2-example-51 -c mt6893_mt6359_d`), confirm read-only `PGA_L_Mux AIN0`, `ADC_L_Mux Left Preamplifier`, `UL1_CH1 ADDA_UL_CH1`/`UL1_CH2 ADDA_UL_CH2` on, `ADDA_UL_Mux MTKAIF`, `MISO0_MUX UL1_CH1`, `MISO1_MUX UL1_CH1`, `UL_SRC_MUX AMIC`, `AIF Out Mux Normal Path`, `PGA1 Volume` `3` (18 dB), then one capture:
   ```sh
   timeout 4 arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 1 /tmp/nord2-example-52
   python3 - <<'PY'
   import wave, struct, math
   w = wave.open('/tmp/nord2-example-52'); n = w.getnframes(); s = struct.unpack('<%dh' % n, w.readframes(n))
   nz = sum(1 for x in s if x); peak = max(abs(x) for x in s); rms = math.sqrt(sum(x*x for x in s)/len(s))
   print('frames', n, 'nonzero', nz, 'fraction', round(nz/n, 4), 'peak', peak, 'rms', round(rms, 1))
   PY
   ```
   **Expected:** `arecord rc=0`, ~96044-byte WAV, nonzero fraction > 0 (quiet-room peak/RMS recorded), no new dmesg error. **Failure reading (still all zero):** record nonzero fraction/peak/RMS, full new dmesg lines (especially `mtkaif phases` and any `mtkaif_chosen_phase` warning), read-only mixer state and codec DAPM debugfs while open if readable; do not change gains beyond the listed UCM Mic sequence; stop. Restore `set _verb HiFi` + disable device and explicit `PGA_L_Mux None`, `ADC_L_Mux Idle`, `UL1_CH1 ADDA_UL_CH1` 0, `UL1_CH2 ADDA_UL_CH2` 0, `MISO1_MUX UL1_CH2`, `PGA1 Volume 0`; remove `/tmp/nord2-example-52`.
4. **Restore/rollback (OWNER OK)**: restore mixer off as in 3, remove temporary files, confirm outputs off and silence. If rollback needed: `denniz-ui stop; cp /etc/apk/world /root/nord2-example-64; echo y | apk add --repositories-file /dev/null -X /root/nord2-example-49/rollback linux-oneplus-denniz=7.3.3-r23 oneplus-denniz-mobile=0.1-r6; cp /root/nord2-example-64 /etc/apk/world; sync`, verify `/boot/boot.img` matches saved R18 phone image; never flash `userdata`; if R19 does not boot, flash `r18-boot.img` first and run package rollback afterwards.

**Still unproven (offline):** whether the DCC type lifts the all-zero AIN0 capture (vendor HAL evidence is strong but only the phone can prove it); whether AIN0/Mic1 is the main handset mic and PGA 18 dB gives usable quiet-room level without clipping; whether `MISO1_MUX UL1_CH1` is required for mono ch1 in the AFE; MTKAIF phase calibration on hardware; TFA9874 audible/tone behavior and container protection limits; display/touch/charging/thermal behavior; rollback on the phone (QEMU only); QEMU uses a plain Linux 7.3.3 kernel with no modules and proves package upgrade/rollback/boot only.

### R20 (mobile `0.1-r8`, kernel unchanged `7.3.3-r24`): persistent sound card with stream-gated speaker amplifiers (offline only, 2026-12-29)

**Problem from R19 (checklist 22d).** With the temporary WirePlumber allow rule and the patched `Speaker.conf`, PipeWire exposed a working `Speaker` profile (sink + source), the quiet tone was clean, and the microphone capture was nonzero through the normal Pulse path. But stock PipeWire ACP activates every UCM device of the selected verb at profile activation: in `acp_card_set_profile()` (`acp.c`, ACP from PipeWire `1.6.12-r3`) it enables every output and input mapping after `_verb`, so a persistently active profile leaves `Speakers Switch` set to `1`. Keeping the switch off in UCM made the tone inaudible, because the `Speakers` DAPM pin was disconnected. The old disable rule and original UCM files were restored.

**Chosen design: persistent UCM profile and WirePlumber allow rule; no kernel change and no runtime helper.** The amplifier power is already gated by ASoC DAPM on the playback stream, not by the `Speakers Switch` pin switch:

- `mt6893-mt6359-denniz.c` in `denniz-audio-speaker.patch` adds only `SND_SOC_DAPM_SPK("Speakers")` with `SOC_DAPM_PIN_SWITCH("Speakers")`, routes `Speaker Right OUT` and `Speaker Left OUT` to it, and disables the pin in `late_probe`. `Speakers Switch` connects the software route only; it is not a supply/event widget.
- `tfa9865.c` in `denniz-audio-amp.patch` models each TFA9874 `Amp` as `SND_SOC_DAPM_OUT_DRV_E(..., tfa9873_amp_event, SND_SOC_DAPM_POST_PMU | SND_SOC_DAPM_PRE_PMD)`, fed by `SND_SOC_DAPM_AIF_IN("AIFINL", "Playback", ...)` with the DAI `stream_name = "Playback"`. `tfa9873_power_up()` (which clears the hardware `PWDN` bit) runs only in the ON branch of that widget event; the OFF/pre-power-down branch calls `tfa9865_update_ampe()` and sets `PWDN` again. Probe leaves `PWDN` set (`regmap_set_bits(... PWDN)`), and `tfa9865_update_ampe()` requires both `powered && unmuted`, while `tfa9865_mute_stream()` only updates `AMPE`, never `PWDN`.
- In ASoC DAPM core (`soc-dapm.c`), `dapm_is_connected_ep()` treats a sink/output pin as connected only when `w->connected` is set and requires an active source/stream endpoint for the input side; `dapm_dai_stream_event()` sets the DAI widget's `is_ep` only on `SND_SOC_DAPM_STREAM_START` and clears it on `STREAM_STOP`. Therefore with `Speakers Switch = 1` and no playback stream, the `Amp` widget has no active input endpoint, `tfa9873_amp_event(POST_PMU)` does not run, and both TFA9874s stay in power-down (`PWDN=1`); the same applies to the capture chain with no capture stream. The BE link's `.ignore_suspend = 1` only affects system suspend, not idle stream gating. No option (c) change is needed; the existing widget ordering already implements default-off/stream-time power.

**UCM and WirePlumber changes.** `denniz-Speaker.conf` becomes the persistent normal-app verb: `SectionVerb.EnableSequence` arms `I2S3_CH1/2 DL1_CH1/2` and the AIN0 capture route (`UL1_CH1/2 ADDA_UL_CH1/2`, `ADDA_UL_Mux MTKAIF`, `MISO0/1_MUX UL1_CH1`, `AIF Out Mux Normal Path`, `UL_SRC_MUX AMIC`, `PGA_L_Mux AIN0`, `ADC_L_Mux Left Preamplifier`, `PGA1 Volume 3`) so ACP's probe, which sets the verb and opens the PCMs before any UCM device is enabled, succeeds; `SectionVerb.DisableSequence` undoes them. `SectionDevice."Speaker"` keeps `I2S3_CH*` and `Speakers Switch` enable/disable and `PlaybackPCM hw:${CardId},0`; a `SectionDevice."Mic"` copies the HiFi `Mic` route with `CapturePCM hw:${CardId},1`, one channel. `denniz-sound.conf` replaces `denniz-no-autosound.conf` and sets `device.disabled = false` for `api.alsa.card.name = "mt6893_mt6359_denniz"`; it starts no program and opens no PCM. `denniz-ui-session` masks the GNOME `libcanberra-login-sound.desktop` autostart for the Phosh session (`Hidden=true` in `$XDG_CONFIG_HOME/autostart`) so enabling the card cannot play a login sound. `oneplus-denniz-mobile` is `0.1-r8`; no kernel, DT, module, boot image, device or optional firmware package changes.

**Offline checks.** `make check` PASS. `python3 -m unittest tests.test_audio tests.test_mobile -v`: 85 tests OK, including the new persistent-profile/ACP-probe checks, the UCM/DAPM idle amp gating checks and the session login-sound mask. `alsaucm` is not installed on the PC (`which alsaucm` empty), so UCM syntax was checked structurally and against the exact profile that worked in R19 22d. **build-host.example.invalid offline build, verification and QEMU:** new root `~/nord2-work/denniz-pipeline-r20` seeded from R19 caches/packages/state/keys; `make plan` reused firmware/linux/device/mesa and rebuilt only mobile; build `EXAMPLE-BUILD-ID` (`REWRITTEN-COMMIT` clean) `make verify` PASS, `make test` 215 run OK (8 skipped), `check_r20.py` 86/86 PASS and `r20_audio.py` 135/135 PASS; kernel `Image` `039a8b53…`, DTB `38901c49…` and `kernel.config` `b1808d94…` identical to R19; linux APK identical to R19, mobile APK `9ac34387…` changes only expected UCM/WirePlumber/session files; signed upgrade bundle `upgrade-from-r19` (`SHA256SUMS` `e508256c…`); QEMU R19 -> R20 upgrade, R20 boot, rollback, R19 boot PASS (`vm-upgrade-r20/upgrade-test.log` `cf9bb3e8…`; plain kernel, no modules, proves package upgrade/rollback/boot only). No phone contact. Still unproven on hardware: TFA9874 `PWDN`/DAPM idle read-back, no pop on stream start/stop, PipeWire idle suspend timing, login-sound masking in the real Phosh session, and phone reboot/rollback. The exact phone trial and restore procedure is in [PHONE-TEST-CHECKLIST.md](PHONE-TEST-CHECKLIST.md) section 24 (and 23b).
