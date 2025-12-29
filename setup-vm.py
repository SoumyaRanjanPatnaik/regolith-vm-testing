#!/usr/bin/env python3
import argparse
import subprocess
import os
import sys
import yaml
import hashlib
from datetime import datetime


def run(cmd):
    print(f"\n[EXEC] {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def get_hash(file_path):
    """Calculates SHA256 of a file."""
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def verify_image(image_path, checksum_url, filename):
    """Downloads checksum file and verifies the image."""
    print(f"[*] Verifying integrity of {filename}...")
    try:
        # Download checksum file to memory
        result = subprocess.check_output(
            ["curl", "-sL", checksum_url], stderr=subprocess.DEVNULL
        ).decode()
        # Find the line corresponding to our filename
        expected_hash = None
        for line in result.splitlines():
            if filename in line:
                expected_hash = line.split()[0]
                break

        if not expected_hash:
            print(
                "[!] Could not find hash for this image in the remote manifest. Skipping check."
            )
            return True

        actual_hash = get_hash(image_path)
        if actual_hash == expected_hash:
            print("[+] Checksum verified.")
            return True
        else:
            print(
                f"[!] Checksum Mismatch!\n    Expected: {expected_hash}\n    Actual:   {actual_hash}"
            )
            return False
    except Exception as e:
        print(f"[!] Verification failed: {e}")
        return False


def get_interactive_updates(args):
    print("\n--- Regolith Test VM Builder (Interactive Mode) ---")
    args.image = (
        input(f"Image (ubuntu / ubuntu-server / debian) [{args.image}]: ") or args.image
    )
    args.regolith_version = input(
        f"Regolith Version (v3.3, v3.4, unstable, testing, etc) [{args.regolith_version}]: "
    ) or getattr(args, "regolith_version", "stable")
    args.dist = (
        input(f"Distro name (e.g., noble, trixie, plucky) [{args.dist}]: ") or args.dist
    )
    args.arch = input(f"Arch (amd64 / arm64) [{args.arch}]: ") or args.arch
    args.session = (
        input(f"Regolith session (none, sway, flashback) [{args.session}]: ")
        or args.session
    )
    args.dm = input(f"Display Manager (gdm3, sddm, lightdm) [{args.dm}]: ") or args.dm
    args.gnome = input(f"Install/Keep GNOME? (y/n) [{args.gnome}]: ") or args.gnome
    args.username = input(f"Username [{args.username}]: ") or args.username
    args.password = input(f"Password [{args.password}]: ") or args.password
    args.hostname = input(f"Hostname [{args.hostname}]: ") or args.hostname
    args.mem = input(f"RAM in MB [{args.mem}]: ") or args.mem
    args.cpus = input(f"CPUs [{args.cpus}]: ") or args.cpus
    args.vm_name = input(f"VM Name [{args.vm_name}]: ") or args.vm_name
    return args


def main():
    parser = argparse.ArgumentParser(description="Regolith Test VM Automator")
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument(
        "--image", choices=["ubuntu", "ubuntu-server", "debian"], default="ubuntu"
    )
    parser.add_argument("--regolith_version", required=True)
    parser.add_argument("--dist", required=True)
    parser.add_argument("--arch", default="amd64")
    parser.add_argument(
        "--session", choices=["none", "sway", "flashback", "all"], default="all"
    )
    parser.add_argument("--dm", required=True)
    parser.add_argument("--gnome", choices=["y", "n"], required=True)
    parser.add_argument("--username", default="regolith")
    parser.add_argument("--password", default="regolith")
    parser.add_argument("--hostname", default="regolith-vm")
    parser.add_argument("--vm-name", help="Name of the VM", default=None)
    parser.add_argument("--img-dir", default="images")
    parser.add_argument("--mem", default="2048")
    parser.add_argument("--cpus", default="2")
    parser.add_argument("--install", help="Extra packages", default="")

    args = parser.parse_args()
    if args.interactive:
        args = get_interactive_updates(args)

    # Use Absolute Paths to prevent doubled directory errors
    base_img_dir = os.path.abspath(args.img_dir)
    os.makedirs(base_img_dir, exist_ok=True)

    # 1. URL and Filename Logic
    if "ubuntu" in args.image:
        base_url = f"https://cloud-images.ubuntu.com/{args.dist}/current/"
        filename = f"{args.dist}-server-cloudimg-{args.arch}.img"
        checksum_url = f"{base_url}SHA256SUMS"
    else:  # debian
        base_url = f"https://cloud.debian.org/images/cloud/{args.dist}/latest/"
        filename = f"debian-{args.dist}-generic-{args.arch}.qcow2"
        checksum_url = f"{base_url}SHA256SUMS"

    today_str = datetime.now().strftime("%Y%m%d")
    vm_name = (
        args.vm_name
        or f"regolith-{args.regolith_version}-{args.dist}-{args.arch}-{today_str}"
    )
    source_path = os.path.join(base_img_dir, filename)
    target_path = os.path.join(base_img_dir, f"{vm_name}.qcow2")

    # 2. Download & Verify
    download_needed = True
    if os.path.exists(source_path):
        if verify_image(source_path, checksum_url, filename):
            download_needed = False
        else:
            print("[*] Image corrupted. Deleting and redownloading...")
            os.remove(source_path)

    if download_needed:
        print(f"[*] Downloading: {base_url + filename}")
        run(["wget", "-O", source_path, base_url + filename])
        if not verify_image(source_path, checksum_url, filename):
            print("[!] Downloaded image failed verification. Exiting.")
            sys.exit(1)

    # 3. Create Overlay Disk (Using Absolute Paths)
    print(f"[*] Creating CoW Overlay: {target_path}")
    # Using absolute paths for -b and target ensures QEMU doesn't double-nest directories
    run(
        [
            "qemu-img",
            "create",
            "-f",
            "qcow2",
            "-b",
            source_path,
            "-F",
            "qcow2",
            target_path,
            "20G",
        ]
    )

    # 4. Cloud-Init (User-Data) Setup
    pw_hash = (
        subprocess.check_output(["openssl", "passwd", "-6", args.password])
        .decode()
        .strip()
    )
    user_data = {
        "hostname": args.hostname,
        "users": [
            {
                "name": args.username,
                "passwd": pw_hash,
                "lock_passwd": False,
                "groups": "sudo",
                "shell": "/bin/bash",
                "sudo": "ALL=(ALL) NOPASSWD:ALL",
            }
        ],
        "packages": [
            args.dm,
            "curl",
            "gnupg",
            "wget",
            "software-properties-common",
        ],
        "runcmd": [],
    }

    if args.session != "none":
        os_type = "ubuntu" if "ubuntu" in args.image else "debian"

        repo_suite = args.regolith_version
        component = "main"
        if args.regolith_version.startswith("v"):
            repo_suite = "stable"
            component = args.regolith_version
        elif args.regolith_version.isnumeric():
            repo_suite = f"v{args.regolith_version}"
            component = "stable"
        else:
            repo_suite = args.regolith_version
            component = "main"

        repo_url = f"https://archive.regolith-desktop.com/{os_type}/{repo_suite}"

        ## Determine regolith packages to install
        regolith_pkgs_to_install = ["regolith-desktop", "regolith-look-lascaille"]
        if args.session == "all":
            regolith_pkgs_to_install.extend(
                ["regolith-session-sway", "regolith-session-flashback"]
            )
        elif args.session != "none":
            regolith_pkgs_to_install.append(f"regolith-session-{args.session}")
        else:
            regolith_pkgs_to_install = []

        setup_script = f"""
#!/bin/bash
set -eux
export DEBIAN_FRONTEND=noninteractive
echo "runcmd: execution started" >> /var/log/cloud-init-runcmd.log
add-apt-repository -y universe
echo "deb [arch={args.arch} signed-by=/usr/share/keyrings/regolith-archive-keyring.gpg] {repo_url} {args.dist} {component}" > /etc/apt/sources.list.d/regolith.list
wget -qO - https://regolith-desktop.org/regolith.key \
| gpg --dearmor -o /usr/share/keyrings/regolith-archive-keyring.gpg
apt update
apt install -y {" ".join(regolith_pkgs_to_install)}
reboot
        """.strip()

        user_data["write_files"] = [
            {
                "path": "/usr/local/bin/regolith-setup.sh",
                "permissions": "0755",
                "content": setup_script,
            }
        ]

        user_data["runcmd"].append("/usr/local/bin/regolith-setup.sh")

    if args.gnome == "y":
        user_data["packages"].append("gnome-shell")
    if args.install:
        user_data["packages"].extend(args.install.split(","))

    with open("user-data", "w") as f:
        f.write("#cloud-config\n" + yaml.dump(user_data))
    with open("meta-data", "w") as f:
        f.write(f"instance-id: {vm_name}\nlocal-hostname: {vm_name}")

    # 5. Provision
    run(
        [
            "virt-install",
            "--name",
            vm_name,
            "--memory",
            str(args.mem),
            "--vcpus",
            str(args.cpus),
            "--disk",
            f"path={target_path},format=qcow2",
            "--import",
            "--os-variant",
            "ubuntu22.04",
            "--network",
            "default",
            "--graphics",
            "vnc,listen=0.0.0.0",
            "--cloud-init",
            "user-data=user-data,meta-data=meta-data",
            "--noautoconsole",
        ]
    )

    print(
        f"\n[SUCCESS] VM '{vm_name}' is ready.\nLogin: {args.username} / {args.password}"
    )


if __name__ == "__main__":
    main()
