import os
import textwrap

import yaml

from .config import determine_repo_os
from .constants import DISPLAY_MANAGERS


def build_regolith_packages(config):
    packages = ["regolith-desktop"]

    if config.session == "all":
        packages.extend(["regolith-session-sway", "regolith-session-flashback"])
    elif config.session != "none":
        packages.append(f"regolith-session-{config.session}")

    packages.append(f"regolith-look-{config.look}")
    return packages


def build_setup_script(config, source_line):
    repo_os = determine_repo_os(config.image)
    display_managers_to_remove = [dm for dm in DISPLAY_MANAGERS if dm != config.dm]

    regolith_packages = build_regolith_packages(config)
    if config.portal_regolith:
        regolith_packages.append("xdg-desktop-portal-regolith")

    lines = [
        "#!/bin/bash",
        "set -euo pipefail",
        "export DEBIAN_FRONTEND=noninteractive",
        "LOG_FILE=/var/log/regolith-setup.log",
        "STATUS_DIR=/run/regolith-setup",
        "STATUS_FILE=$STATUS_DIR/status",
        "TOTAL_STEPS=6",
        'CURRENT_STEP="Not started"',
        'CURRENT_STEP_NUMBER="0"',
        "",
        "mkdir -p \"$STATUS_DIR\"",
        "touch \"$LOG_FILE\"",
        "exec > >(tee -a \"$LOG_FILE\") 2>&1",
        "",
        "show_header() {",
        "    echo",
        "    echo '============================================================'",
        "    echo 'Regolith first-boot setup'",
        "    echo '============================================================'",
        "    echo \"Progress: ${CURRENT_STEP_NUMBER}/${TOTAL_STEPS} ${CURRENT_STEP}\"",
        "    echo \"Logs: $LOG_FILE\"",
        "    echo \"Status: $STATUS_FILE\"",
        "    echo",
        "}",
        "",
        "record_step() {",
        "    CURRENT_STEP_NUMBER=\"$1\"",
        "    CURRENT_STEP=\"$2\"",
        "    printf '%s/%s %s\n' \"$CURRENT_STEP_NUMBER\" \"$TOTAL_STEPS\" \"$CURRENT_STEP\" > \"$STATUS_FILE\"",
        "    show_header",
        "    printf '[%s] Step %s/%s: %s\n' \"$(date -Is)\" \"$CURRENT_STEP_NUMBER\" \"$TOTAL_STEPS\" \"$CURRENT_STEP\"",
        "}",
        "",
        "handle_error() {",
        "    exit_code=$?",
        "    echo",
        "    echo '[FAIL] Regolith first-boot setup failed.'",
        "    echo \"[FAIL] Step ${CURRENT_STEP_NUMBER}/${TOTAL_STEPS}: ${CURRENT_STEP}\"",
        "    echo \"[FAIL] Exit code: $exit_code\"",
        "    echo \"[FAIL] Setup log: $LOG_FILE\"",
        "    echo '[FAIL] Cloud-init logs: /var/log/cloud-init.log /var/log/cloud-init-output.log'",
        "    printf 'failed %s/%s %s (exit %s)\n' \"$CURRENT_STEP_NUMBER\" \"$TOTAL_STEPS\" \"$CURRENT_STEP\" \"$exit_code\" > \"$STATUS_FILE\"",
        "    exit \"$exit_code\"",
        "}",
        "",
        "trap handle_error ERR",
        "printf '\\033[2J\\033[H'",
        "show_header",
        "",
        "record_step 1 'Add Regolith repository and key'",
        f'echo "{source_line}" > /etc/apt/sources.list.d/regolith.list',
        "curl -fsSL https://archive.regolith-desktop.com/regolith.key | gpg --dearmor -o /usr/share/keyrings/regolith-archive-keyring.gpg",
    ]

    if repo_os == "ubuntu":
        lines.extend(
            [
                "record_step 2 'Enable Ubuntu universe repository'",
                "apt-get install -y software-properties-common",
                "add-apt-repository -y universe",
            ]
        )
    else:
        lines.append("record_step 2 'Skip Ubuntu-specific repository setup'")

    lines.extend(
        [
            "record_step 3 'Refresh apt metadata and install Regolith packages'",
            "apt-get update",
            f"apt-get install -y {' '.join(regolith_packages)}",
            "",
            "record_step 4 'Install the selected display manager'",
            f"apt-get install -y {config.dm}",
            f"apt-get remove -y {' '.join(display_managers_to_remove)}",
            "",
            "record_step 5 'Apply the requested GNOME shell selection'",
            f'if [ "{config.gnome}" = "n" ]; then',
            "    apt-get purge -y gnome-shell",
            "else",
            "    apt-get install -y gnome-shell",
            "fi",
            "",
            "record_step 6 'Setup complete, rebooting'",
            "printf 'complete %s/%s rebooting\n' \"$TOTAL_STEPS\" \"$TOTAL_STEPS\" > \"$STATUS_FILE\"",
            "echo '[OK] Regolith first-boot setup completed successfully.'",
            "echo '[OK] Rebooting now to start the configured session.'",
            "systemctl reboot",
        ]
    )

    return "\n".join(lines)


