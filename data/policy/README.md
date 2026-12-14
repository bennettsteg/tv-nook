# data/policy

| File | What it is |
| --- | --- |
| `policy-base.json` | The static base Policy (ADR-0003). Everything in it is fixed; the root helper adds the Allowlist and the Shields entries from the user's Tiles and writes the result to `/etc/brave/policies/managed/tv-nook.json`. Replaced on every package upgrade; never edited by the helper. |

JSON cannot hold comments, so here is what each group of settings is for:

| Settings | Why |
| --- | --- |
| `URLBlocklist: ["*"]` | Block every URL by default. Only the generated Allowlist gets through. |
| `URLAllowlist: [brave://settings, brave://components]` | The browser's own pages, needed for Widevine setup. The helper appends the Tiles' domains after these. Whether the blanket block really lets these through is an open question (see `launcher/tvnook/policy.py`). |
| `DefaultPopupsSetting: 2` | 2 means block: no popups. |
| `DefaultNotificationsSetting: 2`, `DefaultGeolocationSetting: 2` | Deny notification and location prompts. |
| `BackgroundModeEnabled: false` | Brave quits when its last window closes (ADR-0002). |
| `BraveRewardsDisabled`, `BraveWalletDisabled`, `BraveVPNDisabled`, `BraveAIChatEnabled: false`, `BraveNewsDisabled`, `TorDisabled`, `BraveWebDiscoveryEnabled: false` | Turn off Brave's extras. |
| `BraveP3AEnabled: false`, `BraveStatsPingEnabled: false`, `MetricsReportingEnabled: false` | Turn off telemetry. |
| `SyncDisabled`, `BrowserSignin: 0` | No sync and no browser sign-in. |

There is deliberately no setting that touches the sandbox: it stays on.
