#!/bin/bash
# test-package.sh: builds the real .deb, then installs, upgrades, removes and purges it with the
# real dpkg into a scratch folder (no root needed, dpkg 1.21.2 or newer), including running the
# install script twice. Commands that would change the machine are stand-ins that only log, and
# curl, wget and apt must never be called. Exit 0: all checks passed; 77: this machine can't run it.
#
# It checks the package (Brave dependency, conffiles, root-owned Python), a refused install without
# Brave, the install script run twice changing nothing, an upgrade keeping edited conffiles,
# container versus bare metal, bad config refused, and removal and purge keeping the user and Tiles.
# launcher/tests/test_package_install.py runs it and skips without bash and dpkg.

# shellcheck disable=SC2016,SC2317,SC2329
# (the stand-ins are single-quoted text on purpose; the check functions are called through `check`)

set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if ! command -v dpkg-deb >/dev/null || ! command -v dpkg >/dev/null; then  # nothing to test with
    echo "skip: dpkg is not installed"
    exit 77
fi
if ! dpkg --force-help 2>&1 | grep -q 'script-chrootless'; then
    echo "skip: this dpkg has no --force-script-chrootless"
    exit 77
fi

work="$(mktemp -d)"
trap 'rm -rf -- "${work}"' EXIT

passed=0  # counts for the summary at the end
failed=0

pass() {
    passed=$((passed + 1))
    echo "ok   - ${1}"
}

fail() {
    failed=$((failed + 1))
    echo "FAIL - ${1}"
}

# check DESCRIPTION COMMAND...: passes when the command succeeds.
check() {
    local description="${1}"
    shift
    if "$@"; then
        pass "${description}"
    else
        fail "${description}"
    fi
}

# check_not DESCRIPTION COMMAND...: passes when the command fails.
check_not() {
    local description="${1}"
    shift
    if "$@"; then
        fail "${description}"
    else
        pass "${description}"
    fi
}

# --- The package ------------------------------------------------------------------------

if ! deb="$(SOURCE_DATE_EPOCH=1700000000 "${repo}/packaging/build-deb.sh" --output "${work}/out")"; then
    echo "FAIL - the package does not build"
    exit 1
fi

# --- Stand-in commands ---------------------------------------------------------------------

bin="${work}/bin"
state="${work}/state"
root="${work}/root"
mkdir -p "${bin}"

write_stub() {
    printf '#!/bin/bash\n%s\n' "${2}" >"${bin}/${1}"
    chmod +x "${bin}/${1}"
}

# Every stand-in logs its name and arguments.
log='echo "$(basename "$0") $*" >>"${STUB_STATE}/log"'

write_stub getent 'case "${1}" in
    passwd) grep "^${2}:" "${STUB_STATE}/passwd" || exit 2 ;;
    group) grep -qx "${2}" "${STUB_STATE}/groups" && echo "${2}:x:100:" || exit 2 ;;
esac'
write_stub useradd "${log}"'
name="${*: -1}"
count="$(wc -l <"${STUB_STATE}/passwd")"
echo "${name}:x:$((1000 + count)):$((1000 + count))::/home/${name}:/bin/bash" >>"${STUB_STATE}/passwd"'
write_stub chown "${log}"
write_stub loginctl "${log}"'
if [ -n "${STUB_NO_LOGIND:-}" ]; then exit 1; fi
mkdir -p "${DPKG_ROOT}/var/lib/systemd/linger"
: >"${DPKG_ROOT}/var/lib/systemd/linger/${2}"'
write_stub systemctl "${log}"'
unit="${*: -1}"
case "${1}" in
    is-enabled) [ -e "${STUB_STATE}/enabled/${unit}" ] ;;
    enable) mkdir -p "${STUB_STATE}/enabled"; : >"${STUB_STATE}/enabled/${unit}" ;;
    disable) rm -f "${STUB_STATE}/enabled/${unit}" ;;
esac'
write_stub systemd-detect-virt "${log}"'
if [ "$(cat "${STUB_STATE}/virt")" = none ]; then echo none; exit 1; fi
cat "${STUB_STATE}/virt"'
write_stub visudo "${log}"'
[ ! -e "${STUB_STATE}/visudo-fails" ]'
for never in curl wget apt apt-get pip pip3; do
    write_stub "${never}" "${log}"'; exit 1'
