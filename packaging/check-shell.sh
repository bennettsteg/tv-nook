#!/bin/bash
# check-shell.sh: run ShellCheck on every shell script in the repository.
#
#   packaging/check-shell.sh            check them all (needs shellcheck; exit 127 if missing)
#   packaging/check-shell.sh --list     only print the files it would check, one per line
#
# A shell script is any file git knows (tracked, or new and not ignored) whose first line is a
# bash or sh shebang. That finds scripts without a .sh name (the package's postinst, the install
# script, the respawn loop) and also picks up a new script without anyone adding it to a list.
# CI runs this same command, so it checks exactly what you can check by hand. The ShellCheck
# settings are in .shellcheckrc at the repository root.

set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repo}"

list_only=0
case "${1:-}" in
    "") ;;
    --list) list_only=1 ;;
    *)
        echo "usage: check-shell.sh [--list]" >&2
        exit 2
        ;;
esac

files=()
while IFS= read -r file; do
    [ -f "${file}" ] || continue
    # Only a shebang at the very start: markdown that shows one in a code block is not a script.
    [ "$(head -c 2 -- "${file}")" = "#!" ] || continue
    first=""
    IFS= read -r first <"${file}" || true
    case "${first}" in
        "#!/bin/bash"* | "#!/usr/bin/bash"* | "#!/bin/sh"* | "#!/usr/bin/env bash"* | "#!/usr/bin/env sh"*)
            files+=("${file}")
            ;;
        *) ;;
    esac
done < <(git ls-files --cached --others --exclude-standard)

if [ "${list_only}" -eq 1 ]; then
    printf '%s\n' "${files[@]}"
    exit 0
fi

if ! command -v shellcheck >/dev/null; then
    echo "check-shell.sh: shellcheck is not installed (apt install shellcheck)" >&2
    exit 127
fi
echo "check-shell.sh: checking ${#files[@]} shell scripts"
shellcheck "${files[@]}"
echo "check-shell.sh: clean"
