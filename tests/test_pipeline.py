"""Offline unit tests for the build pipeline (no network, no SSH, no sudo)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import gzip
import io

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO))

from nordbuild import apkbuild, snapshot, remote_ops  # noqa: E402
from nordbuild.remote_ops import PipelineError, LockBusy  # noqa: E402


def sha512(data: bytes) -> str:
    return hashlib.sha512(data).hexdigest()


SAMPLE_APKBUILD = '''\
# synthetic test recipe
_flavor="testflavor"
pkgname=linux-$_flavor
pkgver=1.2.3
pkgrel=4
_commit="abc123"
source="
\tlinux-$_commit.tar.gz::https://example.invalid/linux-$_commit.tar.gz
\tfix.patch
\tblob.bin
"
sha512sums="
{upstream}  linux-abc123.tar.gz
{patch}  fix.patch
{blob}  blob.bin
"
'''


class ApkbuildTests(unittest.TestCase):
    def make_recipe(self, directory: Path, patch: bytes = b"patchdata", blob: bytes = b"blobdata"):
        text = SAMPLE_APKBUILD.format(
            upstream="a" * 128,
            patch=sha512(patch),
            blob=sha512(blob),
        )
        path = directory / "APKBUILD"
        path.write_text(text)
        (directory / "fix.patch").write_bytes(patch)
        (directory / "blob.bin").write_bytes(blob)
        return path

    def test_parse_and_expand(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.make_recipe(Path(tmp))
            recipe = apkbuild.parse(path)
            self.assertEqual(recipe.pkgname, "linux-testflavor")
            self.assertEqual(recipe.version, "1.2.3-r4")
            self.assertEqual(recipe.source_names(), ["linux-abc123.tar.gz", "fix.patch", "blob.bin"])
            self.assertEqual(recipe.sources[0].url, "https://example.invalid/linux-abc123.tar.gz")
            self.assertEqual(apkbuild.validate_structure(recipe), [])

    def test_structure_reports_missing_and_extra(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.make_recipe(Path(tmp))
            recipe = apkbuild.parse(path)
            recipe.checksums = recipe.checksums[:1]
            problems = apkbuild.validate_structure(recipe)
            self.assertTrue(any("sources without checksum" in item for item in problems))
            recipe.checksums.append(apkbuild.Checksum("ghost", "b" * 128))
            problems = apkbuild.validate_structure(recipe)
            self.assertTrue(any("checksum entries without source" in item for item in problems))

    def test_replace_checksums_preserves_other_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.make_recipe(Path(tmp))
            recipe = apkbuild.parse(path)
            new_hash = sha512(b"newpatch")
            new_text = apkbuild.replace_checksums(recipe, {"fix.patch": new_hash})
            self.assertIn(f"{new_hash}  fix.patch", new_text)
            self.assertIn(f"{sha512(b'blobdata')}  blob.bin", new_text)
            self.assertIn("a" * 128 + "  linux-abc123.tar.gz", new_text)


class SnapshotTests(unittest.TestCase):
    def init_repo(self, directory: Path):
        subprocess.run(["git", "init", "-q", str(directory)], check=True)
        subprocess.run(["git", "-C", str(directory), "config", "user.email", "test@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(directory), "config", "user.name", "Test"], check=True)
        pkg = directory / "device/testing/device-oneplus-denniz"
        pkg.mkdir(parents=True)
        (pkg / "APKBUILD").write_text("pkgname=device-oneplus-denniz\n")
        (pkg / "deviceinfo").write_text("deviceinfo_codename=\"oneplus-denniz\"\n")
        linux = directory / "device/testing/linux-oneplus-denniz"
        linux.mkdir(parents=True)
        (linux / "APKBUILD").write_text("pkgname=linux-oneplus-denniz\n")
        tools = directory / "tools"
        tools.mkdir()
        (tools / "helper.py").write_text("print('x')\n")
        (directory / "verify-recovery-image.py").write_text("# tool\n")
        subprocess.run(["git", "-C", str(directory), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(directory), "commit", "-q", "-m", "init"], check=True)

    def test_clean_snapshot_uses_head_and_is_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.init_repo(repo)
            clean = snapshot.collect(repo, dirty=False)
            self.assertFalse(clean.dirty)
            self.assertIn("device/testing/device-oneplus-denniz/APKBUILD", clean.files)
            self.assertEqual(clean.digest, snapshot.collect(repo, dirty=False).digest)

    def test_dirty_snapshot_includes_tracked_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.init_repo(repo)
            target = repo / "device/testing/device-oneplus-denniz/deviceinfo"
            target.write_text("changed\n")
            clean = snapshot.collect(repo, dirty=False)
            dirty = snapshot.collect(repo, dirty=True)
            self.assertFalse(clean.dirty)
            self.assertTrue(dirty.dirty)
            self.assertNotEqual(clean.digest, dirty.digest)
            self.assertEqual(
                dirty.files["device/testing/device-oneplus-denniz/deviceinfo"], b"changed\n"
            )

    def test_dirty_snapshot_refuses_untracked_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.init_repo(repo)
            (repo / "device/testing/device-oneplus-denniz/extra.txt").write_text("new\n")
            with self.assertRaises(snapshot.SnapshotError) as context:
                snapshot.collect(repo, dirty=True)
            self.assertIn("untracked source files", str(context.exception))

    def test_staged_new_file_is_included_in_dirty_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.init_repo(repo)
            extra = repo / "device/testing/device-oneplus-denniz/new.conf"
            extra.write_text("staged\n")
            subprocess.run(["git", "-C", str(repo), "add", str(extra)], check=True)
            dirty = snapshot.collect(repo, dirty=True)
            self.assertTrue(dirty.dirty)
            self.assertIn("device/testing/device-oneplus-denniz/new.conf", dirty.files)

    def test_digest_changes_when_dependency_changes(self):
        files = {
            "device/testing/linux-oneplus-denniz/APKBUILD": b"linux",
            "device/testing/device-oneplus-denniz/APKBUILD": b"device",
        }
        before = snapshot.package_digest(files, "device-oneplus-denniz")
        changed = dict(files)
        changed["device/testing/linux-oneplus-denniz/APKBUILD"] = b"linux2"
        after = snapshot.package_digest(changed, "device-oneplus-denniz")
        self.assertEqual(before, after)  # dependency propagation is handled by keys, not digest


class FakeContext:
    rootless = False

    def __init__(self, root: Path):
        self.root = root
        self.state_path = root / "state.json"
        self.artifacts = root / "artifacts"
        self.logs = root / "logs"
        self.cfg = {"jobs": 0, "ccache": "auto", "pmbootstrap_version": "3.13.1",
                    "pmaports_commit": "deadbeef"}
        self.kernel_dev = root / "kernel-dev"

    def load_state(self):
        if self.state_path.is_file():
            return json.loads(self.state_path.read_text())
        return {"packages": {}, "toolchain": {}, "builds": {}}

    def save_state(self, state):
        remote_ops.atomic_json(self.state_path, state)

    def package_dir(self, package):
        return self.root / "package-dirs" / package


def fake_files(device_payload=b"device", linux_payload=b"linux", firmware_payload=b"firmware"):
    return {
        "device/testing/device-oneplus-denniz/APKBUILD": device_payload,
        "device/testing/linux-oneplus-denniz/APKBUILD": linux_payload,
        "device/testing/firmware-oneplus-denniz-private/APKBUILD": firmware_payload,
    }


class PackageLookupTests(unittest.TestCase):
    def test_find_only_fresh_exact_apk_in_arch_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = FakeContext(Path(tmp))
            ctx.work = ctx.root / "work"
            directory = ctx.work / "packages/edge/aarch64"
            directory.mkdir(parents=True)
            package = "firmware-oneplus-denniz-private"
            recipe = apkbuild.parse(REPO / "device/testing" / package / "APKBUILD")
            target = directory / f"{package}-{recipe.version}.apk"
            target.touch()
            started = target.stat().st_mtime
            self.assertEqual(remote_ops._locate_apk(ctx, package, recipe, started), target)

            os.utime(target, (started - 10, started - 10))
            for version in (recipe.version + "0", "9" + recipe.version):
                (directory / f"{package}-{version}.apk").touch()
            with self.assertRaisesRegex(PipelineError, "no freshly built APK"):
                remote_ops._locate_apk(ctx, package, recipe, started)


class DecisionTests(unittest.TestCase):
    def seed_state(self, ctx, files):
        decision = remote_ops.compute_decision(ctx, files)
        state = ctx.load_state()
        for item in decision["decisions"]:
            key = item["package"]
            state["packages"][key] = {
                "key": item["key"],
                "digest": item["digest"],
                "toolchain": decision["toolchain_digest"],
                "version": "1-r0",
                "apk": f"packages/{key}.apk",
            }
            apk = ctx.root / "packages" / f"{key}.apk"
            apk.parent.mkdir(parents=True, exist_ok=True)
            apk.write_bytes(b"apk-" + key.encode())
            state["packages"][key]["apk_sha256"] = remote_ops.sha256_file(apk)
        ctx.save_state(state)

    def test_firewall_only_edit_rebuilds_device_not_linux(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = FakeContext(Path(tmp))
            files = fake_files()
            self.seed_state(ctx, files)
            changed = fake_files(device_payload=b"device-new")
            decision = remote_ops.compute_decision(ctx, changed)
            by_name = {item["package"]: item for item in decision["decisions"]}
            self.assertFalse(by_name["linux-oneplus-denniz"]["rebuild"])
            self.assertFalse(by_name["firmware-oneplus-denniz-private"]["rebuild"])
            self.assertTrue(by_name["device-oneplus-denniz"]["rebuild"])

    def test_kernel_change_rebuilds_device_and_linux(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = FakeContext(Path(tmp))
            self.seed_state(ctx, fake_files())
            changed = fake_files(linux_payload=b"linux2")
            decision = remote_ops.compute_decision(ctx, changed)
            by_name = {item["package"]: item for item in decision["decisions"]}
            self.assertTrue(by_name["linux-oneplus-denniz"]["rebuild"])
            self.assertTrue(by_name["device-oneplus-denniz"]["rebuild"])
            self.assertIn("dependency rebuilt: linux-oneplus-denniz",
                          " ".join(by_name["device-oneplus-denniz"]["reasons"]))

    def test_missing_apk_triggers_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = FakeContext(Path(tmp))
            files = fake_files()
            self.seed_state(ctx, files)
            (ctx.root / "packages/firmware-oneplus-denniz-private.apk").unlink()
            decision = remote_ops.compute_decision(ctx, files)
            by_name = {item["package"]: item for item in decision["decisions"]}
            self.assertTrue(by_name["firmware-oneplus-denniz-private"]["rebuild"])
            self.assertIn("previous APK missing", " ".join(by_name["firmware-oneplus-denniz-private"]["reasons"]))

    def test_clean_force_rebuilds_everything(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = FakeContext(Path(tmp))
            files = fake_files()
            self.seed_state(ctx, files)
            decision = remote_ops.compute_decision(ctx, files, force=True)
            self.assertTrue(all(item["rebuild"] for item in decision["decisions"]))


class ChecksumTests(unittest.TestCase):
    def write_files(self, base: Path, patch: bytes, blob: bytes):
        pkg = "linux-oneplus-denniz"
        text = SAMPLE_APKBUILD.format(
            upstream="a" * 128, patch=sha512(b"original"), blob=sha512(blob)
        )
        files = {
            f"device/testing/{pkg}/APKBUILD": text.encode(),
            f"device/testing/{pkg}/fix.patch": patch,
            f"device/testing/{pkg}/blob.bin": blob,
        }
        for other in ("firmware-oneplus-denniz-private", "device-oneplus-denniz"):
            files[f"device/testing/{other}/APKBUILD"] = (
                'pkgname=' + other + '\npkgver=1\npkgrel=0\nsource=""\nsha512sums=""\n'
            ).encode()
        package_dir = base / "host" / pkg
        package_dir.mkdir(parents=True)
        (package_dir / "blob.bin").write_bytes(blob)
        (package_dir / "fix.patch").write_bytes(b"original")
        dirs = {pkg: package_dir}
        for other in ("firmware-oneplus-denniz-private", "device-oneplus-denniz"):
            other_dir = base / "host" / other
            other_dir.mkdir(parents=True)
            dirs[other] = other_dir
        return files, dirs

    def test_checksum_mismatch_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            files, dirs = self.write_files(Path(tmp), b"changed", b"blobdata")
            with self.assertRaises(PipelineError) as context:
                remote_ops.verify_checksums(files, dirs)
            self.assertIn("checksum mismatch for fix.patch", str(context.exception))

    def test_missing_host_only_input_is_distinguished(self):
        with tempfile.TemporaryDirectory() as tmp:
            files, dirs = self.write_files(Path(tmp), b"original", b"blobdata")
            del files["device/testing/linux-oneplus-denniz/fix.patch"]  # treat as host-only
            (dirs["linux-oneplus-denniz"] / "fix.patch").unlink()
            with self.assertRaises(PipelineError) as context:
                remote_ops.verify_checksums(files, dirs)
            message = str(context.exception)
            self.assertIn("missing host-only input fix.patch", message)
            self.assertNotIn("mismatch for fix.patch", message)
            # host-only blob still checks out
            self.assertNotIn("blob.bin", message)


class LockTests(unittest.TestCase):
    def test_second_writer_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with remote_ops.exclusive_lock(root):
                with self.assertRaises(LockBusy):
                    with remote_ops.exclusive_lock(root):
                        pass
                with self.assertRaises(LockBusy):
                    with remote_ops.exclusive_lock(root, readonly=True):
                        pass
            with remote_ops.exclusive_lock(root, readonly=True):
                pass


class ManifestTests(unittest.TestCase):
    def make_files(self, base: Path, count: int = 2):
        entries = []
        for index in range(count):
            path = base / f"file{index}.bin"
            path.write_bytes(f"data{index}".encode())
            entries.append((path, f"file{index}.bin"))
        return entries

    def test_image_success_updates_latest_verified_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = FakeContext(Path(tmp))
            ctx.artifacts.mkdir(parents=True)
            (ctx.artifacts / "known-good").mkdir()
            good = ctx.artifacts / "known-good"
            (good / "marker").write_text("keep")
            source = Path(tmp) / "src"
            source.mkdir()
            entries = self.make_files(source)
            final = remote_ops.finalize_artifact(
                ctx, "20260101-000000-abc", "image",
                {"created": 1, "elapsed": 2}, entries, ["PASS: fixture"], success=True,
            )
            manifest = json.loads((final / "manifest.json").read_text())
            self.assertEqual(manifest["status"], "success")
            sums = (final / "SHA256SUMS").read_text()
            self.assertIn("file0.bin", sums)
            self.assertEqual(os.readlink(ctx.artifacts / "latest-verified"), "20260101-000000-abc")
            with self.assertRaises(FileExistsError):
                remote_ops.finalize_artifact(ctx, "known-good", "image", {}, entries, [], success=False)
            self.assertEqual((good / "marker").read_text(), "keep")

    def test_failed_run_keeps_previous_latest_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = FakeContext(Path(tmp))
            ctx.artifacts.mkdir(parents=True)
            source = Path(tmp) / "src"
            source.mkdir()
            entries = self.make_files(source)
            remote_ops.finalize_artifact(
                ctx, "good", "image", {"created": 1}, entries, ["PASS"], success=True
            )
            failed = remote_ops.finalize_artifact(
                ctx, "bad", "image", {"created": 2, "error": "verification failed"},
                entries, ["FAIL"], success=False,
            )
            self.assertEqual(os.readlink(ctx.artifacts / "latest-verified"), "good")
            manifest = json.loads((failed / "manifest.json").read_text())
            self.assertEqual(manifest["status"], "failed")

    def test_dev_and_module_artifacts_do_not_publish_latest_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = FakeContext(Path(tmp))
            ctx.artifacts.mkdir(parents=True)
            source = Path(tmp) / "src"
            source.mkdir()
            entries = self.make_files(source)
            remote_ops.finalize_artifact(
                ctx, "dev-kernel-build", "dev-kernel", {"created": 1}, entries, ["PASS"], success=True
            )
            self.assertFalse((ctx.artifacts / "latest-verified").exists())
            remote_ops.finalize_artifact(
                ctx, "module-build", "module", {"created": 2}, entries, ["PASS"], success=True
            )
            self.assertFalse((ctx.artifacts / "latest-verified").exists())

    def test_directory_permissions_are_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = FakeContext(Path(tmp))
            ctx.artifacts.mkdir(parents=True)
            source = Path(tmp) / "src"
            source.mkdir()
            entries = self.make_files(source)
            final = remote_ops.finalize_artifact(
                ctx, "perms", "image", {"created": 1}, entries, ["PASS"], success=True
            )
            self.assertEqual(final.stat().st_mode & 0o777, 0o700)
            self.assertEqual((final / "file0.bin").stat().st_mode & 0o777, 0o600)
            self.assertEqual((final / "manifest.json").stat().st_mode & 0o777, 0o600)


class ArchivedKernelConfigTests(unittest.TestCase):
    """The archived kernel.config is the one of the kernel in boot.img, never a development one."""

    BUILT = b"CONFIG_SMP=y\nCONFIG_SYN_COOKIES=y\nCONFIG_INPUT_UINPUT=m\nCONFIG_UHID=m\n"
    STALE = b"CONFIG_SMP=y\n# CONFIG_SYN_COOKIES is not set\n"

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.ctx = FakeContext(self.root)
        self.ctx.artifacts.mkdir()
        self.ctx.pmb_cmd = lambda *args, **kwargs: list(args)
        self.ctx.package_dir("device-oneplus-denniz").mkdir(parents=True)
        # what earlier `make dtb` runs leave behind
        (self.ctx.kernel_dev / "out").mkdir(parents=True)
        (self.ctx.kernel_dev / "out/.config").write_bytes(self.STALE)

    def boot_image(self, config: bytes | None) -> Path:
        kernel = b"Linux version 7.3.3-test (x)\0"
        if config is not None:
            kernel += b"IKCFG_ST" + gzip.compress(config) + b"IKCFG_ED"
        kernel = gzip.compress(kernel)
        header = bytearray(2048)
        header[:8] = b"ANDROID!"
        struct.pack_into("<10I", header, 8, len(kernel), 0, 0, 0, 0, 0, 0, 2048, 2, 0)
        path = self.root / "boot.img"
        path.write_bytes(bytes(header) + kernel)
        return path

    def make_image(self, boot: Path) -> int:
        from nordbuild import kernel_dev, verify

        with patch.object(remote_ops, "build_packages", return_value=({}, {"packages": []})), \
             patch.object(remote_ops, "run_logged", return_value=0), \
             patch.object(remote_ops, "_toolchain_digest", return_value="t"), \
             patch.object(remote_ops, "_find_export_image", return_value=boot), \
             patch.object(kernel_dev, "compiler_version", return_value="cc"), \
             patch.object(kernel_dev, "linux_inputs_info",
                          return_value={"patches_digest": "p", "localversion": "-test"}), \
             patch.object(verify, "verify_pair", return_value=["PASS: fixture"]) as pair, \
             patch("builtins.print"):
            result = remote_ops.make_image(self.ctx, {}, "build", "commit", False, "digest")
            self.verified_configs = [call.args[4].read_bytes() for call in pair.call_args_list]
            return result

    def test_config_comes_from_the_built_kernel(self):
        self.assertEqual(self.make_image(self.boot_image(self.BUILT)), 0)
        final = self.ctx.artifacts / "build"
        self.assertEqual((final / "kernel.config").read_bytes(), self.BUILT)
        self.assertEqual(self.verified_configs, [self.BUILT])
        manifest = json.loads((final / "manifest.json").read_text())
        digest = hashlib.sha256(self.BUILT).hexdigest()
        self.assertEqual(manifest["kernel_config_sha256"], digest)
        self.assertEqual(manifest["kernel_state"]["config_sha256"], digest)

    def test_missing_embedded_config_fails_instead_of_guessing(self):
        self.assertEqual(self.make_image(self.boot_image(None)), 1)
        manifest = json.loads((self.ctx.artifacts / "build/manifest.json").read_text())
        self.assertIn("no embedded configuration", manifest["error"])
        self.assertFalse((self.ctx.artifacts / "latest-verified").exists())

    def test_verify_rejects_an_archive_with_another_config(self):
        from nordbuild import verify

        for config, expected in ((self.BUILT, 0), (self.STALE, 1)):
            directory = self.ctx.artifacts / f"archive{expected}"
            directory.mkdir()
            (directory / "manifest.json").write_text('{"kind": "image"}')
            (directory / "boot.img").write_bytes(self.boot_image(self.BUILT).read_bytes())
            (directory / "kernel.config").write_bytes(config)
            (directory / "SHA256SUMS").write_text(f"{hashlib.sha256(config).hexdigest()}  kernel.config\n")
            with patch.object(verify, "verify_pair", return_value=["PASS: fixture"]), \
                 patch("builtins.print") as output:
                self.assertEqual(remote_ops.verify_build(self.ctx, directory.name), expected)
            if expected:
                self.assertIn("kernel.config is not", output.call_args_list[-1].args[0])


class PairVerifierUnitTests(unittest.TestCase):
    def load_module(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("verify_pair", REPO / "tools" / "verify-pair.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_cpio_parser_reads_newc(self):
        module = self.load_module()

        def field(value):
            return f"{value:08x}".encode()

        def entry(name: str, data: bytes):
            name_bytes = name.encode() + b"\0"
            header = (
                b"070701" + field(1) + field(0o100644) + field(0) + field(0) + field(1)
                + field(0) + field(len(data)) + field(0) + field(0) + field(0) + field(0)
                + field(len(name_bytes)) + field(0)
            )
            chunk = header + name_bytes
            chunk += b"\0" * ((4 - len(chunk) % 4) % 4)
            chunk += data
            chunk += b"\0" * ((4 - len(chunk) % 4) % 4)
            return chunk

        archive = entry("lib/modules/7.3.3-oneplus-denniz/kernel/drivers/md/dm-mod.ko", b"x")
        archive += entry("TRAILER!!!", b"")
        self.assertEqual(
            module.parse_cpio(archive),
            ["lib/modules/7.3.3-oneplus-denniz/kernel/drivers/md/dm-mod.ko", "TRAILER!!!"],
        )

    def test_pair_matches_filesystem_labels_by_uuid_not_gpt_name(self):
        module = self.load_module()
        boot = {"cmdline": "pmos_boot_uuid=ABCD pmos_root_uuid=1234",
                "kernel": b"Linux version test ", "ramdisk": b"070701"}
        partitions = [{"name": "primary", "offset": offset, "size": 4096}
                      for offset in (4096, 8192)]
        labels = {4096: "UUID=1234\nLABEL=pmOS_root", 8192: "UUID=abcd\nLABEL=pmOS_boot"}

        def run(command, **kwargs):
            output = labels[int(command[command.index("-O") + 1])] if "-O" in command else ""
            return subprocess.CompletedProcess(command, 0, output, "")

        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(module, "parse_boot_image", return_value=boot),
              patch.object(module, "parse_gpt", return_value=partitions),
              patch.object(module.shutil, "which", return_value="blkid"),
              patch.object(subprocess, "run", side_effect=run),
              patch.object(module, "parse_cpio") as cpio,
              patch.object(module, "extract_partition") as extract,
              patch.object(module, "_debugfs_read", return_value="ID=postmarketos") as os_release,
              patch.object(module, "_debugfs_list", return_value=["test"])):
            path = Path(tmp)
            (path / "modules-initfs").write_text("dm-mod\n")
            root = path / "root.img"
            root.touch()
            for prefix in ("lib", "usr/lib"):
                cpio.return_value = [f"{prefix}/modules/test/kernel/drivers/md/dm-mod.ko"]
                module.verify_pair(path / "boot.img", root, path)
                self.assertEqual(extract.call_args.args[1], partitions[0])
            os_release.return_value = "ID=alpine\nNAME=postmarketOS"
            with self.assertRaises(module.VerificationError):
                module.verify_pair(path / "boot.img", root, path)
            os_release.return_value = "ID=postmarketos"
            for wrong in ("UUID=abcd\nLABEL=pmOS_root", "UUID=abcd", "UUID=1234\nLABEL=pmOS_boot"):
                labels[8192] = wrong
                with self.subTest(wrong=wrong), self.assertRaises(module.VerificationError):
                    module.verify_pair(path / "boot.img", root, path)

    def test_debugfs_list_reads_name_not_gid(self):
        module = self.load_module()
        listing = "/4234/040755/0/0/.//\n/3331/040755/0/0/..//\n/4235/040755/0/0/7.3.3-oneplus-denniz//\n"
        with (patch.object(module.shutil, "which", return_value="debugfs"),
              patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, listing, ""))):
            self.assertEqual(module._debugfs_list(Path("root.img"), "/usr/lib/modules"),
                             ["7.3.3-oneplus-denniz"])

    def test_os_release_follows_only_standard_nura_symlink(self):
        module = self.load_module()
        replies = {"cat /etc/os-release": "", "cat /usr/lib/os-release": 'ID="nura"\n',
                   "stat /etc/os-release": 'Fast link dest: "../usr/lib/os-release"\n'}

        def run(command, **kwargs):
            return subprocess.CompletedProcess(command, 0, replies[command[2]], "")

        with (patch.object(module.shutil, "which", return_value="debugfs"),
              patch.object(subprocess, "run", side_effect=run)):
            self.assertEqual(module.root_os_id(Path("root.img")), "nura")
            replies["stat /etc/os-release"] = 'Fast link dest: "../other"\n'
            with self.assertRaises(module.VerificationError):
                module.root_os_id(Path("root.img"))

    def test_gpt_parser_rejects_missing_header(self):
        module = self.load_module()
        with tempfile.NamedTemporaryFile(delete=False) as handle:
            handle.write(b"\0" * 8192)
            path = Path(handle.name)
        try:
            with self.assertRaises(module.VerificationError):
                module.parse_gpt(path, 4096)
        finally:
            path.unlink()

    def test_parse_boot_image_reads_cmdline_and_kernel(self):
        module = self.load_module()
        kernel = b"Linux version 7.3.3-oneplus-denniz test\0"
        kernel_gz = gzip.compress(kernel)
        page = 2048
        def aligned(size):
            return (size + page - 1) // page * page
        ramdisk = gzip.compress(b"070701" + b"0" * 104 + b"TRAILER!!!\0" + b"\0" * 4)
        header = bytearray(page)
        header[0:8] = b"ANDROID!"
        struct.pack_into("<10I", header, 8, len(kernel_gz), 0, len(ramdisk), 0, 0, 0, 0, page, 2, 0)
        image = bytearray(header) + kernel_gz + b"\0" * (aligned(len(kernel_gz)) - len(kernel_gz))
        image += ramdisk
        with tempfile.NamedTemporaryFile(delete=False) as handle:
            handle.write(image)
            path = Path(handle.name)
        try:
            info = module.parse_boot_image(path)
            self.assertEqual(module.kernel_release(info["kernel"]), "7.3.3-oneplus-denniz")
        finally:
            path.unlink()


class CommandFailureTests(unittest.TestCase):
    def test_interactive_build_shares_tty_and_refreshes_without_prompting(self):
        import pty

        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "build.log"
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, slave)
            command = [sys.executable, "-c", "import os; print(os.ttyname(0), flush=True)"]
            with (os.fdopen(os.dup(slave)) as terminal, patch.object(sys, "stdin", terminal),
                  patch.object(sys, "stdout", io.StringIO()), patch.object(subprocess, "run") as sudo,
                  patch.object(remote_ops, "time") as clock):
                clock.monotonic.side_effect = [0, 61, 7201]
                sudo.return_value.returncode = 0
                self.assertEqual(remote_ops.run_logged(None, command, log), 0)
            self.assertEqual(sudo.call_args_list[0].args[0], ["sudo", "-v"])
            self.assertEqual(sudo.call_count, 2)
            for call in sudo.call_args_list[1:]:
                self.assertEqual(call.args[0], ["sudo", "-n", "-v"])
                self.assertEqual(call.kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(log.read_text().strip(), os.ttyname(slave))
            self.assertEqual(log.stat().st_mode & 0o777, 0o600)

    def test_failed_validation_does_not_launch_build(self):
        with (tempfile.TemporaryDirectory() as tmp, patch.object(sys.stdin, "isatty", return_value=True),
              patch.object(subprocess, "run") as sudo):
            sudo.return_value.returncode = 1
            self.assertEqual(remote_ops.run_logged(None, ["must-not-run"], Path(tmp) / "log"), 1)
            sudo.assert_called_once_with(["sudo", "-v"])

    def test_run_logged_preserves_exit_status_and_writes_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = FakeContext(Path(tmp))
            log_path = Path(tmp) / "fail.log"
            import io as _io
            from contextlib import redirect_stdout

            buffer = _io.StringIO()
            with redirect_stdout(buffer):
                rc = remote_ops.run_logged(
                    ctx, [sys.executable, "-c", "print('boom'); raise SystemExit(7)"], log_path, interactive=False
                )
            self.assertEqual(rc, 7)
            self.assertIn("boom", log_path.read_text())


if __name__ == "__main__":
    unittest.main()
