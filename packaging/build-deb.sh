#!/bin/bash
# build-deb.sh: build the single TV Nook .deb from this repository.
#
#   packaging/build-deb.sh [--dev] [--version VERSION] [--output DIR]
#
# VERSION defaults to the one in pyproject.toml; DIR defaults to dist/ (git ignores it).
# --dev appends +dev<UTC time> to the version (the development install script uses it).
# Prints the path of the .deb. Needs dpkg-deb (Linux, WSL or an Ubuntu container). It copies
# files and runs nothing from the package; it downloads nothing.
#
# Set SOURCE_DATE_EPOCH to a Unix time to get the same bytes on every build.
#
# Where each file of the repository ends up is listed in packaging/README.md.

set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
version=""
output="${repo}/dist"
dev=0

while [ "$#" -gt 0 ]; do
    case "${1}" in
        --version)
            version="${2:?--version needs a value}"
            shift 2
            ;;
        --output)
            output="${2:?--output needs a folder}"
            shift 2
            ;;
        --dev)
            dev=1
            shift
            ;;
        *)
            echo "usage: build-deb.sh [--dev] [--version VERSION] [--output DIR]" >&2
            exit 2
            ;;
    esac
done

if [ -z "${version}" ]; then
    # tr: a Windows checkout of pyproject.toml may have carriage returns.
    version="$(tr -d '\r' <"${repo}/pyproject.toml" | sed -n 's/^version = "\(.*\)"$/\1/p' | head -n 1)"
fi
if [ "${dev}" -eq 1 ]; then
    # A development build: "+dev" and the UTC time sort after the release it is based on and
    # after the previous dev build, so apt treats every new build as an upgrade and installs it.
    version="${version}+dev$(date -u +%Y%m%d%H%M%S)"
fi
if ! [[ "${version}" =~ ^[0-9][A-Za-z0-9.+~-]*$ ]]; then
    echo "build-deb.sh: '${version}' is not a valid Debian version" >&2
    exit 2
fi

stage="$(mktemp -d)"
trap 'rm -rf -- "${stage}"' EXIT

# put MODE SOURCE DESTINATION-INSIDE-THE-PACKAGE
put() {
    install -D -m "${1}" -- "${repo}/${2}" "${stage}${3}"
}

# The Python package goes into a root-owned folder on Python's default path: the Policy helper
# runs as root and imports it, so the `tv` user must not be able to change it. fake_runner.py
# only exists for the tests.
for file in "${repo}"/launcher/tvnook/*.py; do
    name="$(basename "${file}")"
    if [ "${name}" != "fake_runner.py" ]; then
        put 0644 "launcher/tvnook/${name}" "/usr/lib/python3/dist-packages/tvnook/${name}"
    fi
done

put 0755 launcher/scripts/tv-nook-policy-helper /usr/lib/tv-nook/tv-nook-policy-helper
put 0755 launcher/scripts/tv-nook-respawn /usr/lib/tv-nook/tv-nook-respawn
put 0755 packaging/tv-nook-install /usr/lib/tv-nook/tv-nook-install
# The one-time hardware setup command. Installed, but no package script ever runs it.
put 0755 packaging/tv-nook-setup-hardware /usr/sbin/tv-nook-setup-hardware
put 0644 packaging/tv-nook.service /usr/lib/systemd/system/tv-nook.service

# Settings: conffiles, so dpkg keeps the owner's edits on upgrade.
put 0644 config/tv-nook.conf /etc/tv-nook/tv-nook.conf
put 0644 config/sway.conf /etc/tv-nook/sway.conf

# Static data, replaced on every upgrade. The sudoers and polkit files are templates for the
# user `tv`; tv-nook-install writes the real rules for the configured user.
put 0644 data/policy/policy-base.json /usr/share/tv-nook/policy-base.json
put 0644 data/wallpaper/wallpaper.png /usr/share/tv-nook/wallpaper.png
put 0644 data/sudoers/tv-nook /usr/share/tv-nook/sudoers
put 0644 data/polkit/50-tv-nook.rules /usr/share/tv-nook/polkit.rules
# The Proxmox host examples: `tv-nook-setup-hardware --proxmox` fills them in.
for file in "${repo}"/data/proxmox/*.example; do
    name="$(basename "${file}")"
    put 0644 "data/proxmox/${name}" "/usr/share/tv-nook/proxmox/${name}"
done
for file in "${repo}"/data/icons/*.png; do
    name="$(basename "${file}")"
    put 0644 "data/icons/${name}" "/usr/share/tv-nook/icons/${name}"
done

put 0644 LICENSE /usr/share/doc/tv-nook/copyright

# Package control files.
mkdir -p "${stage}/DEBIAN"
sed "s/@VERSION@/${version}/" "${repo}/packaging/control" >"${stage}/DEBIAN/control"
chmod 0644 "${stage}/DEBIAN/control"
install -m 0644 -- "${repo}/packaging/conffiles" "${stage}/DEBIAN/conffiles"
for script in postinst prerm postrm; do
    install -m 0755 -- "${repo}/packaging/${script}" "${stage}/DEBIAN/${script}"
done

# One mtime for every file when asked, so the same commit gives the same package.
if [ -n "${SOURCE_DATE_EPOCH:-}" ]; then
    find "${stage}" -exec touch -h -d "@${SOURCE_DATE_EPOCH}" {} +
fi

mkdir -p "${output}"
deb="${output}/tv-nook_${version}_all.deb"
dpkg-deb --root-owner-group -Zxz --build "${stage}" "${deb}" >/dev/null
echo "${deb}"
