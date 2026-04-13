import os
import subprocess
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass

from .constants import (
    DEBIAN_ROLLING_VARIANTS,
    SUPPORTED_DISTS,
)
from .virt import run_command


@dataclass(frozen=True)
class ImageSpec:
    base_url: str
    filename: str
    checksum_url: str
    checksum_algorithm: str


def get_hash(file_path, algorithm="sha256"):
    if algorithm == "sha512":
        import hashlib

        hasher = hashlib.sha512()
    elif algorithm == "sha256":
        import hashlib

        hasher = hashlib.sha256()
    else:
        raise ValueError("Unsupported hash algorithm")

    with open(file_path, "rb") as file_handle:
        for byte_block in iter(lambda: file_handle.read(4096), b""):
            hasher.update(byte_block)
    return hasher.hexdigest()


def get_expected_hash(checksum_manifest, filename):
    for line in checksum_manifest.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        candidate = os.path.basename(parts[-1].lstrip("*"))
        if candidate == filename:
            return parts[0]
    return None


def verify_image(image_path, checksum_url, filename, checksum_algorithm):
    print(f"[*] Verifying integrity of {filename}...")
    try:
        result = subprocess.check_output(
            ["curl", "-fsSL", checksum_url], stderr=subprocess.STDOUT
        ).decode()
        expected_hash = get_expected_hash(result, filename)

        if not expected_hash:
            print("[!] Could not find hash for this image in the remote manifest.")
            return False

        actual_hash = get_hash(image_path, checksum_algorithm)
        if actual_hash.lower() == expected_hash.lower():
            print("[+] Checksum verified.")
            return True

        print(
            f"[!] Checksum mismatch!\n"
            f"    Expected: {expected_hash}\n"
            f"    Actual:   {actual_hash}"
        )
        return False
    except Exception as exc:
        print(f"[!] Verification failed: {exc}")
        return False


class ImageProvider(ABC):
    image_name = ""

    @classmethod
    def for_image(cls, image):
        providers = {
            "ubuntu": UbuntuImageProvider,
            "ubuntu-server": UbuntuServerImageProvider,
            "debian": DebianImageProvider,
        }
        try:
            return providers[image]()
        except KeyError as exc:
            raise ValueError(f"Unsupported image type: {image}") from exc

    def get_available_dists(self):
        return list(self.get_supported_dists())

    def validate_dist(self, dist):
        if not dist:
            return

        available_dists = self.get_available_dists()
        if dist in available_dists:
            return

        raise ValueError(
            f"'{dist}' is not a valid dist for {self.image_name}. Choose one of: {', '.join(available_dists)}"
        )

    @abstractmethod
    def get_supported_dists(self):
        raise NotImplementedError

    @abstractmethod
    def resolve_image_spec(self, config):
        raise NotImplementedError

    def ensure_base_image(self, image_spec, source_path):
        download_needed = True
        if os.path.exists(source_path):
            if verify_image(
                source_path,
                image_spec.checksum_url,
                image_spec.filename,
                image_spec.checksum_algorithm,
            ):
                download_needed = False
            else:
                print("[*] Image corrupted. Deleting and redownloading...")
                os.remove(source_path)

        if not download_needed:
            return

        image_url = image_spec.base_url + image_spec.filename
        print(f"[*] Downloading: {image_url}")
        try:
            run_command(["wget", "-O", source_path, image_url])
        except subprocess.CalledProcessError as exc:
            print(f"[!] Download failed for {image_url}")
            print(f"[!] wget exited with status {exc.returncode}")
            sys.exit(exc.returncode)
        if not verify_image(
            source_path,
            image_spec.checksum_url,
            image_spec.filename,
            image_spec.checksum_algorithm,
        ):
            print("[!] Downloaded image failed verification. Exiting.")
            sys.exit(1)


class UbuntuImageProvider(ImageProvider):
    image_name = "ubuntu"

    def get_supported_dists(self):
        return list(SUPPORTED_DISTS[self.image_name])

    def resolve_image_spec(self, config):
        base_url = f"https://cloud-images.ubuntu.com/{config.dist}/current/"
        filename = f"{config.dist}-server-cloudimg-{config.arch}.img"
        return ImageSpec(
            base_url=base_url,
            filename=filename,
            checksum_url=f"{base_url}SHA256SUMS",
            checksum_algorithm="sha256",
        )


class UbuntuServerImageProvider(ImageProvider):
    image_name = "ubuntu-server"

    def get_supported_dists(self):
        return list(SUPPORTED_DISTS[self.image_name])

    def resolve_image_spec(self, config):
        base_url = f"https://cloud-images.ubuntu.com/{config.dist}/current/"
        filename = f"{config.dist}-server-cloudimg-{config.arch}.img"
        return ImageSpec(
            base_url=base_url,
            filename=filename,
            checksum_url=f"{base_url}SHA256SUMS",
            checksum_algorithm="sha256",
        )


class DebianImageProvider(ImageProvider):
    image_name = "debian"

    def get_supported_dists(self):
        return list(SUPPORTED_DISTS[self.image_name])

    def validate_dist(self, dist):
        if not dist:
            return

        available_dists = self.get_available_dists()
        if dist in available_dists:
            return

        if dist == "testing":
            raise ValueError(
                "Debian cloud images do not publish a 'testing' path; use the current testing codename 'forky'"
            )

        if dist == "unstable":
            raise ValueError(
                "Debian cloud images do not publish an 'unstable' path; use 'sid'"
            )

        raise ValueError(
            f"'{dist}' is not a valid dist for {self.image_name}. Choose one of: {', '.join(available_dists)}"
        )

    def resolve_image_spec(self, config):
        base_url = f"https://cloud.debian.org/images/cloud/{config.dist}/latest/"
        if config.dist in DEBIAN_ROLLING_VARIANTS:
            base_url = f"https://cloud.debian.org/images/cloud/{config.dist}/daily/latest/"

        filename = f"debian-{config.dist}-generic-{config.arch}.qcow2"
        return ImageSpec(
            base_url=base_url,
            filename=filename,
            checksum_url=f"{base_url}SHA512SUMS",
            checksum_algorithm="sha512",
        )