def build_setup_service():
    return textwrap.dedent(
        """\
        [Unit]
        Description=Regolith first-boot setup

        [Service]
        Type=oneshot
        ExecStart=/usr/local/bin/regolith-setup.sh
        """
    ).strip()


def build_progress_viewer_script():
    return textwrap.dedent(
        """\
        #!/bin/bash
        set -euo pipefail

        STATUS_FILE=/run/regolith-setup/status
        SETUP_LOG=/var/log/regolith-setup.log
        CLOUD_INIT_LOG=/var/log/cloud-init-output.log

        read_status() {
            if [ -f "$STATUS_FILE" ]; then
                cat "$STATUS_FILE" 2>/dev/null || true
            fi
        }

        show_log_tail() {
            log_path="$1"
            if [ -f "$log_path" ]; then
                tail -n 20 "$log_path" 2>/dev/null || true
                return 0
            fi

            return 1
        }

        render_screen() {
            printf '\033[2J\033[H'
            echo '============================================================'
            echo 'Regolith first-boot progress'
            echo '============================================================'
            echo
            echo 'tty1 is reserved for first-boot setup.'
            echo 'Use tty2 if you need a login prompt during setup.'
            echo

            status_text=$(read_status)

            echo 'Current setup step:'
            if [ -n "$status_text" ]; then
                echo "$status_text"
            else
                echo 'Waiting for Regolith package installation to start...'
            fi
            echo

            echo 'Recent logs:'
            if ! show_log_tail "$SETUP_LOG"; then
                if ! show_log_tail "$CLOUD_INIT_LOG"; then
                    echo 'Waiting for cloud-init logs...'
                fi
            fi

            case "$status_text" in
                complete*)
                    echo
                    echo 'Setup complete. Waiting for reboot...'
                    ;;
                failed*)
                    echo
                    echo 'Setup failed. tty1 will stay on this screen.'
                    ;;
            esac

            echo
        }

        while true; do
            status_text=$(read_status)
            render_screen

            case "$status_text" in
                complete*|failed*)
                    sleep 5
                    continue
                    ;;
            esac

            sleep 2
        done
        """
    ).strip()


def build_progress_viewer_service():
    return textwrap.dedent(
        """\
        [Unit]
        Description=Regolith first-boot progress viewer
        Conflicts=getty@tty1.service
        Before=getty@tty1.service

        [Service]
        Type=simple
        Restart=on-failure
        RestartSec=1
        StandardInput=tty-force
        StandardOutput=tty
        StandardError=tty
        TTYPath=/dev/tty1
        TTYReset=yes
        TTYVHangup=yes
        TTYVTDisallocate=yes
        ExecStart=/run/regolith-progress-viewer.sh
        """
    ).strip()