done

# The Policy helper stand-in (see the header).
policy_helper="${work}/policy-helper"
cat >"${policy_helper}" <<EOF
#!/bin/bash
echo "policy-helper" >>"\${STUB_STATE}/log"
if [ -e "\${STUB_STATE}/helper-fails" ]; then exit 1; fi
if python3 -c 'import tldextract' 2>/dev/null; then
    PYTHONPATH="${repo}/launcher" python3 -I -c '
import os, sys
from pathlib import Path
sys.path.insert(0, "${repo}/launcher")
from tvnook.helper import Paths, main
r = Path(os.environ["DPKG_ROOT"])
sys.exit(main([], paths=Paths(
    r / "var/lib/tv-nook/tiles.json",
    r / "usr/share/tv-nook/policy-base.json",
    r / "etc/brave/policies/managed/tv-nook.json")))
'
else
    mkdir -p "\${DPKG_ROOT}/etc/brave/policies/managed"
    echo '{"stand-in": true}' >"\${DPKG_ROOT}/etc/brave/policies/managed/tv-nook.json"
fi
EOF
chmod +x "${policy_helper}"

export PATH="${bin}:${PATH}"
export STUB_STATE="${state}"
export DPKG_ROOT="${root}"
export TV_NOOK_POLICY_HELPER="${policy_helper}"

# --- Helpers --------------------------------------------------------------------------------

# fresh [virt]: an empty scratch machine. virt is "none" (bare metal, the default) or "lxc".
fresh() {
    rm -rf -- "${root}" "${state}"
    mkdir -p "${state}" "${root}/var/lib/dpkg/info" "${root}/var/lib/dpkg/updates" \
        "${root}/run/systemd/system"
    : >"${root}/var/lib/dpkg/status"
    : >"${root}/var/lib/dpkg/available"
    : >"${state}/passwd"
    : >"${state}/log"
    printf '%s\n' audio video render input _seatd >"${state}/groups"
    echo "${1:-none}" >"${state}/virt"
}

# Marks the packages the deb depends on as installed, except those named in the arguments.
install_dependencies_except() {
    local deps entry name
    deps="$(dpkg-deb -f "${deb}" Depends)"
    while IFS= read -r entry; do
        name="$(echo "${entry}" | sed 's/(.*//; s/|.*//; s/[[:space:]]//g')"
        [ -n "${name}" ] || continue
        case " ${*} " in *" ${name} "*) continue ;; esac
        printf 'Package: %s\nStatus: install ok installed\nArchitecture: all\nVersion: 99\nMaintainer: test\nDescription: stand-in\n\n' \
            "${name}" >>"${root}/var/lib/dpkg/status"
    done < <(echo "${deps}" | tr ',' '\n')
}

dpkg_root() {
    dpkg --root="${root}" --force-not-root --force-script-chrootless --no-triggers \
        --force-confold "$@" 2>&1
}

installed() {
    dpkg_root --install "${deb}"
}

run_install_script() {
    "${root}/usr/lib/tv-nook/tv-nook-install" 2>&1
}

set_conf() {
    sed -i "s|^${1}=.*|${1}=\"${2}\"|" "${root}/etc/tv-nook/tv-nook.conf"
}

# A listing of every file under the scratch root (except dpkg's own records): path, type, mode,
# link target and content hash. Equal listings mean "nothing changed".
snapshot() {
    (
        cd "${root}" || exit 1
        {
            find . -path ./var/lib/dpkg -prune -o -printf '%p %y %m %l\n'
            find . -path ./var/lib/dpkg -prune -o -type f -exec sha256sum {} +
        } | sort
    )
}

logged() {
    grep -q -- "${1}" "${state}/log"
}

log_count() {
    grep -c -- "${1}" "${state}/log" || true
}

in_file() {
    grep -qF -- "${2}" "${1}"
}

# --- Brave is a hard dependency -------------------------------------------------------------

echo "# the package"
check "declares Brave as a hard dependency" \
    bash -c "dpkg-deb -f '${deb}' Depends | grep -q 'brave-browser'"
check "is architecture independent" \
    bash -c "[ \"\$(dpkg-deb -f '${deb}' Architecture)\" = all ]"
