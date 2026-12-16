# Manual checklist: phase 2 (config, runner, launch and close an App)

Steps 1 to 4 run anywhere, including plain Windows. Steps 5 to 8 need the real machine (the
LXC or bare metal) with Brave installed and Sway running as the `tv` user.

1. `pytest` and `ruff check .` finish with no failures (`pip install -e ".[dev]"` first).
2. Linux or WSL: `sh -c '. config/tv-nook.conf && echo "$TV_USER $TV_TTY"'` prints `tv tty1`.
3. In a Python prompt, check the launch command (no Brave needed):

   ```python
   from tvnook.browser import Browser, default_data_dir
   from tvnook.config import load_config

   c = load_config("config/tv-nook.conf")
   print(Browser(c, default_data_dir(c)).launch_command("netflix", "https://www.netflix.com/"))
   ```

   It prints a list starting `brave-browser --ozone-platform=wayland --user-data-dir=...`, with
   `--profile-directory=netflix`, `--kiosk` and `--app=https://www.netflix.com/`, and no sandbox flag.
4. Put `TV_BRAVE_EXTRA_FLAGS="--no-sandbox"` in a copy of the config: loading works, but building
   a launch command raises an error that says the sandbox must stay on.
5. On the machine, as `tv`, inside the Sway session, run the same snippet with `.launch(...)`
   instead of `.launch_command(...)`: the App opens fullscreen. Sign in to something.
   Move the pointer to the very top edge of the screen: no round X ("exit fullscreen") appears.
   Press F11 and then Esc: the App stays fullscreen and nothing splits the screen. Alt+Left still
   goes Back. (`dev/sway-test.sh` covers fullscreen and Home, not the pointer or F11.)
6. Run `Browser(c, default_data_dir(c)).close()`: it returns `"graceful"` and `ps -eo pid=,args= |
   grep user-data-dir` shows no Brave left. Launch the same Tile again: you are still signed in.
7. Launch an App, then start a second one with `.launch(...)` for a different Tile without
   closing: the first browser is closed and only the second App is open (the stale check works).
8. Answer the two open questions in `launcher/tvnook/browser.py` (`grep -n TODO launcher/tvnook/browser.py`
   shows exactly two hits): in step 6, did the close return `"graceful"` or `"forced"`? And which
   extra flags give hardware video decoding (try a 1080p video with `chrome://gpu` open)?
