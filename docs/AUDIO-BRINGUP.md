# Audio bring-up on the OnePlus Nord 2 5G (DN2103, denniz)

Status: **R12 (kernel `7.3.3-r13`) installed on the phone and read-only audio
enumeration run on 2026-12-29; no sound card, no module load, no mixer write.**
No internal ALSA card exists on R11 or R12. This note records the real hardware, what
the mainline/fork kernel and packages have, what was changed locally, and the
supervised phone plan for after the owner builds and approves a test image.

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

### Next steps after this commit (not implemented)

1. A denniz machine card for MT6893 AFE + MT6359 (reuse the mainline
   `mt8192-mt6359` card patterns / `mtk-soundcard` helpers; capture first, then
   headphone output). Keep I2S3/TFA9874 out of that card.
2. ALSA UCM in the mobile package once a card exists (device names from
   `audio_policy_configuration.xml`: Speaker, Earpiece, Built-In Mic, Built-In Back Mic).
3. TFA9874 speakers/earpiece: obtain the handset's own `tfa98xx.cnt` container
   (owner-approved, read-only) and port the vendor NXP driver or find upstream
   support. This is the only path to internal playback; do not guess register values.
   The copied `camera_main_two@37` node on i2c8 is removed in this change, offline,
   because the real TFA9874 left amplifier is also at 0x37 (vendor overlay `:23-31`);
   i2c8 stays disabled and no amplifier node is added.
4. USB-C analog headset via FSA4480 only after Type-C/analog-audio support exists.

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

### Step 3 — future playback/microphone test (after a machine driver exists)

Only with separate owner OK. Start with the lowest mixer volume, a quiet 440 Hz tone
or speech for at most 10 s, and `denniz-ui`/thermal status open. **What to listen for:**
a clear tone from the bottom loudspeaker and (when selected) the top earpiece; no
thump, click, crackle, buzz, rattle or silence-with-heat. Stop immediately on any
unexpected sound or smell. For microphone capture, record 3 s with `arecord` to a
temp file, play it back, and check speech is clear with no hum or echo; stop on noise
or thermal rise. Do not test TFA9874 speakers until the vendor container and driver
are in place and the owner approves a low-volume trial.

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

- If the new image does not boot or misbehaves: restore the saved R11
  `recovery`/boot image using the existing rollback procedure; do not rely on a plain
  reboot.
- If a later package change is the cause: use the existing package rollback (R11
  `linux-oneplus-denniz=7.3.3-r12`, mobile `0.1-r3`), then flash the saved R11 kernel
  image if the DT was changed. Keep the phone attended and cool.

[opr]: https://github.com/OnePlusOSS/android_kernel_oneplus_mt6893/tree/LOCAL-ARTIFACT-DIGEST
[opt]: https://github.com/OnePlusOSS/android_vendor_mediatek_kernel_modules_mt6893/tree/LOCAL-ARTIFACT-DIGEST
