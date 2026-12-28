# Nord 2 build pipeline: implementation plan and usage guide

**Status: implemented locally; remote validation pending.** Use `make check` and `make test` for offline checks. The checklist below describes acceptance criteria, not completed validation. Keep the [manual build environment](../README.md#build-on-108010) intact.

## Source baseline and rollback

`4180dbba715c` is the pre-pipeline source baseline, **not** a hardware-tested image ID. To inspect or reproduce those recipes without disturbing current work, run `git archive 4180dbba715c | tar -x -C /path/to/empty-directory` in this checkout, using a fresh empty directory. To undo a package change on a clean branch, use `git revert <package-commit>` and rerun `make check` and `make test`. This does not roll back a device.

Before replacing a candidate, record its build ID and preserve its complete private archive, manifest and checksums. Recheck the selected pair with `make verify BUILD=<id>`; never mix builds. `latest-verified` tracks image checks, not a successful boot. Keep hardware test records separately and do not designate a known-good pair without them. On failure stop, retain the previous archive, and do not flash. [FIRST-BOOT.md](FIRST-BOOT.md) records a historical TWRP fallback, not a stock or user-data restore.

## Goal and boundaries

From the local checkout, run one command to produce a private, verified candidate on `build-host.example.invalid`. For development, rebuild only what changed. Measure elapsed time from invoking the command to getting a usable artifact, including sync and verification.

Use Make for discoverable commands, Python 3 for orchestration and tests, SSH for transport, and the existing pmbootstrap recipes for authoritative builds. Keep the existing manual build environment usable. No phone connection, flashing, rebooting, image deployment, public uploads or unattended hardware tests. A verified image is **not** a hardware-tested image.

## Implementation order

### 1. Establish a baseline and a read-only preflight

- [ ] Add `Makefile` targets `help`, `doctor` and `check`, backed by `tools/build.py`. Keep host and directory overrides in a gitignored local config with a tracked example. Do not store credentials.
- [ ] Check SSH host identity through normal SSH configuration, disk space, CPU, memory, available tools and the interactive sudo path. Check pmbootstrap **3.13.1**, the pmaports base **9fdaf1a495**, device `oneplus-denniz`, `systemd-edge` and UI `none`. Report mismatches without changing the existing setup.
- [ ] Check local recipe syntax, source lists and SHA-512 entries offline. Separately verify host-only donor and firmware inputs on the host. Distinguish missing inputs from checksum failures. Check patch application against the pinned kernel source before compiling.
- [ ] Time the manual clean build, unchanged repeat, handoff module edit, volume-key DT edit and device-only edit in a disposable workspace. Record versions, job count, timings and cache state. Use these as the comparison, not estimated speedups.

**Done when:** an invalid local checksum fails without SSH; a missing host donor or wrong tool version fails before any build. The guide explains each failure and how to fix it.

### 2. Build packages through one remote entry point

- [ ] Add `make plan` to preview changed inputs, files to send, invalidated packages and reasons. Default to a clean committed snapshot. `DIRTY=1` explicitly includes tracked edits and records their content digest; report untracked source files and require staging them first. Never silently build HEAD instead of local edits.
- [ ] Stage only allowlisted source files from the three Denniz packages and required verification tools. No whole-repository sync or destructive mirroring. Provision a separate pipeline checkout, config and work directory. Reuse verified private inputs only on the host; never copy them back to Git. Lock shared build state to one writer at a time.
- [ ] Add `make checksums` as an explicit reviewable update for edited local source entries only. Never regenerate trusted upstream, donor or private blob pins. `check` and builds must not edit the checkout.
- [ ] Run the existing recipes in dependency order: private firmware and kernel before the device package. Pass through interactive prompts using an SSH terminal. Stream logs, preserve exit status and save a private log on failure. Never capture passwords.
- [ ] Key reuse on actual input contents, pinned sources, build configuration, dependencies and toolchain, not just package version. Force changed recipes to rebuild even when `pkgrel` is unchanged. Confirm that the intended package was selected, not an old cached APK.

**Done when:** a firewall-only edit rebuilds the device package without recompiling Linux; two simultaneous requests cannot corrupt the workspace; a failed sync leaves the manual tree and private inputs intact.

### 3. Generate, verify and archive matched images

- [ ] Implement `make image` as a host-only pmbootstrap install/export using the selected packages. `make full` starts from clean build state, bypasses development caches and requires a clean source snapshot. Neither command accepts a phone target.
- [ ] Run [verify-recovery-image.py](../verify-recovery-image.py) unchanged for Android v2 layout, recovery capacity, kernel and donor payload checks. Add a separate read-only pair verifier for `boot.img` and `oneplus-denniz.img`: inspect the inner boot/root filesystems, compare the expected root identifier with the actual filesystem, check storage dependencies in the initramfs and match the kernel release to installed modules. Fail closed if a check cannot be completed.
- [ ] Save both images together with `SHA256SUMS`, `manifest.json`, the kernel config, package versions, source identity, build timings, logs and verification results. Use unique build IDs including time and revision, with a suffix for dirty snapshots. Restrict access to the build user. Images can contain per-device data.
- [ ] Expose `make builds` and `make verify BUILD=<id>`. Publish `latest-verified` atomically only after all checks pass. Keep failed runs separate. Never replace a manually designated known-good build. No automatic pruning in the first version.

**Done when:** one clean build produces a pair that passes independent re-verification. Corrupting a copy, substituting a mismatched root image or interrupting a build must fail without advancing `latest-verified`. Never reuse the historical hashes in [FIRST-BOOT.md](FIRST-BOOT.md) for a new build.

### 4. Speed up common development changes

- [ ] Keep a separate prepared kernel tree and output directory for development. Validate compiler, kernel revision, patches, effective config, local version and generated build metadata before reuse. Enable `ccache` only after confirming the cross-compiler actually uses it. Set parallelism from measured CPU and memory limits.
- [ ] `make module BASE=<id>` builds `denniz_fastboot_handoff.ko` against the matching prepared kernel and checks release, vermagic and required exported symbols. Refuse an incompatible or unavailable base. Do not install or load the module.
- [ ] `make dtb` rebuilds the **embedded Denniz board DT** and the necessary `Image.gz` targets. Confirm the new DT is embedded. The LK table and recovery DTBO are separate pinned donors, never outputs of this target. If a safe incremental path cannot be proven, fall back to a normal kernel build and explain why.
- [ ] `make kernel` builds the kernel and matching modules. Keep development outputs separate from release packages. `make image` must use packaged inputs, not an arbitrary loose module or kernel.
- [ ] Repeat phase 1 measurements, recording cold and warm runs separately. Compare the resulting config, DT changes, module compatibility and image checks against a clean build. Document measured timings and any remaining bottleneck.

**Done when:** a compatible module-only edit skips the full kernel build, a DT change reaches the embedded DT, incompatible state triggers a safe rebuild or explicit failure, and measured iteration time improves over the baseline.

### 5. Documentation and regression tests

Documentation ships **with each phase**. This last step checks the complete workflow before switching the README quick start to the pipeline.

- [ ] `README.md`: prerequisites, quickest successful build, link to `BUILDING.md` and preserved manual fallback. `make help`: list only implemented targets and their outputs.
- [ ] `BUILDING.md`: verify the examples below from a fresh checkout. Explain one-time host provisioning, prompts, local overrides, privacy, cache invalidation, finding logs, failed builds, disk pressure and recovering a previous artifact by ID. Document what each verification check does **not** prove.
- [ ] `tests/`: use fake SSH/pmbootstrap commands and synthetic fixtures for offline tests of input selection, invalidation, checksum handling, command failures, locking and manifest publication. Keep private data out of fixtures and CI. Run the real end-to-end smoke test only on the private build host.
- [ ] Have someone follow the guide without extra instructions. Confirm a fresh checkout, a tracked local edit and a deliberately failed verification all behave as documented. Record results before declaring the pipeline ready.

Defer Git triggers, dashboards and scheduled builds until the manual path works reliably and interactive credentials and private inputs have a safe unattended design.

## Draft usage guide — planned commands

Run from the repository root on the development machine. The build host is `build-host.example.invalid`; use your own SSH identity. The phone does not need to be attached. All build outputs stay on the private host.

### First setup and first build

1. Install Git, Make, Python 3 and an SSH client locally. Confirm host access and verify the host key through a trusted channel. The host needs the pinned tools, pmaports checkout and device-specific inputs described in the [README](../README.md). Do not put private inputs in this checkout.
2. Run the checks below. Resolve every `doctor` failure before starting a build. Run builds in an interactive terminal. Each pmbootstrap stage validates sudo on the shared SSH terminal before logging starts. During that stage, the runner requests noninteractive renewal once a minute for up to two hours. No renewal process runs between stages or after exit. Stay available for prompts: host policy can require reauthentication, and image account setup may need input.

```sh
make help       # Show supported targets
make check      # Local recipe and checksum validation; no network
make doctor     # Read-only host and private-input checks
make plan       # Preview source snapshot and rebuild decisions
make full       # Clean package build, image generation and verification
make builds     # List build IDs, status, elapsed time and host paths
```

A successful image build should print a build ID, private artifact directory and verification summary. Save that ID. A successful package-only build does not produce an image pair.

### Everyday development

| What changed? | Command | Expected result |
|---|---|---|
| Firewall, SSH or module defaults | `make device` | Updated device APK; reuse valid dependencies |
| Handoff driver only | `make module BASE=<id>` | Experimental `.ko` for that kernel, not installed |
| Volume keys or board DT | `make dtb` | Updated development kernel with embedded DT |
| Kernel config or other driver | `make kernel` | Kernel and matching modules |
| Need a complete test candidate | `make image` | Verified pair from current packaged sources |
| Need a clean baseline | `make full` | Clean build and verified pair |
| Recheck an archived candidate | `make verify BUILD=<id>` | Recomputed hashes and pair verification |

Replace `<id>` with an actual ID from `make builds`. Use `DIRTY=1` on development commands to include reviewed tracked edits. Example for an uncommitted firewall change:

```sh
make checksums                # Update eligible changed local entries only
git diff HEAD -- device/testing/  # Review staged and unstaged changes
make check
make plan DIRTY=1             # Confirm Linux is not scheduled for rebuild
make device DIRTY=1           # Build just the affected package and dependencies
make image DIRTY=1            # Optional: assemble and verify the complete pair
```

### If something goes wrong

- **Checksum mismatch:** review the changed input. For an intended local source edit, use `make checksums` and inspect the diff. For donor, firmware or upstream mismatches, stop and restore the pinned input on the host.
- **Unexpected rebuild:** inspect `make plan` with the same `DIRTY` setting. Check the reported configuration, dependency or compiler change before clearing anything.
- **Build interrupted or verification failed:** use `make builds` to locate the failed stage and log. Fix the issue and rerun. Do not combine separate builds or assume the newest directory is valid.
- **Need the previous candidate:** select its exact ID from `make builds`, re-run `make verify BUILD=<id>`, and keep the two images together. This retrieves a build for review; it does not restore a phone. Hardware testing remains a separate supervised decision.
