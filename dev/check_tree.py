import json
import sys


def windows(node):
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
