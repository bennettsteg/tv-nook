# .github/workflows

GitHub reads this folder, so the CI configuration has to live here. (This file is not in `.github/` itself on purpose: GitHub shows a `README.md` there as the project's front page, ahead of the root one.)

| File | What it is |
| --- | --- |
| `ci.yml` | The CI workflow, below. |

## What CI does

| Job | Runs | Steps |
| --- | --- | --- |
| `checks` | on every push to any branch, on every pull request, and on version tags | `pip install -e ".[dev]"`, `ruff check .`, `ruff format --check .`, `packaging/check-shell.sh` (ShellCheck on every shell script), `pytest` |
| `release` | only for a tag starting with `v`, and only after `checks` passed | checks that the tag is `v` plus the version in `pyproject.toml`, builds the `.deb` with `packaging/build-deb.sh`, keeps it as the `tv-nook-deb` workflow artifact and also copies it to the fixed name `tv-nook.deb` next to `install.sh`, and attaches those to the GitHub release (creating the release if the tag has none) |

* **Same commands as by hand.** Everything `checks` runs is in the root README's "Development"
  section, so a green run on your machine means a green run in CI. `pytest` includes
  `packaging/test-package.sh`, which needs `dpkg`; the runner is Ubuntu, so it runs there.
* **Two checks no ticket asked for, kept on purpose.** `ruff format --check .` so formatting is never
  a review comment, and the tag-versus-`pyproject.toml` check so a `.deb` can never be published
  under a version that is not the one inside it. Both cost nothing to run.
* **ShellCheck finds the scripts itself.** `packaging/check-shell.sh` takes every file git knows
  whose first line is a bash or sh shebang, so a new script (with or without a `.sh` name) is
  checked without anyone editing a list. `packaging/check-shell.sh --list` shows what it covers.
* **Releasing.** Raise `version` in `pyproject.toml`, commit, then `git tag v<version>` and push the
  tag. A tag that does not match `pyproject.toml` fails the `release` job before anything is built.
  The file time inside the package is the commit time, so building the same commit again gives the
  same package contents.
* **Permissions.** The workflow can only read the repository, except the `release` job, which gets
  `contents: write` to attach the `.deb` to the release. Nothing else uses a secret; the release
  uses the workflow's own token.
* **CI never adds Brave's apt repository** and installs nothing from the package. It only builds it.
  That repository is added by `install.sh` alone, after asking (a test checks this).
