import argparse
import platform
import re
import sys
from dataclasses import dataclass
from datetime import datetime

from .constants import ARCHITECTURE_MAP, DISPLAY_MANAGERS, LOOKS, REPO_SUITES
from .image import ImageProvider


class ValidationError(Exception):
    pass


@dataclass
class VmConfig:
    interactive: bool = False
    interactive_gui: bool = False
    image: str | None = None
    dist: str | None = None
    arch: str | None = None
    repo_suite: str | None = None
    repo_component: str | None = None
    session: str | None = None
    look: str | None = None
    portal_regolith: bool = False
    dm: str | None = None
    gnome: str | None = None
    username: str | None = None
    password: str | None = None
    hostname: str | None = None
    vm_name: str | None = None
    img_dir: str = "images"
    mem: int = 2048
    cpus: int = 2
    install: str = ""


def from_namespace(args):
    return VmConfig(**vars(args))


def parse_positive_int(value):
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("value must be a positive integer")
    return parsed


def get_host_architecture():
    host_arch = platform.machine().lower()
    normalized = ARCHITECTURE_MAP.get(host_arch)
    if normalized is None:
        print(
            f"[!] Unsupported host architecture '{host_arch}'. "
            "Specify --arch explicitly."
        )
        sys.exit(1)
    return normalized


def parse_yes_no_flag(value):
    lowered = value.strip().lower()
    if lowered in ["y", "yes", "true", "1"]:
        return True
    if lowered in ["n", "no", "false", "0"]:
        return False
    raise ValidationError("value must be y or n")


def normalize_config(config):
    if not config.arch:
        config.arch = get_host_architecture()
    if not config.repo_suite:
        config.repo_suite = "stable"
    if not config.repo_component:
        config.repo_component = "main"
    if not config.session:
        config.session = "all"
    if not config.look:
        config.look = "lascaille"
    if not config.dm:
        config.dm = "lightdm"
    if not config.gnome:
        config.gnome = "n"
    if not config.username:
        config.username = "regolith"
    if not config.password:
        config.password = "regolith"
    if not config.hostname:
        config.hostname = "regolith-vm"
    return config


def validate_config(config):
    if not config.image:
        raise ValidationError("missing required argument: --image")
    if not config.dist:
        raise ValidationError("missing required argument: --dist")

    if config.dm not in DISPLAY_MANAGERS:
        raise ValidationError(f"--dm must be one of: {', '.join(DISPLAY_MANAGERS)}")
    if config.arch not in ["amd64", "arm64"]:
        raise ValidationError("--arch must be one of: amd64, arm64")
    if config.session not in ["none", "sway", "flashback", "all"]:
        raise ValidationError("--session must be one of: none, sway, flashback, all")
    if config.gnome not in ["y", "n"]:
        raise ValidationError("--gnome must be one of: y, n")
    if config.repo_suite not in REPO_SUITES:
        raise ValidationError(f"--repo-suite must be one of: {', '.join(REPO_SUITES)}")
    if config.look not in LOOKS:
        raise ValidationError("--look must be one of: " + ", ".join(LOOKS))

    try:
        ImageProvider.for_image(config.image).validate_dist(config.dist)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc

    if config.repo_suite != "stable" and config.repo_component != "main":
        raise ValidationError(
            "--repo-component may only be changed when --repo-suite stable; non-stable suites always use main"
        )

    if config.repo_suite == "stable":
        if config.repo_component != "main" and not re.fullmatch(
            r"v\d+\.\d+", config.repo_component
        ):
            raise ValidationError(
                "--repo-component for stable must be main or a version like v3.4"
            )


def determine_repo_os(image):
    return "ubuntu" if "ubuntu" in image else "debian"


def determine_os_variant(image, dist):
    if "ubuntu" in image:
        ubuntu_variants = {
            "jammy": "ubuntu22.04",
            "noble": "ubuntu24.04",
            "oracular": "ubuntu24.10",
            "plucky": "ubuntu24.10",
            "questing": "ubuntu24.10",
        }
        return ubuntu_variants.get(dist, "ubuntu24.04")

    debian_variants = {
        "bookworm": "debian12",
        "trixie": "debiantesting",
        "sid": "debiantesting",
        "forky": "debiantesting",
    }
    return debian_variants.get(dist, "debian12")


def build_repo_source_line(config):
    repo_os = determine_repo_os(config.image)
    repo_url = f"https://archive.regolith-desktop.com/{repo_os}/{config.repo_suite}"
    source_line = (
        f"deb [arch={config.arch} signed-by=/usr/share/keyrings/regolith-archive-keyring.gpg] "
        f"{repo_url} {config.dist} {config.repo_component}"
    )
    return repo_url, source_line


def build_vm_name(config):
    today_str = datetime.now().strftime("%Y%m%d")
    return config.vm_name or f"regolith-{config.repo_suite}-{config.dist}-{config.arch}-{today_str}"


def parse_extra_packages(install):
    return [pkg.strip() for pkg in install.split(",") if pkg.strip()]
