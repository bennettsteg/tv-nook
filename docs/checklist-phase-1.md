# Manual checklist: phase 1 (Tiles, Domains and Presets)

Runs on any machine with Python 3.10+, including plain Windows. No Sway, GTK or Brave needed.

1. From a fresh checkout: `pip install -e ".[dev]"`, then `pytest` and `ruff check .` both finish
   with no failures.
2. Linux or WSL only: `shellcheck $(git ls-files '*.sh')` reports nothing (there is no script yet,
   so this only proves the configuration in `.shellcheckrc` is accepted).
3. Try it by hand in a Python prompt, using a throwaway folder:

   ```python
   from tvnook.tiles import TilesStore

   s = TilesStore("demo/tiles.json")
   s.first_run()
   print([t["id"] for t in s.load()])  # youtube, netflix, twitch, prime-video
   s.add("BBC", "https://www.bbc.co.uk")
   s.add("Foo", "https://foo.github.io")
   s.add("Server", "http://192.168.1.20:8096")
   print(s.allowlist())  # includes bbc.co.uk, foo.github.io, 192.168.1.20:8096
   s.add("Netflix", "https://www.netflix.com")  # id is netflix-2
   s.add("Bad", "http://[::1]/")  # raises TilesError, message mentions IPv6
   ```
4. Open `demo/tiles.json`: the Tiles are there. Run `s.first_run()` again and confirm the file
   does not change. Delete the `demo` folder afterwards.
5. Check the open question is in one place only: `grep -n TODO launcher/tvnook/presets.py` shows exactly
   one hit. (The Browser's two open questions live in `launcher/tvnook/browser.py`; see the phase 2
   checklist.)
6. On the real LXC later (not needed yet): sign in to each Preset and note which extra domains
   the sign-in needed; that answers the TODO.
