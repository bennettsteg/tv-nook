"""TV Nook: a browser-only TV appliance. A Tile is a website that opens as a fullscreen Brave App.

Only the GTK window files (launcher.py, launcher_dialogs.py, settings_view.py) need GTK. Everything
else runs on plain Windows too, because commands go through the injected runner (runner.py).
"""
