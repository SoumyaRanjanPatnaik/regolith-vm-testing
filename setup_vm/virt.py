import shutil
import subprocess


def run_command(cmd):
    print(f"\n[EXEC] {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def check_dependencies(commands):
    missing = [cmd for cmd in commands if shutil.which(cmd) is None]
    if missing:
        print(f"[!] Missing required commands: {', '.join(missing)}")
        raise SystemExit(1)


def hash_password(password):
    return subprocess.check_output(["openssl", "passwd", "-6", password]).decode().strip()


def create_overlay(source_path, target_path):
    print(f"[*] Creating CoW overlay: {target_path}")
    run_command(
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


def run_virt_install(vm_name, mem, cpus, target_path, os_variant, user_data_path, meta_data_path):
    run_command(
        [
            "virt-install",
            "--name",
            vm_name,
            "--memory",
            str(mem),
            "--vcpus",
            str(cpus),
            "--boot",
            "uefi=on",
            "--disk",
            f"path={target_path},format=qcow2",
            "--import",
            "--os-variant",
            os_variant,
            "--network",
            "default",
            "--graphics",
            "vnc,listen=0.0.0.0",
            "--cloud-init",
            f"user-data={user_data_path},meta-data={meta_data_path}",
            "--noautoconsole",
        ]
    )
