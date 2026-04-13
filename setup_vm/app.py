import argparse
import os
import sys
import tempfile
import textwrap

from .config import (
    ValidationError,
    build_repo_source_line,
    build_vm_name,
    determine_os_variant,
    from_namespace,
    get_host_architecture,
    normalize_config,
    parse_extra_packages,
    parse_positive_int,
    validate_config,
)
from .constants import DEBIAN_DIST_SUGGESTIONS, DISPLAY_MANAGERS, LOOKS, REPO_SUITES, UBUNTU_DIST_SUGGESTIONS
from .image import ImageProvider
from .interaction import (
    collect_gui_args,
    confirm_settings_cli,
    confirm_settings_gui,
    get_interactive_updates,
    resolve_interaction_mode,
)
from .provisioning import build_user_data, render_summary, write_cloud_init_files
from .virt import check_dependencies, create_overlay, hash_password, run_virt_install


def build_parser():
    default_arch = get_host_architecture()
    parser = argparse.ArgumentParser(
        description="Regolith Test VM Automator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(
            f"""
            Suggestions:
              Ubuntu dist examples: {', '.join(UBUNTU_DIST_SUGGESTIONS)}
              Debian dist examples: {', '.join(DEBIAN_DIST_SUGGESTIONS)}
              Repo suites: {', '.join(REPO_SUITES)}
              Stable repo components: main, v3.4, v3.3
              Looks: {', '.join(LOOKS)}

            Notes:
              --repo-component defaults to main.
              Non-stable repo suites always use the main component.
              Default arch is detected from the current host ({default_arch}).
            """
        ),
    )
    interaction_group = parser.add_mutually_exclusive_group()
    interaction_group.add_argument("--interactive", action="store_true")
    interaction_group.add_argument(
        "--interactive-gui",
        action="store_true",
        help="Collect settings in a zenity dialog; falls back to --interactive if DISPLAY is unset or zenity is unavailable",
    )
    parser.add_argument(
        "--image",
        choices=["ubuntu", "ubuntu-server", "debian"],
        help="Base cloud image to use",
    )
    parser.add_argument(
        "--dist",
        help=(
            "Distro codename. Examples: ubuntu={jammy,noble,plucky,questing,resolute}, "
            "debian={bookworm,trixie,forky,sid}"
        ),
    )
    parser.add_argument(
        "--arch",
        choices=["amd64", "arm64"],
        default=None,
        help=f"VM architecture (default: current host architecture: {default_arch})",
    )
    parser.add_argument(
        "--repo-suite",
        choices=REPO_SUITES,
        default=None,
        help="Regolith repo suite: experimental, unstable, testing, or stable (default: stable)",
    )
    parser.add_argument(
        "--repo-component",
        default=None,
        help="Regolith repo component. Defaults to main. Only custom values are valid with --repo-suite stable, e.g. v3.4",
    )
    parser.add_argument(
        "--session",
        choices=["none", "sway", "flashback", "all"],
        default=None,
        help="Regolith session packages to install (default: all)",
    )
    parser.add_argument(
        "--look",
        choices=LOOKS,
        default=None,
        help="Regolith look package suffix to install (default: lascaille)",
    )
    parser.add_argument(
        "--portal-regolith",
        action="store_true",
        help="Install xdg-desktop-portal-regolith (default: off)",
    )
    parser.add_argument(
        "--dm",
        choices=DISPLAY_MANAGERS,
        default=None,
        help="Display manager to install (choices: gdm3, sddm, lightdm; default: lightdm)",
    )
    parser.add_argument(
        "--gnome",
        choices=["y", "n"],
        default=None,
        help="Install or keep GNOME shell (default: n)",
    )
    parser.add_argument("--username", default="regolith")
    parser.add_argument("--password", default="regolith")
    parser.add_argument("--hostname", default="regolith-vm")
    parser.add_argument("--vm-name", help="Name of the VM", default=None)
    parser.add_argument("--img-dir", default="images")
    parser.add_argument("--mem", type=parse_positive_int, default=2048)
    parser.add_argument("--cpus", type=parse_positive_int, default=2)
    parser.add_argument("--install", help="Extra packages, comma-separated", default="")
    return parser


def main():
    parser = build_parser()
    config = from_namespace(parser.parse_args())
    config = resolve_interaction_mode(config)

    if config.interactive_gui:
        config = collect_gui_args(config)
    elif config.interactive:
        config = get_interactive_updates(config)

    config = normalize_config(config)
    try:
        validate_config(config)
    except ValidationError as exc:
        parser.error(str(exc))

    check_dependencies(["curl", "openssl", "qemu-img", "virt-install", "wget"])

    base_img_dir = os.path.abspath(config.img_dir)
    os.makedirs(base_img_dir, exist_ok=True)

    provider = ImageProvider.for_image(config.image)
    image_spec = provider.resolve_image_spec(config)
    vm_name = build_vm_name(config)
    source_path = os.path.join(base_img_dir, image_spec.filename)
    target_path = os.path.join(base_img_dir, f"{vm_name}.qcow2")
    os_variant = determine_os_variant(config.image, config.dist)
    _, source_line = build_repo_source_line(config)
    extra_packages = parse_extra_packages(config.install)
    preflight_summary = render_summary(
        config,
        vm_name,
        target_path,
        image_spec.base_url + image_spec.filename,
        source_line,
        extra_packages,
        "Selected configuration",
        include_password=False,
    )

    if config.interactive_gui:
        confirm_settings_gui(preflight_summary)
    else:
        confirm_settings_cli(preflight_summary)

    if os.path.exists(target_path):
        print(f"[!] Overlay image already exists: {target_path}")
        sys.exit(1)

    provider.ensure_base_image(image_spec, source_path)
    create_overlay(source_path, target_path)

    password_hash = hash_password(config.password)
    user_data = build_user_data(config, source_line, extra_packages, password_hash)

    with tempfile.TemporaryDirectory(prefix="regolith-vm-") as cloud_init_dir:
        user_data_path, meta_data_path = write_cloud_init_files(
            cloud_init_dir, user_data, vm_name
        )
        run_virt_install(
            vm_name,
            config.mem,
            config.cpus,
            target_path,
            os_variant,
            user_data_path,
            meta_data_path,
        )

    print()
    print(
        render_summary(
            config,
            vm_name,
            target_path,
            image_spec.base_url + image_spec.filename,
            source_line,
            extra_packages,
            "VM booted",
            include_password=True,
        )
    )
