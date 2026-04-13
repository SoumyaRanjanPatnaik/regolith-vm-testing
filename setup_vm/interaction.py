import argparse
import getpass
import os
import shutil
import subprocess
import sys

from .config import (
    ValidationError,
    get_host_architecture,
    normalize_config,
    parse_positive_int,
    parse_yes_no_flag,
    validate_config,
)
from .constants import (
    ALL_SUPPORTED_DISTS,
    DISPLAY_MANAGERS,
    LOOKS,
    REPO_SUITES,
)
from .image import ImageProvider


def prompt_with_default(prompt, current_value, fallback=None, secret=False):
    default = current_value if current_value not in (None, "") else fallback
    if secret:
        suffix = " [hidden default]" if default not in (None, "") else ""
        entered = getpass.getpass(f"{prompt}{suffix}: ")
    else:
        suffix = f" [{default}]" if default not in (None, "") else ""
        entered = input(f"{prompt}{suffix}: ")
    return entered or default


def prompt_choice(prompt, current_value, choices, fallback=None, secret=False):
    while True:
        value = prompt_with_default(prompt, current_value, fallback=fallback, secret=secret)
        if value in choices:
            return value
        print(f"[!] Invalid value '{value}'. Choose one of: {', '.join(choices)}")


def prompt_yes_no(prompt, default=False):
    suffix = "[Y/n]" if default else "[y/N]"
    response = input(f"{prompt} {suffix}: ").strip().lower()
    if not response:
        return default
    return response in ["y", "yes"]


def is_gui_session_available():
    return bool(os.environ.get("DISPLAY"))


def require_interactive_stdin(message):
    if not sys.stdin.isatty():
        print(f"[!] {message}")
        sys.exit(1)


def ordered_choices(current_value, choices):
    if current_value in choices:
        return [current_value] + [choice for choice in choices if choice != current_value]
    return list(choices)


def run_zenity(command):
    return subprocess.run(command, capture_output=True, text=True)


def handle_zenity_result(result, context):
    if result.returncode == 0:
        return result.stdout

    stderr = (result.stderr or "").strip()
    if stderr:
        raise ValidationError(f"zenity failed during {context}: {stderr}")

    print("[*] Aborted by user.")
    sys.exit(0)


def show_zenity_error(message):
    run_zenity(["zenity", "--error", "--title", "Regolith VM Setup", "--text", message])


def entry_value(value):
    return "" if value is None else str(value)


def build_gui_form_command(config):
    field_separator = "\x1f"
    command = [
        "zenity",
        "--forms",
        "--title",
        "Regolith VM Setup",
        "--text",
        (
            "Fields are prefilled with the current defaults. "
            "The Dist dropdown contains all supported Ubuntu and Debian releases; "
            "invalid image/dist pairs will be rejected after submit."
        ),
        "--width",
        "1100",
        "--height",
        "900",
        "--separator",
        field_separator,
        "--add-combo",
        "Image",
        "--combo-values",
        "|".join(ordered_choices(config.image, ["ubuntu", "ubuntu-server", "debian"])),
        "--add-combo",
        "Dist",
        "--combo-values",
        "|".join(ordered_choices(config.dist, ALL_SUPPORTED_DISTS)),
        "--add-combo",
        "Arch",
        "--combo-values",
        "|".join(ordered_choices(config.arch, ["amd64", "arm64"])),
        "--add-combo",
        "Repo suite",
        "--combo-values",
        "|".join(ordered_choices(config.repo_suite, REPO_SUITES)),
        "--add-entry",
        "Repo component",
        entry_value(config.repo_component),
        "--add-combo",
        "Session",
        "--combo-values",
        "|".join(ordered_choices(config.session, ["none", "sway", "flashback", "all"])),
        "--add-combo",
        "Look",
        "--combo-values",
        "|".join(ordered_choices(config.look, LOOKS)),
        "--add-combo",
        "Install xdg-desktop-portal-regolith?",
        "--combo-values",
        "|".join(ordered_choices("y" if config.portal_regolith else "n", ["y", "n"])),
        "--add-combo",
        "Display manager",
        "--combo-values",
        "|".join(ordered_choices(config.dm, DISPLAY_MANAGERS)),
        "--add-combo",
        "Keep GNOME?",
        "--combo-values",
        "|".join(ordered_choices(config.gnome, ["y", "n"])),
        "--add-entry",
        "Username",
        entry_value(config.username),
        "--add-password",
        "Password",
        entry_value(config.password),
        "--add-entry",
        "Hostname",
        entry_value(config.hostname),
        "--add-entry",
        "RAM in MB",
        entry_value(config.mem),
        "--add-entry",
        "CPUs",
        entry_value(config.cpus),
        "--add-entry",
        "Image cache dir",
        entry_value(config.img_dir),
        "--add-entry",
        "Extra packages (comma-separated)",
        entry_value(config.install),
        "--add-entry",
        "VM name",
        entry_value(config.vm_name),
    ]
    return command, field_separator


