#!/bin/bash
# check-shell.sh: runs ShellCheck on every shell script in the repository (`--list` only prints them).
# A script is any git-known file (tracked, or new and not ignored) whose first line is a bash or sh
# shebang, so scripts without a .sh name are found and new ones need no list. CI runs the same command.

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