check "lists the config file and the Sway config as conffiles" \
    bash -c "[ \"\$(dpkg-deb -I '${deb}' conffiles | sort | tr '\n' ' ')\" = '/etc/tv-nook/sway.conf /etc/tv-nook/tv-nook.conf ' ]"
check "puts the Python package in a root-owned folder" \
    bash -c "dpkg-deb -c '${deb}' | grep 'root/root.*usr/lib/python3/dist-packages/tvnook/helper.py' >/dev/null"
check_not "does not ship the test double" \
    bash -c "dpkg-deb -c '${deb}' | grep fake_runner >/dev/null"
check "the two root helpers and the respawn loop are executable" \
    bash -c "dpkg-deb -c '${deb}' | grep -E '^-rwxr-xr-x root/root .*usr/lib/tv-nook/tv-nook-(policy-helper|update|respawn)' | wc -l | grep -qx 3"

echo "# install refuses without Brave"
fresh
install_dependencies_except brave-browser
output="$(installed)"
check "dpkg refuses and names brave-browser" bash -c "grep -q 'brave-browser' <<<'${output//\'/}'"
# apt refuses before unpacking anything; `dpkg -i` unpacks but leaves the package unconfigured.
check_not "the package is not configured" bash -c "dpkg --root='${root}' --force-not-root --status tv-nook | grep 'Status: install ok installed' >/dev/null"
check_not "no install script ran: no user is created" logged useradd
check_not "no Policy was built" logged policy-helper

# --- First install on bare metal ------------------------------------------------------------

echo "# first install, bare metal, no tv user yet"
fresh none
install_dependencies_except
mkdir -p "${root}/var/lib/tv-nook"
printf '{"tiles": [{"id": "mine", "name": "Mine", "url": "https://example.org", "allow": []}]}\n' \
    >"${root}/var/lib/tv-nook/tiles.json"
touch -d '2020-01-01 00:00:00' "${root}/var/lib/tv-nook/tiles.json"
tiles_before="$(sha256sum "${root}/var/lib/tv-nook/tiles.json")"
tiles_time="$(stat -c %Y "${root}/var/lib/tv-nook/tiles.json")"

installed >/dev/null
check "dpkg installs it" bash -c "dpkg --root='${root}' --force-not-root --status tv-nook | grep -q 'Status: install ok installed'"
check "creates the tv user once" bash -c "[ \"\$(grep -c '^useradd' '${state}/log')\" = 1 ] && grep -q '^tv:' '${state}/passwd'"
check "puts the new user in the device groups that exist" logged "useradd --create-home --shell /bin/bash --comment TV Nook --groups audio,video,render,input,_seatd tv"
check "enables lingering for tv" test -e "${root}/var/lib/systemd/linger/tv"
check "installs the service and enables it" bash -c "test -f '${root}/usr/lib/systemd/system/tv-nook.service' && grep -q 'systemctl enable tv-nook.service' '${state}/log'"
check "does not start the service" bash -c "! grep -q 'systemctl start' '${state}/log'"
check "installs the sudoers rules for tv: the two helpers, no arguments, mode 0440" \
    bash -c "grep -v '^#' '${root}/etc/sudoers.d/tv-nook' | paste -sd '|' | grep -qxF 'tv ALL=(root) NOPASSWD: /usr/lib/tv-nook/tv-nook-policy-helper \"\"|tv ALL=(root) NOPASSWD: /usr/lib/tv-nook/tv-nook-update \"\"' && [ \"\$(stat -c %a '${root}/etc/sudoers.d/tv-nook')\" = 440 ]"
check "checks the sudoers rule with visudo before installing it" logged "visudo -c -f"
check "installs the polkit rule" in_file "${root}/etc/polkit-1/rules.d/50-tv-nook.rules" 'subject.user == "tv"'
check "makes the data folder writable by tv, with an icons folder" \
    bash -c "grep -q 'chown tv: -- ${root}/var/lib/tv-nook\$' '${state}/log' && test -d '${root}/var/lib/tv-nook/icons'"