def get_interactive_gui_updates(config):
    command, field_separator = build_gui_form_command(config)
    result = run_zenity(command)
    stdout = handle_zenity_result(result, "Regolith VM Setup form")
    values = stdout.rstrip("\n").split(field_separator)
    if len(values) != 18:
        raise ValidationError("Unexpected zenity form output. Please try again.")

    (
        image,
        dist,
        arch,
        repo_suite,
        repo_component,
        session,
        look,
        portal_regolith,
        dm,
        gnome,
        username,
        password,
        hostname,
        mem,
        cpus,
        img_dir,
        install,
        vm_name,
    ) = values

    config.image = image or config.image
    config.dist = dist or config.dist
    config.arch = arch or config.arch
    config.repo_suite = repo_suite or config.repo_suite
    config.repo_component = repo_component or config.repo_component
    config.session = session or config.session
    config.look = look or config.look
    config.portal_regolith = parse_yes_no_flag(
        portal_regolith or ("y" if config.portal_regolith else "n")
    )
    config.dm = dm or config.dm
    config.gnome = gnome or config.gnome
    config.username = username or config.username
    config.password = password or config.password
    config.hostname = hostname or config.hostname
    config.mem = parse_positive_int(mem or str(config.mem))
    config.cpus = parse_positive_int(cpus or str(config.cpus))
    config.img_dir = img_dir or config.img_dir
    config.install = install or config.install
    config.vm_name = vm_name or config.vm_name
    return config


def get_interactive_updates(config):
    print("\n--- Regolith Test VM Builder (Interactive Mode) ---")
    config.image = prompt_choice(
        "Image (ubuntu / ubuntu-server / debian)",
        config.image,
        ["ubuntu", "ubuntu-server", "debian"],
        fallback=None,
    )
    dist_choices = ImageProvider.for_image(config.image).get_available_dists()
    print(f"Available {config.image} dists: {', '.join(dist_choices)}")
    config.dist = prompt_choice(
        "Distro codename", config.dist, dist_choices, fallback=None
    )
    config.arch = prompt_choice(
        "Arch (amd64 / arm64)",
        config.arch,
        ["amd64", "arm64"],
        fallback=get_host_architecture(),
    )
    config.repo_suite = prompt_choice(
        "Repo suite (experimental / unstable / testing / stable)",
        config.repo_suite,
        REPO_SUITES,
        fallback="stable",
    )
    component_default = config.repo_component or "main"
    if config.repo_suite == "stable":
        config.repo_component = prompt_with_default(
            "Repo component (main or vX.Y, e.g. v3.4)",
            config.repo_component,
            fallback=component_default,
        )
    else:
        print("Repo component is fixed to 'main' when repo suite is not stable.")
        config.repo_component = "main"

    config.session = prompt_choice(
        "Regolith session (none, sway, flashback, all)",
        config.session,
        ["none", "sway", "flashback", "all"],
        fallback="all",
    )
    config.look = prompt_choice(
        "Regolith look (e.g. lascaille, nord, dracula)",
        config.look,
        LOOKS,
        fallback="lascaille",
    )
    config.dm = prompt_choice(
        "Display manager (gdm3, sddm, lightdm)",
        config.dm,
        DISPLAY_MANAGERS,
        fallback="lightdm",
    )
    config.gnome = prompt_choice(
        "Install/Keep GNOME? (y/n)", config.gnome, ["y", "n"], fallback="n"
    )
    config.username = prompt_with_default("Username", config.username, fallback="regolith")
    config.password = prompt_with_default(
        "Password", config.password, fallback="regolith", secret=True
    )
    config.hostname = prompt_with_default(
        "Hostname", config.hostname, fallback="regolith-vm"
    )
    config.mem = parse_positive_int(
        prompt_with_default("RAM in MB", str(config.mem), fallback="2048")
    )
    config.cpus = parse_positive_int(
        prompt_with_default("CPUs", str(config.cpus), fallback="2")
    )
    config.img_dir = prompt_with_default("Image cache dir", config.img_dir, fallback="images")
    config.install = prompt_with_default(
        "Extra packages (comma-separated)", config.install, fallback=""
    )
    config.portal_regolith = parse_yes_no_flag(
        prompt_with_default(
            "Install xdg-desktop-portal-regolith? (y/n)",
            "y" if config.portal_regolith else "n",
            fallback="n",
        )
    )
    config.vm_name = prompt_with_default("VM name", config.vm_name, fallback=None)
    return config


def collect_gui_args(config):
    candidate = normalize_config(config)
    while True:
        try:
            candidate = get_interactive_gui_updates(candidate)
            candidate = normalize_config(candidate)
            validate_config(candidate)
            return candidate
        except (ValidationError, argparse.ArgumentTypeError, ValueError) as exc:
            show_zenity_error(str(exc))


def confirm_settings_cli(summary_text):
    print()
    print(summary_text)
    try:
        confirmed = prompt_yes_no("Proceed with VM creation?", default=False)
    except EOFError:
        print("[!] Confirmation requires user input.")
        sys.exit(1)
    if not confirmed:
        print("[*] Aborted by user.")
        sys.exit(0)


def confirm_settings_gui(summary_text):
    result = run_zenity(
        [
            "zenity",
            "--question",
            "--title",
            "Confirm Regolith VM Settings",
            "--width",
            "900",
            "--height",
            "700",
            "--ok-label",
            "Create VM",
            "--cancel-label",
            "Cancel",
            "--text",
            summary_text,
        ]
    )
    if result.returncode != 0:
        print("[*] Aborted by user.")
        sys.exit(0)


def resolve_interaction_mode(config):
    if not config.interactive_gui:
        return config

    if not is_gui_session_available():
        print("[*] DISPLAY is not set. Falling back to terminal interactive mode.")
        require_interactive_stdin(
            "Cannot fall back to terminal prompts because stdin is not interactive."
        )
        config.interactive = True
        config.interactive_gui = False
        return config

    if shutil.which("zenity") is None:
        print("[*] zenity is not available. Falling back to terminal interactive mode.")
        require_interactive_stdin(
            "Cannot fall back to terminal prompts because stdin is not interactive."
        )
        config.interactive = True
        config.interactive_gui = False

    return config
