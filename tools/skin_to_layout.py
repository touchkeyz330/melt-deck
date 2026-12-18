#!/usr/bin/env python3
"""Flatten an MPC skin (Plugin Skins/TUI.json) into layout.txt, the simple list the Pro Tools window draws.

    python tools/skin_to_layout.py "<Plugin Skins folder>" out/layout.txt

One element per line, tab-separated, drawn in order (later = on top):
    size  W H
    tab   NAME BGCOLOUR(AARRGGBB)
    img   FILE x y w h
    film  FILE frames x y w h param            (read-only film strip, frames stacked vertically)
    knob  FILE frames x y w h param            (drag up/down)
    button ON OFF x y w h param id group       (group 1 = toggle; group n = choice "id")
    label KIND x y w h param colour size just text   (KIND = Value | Name | Text)
    menu  x y w h param                        (click opens the parameter's list of values)
param is the plugin parameter index (-1 = none). Q-Link focus frames and MPC overlays are left out.
"""
import json
import os
import re
import sys


def bounds(s):
    x, y, w, h = (float(v) for v in s.split())
    return x, y, w, h


def param_of(entry, parent_param):
    for m in entry.get("handle remapping", {}).get("map", []):
        if m.get("key") == "Data":
            v = str(m.get("value", ""))
            r = re.match(r"Parameter (\d+)$", v)
            if r:
                return int(r.group(1))
            if v == "Data":
                return parent_param
    return parent_param


def convert(skin_dir):
    pd = json.load(open(os.path.join(skin_dir, "TUI.json"), encoding="utf-8"))["pageData"]
    defs = {d["key"]: d["value"] for d in pd["componentDefinitions"]["localComponentDefinitions"]}
    out = []
    maxw, maxh = 1280, 628

    def walk(children, ox, oy, parent_param):
        nonlocal maxw, maxh
        for e in children:
            cd = e["componentData"]
            t, data = cd["type"], cd.get("data", {})
            x, y, w, h = bounds(e["bounds"]["bounds"])
            x += ox; y += oy
            p = param_of(e, parent_param)
            if t == "Image":
                if data.get("imageType") == "FilmStrip":
                    out.append(["film", data["image"], int(data.get("numFrames", 1)), x, y, w, h, p])
                elif data.get("image"):
                    out.append(["img", data["image"], x, y, w, h])
                    if x == 0 and y == 0:
                        maxw, maxh = max(maxw, int(w)), max(maxh, int(h))
            elif t == "Knob":
                out.append(["knob", data.get("filmStrip", ""), int(data.get("numFrames", 1)), x, y, w, h, p])
            elif t == "Button":
                out.append(["button", data.get("onImage", ""), data.get("offImage", ""), x, y, w, h, p,
                            int(data.get("buttonId", 1)), int(data.get("numButtonsInGroup", 1))])
            elif t == "Label":
                ts = data.get("textStyle", {})
                out.append(["label", data.get("type", "Value"), x, y, w, h, p, ts.get("colour", "ffffffff"),
                            float(ts.get("font", {}).get("height", 20.0)), ts.get("justification", "centred"),
                            str(data.get("text", "")).replace("\t", " ").replace("\n", " ")])
            elif t in defs:
                d = defs[t]
                walk(d.get("componentsData", []), x, y, p)
                acts = d.get("actions", [])
                is_menu = any(a.get("additionalData") == "menu overlay" for a in acts)
                has_buttons = any(c["componentData"]["type"] == "Button" for c in d.get("componentsData", []))
                if is_menu and not has_buttons and p >= 0:
                    out.append(["menu", x, y, w, h, p])
            # Focus, KnobOverlay, MenuOverlay and anything unknown: nothing to draw here

    for t in pd["tabs"]:
        cdef = t["componentDefinition"]
        bg = cdef.get("backgroundData", {}).get("unfocussed", {}).get("colour", "ff000000")
        out.append(["tab", t.get("tabName", "MAIN"), bg])
        walk(cdef.get("componentsData", []), 0, 0, -1)
    return [["size", maxw, maxh]] + out


def fmt(v):
    if isinstance(v, float):
        return ("%.2f" % v).rstrip("0").rstrip(".")
    return str(v)


def main():
    skin_dir, dst = sys.argv[1], sys.argv[2]
    rows = convert(skin_dir)
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write("\t".join(fmt(v) for v in r) + "\n")
    print("layout: %d elements" % len(rows))


if __name__ == "__main__":
    main()
