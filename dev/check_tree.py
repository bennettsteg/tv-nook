"""Checks every window in a saved `swaymsg -t get_tree -r` file. Run by dev/check.sh inside the dev
container: `python3 check_tree.py TREE.json`. Prints one PASS/FAIL line per window and exits 1 if
any window fails or there is none.

A window passes if nothing is drawn around it (no border, no title bar) and it covers the whole
screen: either it is fullscreen, or (Sway takes the Launcher out of fullscreen when an App opens)
it is as big as the output, which looks the same once the border is off.

This has its own small tree walk on purpose: `tvnook.sway.Window` is the production view of a
window and carries neither the border nor the fullscreen state.
"""

import json
import sys


def windows(node):
    """Every leaf container that holds an application, tiled or floating."""
    children = [*node.get("nodes", []), *node.get("floating_nodes", [])]
    for child in children:
        yield from windows(child)
    if not children and node.get("type") in ("con", "floating_con"):
        yield node


def main(path):
    with open(path, encoding="utf-8") as tree_file:
        tree = json.load(tree_file)
    screen = next(n for n in tree["nodes"] if n.get("type") == "output" and n["name"] != "__i3")[
        "rect"
    ]
    found = list(windows(tree))
    if not found:
        print("  FAIL  no window at all")
        return 1
    failed = False
    for window in found:
        app = window.get("app_id") or (window.get("window_properties") or {}).get("class") or "?"
        rect = window["rect"]
        covers = (rect["width"], rect["height"]) == (screen["width"], screen["height"])
        fullscreen = window.get("fullscreen_mode")
        ok = window.get("border") == "none" and (fullscreen == 1 or covers)
        failed = failed or not ok
        print(
            f"  {'PASS' if ok else 'FAIL'}  app_id={app}  border={window.get('border')}  "
            f"fullscreen_mode={fullscreen}  {rect['width']}x{rect['height']}"
        )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
