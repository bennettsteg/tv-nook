#!/bin/bash
# install.sh: the development install script. Builds the TV Nook .deb from this checkout and
# installs it, for fast local testing on an Ubuntu Server 26.04 machine (bare metal or LXC).
#
#   ./install.sh
#
# It does the same steps as the package because it IS the package: it builds the .deb with
# packaging/build-deb.sh and installs it with apt, so the package's own install script
# (packaging/tv-nook-install, run by postinst) does the real work. Nothing is copied by hand,
# so this script cannot drift from the package. Each run gets a new version (the version in
# pyproject.toml plus +dev and the time), so apt always installs the files of the current checkout.
#
# This is the only place that adds Brave's apt repository. The package itself depends on
# brave-browser and never downloads anything. If Brave cannot be installed from the machine's
# apt sources, this script prints exactly what it would add and asks before doing it. Brave
# already installable means nothing is asked and nothing is added.
#
# Needs sudo (or run it as root). It builds as the current user, so dist/ is never root-owned.
# The service is enabled but not started: `sudo systemctl start tv-nook` or reboot.
# More in the root README.md ("Development").

set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Brave's own apt repository, the same three things the root README.md shows.
brave_key_url="https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg"
brave_key_file="/usr/share/keyrings/brave-browser-archive-keyring.gpg"
brave_source_file="/etc/apt/sources.list.d/brave-browser-release.list"
brave_source_line="deb [signed-by=${brave_key_file}] https://brave-browser-apt-release.s3.brave.com/ stable main"

say() {
    echo "install.sh: $*"
}

die() {
    echo "install.sh: error: $*" >&2
    exit 1
}

usage() {
    echo "usage: ./install.sh"
    echo "Builds the TV Nook .deb from this checkout and installs it. Asks before adding"
    echo "Brave's apt repository (only when Brave cannot be installed already)."
}

# as_root COMMAND...: run a command as root, through sudo unless already root.
as_root() {
    if [ "$(id -u)" -eq 0 ]; then
        "$@"
    else
        sudo "$@"
    fi
}

# brave_installable: true when apt knows a version of brave-browser to install.
brave_installable() {
    local candidate
    candidate="$(apt-cache policy brave-browser 2>/dev/null | sed -n 's/^ *Candidate: //p')"
    [ -n "${candidate}" ] && [ "${candidate}" != "(none)" ]
}

case "${1:-}" in
    "") ;;
    -h | --help)
        usage
        exit 0
        ;;
    *)
        usage >&2
        exit 2
        ;;
esac

for program in apt-get apt-cache dpkg-deb; do
    command -v "${program}" >/dev/null || die "${program} not found: this needs Ubuntu or Debian"
done
if [ "$(id -u)" -ne 0 ]; then
    command -v sudo >/dev/null || die "sudo not found: run this as root or install sudo"
fi

# --- 1. Build the package (changes nothing but dist/) ------------------------------------

deb="$("${repo}/packaging/build-deb.sh" --dev --output "${repo}/dist")"
say "built ${deb}"

# --- 2. Brave's apt repository (the only place it is ever added) ------------------------

if brave_installable; then
    say "brave-browser is available from apt; not touching apt sources"
else
    echo
    echo "brave-browser cannot be installed from this machine's apt sources, and TV Nook needs it."
    echo "To fix that, this script would now, as root:"
    echo "  1. download Brave's signing key from"
    echo "       ${brave_key_url}"
    echo "     to ${brave_key_file}"
    echo "  2. write this one line to ${brave_source_file}:"
    echo "       ${brave_source_line}"
    echo "  3. run: apt-get update"
    echo
    printf "Add Brave's apt repository and continue? [y/N] "
    answer=""
    read -r answer || true
    case "${answer}" in
        y | Y | yes | YES | Yes) ;;
        *)
            echo
            die "Brave's apt repository was not added and nothing was installed (the package is built: ${deb})"
            ;;
    esac

    as_root curl -fsSLo "${brave_key_file}" "${brave_key_url}"
    echo "${brave_source_line}" | as_root tee "${brave_source_file}" >/dev/null
    as_root apt-get update
    brave_installable || die "brave-browser is still not available after adding the repository"
fi

# --- 3. Install the package (its postinst runs tv-nook-install) -------------------------

# --reinstall: the same files again are fine. A conffile edited on both sides makes dpkg ask;
# that is the same question an upgrade of the released package asks.
say "installing it with apt (the package runs its own install script)"
as_root apt-get install -y --reinstall "${deb}"

say "done. The service is enabled but not started: sudo systemctl start tv-nook (or reboot)"
