DEBIAN_ROLLING_VARIANTS = ["sid", "forky"]
DISPLAY_MANAGERS = ["gdm3", "sddm", "lightdm"]
REPO_SUITES = ["experimental", "unstable", "testing", "stable"]
LOOKS = [
    "ayu-dark",
    "ayu-mirage",
    "ayu",
    "blackhole",
    "default-loader",
    "default",
    "dracula",
    "gruvbox",
    "i3-default",
    "lascaille",
    "nevil",
    "nord",
    "solarized-dark",
]
UBUNTU_DIST_SUGGESTIONS = ["jammy", "noble", "plucky", "questing", "resolute"]
DEBIAN_DIST_SUGGESTIONS = ["bookworm", "trixie", "forky", "sid"]
SUPPORTED_DISTS = {
    "ubuntu": UBUNTU_DIST_SUGGESTIONS,
    "ubuntu-server": UBUNTU_DIST_SUGGESTIONS,
    "debian": DEBIAN_DIST_SUGGESTIONS,
}
ALL_SUPPORTED_DISTS = []
for distro_list in SUPPORTED_DISTS.values():
    for distro in distro_list:
        if distro not in ALL_SUPPORTED_DISTS:
            ALL_SUPPORTED_DISTS.append(distro)
ARCHITECTURE_MAP = {
    "x86_64": "amd64",
    "amd64": "amd64",
    "aarch64": "arm64",
    "arm64": "arm64",
}
