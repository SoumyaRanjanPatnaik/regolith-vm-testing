# Regolith VM Autoinstalls

Small Python CLI for creating disposable Regolith test VMs from Ubuntu or Debian cloud images.

The tool downloads a cloud image, verifies it, creates a qcow2 overlay, generates cloud-init data, and boots the VM with `virt-install`.

Recommended usage is `--interactive-gui`, which walks through the supported choices and reduces invalid combinations.

## What It Does

- Uses Ubuntu or Debian cloud images as the VM base
- Adds the Regolith apt repository for the selected suite/component
- Installs Regolith, the selected session packages, and a chosen display manager
- Optionally keeps GNOME and installs extra guest packages
- Launches the guest with libvirt via `virt-install`

## Requirements

Host commands required for real runs:

- `curl`
- `openssl`
- `qemu-img`
- `virt-install`
- `wget`

Python requirements:

- Python 3
- `PyYAML` available as `yaml`

Optional for GUI prompts:

- `zenity`
- a graphical session with `DISPLAY` set

## Usage

Recommended entrypoint:

```bash
python3 setup-vm.py --interactive-gui
```

Equivalent module entrypoint:

```bash
python3 -m setup_vm --interactive-gui
```

Run either help command:

```bash
python3 setup-vm.py --help
python3 -m setup_vm --help
```

Interactive terminal mode:

```bash
python3 setup-vm.py --interactive
```

Interactive GUI mode:

```bash
python3 setup-vm.py --interactive-gui
```

This should be the default way to use the tool. If `DISPLAY` is unset or `zenity` is unavailable, GUI mode falls back to terminal prompts when stdin is interactive.

## How It Works

In brief, the flow is:

1. Parse CLI options and optionally collect missing values through terminal prompts or Zenity forms.
2. Normalize defaults such as repo suite, display manager, session, look, hostname, and architecture.
3. Validate the selected image, distro, repo component, and other constrained options.
4. Check required host tools like `virt-install`, `qemu-img`, `curl`, `wget`, and `openssl`.
5. Resolve the right Ubuntu or Debian cloud image URL for the chosen distro and architecture.
6. Download the base image into `images/` if needed, then verify it against the published checksum manifest.
7. Create a 20G qcow2 copy-on-write overlay for the VM instead of modifying the cached base image.
8. Build cloud-init data that creates the guest user, writes `/usr/local/bin/regolith-setup.sh`, and schedules it in `runcmd`.
9. The guest setup script adds the Regolith apt repository, installs Regolith packages, installs the chosen display manager, removes the others, optionally installs or purges GNOME, and reboots the guest.
10. Launch the VM with `virt-install`, UEFI boot, libvirt networking, VNC graphics, and the generated cloud-init files.

The root `user-data` and `meta-data` files are not the active provisioning path for normal runs. The real source of truth is the generated cloud-init payload from `setup_vm/provisioning.py`.

## Example Commands

Ubuntu Noble, stable Regolith repo, default sessions:

```bash
python3 setup-vm.py \
  --image ubuntu \
  --dist noble \
  --repo-suite stable
```

Debian Trixie, unstable Regolith repo, Sway only:

```bash
python3 setup-vm.py \
  --image debian \
  --dist trixie \
  --repo-suite unstable \
  --session sway \
  --dm lightdm
```

Stable repo pinned to a Regolith release component:

```bash
python3 setup-vm.py \
  --image ubuntu \
  --dist noble \
  --repo-suite stable \
  --repo-component v3.4
```

With extra guest packages:

```bash
python3 setup-vm.py \
  --image ubuntu \
  --dist noble \
  --install firefox,git,vim
```

## Key Options

- `--image {ubuntu,ubuntu-server,debian}`
- `--dist DIST`
- `--arch {amd64,arm64}`
- `--repo-suite {experimental,unstable,testing,stable}`
- `--repo-component main|vX.Y`
- `--session {none,sway,flashback,all}`
- `--look LOOK`
- `--portal-regolith`
- `--dm {gdm3,sddm,lightdm}`
- `--gnome {y,n}`
- `--username USERNAME`
- `--password PASSWORD`
- `--hostname HOSTNAME`
- `--vm-name VM_NAME`
- `--img-dir DIR`
- `--mem MB`
- `--cpus COUNT`
- `--install pkg1,pkg2,...`

## Important Behavior

- Defaults are finalized in `setup_vm/config.py`, not only in argparse help.
- `--repo-component` can only be customized with `--repo-suite stable`.
- Non-stable repo suites always use the `main` component.
- Debian cloud image selection does not accept `testing` or `unstable` image paths. Use `forky` or `sid` instead.
- Existing overlay images are not overwritten. If the target qcow2 already exists, the command exits.
- Cached base images in `images/` are checksum-verified before reuse.
- A real run is heavyweight: it may fetch cloud image indexes, download base images, create overlays, and start a VM.

## Generated Artifacts

- `images/` is the default image cache and overlay directory
- cloud-init `user-data` and `meta-data` are generated into a temporary directory for each run

The root `user-data` and `meta-data` files in the repo are not the provisioning source of truth.

## Project Layout

- `setup-vm.py`: thin script entrypoint
- `setup_vm/app.py`: CLI orchestration
- `setup_vm/config.py`: defaults, validation, naming
- `setup_vm/image.py`: image discovery, download, verification
- `setup_vm/provisioning.py`: cloud-init and guest setup script generation
- `setup_vm/interaction.py`: terminal and Zenity flows
- `setup_vm/virt.py`: dependency checks, password hashing, `qemu-img`, `virt-install`

## Verification

Cheap smoke check:

```bash
python3 setup-vm.py --help
```

There is no repo-local test, lint, typecheck, or CI configuration in this repository.