def build_progress_viewer_bootcmd():
    script_content = build_progress_viewer_script()
    service_content = build_progress_viewer_service()
    python_payload = textwrap.dedent(
        f"""\
        from pathlib import Path
        import subprocess

        systemd_dir = Path('/run/systemd/system')
        systemd_dir.mkdir(parents=True, exist_ok=True)

        viewer_script = Path('/run/regolith-progress-viewer.sh')
        viewer_script.write_text({script_content!r}, encoding='utf-8')
        viewer_script.chmod(0o755)

        viewer_service = systemd_dir / 'regolith-progress-viewer.service'
        viewer_service.write_text({service_content!r}, encoding='utf-8')

        getty_mask = systemd_dir / 'getty@tty1.service'
        if getty_mask.exists() or getty_mask.is_symlink():
            getty_mask.unlink()
        getty_mask.symlink_to('/dev/null')

        subprocess.run(['systemctl', 'daemon-reload'], check=True)
        subprocess.run(['systemctl', 'stop', 'getty@tty1.service'], check=False)
        subprocess.run(['systemctl', 'start', '--no-block', 'regolith-progress-viewer.service'], check=True)
        """
    ).strip()
    return f"cloud-init-per once regolith-progress-viewer-bootstrap python3 - <<'PY'\n{python_payload}\nPY"


def build_user_data(config, source_line, extra_packages, password_hash):
    user_data = {
        "hostname": config.hostname,
        "users": [
            {
                "name": config.username,
                "passwd": password_hash,
                "lock_passwd": False,
                "groups": "sudo",
                "shell": "/bin/bash",
                "sudo": "ALL=(ALL) NOPASSWD:ALL",
            }
        ],
        "packages": [
            "curl",
            "gnupg",
            "wget",
            "software-properties-common",
        ],
        "bootcmd": [build_progress_viewer_bootcmd()],
        "runcmd": [],
    }

    user_data["write_files"] = [
        {
            "path": "/usr/local/bin/regolith-setup.sh",
            "permissions": "0755",
            "content": build_setup_script(config, source_line),
        },
        {
            "path": "/etc/systemd/system/regolith-setup.service",
            "permissions": "0644",
            "content": build_setup_service(),
        }
    ]
    user_data["runcmd"].extend(
        [
            "systemctl daemon-reload",
            "systemctl start --no-block regolith-setup.service",
        ]
    )

    if config.gnome == "y":
        user_data["packages"].append("gnome-shell")
    if extra_packages:
        user_data["packages"].extend(extra_packages)

    return user_data


def write_cloud_init_files(cloud_init_dir, user_data, vm_name):
    user_data_path = os.path.join(cloud_init_dir, "user-data")
    meta_data_path = os.path.join(cloud_init_dir, "meta-data")

    with open(user_data_path, "w", encoding="utf-8") as file_handle:
        file_handle.write("#cloud-config\n")
        yaml.safe_dump(user_data, file_handle, sort_keys=False)

    with open(meta_data_path, "w", encoding="utf-8") as file_handle:
        file_handle.write(f"instance-id: {vm_name}\nlocal-hostname: {vm_name}\n")

    return user_data_path, meta_data_path


def render_summary(
    config,
    vm_name,
    target_path,
    image_url,
    source_line,
    extra_packages,
    heading,
    include_password,
):
    extra_packages_display = ", ".join(extra_packages) if extra_packages else "(none)"
    portal_package = "enabled" if config.portal_regolith else "disabled"
    password_display = config.password if include_password else "(hidden until VM boot)"
    return textwrap.dedent(
        f"""
        [SUMMARY] {heading}
        VM name: {vm_name}
        Image: {config.image}
        Dist: {config.dist}
        Arch: {config.arch}
        Repo suite: {config.repo_suite}
        Repo component: {config.repo_component}
        Apt source: {source_line}
        Image URL: {image_url}
        Session: {config.session}
        Look: {config.look}
        xdg-desktop-portal-regolith: {portal_package}
        Display manager: {config.dm}
        Keep GNOME: {config.gnome}
        Username: {config.username}
        Password: {password_display}
        Hostname: {config.hostname}
        RAM (MB): {config.mem}
        CPUs: {config.cpus}
        Image cache dir: {os.path.abspath(config.img_dir)}
        Overlay disk: {target_path}
        Extra packages: {extra_packages_display}
        First boot progress: tty1 on the VM console (for example the VNC display); tty2 remains available for login
        """
    ).strip()