check "builds the Policy" bash -c "grep -q policy-helper '${state}/log' && test -s '${root}/etc/brave/policies/managed/tv-nook.json'"
service_dropin="${root}/etc/systemd/system/tv-nook.service.d/10-tv-nook.conf"
check "bare metal: logind, a login session and the TTY" bash -c "grep -q 'LIBSEAT_BACKEND=logind' '${service_dropin}' && grep -q 'PAMName=login' '${service_dropin}' && grep -q 'TTYPath=/dev/tty1' '${service_dropin}'"
check "bare metal: no seatd drop-in" test ! -e "${root}/etc/systemd/system/seatd.service.d/tv-nook.conf"
check "the service waits for the user's runtime directory" bash -c "grep -q 'Requires=user-runtime-dir@1000.service' '${service_dropin}' && grep -q 'After=user-runtime-dir@1000.service' '${service_dropin}'"
check "runs Sway as tv" in_file "${service_dropin}" "User=tv"
check "the shipped files are in place" bash -c "cd '${root}' && test -x usr/lib/tv-nook/tv-nook-policy-helper && test -x usr/lib/tv-nook/tv-nook-update && test -x usr/lib/tv-nook/tv-nook-respawn && test -f usr/share/tv-nook/policy-base.json && test -f usr/share/tv-nook/wallpaper.png && test -f etc/tv-nook/sway.conf && test -f etc/tv-nook/tv-nook.conf && test -f usr/lib/python3/dist-packages/tvnook/launcher.py"
check "ships the hardware setup command, the container setup command and the Proxmox examples" bash -c "cd '${root}' && test -x usr/sbin/tv-nook-setup-hardware && test -x usr/sbin/tv-nook-setup-container && test -f usr/share/tv-nook/container/proxmox/lxc.conf.example && test -f usr/share/tv-nook/container/proxmox/99-tv-nook-remote.rules.example"
check "installing never runs the hardware setup (no mount, no amixer, no alsactl, no fstab)" bash -c "! grep -qE '^(mount|umount|amixer|alsactl) ' '${state}/log' && test ! -e '${root}/etc/fstab' && test ! -e '${root}/var/lib/tv-nook/hardware-setup'"
check "never calls the network" bash -c "! grep -qE '^(curl|wget|apt|apt-get|pip|pip3) ' '${state}/log'"
check "leaves the Tiles file alone" bash -c "[ \"\$(sha256sum '${root}/var/lib/tv-nook/tiles.json')\" = '${tiles_before}' ] && [ \"\$(stat -c %Y '${root}/var/lib/tv-nook/tiles.json')\" = '${tiles_time}' ]"

echo "# the install script run a second time"
snapshot_one="$(snapshot)"
log_lines="$(wc -l <"${state}/log")"
run_install_script >/dev/null
status=$?
check "succeeds" test "${status}" -eq 0
check "changes nothing on disk" test "${snapshot_one}" = "$(snapshot)"
second_run_log="$(tail -n +"$((log_lines + 1))" "${state}/log")"
check_not "creates no user, enables nothing, reloads nothing" \
    bash -c "grep -qE '^(useradd|loginctl enable-linger|systemctl (enable|daemon-reload|try-restart))' <<<'${second_run_log}'"
check "still builds the Policy (it is safe to rebuild)" bash -c "grep -q policy-helper <<<'${second_run_log}'"
check "leaves the Tiles file alone, byte for byte and in time" bash -c "[ \"\$(sha256sum '${root}/var/lib/tv-nook/tiles.json')\" = '${tiles_before}' ] && [ \"\$(stat -c %Y '${root}/var/lib/tv-nook/tiles.json')\" = '${tiles_time}' ]"

# --- Upgrade ------------------------------------------------------------------------------------

echo "# upgrade over an edited install"
set_conf TV_BRAVE_EXTRA_FLAGS "--enable-features=VaapiVideoDecoder"
echo "# my wallpaper" >>"${root}/etc/tv-nook/sway.conf"
echo '{"changed": true}' >"${root}/usr/share/tv-nook/policy-base.json"
conf_before="$(sha256sum "${root}/etc/tv-nook/tv-nook.conf" "${root}/etc/tv-nook/sway.conf")"
installed >/dev/null
check "keeps the owner's edits to the config file and the Sway config" \
    bash -c "[ \"\$(sha256sum '${root}/etc/tv-nook/tv-nook.conf' '${root}/etc/tv-nook/sway.conf')\" = '${conf_before}' ]"
