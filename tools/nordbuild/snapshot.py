"""Local source snapshot selection, digesting and allowlist checks."""

from __future__ import annotations

from dataclasses import dataclass
import fnmatch
import hashlib
import subprocess
from pathlib import Path

from .config import PACKAGES, SNAPSHOT_TOOLS


class SnapshotError(Exception):
    pass


@dataclass
class Snapshot:
    commit: str
    dirty: bool
    files: dict[str, bytes]
    digest: str

    def package_files(self, package: str) -> dict[str, bytes]:
        prefix = f"device/testing/{package}/"
        return {path: data for path, data in self.files.items() if path.startswith(prefix)}


def _git(repo: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, check=False
    )
    if result.returncode != 0:
        raise SnapshotError(result.stderr.decode().strip() or f"git {' '.join(args)} failed")
    return result.stdout


def _git_text(repo: Path, *args: str) -> str:
    return _git(repo, *args).decode().strip()


def package_dirs() -> list[str]:
    return [f"device/testing/{package}" for package in PACKAGES]


def snapshot_digest(files: dict[str, bytes]) -> str:
    digest = hashlib.sha256()
    digest.update(b"nord-snapshot-v1\n")
    for path in sorted(files):
        digest.update(path.encode() + b"\0")
        digest.update(hashlib.sha256(files[path]).hexdigest().encode() + b"\n")
    return digest.hexdigest()


def package_digest(files: dict[str, bytes], package: str) -> str:
    prefix = f"device/testing/{package}/"
    selected = {
        path[len(prefix):]: data for path, data in files.items() if path.startswith(prefix)
    }
    digest = hashlib.sha256()
    digest.update(b"nord-package-v1\n")
    for path in sorted(selected):
        digest.update(path.encode() + b"\0")
        digest.update(hashlib.sha256(selected[path]).hexdigest().encode() + b"\n")
    return digest.hexdigest()


def _allowlist_pathspecs() -> list[str]:
    return package_dirs() + SNAPSHOT_TOOLS


def _matches_allowlist(path: str) -> bool:
    for prefix in package_dirs():
        if path.startswith(prefix + "/"):
            return True
    for tool in SNAPSHOT_TOOLS:
        if path == tool or path.startswith(tool + "/"):
            return True
    return False


def collect(repo: Path, dirty: bool = False) -> Snapshot:
    repo = repo.resolve()
    commit = _git_text(repo, "rev-parse", "HEAD")
    short = _git_text(repo, "rev-parse", "--short", "HEAD")

    untracked_raw = _git_text(
        repo, "ls-files", "--others", "--exclude-standard", "--", *package_dirs()
    )
    untracked = [line for line in untracked_raw.splitlines() if line]
    if untracked:
        listing = "\n  ".join(untracked)
        raise SnapshotError(
            "untracked source files present in package directories; "
            f"stage (git add) or remove them first:\n  {listing}"
        )

    head_files = [
        line
        for line in _git_text(repo, "ls-tree", "-r", "--name-only", "HEAD", "--", *_allowlist_pathspecs()).splitlines()
        if line
    ]
    dirty_files: dict[str, bytes] = {}
    changed = False

    if dirty:
        index_files = [
            line
            for line in _git_text(repo, "ls-files", "--", *_allowlist_pathspecs()).splitlines()
            if line
        ]
        for path in index_files:
            full = repo / path
            if not full.is_file():
                raise SnapshotError(f"tracked file is missing locally: {path}")
            dirty_files[path] = full.read_bytes()
        # Detect difference against HEAD for id/dirty suffix.
        head_hashes = {}
        for path in head_files:
            head_hashes[path] = hashlib.sha256(_git(repo, "show", f"HEAD:{path}")).hexdigest()
        for path, data in dirty_files.items():
            if path not in head_hashes or hashlib.sha256(data).hexdigest() != head_hashes[path]:
                changed = True
                break
        if not changed and set(dirty_files) != set(head_files):
            changed = True
        files = dirty_files
    else:
        files = {}
        for path in head_files:
            files[path] = _git(repo, "show", f"HEAD:{path}")

    for path in files:
        if not _matches_allowlist(path):
            raise SnapshotError(f"refusing to stage non-allowlisted path: {path}")

    return Snapshot(
        commit=commit,
        dirty=changed,
        files=files,
        digest=snapshot_digest(files),
    )


def tracked_in_package(repo: Path, package: str) -> set[str]:
    output = _git_text(repo, "ls-files", "--", f"device/testing/{package}")
    prefix = f"device/testing/{package}/"
    return {
        line[len(prefix):]
        for line in output.splitlines()
        if line.startswith(prefix)
    }
