# AGENTS.md

## Entry Points
- Run the tool with `python3 setup-vm.py` or `python3 -m setup_vm`. `setup-vm.py` is only a thin wrapper into `setup_vm.app:main`.
- Main module boundaries:
- `setup_vm/app.py`: CLI flow and orchestration
- `setup_vm/config.py`: defaults and validation
- `setup_vm/image.py`: image discovery, download, checksum verification
- `setup_vm/provisioning.py`: generated cloud-init and guest setup script
- `setup_vm/interaction.py`: terminal and Zenity interactive flows
- `setup_vm/virt.py`: host dependency checks, password hashing, `qemu-img`, `virt-install`

## Source Of Truth
- Do not edit root `user-data` or `meta-data` to change provisioning. They are gitignored artifacts/examples; the app generates fresh cloud-init files in a temp dir via `setup_vm/provisioning.py`.
- `images/` is the default cache/output dir and is gitignored.

## Run And Verify
- Fast smoke check: `python3 setup-vm.py --help`
- Equivalent module entrypoint: `python3 -m setup_vm --help`
- There is no repo-local test, lint, typecheck, packaging, or CI config to run.
- A real invocation is heavyweight: it may fetch cloud image indexes, download base images, create qcow2 overlays, and start `virt-install`.

## Runtime Requirements
- Real runs require host commands: `curl`, `openssl`, `qemu-img`, `virt-install`, `wget`.
- The code imports `yaml`, so `PyYAML` must be available even though the repo does not declare Python dependencies.
- `--interactive-gui` needs both `DISPLAY` and `zenity`; otherwise the code falls back to terminal prompts only if stdin is interactive.

## Behavior Quirks
- Defaults are finalized in `setup_vm/config.py:normalize_config`, not only in argparse.
- `--repo-component` is only customizable with `--repo-suite stable`; non-stable suites force `main`.
- Debian cloud image validation does not accept `testing` or `unstable` paths; use the current codename (`forky`) or `sid`.
- Existing overlay paths are not overwritten. The app exits if the target qcow2 already exists.
- Cached base images are checksum-verified; failed verification deletes and redownloads them.
- If you add distro or image support, update `setup_vm/constants.py`, `setup_vm/image.py`, and `setup_vm/config.py` together; `determine_os_variant()` in `setup_vm/config.py` is easy to miss.