check "replaces the static Policy with the shipped one" \
    bash -c "cmp -s '${root}/usr/share/tv-nook/policy-base.json' '${repo}/data/policy/policy-base.json'"
check "leaves the Tiles file alone" bash -c "[ \"\$(sha256sum '${root}/var/lib/tv-nook/tiles.json')\" = '${tiles_before}' ]"
check "does not create the user again" bash -c "[ \"\$(grep -c '^useradd' '${state}/log')\" = 1 ]"

# --- An existing user -----------------------------------------------------------------------

echo "# an existing tv user is never changed"
fresh none
install_dependencies_except
echo "tv:x:1234:1234::/srv/tv:/bin/zsh" >"${state}/passwd"
installed >/dev/null
check "no useradd, no change to the user" bash -c "! grep -qE '^(useradd|usermod)' '${state}/log' && [ \"\$(cat '${state}/passwd')\" = 'tv:x:1234:1234::/srv/tv:/bin/zsh' ]"
check "uses the existing user's numeric id" in_file "${root}/etc/systemd/system/tv-nook.service.d/10-tv-nook.conf" "user-runtime-dir@1234.service"

# --- Container --------------------------------------------------------------------------------

echo "# container"
fresh lxc
install_dependencies_except
installed >/dev/null
service_dropin="${root}/etc/systemd/system/tv-nook.service.d/10-tv-nook.conf"
seatd_dropin="${root}/etc/systemd/system/seatd.service.d/tv-nook.conf"
check "detects it with systemd-detect-virt --container" logged "systemd-detect-virt --container"
check "uses seatd, not logind or a login session" bash -c "grep -q 'LIBSEAT_BACKEND=seatd' '${service_dropin}' && ! grep -q 'PAMName' '${service_dropin}' && grep -q 'Wants=seatd.service' '${service_dropin}'"
check "adds the seatd drop-in without a virtual terminal" in_file "${seatd_dropin}" "Environment=SEATD_VTBOUND=0"
check "enables seatd" logged "systemctl enable seatd.service"

echo "# container with the TTY switched off in the config file"
set_conf TV_TTY ""
run_install_script >/dev/null
check "no TTY lines at all" bash -c "! grep -qE 'TTY|getty|Utmp|StandardInput' '${service_dropin}'"
check "the service still starts after seatd and the runtime directory" bash -c "grep -q 'user-runtime-dir@' '${service_dropin}' && grep -q 'seatd' '${service_dropin}'"

echo "# the machine turns out to be bare metal later"
echo none >"${state}/virt"
run_install_script >/dev/null
check "the seatd drop-in is removed and logind is used" bash -c "test ! -e '${seatd_dropin}' && grep -q 'LIBSEAT_BACKEND=logind' '${service_dropin}'"

echo "# a command that is not clear counts as a container"
echo "" >"${state}/virt"
write_stub systemd-detect-virt 'exit 127'
run_install_script >/dev/null
check "seatd is chosen" in_file "${service_dropin}" "LIBSEAT_BACKEND=seatd"
write_stub systemd-detect-virt "${log}"'
if [ "$(cat "${STUB_STATE}/virt")" = none ]; then echo none; exit 1; fi
cat "${STUB_STATE}/virt"'

# --- Another user ---------------------------------------------------------------------------------

echo "# a different user in the config file"
fresh none
install_dependencies_except
installed >/dev/null
set_conf TV_USER "kiosk"
run_install_script >/dev/null
check "creates that user" bash -c "grep -q '^kiosk:' '${state}/passwd'"
check "the sudoers rules name that user" bash -c "grep -q '^kiosk ALL=(root) NOPASSWD: /usr/lib/tv-nook/tv-nook-policy-helper \"\"\$' '${root}/etc/sudoers.d/tv-nook' && grep -q '^kiosk ALL=(root) NOPASSWD: /usr/lib/tv-nook/tv-nook-update \"\"\$' '${root}/etc/sudoers.d/tv-nook' && ! grep -q '^tv ' '${root}/etc/sudoers.d/tv-nook'"
check "the polkit rule names that user" bash -c "grep -q 'subject.user == \"kiosk\"' '${root}/etc/polkit-1/rules.d/50-tv-nook.rules' && ! grep -q 'subject.user == \"tv\"' '${root}/etc/polkit-1/rules.d/50-tv-nook.rules'"

