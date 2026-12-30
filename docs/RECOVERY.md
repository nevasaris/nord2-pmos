# Recovery and rollback: R20

This page covers the installed R20 release on this one DN2103. It replaces the install and rollback commands of checklist sections 23b and 24b.

**Status.** R20-to-R19 package rollback passed in QEMU. It has **not** run on the phone, and neither has the script below. This page authorizes nothing: every connection, package change, restart and playback needs the owner's approval at that moment.

## Which case is it?

| Phone state | What to do |
| --- | --- |
| SSH works and a root shell opens | [Package rollback](#ssh-works-package-rollback). No flash is needed: R19 and R20 use the same kernel and boot image |
| SSH works, only the shell or audio is broken | Keep the SSH session open and collect logs first. A rollback is optional |
| SSH is lost, or the phone does not start | [No SSH](#no-ssh-stop-and-identify). Package rollback is impossible without a root shell |
| Heat, smell or swelling | Unplug USB first and move away from the phone. Do not rely on poweroff to cut power |

The [session stop limits](PHONE-TEST-CHECKLIST.md#stop-limits-for-the-whole-session) apply throughout.

## SSH works: package rollback

| Item | Value |
| --- | --- |
| Rollback repository | `/root/nord2-example-56/rollback`, **not** `/root/nord2-example-49/rollback` (that one holds the R18 packages) |
| Change | `oneplus-denniz-mobile` `0.1-r8 -> 0.1-r7`, nothing else |
| `/root/nord2-example-56/SHA256SUMS` | `LOCAL-ARTIFACT-DIGEST` |
| `/boot/boot.img`, before and after | `LOCAL-ARTIFACT-DIGEST` |

The retained PC bundle passed the manifest and all six file checks on December 30. Both APK indexes and package metadata matched the expected aarch64 versions. The saved R19 phone image matched the hash above and passed `verify-recovery-image.py`. These checks establish file identity and image structure only.

The helper below still needs a QEMU rehearsal before phone use. Its exact rollback simulation wording is an assumption. If the output differs, stop and compare with the actual transaction in QEMU.

### 1. Define the procedure

Use only with separate owner approval in an existing root session. Defining it changes nothing. Without `--apply` it only simulates.

```sh
denniz_change() (
	set -u
	die() { echo "STOP: $*" >&2; exit 1; }
	pkg=oneplus-denniz-mobile; r=/root/nord2-example-56
	world=/etc/apk/world; boot=/boot/boot.img; conf=/etc/denniz/mobile.conf
	boot_sum=LOCAL-ARTIFACT-DIGEST
	case "${1:-}" in
		rollback) from=0.1-r8; to=0.1-r7; verb=Downgrading; cmd=add; repo=$r/rollback; target="$pkg=$to" ;;
		install) from=0.1-r7; to=0.1-r8; verb=Upgrading; cmd=upgrade; repo=$r/upgrade; target=$pkg ;;
		*) die "use: denniz_change rollback|install [--apply]" ;;
	esac
	[ "$#" -le 2 ] || die "too many arguments"
	case "${2:-}" in ''|--apply) ;; *) die "unknown option: $2" ;; esac
	installed() { apk info -v 2>/dev/null | grep -qxF "$pkg-$1"; }
	others() { apk info -v 2>/dev/null | grep -v "^$pkg-[0-9]" | sort; }
	unpinned() { grep -Ev "^$pkg([=<>~@].*)?\$" "$1" | sort; }
	boot_ok() { echo "$boot_sum  $boot" | sha256sum -c -; }

	[ "$(id -u)" = 0 ] || die "not root"
	cd "$r" || die "no bundle in $r"
	echo "LOCAL-ARTIFACT-DIGEST  SHA256SUMS" |
		sha256sum -c - || die "wrong bundle"
	sha256sum -c SHA256SUMS || die "damaged bundle"
	boot_ok || die "unexpected $boot"
	installed "$from" || die "$pkg $from is not installed"

	plan=$(apk "$cmd" --simulate --repositories-file /dev/null -X "$repo" "$target" 2>&1) ||
		{ printf '%s\n' "$plan"; die "simulation failed"; }
	printf '%s\n' "$plan"
	steps=$(printf '%s\n' "$plan" | grep -E '^\( *[0-9]+/[0-9]+\)')
	[ "$steps" = "(1/1) $verb $pkg ($from -> $to)" ] || die "unexpected transaction"
	[ "${2:-}" = --apply ] || { echo "SIMULATION OK, nothing changed"; exit 0; }

	b=$(mktemp -d "/root/nord2-example-66$1.XXXXXX") || die "no backup directory"
	cp -p "$world" "$b/world" && cp -p "$conf" "$b/mobile.conf" && others > "$b/packages" &&
		[ -s "$b/world" ] && [ -s "$b/packages" ] && sync || die "backup failed"
	echo "backup: $b"
	denniz-ui stop && [ "$(systemctl is-active denniz-ui.service)" = inactive ] ||
		die "cannot confirm the shell stopped"
	apk "$cmd" --repositories-file /dev/null -X "$repo" "$target" ||
		die "apk failed. World was not restored, backup in $b. Do not restart"

	# "apk add name=version" pins the version in world. Undo only that pin.
	[ "$(unpinned "$world")" = "$(unpinned "$b/world")" ] || die "other world entries changed, backup in $b"
	cmp -s "$b/world" "$world" ||
		{ cp -p "$b/world" "$world.denniz" && mv "$world.denniz" "$world"; } || die "world not restored"
	installed "$to" || die "$pkg $to is not installed"
	[ "$(others)" = "$(cat "$b/packages")" ] || die "another package changed"
	cmp -s "$b/mobile.conf" "$conf" || die "$conf changed, backup in $b"
	boot_ok || die "$boot changed"
	sync || die "sync failed"
	echo "DONE: $pkg $to, backup in $b"
)
```

### 2. Simulate (owner approval to connect)

```sh
denniz_change rollback
```

Continue only if the last line is `SIMULATION OK, nothing changed`. Any `STOP:` line ends the attempt. Keep the output; do not work around the check.

### 3. Apply (separate owner approval)

```sh
denniz_change rollback --apply
```

It repeats every check and the simulation first. If apk asks for confirmation, answer only after its list matches the simulation. Success is the `DONE:` line. On `STOP:` after the package change began, **keep SSH open and do not restart** until the state is understood.

`install` instead of `rollback` is the R19-to-R20 direction. It has the same two steps and approvals.

### 4. Restart audio and check

```sh
uid=$(systemctl show -p User --value denniz-ui.service)
user=$(getent passwd "$uid" | cut -d: -f1); home=$(getent passwd "$uid" | cut -d: -f6)
as_user() { runuser -u "$user" -- env LC_ALL=C XDG_RUNTIME_DIR="/run/user/$uid" "$@"; }
echo "desktop user: ${user:?STOP: not found}, home: ${home:?STOP: not found}"
```

If the last line does not name the expected desktop user, stop. Otherwise:

```sh
as_user systemctl --user restart pipewire pipewire-pulse wireplumber
ls /usr/share/wireplumber/wireplumber.conf.d/
as_user pactl list cards; as_user pactl list short sinks
```

- **After rollback to R19:** `90-denniz-no-autosound.conf` is present and `90-denniz-sound.conf` absent, no card is listed, and `auto_null` is the only sink.
- **On R20:** the reverse. The card is listed with active profile `Speaker`. Then run the volume check below.

### What stays untouched

- **World:** only the temporary version pin is removed. Never copy an older saved world, such as `/root/nord2-example-65`, over it.
- **User files:** leave everything in the user's home. `~/.config/autostart/libcanberra-login-sound.desktop` may be the user's own file; it only keeps the login sound off and is harmless on R19. Leave WirePlumber's saved state too.
- **Package files:** do not copy `Speaker.conf` or the WirePlumber rule back by hand. That leaves files that disagree with the package database.
- **Existing backups:** keep `/root/nord2-example-56`, `/root/nord2-example-57` and older bundles. Do not rerun the old backup commands: on R20 they would save the R20 `Speaker.conf` over the R19 copy.

## Volume check after suspend (R20 only)

On R20 the volume was found at 100 % after an immediate readback had confirmed 40 % ([24d](PHONE-TEST-CHECKLIST.md#L2676)). An immediate readback therefore proves nothing. After any playback, with all streams closed and `as_user` defined as above:

```sh
denniz_volume() (
	sink=alsa_output.platform-sound.Speaker__Speaker__sink
	state() { as_user pactl list short sinks | awk -v s="$sink" '$2 == s { print $NF }'; }
	level() { as_user pactl get-sink-volume "$sink" | grep -oE '[0-9]+ +/ +[0-9]+%' | awk '{ print $1 }' | sort -u; }
	sleep 15
	[ "$(state)" = SUSPENDED ] || { echo "STOP: sink is not suspended"; exit 1; }
	current=$(level)
	case "$current" in ''|*[!0-9]*) echo "STOP: missing or inconsistent volume"; exit 1 ;; esac
	echo "volume after suspend: $current"
	[ "$current" = 26214 ] || as_user pactl set-sink-volume "$sink" 26214 || { echo "STOP: volume not set"; exit 1; }
	for i in 1 2 3; do
		sleep 5
		[ "$(state)" = SUSPENDED ] && [ "$(level)" = 26214 ] ||
			{ echo "STOP: volume or sink state changed"; exit 1; }
	done
	echo "VOLUME OK: 40 %, suspended"
)
denniz_volume
```

It may write the sink volume once, so it belongs to an approved audio step. Record the first value even if the check passes. On `STOP:`, play nothing more.

## No SSH: stop and identify

Losing SSH does not prove that the phone is unbootable. Change nothing until the state is known.

1. Check for heat, then the cable, the USB network interface on the PC and, if it was set up, the Wi-Fi address. Note what the screen shows.
2. If SSH returns, use the package route above.
3. If the phone is in fastboot, these commands only read: `fastboot devices`, `fastboot getvar product` (`oplus6893`), `fastboot getvar is-userspace` (`no`).
4. With owner approval, start the **existing** recovery image once, from the boot menu or with `fastboot reboot recovery`. This writes no partition.
5. If that fails, stop and record the evidence. R20 changed no boot file, so a failed start is not by itself a reason to flash `recovery`.

**Do not** use a plain `reboot` or select a normal start: that can enter Android, which has replaced `recovery` before. There is no approved flashing procedure for R20 here. Any flash is a separate plan and a separate owner decision.

## Limits of the rescue options

| Option | Limit |
| --- | --- |
| Package rollback | Needs a working root shell. Phone run still outstanding |
| Bundles and backups in `/root` | They are on `userdata`, so they are lost or unreachable with it |
| Independent rescue system | **None installed.** Linux occupies `recovery`, and `fastboot boot` is not usable on this bootloader |
| Saved TWRP image | Restores `recovery` only and would replace the Linux boot image. It restores neither data nor Android |
| `userdata` | No current backup, by the owner's earlier decision. Rewriting it erases everything |
| Stock Android | No verified way back |

An independent rescue path must be documented and tested before any boot target changes.
