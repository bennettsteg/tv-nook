# One shared browser data directory, one Profile per Tile

All Apps use the same Brave `--user-data-dir` and differ only by `--profile-directory=<tile id>`. We chose this because Widevine (needed for Netflix and similar) is stored at the data-directory level, so it is set up once instead of per Tile; separate Profiles still keep each Tile's logins apart.

## Consequences

- Chromium runs one browser process per data directory, so there is no per-Profile process to kill. The Home key's force-kill targets the whole Brave process for that directory, which is safe because only one App runs at a time.
- A lingering browser process would swallow the next launch, so the Policy sets `BackgroundModeEnabled: false` and the launcher checks for a stale process before starting an App.