echo "# a bad value in the config file"
set_conf TV_USER 'bad user; rm -rf /'
before="$(snapshot)"
output="$(run_install_script)"
status=$?
check "is refused with a message" bash -c "[ ${status} -ne 0 ] && grep -q 'TV_USER' <<<'${output//\'/}'"
check "and nothing else is changed" test "${before}" = "$(snapshot)"
set_conf TV_USER "kiosk"

echo "# an invalid sudoers rule is never installed"
fresh none
install_dependencies_except
touch "${state}/visudo-fails"
installed >/dev/null
check_not "no sudoers file is left behind" test -e "${root}/etc/sudoers.d/tv-nook"

echo "# the Policy helper fails"
fresh none
install_dependencies_except
touch "${state}/helper-fails"
installed >/dev/null
check "the package is left unconfigured so the problem is seen" bash -c "dpkg --root='${root}' --force-not-root --status tv-nook | grep -q 'Status: install ok half-configured'"
check "the service, rules and folders were still set up" bash -c "test -f '${root}/etc/sudoers.d/tv-nook' && grep -q 'systemctl enable tv-nook.service' '${state}/log'"
rm "${state}/helper-fails"
run_install_script >/dev/null
check "running the script again afterwards succeeds" bash -c "test -s '${root}/etc/brave/policies/managed/tv-nook.json'"

# --- No logind to talk to ----------------------------------------------------------------------

echo "# lingering when logind cannot be reached"
fresh none
install_dependencies_except
STUB_NO_LOGIND=1 installed >/dev/null
check "the linger file is written directly" test -e "${root}/var/lib/systemd/linger/tv"

# --- Removal and purge ------------------------------------------------------------------------

echo "# removal"
fresh none
install_dependencies_except
installed >/dev/null
mkdir -p "${root}/home/tv/.config/tv-nook/browser/netflix"
echo cookie >"${root}/home/tv/.config/tv-nook/browser/netflix/Cookies"
printf '{"tiles": []}\n' >"${root}/var/lib/tv-nook/tiles.json"
echo "# my tweak" >>"${root}/etc/tv-nook/tv-nook.conf"
output="$(dpkg_root --remove tv-nook)"
check "stops the service" logged "systemctl stop tv-nook.service"
check "deletes the generated Policy and says so" bash -c "test ! -e '${root}/etc/brave/policies/managed/tv-nook.json' && grep -q 'deleted the generated browser Policy /etc/brave/policies/managed/tv-nook.json' <<<'${output//\'/}'"
check "removes the sudoers rule, the polkit rule and the drop-ins" bash -c "cd '${root}' && test ! -e etc/sudoers.d/tv-nook && test ! -e etc/polkit-1/rules.d/50-tv-nook.rules && test ! -e etc/systemd/system/tv-nook.service.d/10-tv-nook.conf"
check "removes the program files" bash -c "test ! -e '${root}/usr/lib/tv-nook' && test ! -e '${root}/usr/lib/systemd/system/tv-nook.service'"
check "keeps the user, its home and Profiles" bash -c "grep -q '^tv:' '${state}/passwd' && ! grep -qE '^(userdel|deluser)' '${state}/log' && test -f '${root}/home/tv/.config/tv-nook/browser/netflix/Cookies'"
check "keeps the Tiles file and the data folder" test -f "${root}/var/lib/tv-nook/tiles.json"
check "keeps the config file (removal is not purge)" in_file "${root}/etc/tv-nook/tv-nook.conf" "my tweak"

echo "# purge"
dpkg_root --purge tv-nook >/dev/null
check "removes the config file with its edits and the Sway config" bash -c "test ! -e '${root}/etc/tv-nook/tv-nook.conf' && test ! -e '${root}/etc/tv-nook/sway.conf'"
check "still keeps the user, Profiles and Tiles" bash -c "grep -q '^tv:' '${state}/passwd' && test -f '${root}/home/tv/.config/tv-nook/browser/netflix/Cookies' && test -f '${root}/var/lib/tv-nook/tiles.json'"

echo
echo "${passed} passed, ${failed} failed"
[ "${failed}" -eq 0 ]
