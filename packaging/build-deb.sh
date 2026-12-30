#!/bin/bash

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
    # "+dev<time>" sorts after the release and the previous dev build, so apt installs every build.
    version="${version}+dev$(date -u +%Y%m%d%H%M%S)"
fi
if ! [[ "${version}" =~ ^[0-9][A-Za-z0-9.+~-]*$ ]]; then
    echo "build-deb.sh: '${version}' is not a valid Debian version" >&2
    exit 2
fi

stage="$(mktemp -d)"
trap 'rm -rf -- "${stage}"' EXIT

put() {
    install -D -m "${1}" -- "${repo}/${2}" "${stage}${3}"
}

for file in "${repo}"/launcher/tvnook/*.py; do
    name="$(basename "${file}")"
    if [ "${name}" != "fake_runner.py" ]; then
        put 0644 "launcher/tvnook/${name}" "/usr/lib/python3/dist-packages/tvnook/${name}"
    fi
done

put 0755 launcher/scripts/tv-nook-policy-helper /usr/lib/tv-nook/tv-nook-policy-helper
put 0755 launcher/scripts/tv-nook-update /usr/lib/tv-nook/tv-nook-update
put 0755 launcher/scripts/tv-nook-respawn /usr/lib/tv-nook/tv-nook-respawn
put 0755 packaging/tv-nook-install /usr/lib/tv-nook/tv-nook-install
put 0755 packaging/tv-nook-setup-hardware /usr/sbin/tv-nook-setup-hardware
put 0755 container/tv-nook-setup-container /usr/sbin/tv-nook-setup-container
put 0644 packaging/tv-nook.service /usr/lib/systemd/system/tv-nook.service

put 0644 config/tv-nook.conf /etc/tv-nook/tv-nook.conf
put 0644 config/sway.conf /etc/tv-nook/sway.conf

put 0644 data/policy/policy-base.json /usr/share/tv-nook/policy-base.json
put 0644 data/wallpaper/wallpaper.png /usr/share/tv-nook/wallpaper.png
put 0644 data/sudoers/tv-nook /usr/share/tv-nook/sudoers
put 0644 data/polkit/50-tv-nook.rules /usr/share/tv-nook/polkit.rules
for file in "${repo}"/container/proxmox/*.example; do
    name="$(basename "${file}")"
    put 0644 "container/proxmox/${name}" "/usr/share/tv-nook/container/proxmox/${name}"
done

put 0644 LICENSE /usr/share/doc/tv-nook/copyright

mkdir -p "${stage}/DEBIAN"
sed "s/@VERSION@/${version}/" "${repo}/packaging/control" >"${stage}/DEBIAN/control"
chmod 0644 "${stage}/DEBIAN/control"
install -m 0644 -- "${repo}/packaging/conffiles" "${stage}/DEBIAN/conffiles"
for script in postinst prerm postrm; do
    install -m 0755 -- "${repo}/packaging/${script}" "${stage}/DEBIAN/${script}"
done

if [ -n "${SOURCE_DATE_EPOCH:-}" ]; then
    find "${stage}" -exec touch -h -d "@${SOURCE_DATE_EPOCH}" {} +
fi

mkdir -p "${output}"
deb="${output}/tv-nook_${version}_all.deb"
dpkg-deb --root-owner-group -Zxz --build "${stage}" "${deb}" >/dev/null
echo "${deb}"
