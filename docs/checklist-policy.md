# Manual checklist: Policy helper and Tile transactions

Steps 1-3 run anywhere with Python 3.10+, including plain Windows. Steps 4-8 need Linux (WSL is
enough for 4-6) and steps 7-8 need the real LXC with Brave. Nothing here installs a package; the
fixed paths are only used on the real machine.

1. `pip install -e ".[dev]"`, then `pytest` and `ruff check .` pass.
2. Run the suite once on Linux or WSL: the three symlink tests, skipped on plain Windows, now run
   and pass.
3. Try the helper by hand with throwaway paths:

   ```python
   from pathlib import Path
   from tvnook.helper import Paths, main
   from tvnook.tiles import TilesStore

   p = Paths(
       Path("demo/tiles.json"), Path("data/policy/policy-base.json"), Path("demo/out/tv-nook.json")
   )
   s = TilesStore("demo/tiles.json")
   s.first_run()
   s.add("BBC", "https://www.bbc.co.uk")
   print(main([], paths=p))  # 0; open demo/out/tv-nook.json and look for bbc.co.uk
   print(main(["x"], paths=p))  # 2: arguments are refused
   ```

   Delete the `demo` folder afterwards.
4. Linux only: `visudo -c -f data/sudoers/tv-nook` says the file is fine.
5. Linux only: in a scratch folder, `ln -s` the Tiles file somewhere else and run step 3's helper
   call: it must fail with "symlink" and write no Policy.
6. Check the open questions are in one place: `grep -n "TODO(" launcher/tvnook/policy.py`
   shows two hits (`policy reload`: Brave pickup speed; `brave:// blocked`: settings pages and Widevine).
7. On the real LXC, after the packaging phase installs the files: as `tv`, run
   `sudo -n /usr/lib/tv-nook/tv-nook-policy-helper` (works, no password) and
   `sudo -n /usr/lib/tv-nook/tv-nook-policy-helper x` (refused) and `sudo -n id` (refused).
8. On the real LXC: open `brave://policy` and check the Policy is listed with no "unknown policy"
   errors (this checks the setting names); then answer the two TODOs in `policy.py`.
