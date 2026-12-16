#!/bin/bash
# sway-test.sh: try config/sway.conf and the Launcher on this PC, in a Docker container.
#
#   dev/sway-test.sh                       test the checkout as it is now
#   dev/sway-test.sh --conf FILE           test a different Sway config instead of config/sway.conf
#   dev/sway-test.sh --before              test the config as last committed (to see a bug come back)
#
# It builds dev/Dockerfile (slow once: it downloads Sway and Brave; cached afterwards), then runs
# dev/check.sh inside: headless Sway with the real config, the real Launcher, and Brave opened as an
# App. Results print here; screenshots (1-launcher.png, 2-app.png, ...), the window trees and the
# logs land in dev/out/. Needs Docker running (Docker Desktop on Windows). Run it from Git Bash,
# WSL or Linux. The repo is mounted read-only, so nothing here changes your files.

set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
conf=""

while [ "$#" -gt 0 ]; do
    case "${1}" in
        --conf)
            conf="${2:?--conf needs a file}"
            shift 2
            ;;
        --before)
            conf="$(mktemp -t tv-nook-sway-before.XXXXXX)"
            git -C "${repo}" show HEAD:config/sway.conf >"${conf}"
            trap 'rm -f -- "${conf}"' EXIT
            echo "sway-test: using config/sway.conf from the last commit"
            shift
            ;;
        -h | --help)
            sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
            exit 0
            ;;
        *)
            echo "usage: dev/sway-test.sh [--conf FILE | --before]" >&2
            exit 2
            ;;
    esac
done

command -v docker >/dev/null || {
    echo "sway-test: docker not found" >&2
    exit 1
}
docker info >/dev/null 2>&1 || {
    echo "sway-test: Docker is not running (start Docker Desktop and try again)" >&2
    exit 1
}

# Git Bash on Windows: Docker wants C:/... style paths and must not have its arguments rewritten.
export MSYS_NO_PATHCONV=1
native() { if command -v cygpath >/dev/null; then cygpath -m "${1}"; else echo "${1}"; fi; }

mkdir -p "${repo}/dev/out"
docker build --quiet --tag tv-nook-sway-test "$(native "${repo}/dev")" >/dev/null

args=(
    --rm
    --volume "$(native "${repo}"):/src:ro"
    --volume "$(native "${repo}/dev/out"):/out"
    # Brave's own sandbox stays on; Docker's default filter blocks the user namespaces it needs.
    --security-opt seccomp=unconfined
    --shm-size 1g
)
if [ -n "${conf}" ]; then
    args+=(--volume "$(native "${conf}"):/conf/sway.conf:ro")
fi

docker run "${args[@]}" tv-nook-sway-test
