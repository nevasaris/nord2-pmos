"""Pipeline configuration: tracked defaults, optional local overrides."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shlex

DEFAULTS = {
    "ssh_host": "build-host.example.invalid",
    "ssh_user": "builder",
    "ssh_port": "22",
    "remote_root": "~/nord2-work/denniz-pipeline",
    "manual_root": "~/nord2-work/denniz-port",
    "pmbootstrap_script": "~/nord2-work/denniz-port/pmbootstrap-3.13.1/pmbootstrap.py",
    "donor_dir": "~/nord2-work/denniz-console/build",
    "pmbootstrap_version": "3.13.1",
    "pmaports_commit": "9fdaf1a49587971957722829c0386a71909c6b66",
    "min_free_gb": "30",
    "jobs": "0",
    "ccache": "auto",
    "variant": "headless",
    "rootless": "0",
}

# Packages in dependency order. Device package depends on the other two.
PACKAGES = [
    "firmware-oneplus-denniz-private",
    "linux-oneplus-denniz",
    "device-oneplus-denniz",
]

PACKAGE_DEPENDS = {
    "firmware-oneplus-denniz-private": [],
    "linux-oneplus-denniz": [],
    "device-oneplus-denniz": ["firmware-oneplus-denniz-private", "linux-oneplus-denniz"],
}

# The mobile variant (R6) adds the shell and a Mesa that knows this GPU. Use it with its own remote_root.
VARIANTS = {
    "headless": {},
    "mobile": {
        "mesa": [],
        "oneplus-denniz-mobile": ["mesa", "device-oneplus-denniz"],
    },
}


def select_variant(name: str) -> None:
    """Add the variant's packages to PACKAGES and PACKAGE_DEPENDS, in place: other modules share them."""
    if name not in VARIANTS:
        raise ConfigError(f"unknown variant '{name}'")
    for package, depends in VARIANTS[name].items():
        if package not in PACKAGES:
            PACKAGES.append(package)
            PACKAGE_DEPENDS[package] = depends


# Files from the checkout that may be staged to the build host.
SNAPSHOT_TOOLS = ["verify-recovery-image.py", "tools"]

REPO_ROOT = Path(__file__).resolve().parents[2]


class ConfigError(Exception):
    pass


@dataclass
class Config:
    values: dict[str, str] = field(default_factory=lambda: dict(DEFAULTS))
    path: Path | None = None

    def __getattr__(self, name: str) -> str:
        try:
            return self.values[name]
        except KeyError as error:
            raise AttributeError(name) from error

    def remote_config(self) -> dict:
        """Configuration shipped to the build host (host-local paths)."""
        return {
            "remote_root": self.remote_root,
            "manual_root": self.manual_root,
            "pmbootstrap_script": self.pmbootstrap_script,
            "donor_dir": self.donor_dir,
            "pmbootstrap_version": self.pmbootstrap_version,
            "pmaports_commit": self.pmaports_commit,
            "min_free_gb": int(self.min_free_gb),
            "jobs": int(self.jobs),
            "ccache": self.ccache,
            "variant": self.variant,
            "rootless": self.rootless == "1",
            "packages": PACKAGES,
            "package_depends": PACKAGE_DEPENDS,
            "snapshot_tools": SNAPSHOT_TOOLS,
        }


def _parse(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for number, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" not in line:
            raise ConfigError(f"{path}:{number}: expected key = value")
        key, value = line.split("=", 1)
        key = key.strip()
        if key not in DEFAULTS:
            raise ConfigError(f"{path}:{number}: unknown setting '{key}'")
        try:
            parsed = shlex.split(value, comments=False, posix=True)
        except ValueError as error:
            raise ConfigError(f"{path}:{number}: {error}") from error
        if len(parsed) > 1:
            raise ConfigError(f"{path}:{number}: unquoted value for '{key}'")
        result[key] = parsed[0] if parsed else ""
    return result


def load(repo_root: Path | None = None) -> Config:
    repo_root = repo_root or REPO_ROOT
    path = repo_root / "pipeline.conf"
    config = Config()
    if path.exists():
        config.values.update(_parse(path))
        config.path = path
    if config.variant != "headless" and config.remote_root == DEFAULTS["remote_root"]:
        raise ConfigError("a non-default variant needs its own remote_root, to keep the headless outputs")
    select_variant(config.variant)
    return config
