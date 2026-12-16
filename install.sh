#!/bin/bash
# install.sh: installs TV Nook with apt, so the package's own install script does the real work.
#
#   ./install.sh                build the .deb from this checkout and install it (development)
#   ./install.sh --release      download the latest released .deb and install it (no checkout needed)
#   add --yes to add Brave's apt repository without asking
#
# One command from a release (needs sudo; the service is enabled but not started):
#   curl -fsSL https://github.com/bennettsteg/tv-nook/releases/latest/download/install.sh | bash -s -- --release
#
# It is the only place that adds Brave's apt repository. Brave stays its own apt package, so it gets
# security updates from Brave's repository. If it isn't installable the script prints exactly what it
# would add and asks first (unless --yes); any answer except yes leaves the machine untouched. From a
# checkout it builds the .deb with `build-deb.sh --dev` (a +dev<time> version, so apt always takes
# your files) and installs that.

set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]:-.}")" && pwd)"  # the checkout (development mode only)
release_url="https://github.com/bennettsteg/tv-nook/releases/latest/download/tv-nook.deb"
mode="dev"  # dev: build from the checkout; release: download the latest release
assume_yes=0  # 1: add Brave's repository without asking

# Brave's own apt repository (check https://brave.com/linux/ for the current form).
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
    echo "usage: ./install.sh [--release] [--yes]"
    echo "Installs TV Nook: builds the .deb from this checkout, or with --release downloads the"
    echo "latest released one. Asks before adding Brave's apt repository (only when Brave cannot be"
    echo "installed already); --yes answers that question with yes."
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

while [ "$#" -gt 0 ]; do
    case "${1}" in
        --release) mode="release" ;;
        --yes) assume_yes=1 ;;
        -h | --help)
            usage
            exit 0
            ;;
        *)
            usage >&2
            exit 2
            ;;
    esac
    shift
done

for program in apt-get apt-cache dpkg-deb; do
    command -v "${program}" >/dev/null || die "${program} not found: this needs Ubuntu or Debian"
done
if [ "${mode}" = "release" ]; then
    command -v curl >/dev/null || die "curl not found: install it with apt, or run ./install.sh without --release"
fi
if [ "$(id -u)" -ne 0 ]; then
    command -v sudo >/dev/null || die "sudo not found: run this as root or install sudo"
fi

# --- 1. Get the package (changes nothing on the machine) ---------------------------------

if [ "${mode}" = "release" ]; then
    # A folder apt can read (the _apt user), removed again when the script ends.
    work="$(mktemp -d)"
    chmod 0755 "${work}"
    trap 'rm -rf -- "${work}"' EXIT
    deb="${work}/tv-nook.deb"
    say "downloading ${release_url}"
    curl -fsSLo "${deb}" "${release_url}" || die "could not download the release package (is there a release yet?)"
    dpkg-deb --info "${deb}" >/dev/null || die "the downloaded file is not a Debian package"
    say "downloaded ${deb}"
else
    deb="$("${repo}/packaging/build-deb.sh" --dev --output "${repo}/dist")"
    say "built ${deb}"
fi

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
    answer=""
    if [ "${assume_yes}" -eq 1 ]; then
        answer="y"
        echo "--yes given: adding it without asking."
    else
        printf "Add Brave's apt repository and continue? [y/N] "
        if [ -f "${BASH_SOURCE[0]:-}" ]; then
            read -r answer || true
        else
            # Run as `curl ... | bash`: stdin is the script itself, so ask on the terminal.
            { read -r answer </dev/tty; } 2>/dev/null || true
        fi
    fi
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

# --reinstall: installing the same files again is fine (dpkg asks about conffiles edited both sides).
say "installing it with apt (the package runs its own install script)"
as_root apt-get install -y --reinstall "${deb}"

say "done. The service is enabled but not started: sudo systemctl start tv-nook (or reboot)"
