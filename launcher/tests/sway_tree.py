import json

LAUNCHER = "tv-nook-launcher"
DEBUG_TERMINAL = "tv-nook-debug"
NETFLIX = "brave-www.netflix.com__-netflix"
YOUTUBE = "brave-www.youtube.com__-youtube"
POPUP = "brave-ads.example.net__-netflix"

GET_TREE = ["swaymsg", "-t", "get_tree", "-r"]


def win(con_id, app_id, *, focused=False, floating=False, name="", x11_class=None):
    node = {
        "id": con_id,
        "type": "floating_con" if floating else "con",
        "name": name or app_id,
        "app_id": app_id,
        "pid": 1000 + con_id,
        "focused": focused,
        "nodes": [],
        "floating_nodes": [],
    }
    if x11_class is not None:
        node["app_id"] = None
        node["window_properties"] = {"class": x11_class}
    return node


def tree(*windows, nested=False):
    tiled = [w for w in windows if w["type"] == "con"]
    floating = [w for w in windows if w["type"] == "floating_con"]
    if nested:
        tiled = [{"id": 900, "type": "con", "name": None, "nodes": tiled, "floating_nodes": []}]
    workspace = {
        "id": 3,
        "type": "workspace",
        "name": "1",
        "nodes": tiled,
        "floating_nodes": floating,
    }
    output = {"id": 2, "type": "output", "name": "HDMI-A-1", "nodes": [workspace]}
    root = {"id": 1, "type": "root", "name": "root", "nodes": [output], "floating_nodes": []}
    return json.dumps(root)
