#!/usr/bin/env python3
"""Melt Box skin: graphite boombox with speaker cones and a live LCD (status, title, artist, BPM, phone volume,
slices), PAIR / transport / GRAB keys, and two tabs: SPEAKER and SAMPLER.

Writes plugins/Melt Box/skins/ (copied verbatim by build.py). Needs cairocffi, numpy, opencv.
Run from the SDK root after a build (needs build/params.json):  python "plugins/Melt Box/skin/make_skin.py"
"""
import math
import os
import sys

import cairocffi as cairo
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(PROJ))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import gen_ui as G  # noqa: E402
import glasskit as K  # noqa: E402

OUT = os.path.join(PROJ, "skins")
W, H = 1280, 628
TEXT, MUTED = (0.93, 0.93, 0.92), (0.60, 0.61, 0.63)
LCD = (0.35, 0.95, 0.85)
AMBER, CORAL, TEAL, VIOLET, BLUE = (1.0, 0.72, 0.30), (1.0, 0.45, 0.42), (0.30, 0.85, 0.95), (0.70, 0.55, 1.0), (0.40, 0.65, 1.0)

GRILLS = [(130, 128, 104), (1150, 128, 104)]
LCDR = (262, 18, 756, 164)
KEY_W, KEY_H, KEY_Y = 132, 46, 196
KEYS = [("Pair", "PAIR", BLUE), ("Previous", "|<<", AMBER), ("Play/Pause", ">||", AMBER), ("Next", ">>|", AMBER), ("Grab", "GRAB", CORAL)]
KEY_X0, KEY_GAP = 268, 9
TOP_H = 252
PANEL_Y = 260

SPK_PANEL = (16, PANEL_Y, 744, 356)
HOW_PANEL = (772, PANEL_Y, 492, 356)
SPK_KNOBS = ["Bass", "Treble", "Output"]
SPK_TOGGLES = [("Listen", "LISTEN"), ("Mono", "MONO")]
K_SPK = 128

SAMP = [("GRAB", CORAL, ["Grab Bars", "Chop", "Start Beat", "BPM Fix"]),
        ("PADS", AMBER, ["Pad Mode", "Pitch", "Attack", "Release"]),
        ("KEYS", VIOLET, ["Keys", "Key Slice", "Sampler"])]
K_SMP = 92
KEYS_W = 96
VB = 96
BIPOLAR = {"Bass", "Treble", "Output", "Pitch", "Sampler"}


def key_x(i):
    return KEY_X0 + i * (KEY_W + KEY_GAP)


def samp_panels():
    n = 3; gap = 12; w = (W - 32 - gap * (n - 1)) / n
    return [(16 + i * (w + gap), PANEL_Y, w, 244) for i in range(n)]


# ------------------------------------------------------------------------------------------------
def key_png(path, label, lit, rgb, w=KEY_W, h=KEY_H):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    for i in range(6, 0, -1):
        K.rrect(cr, 3 - i * 0.3, 4 + i * 0.6, w - 6, h - 6, 8); cr.set_source_rgba(0, 0, 0, 0.07); cr.fill()
    K.rrect(cr, 3, 2, w - 6, h - 6, 8)
    g = cairo.LinearGradient(0, 2, 0, h - 4)
    g.add_color_stop_rgb(0, 0.30, 0.30, 0.32); g.add_color_stop_rgb(1, 0.12, 0.12, 0.13)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(1, 1, 1, 0.18); cr.set_line_width(1.2); cr.stroke()
    led = (14, h / 2 - 9, 5, 16)
    if lit:
        for k, al in ((6, 0.12), (3, 0.3)):
            K.rrect(cr, led[0] - k, led[1] - k, led[2] + 2 * k, led[3] + 2 * k, 3 + k); cr.set_source_rgba(*rgb, al); cr.fill()
    K.rrect(cr, *led, 2); cr.set_source_rgba(*(rgb if lit else rgb), 1.0 if lit else 0.35); cr.fill()
    cx = w / 2 + 8
    if label in ("|<<", ">||", ">>|"):
        cr.set_source_rgb(*TEXT)
        y = h / 2
        if label == ">||":
            cr.move_to(cx - 14, y - 9); cr.line_to(cx - 1, y); cr.line_to(cx - 14, y + 9); cr.close_path(); cr.fill()
            cr.rectangle(cx + 3, y - 9, 4, 18); cr.rectangle(cx + 10, y - 9, 4, 18); cr.fill()
        else:
            d = -1 if label == "|<<" else 1
            for o in (0, 11):
                x0 = cx + d * (o - 11)
                cr.move_to(x0 - d * 5, y - 8); cr.line_to(x0 + d * 6, y); cr.line_to(x0 - d * 5, y + 8); cr.close_path(); cr.fill()
            cr.rectangle(cx + d * 12 - 2, y - 8, 3, 16); cr.fill()
    else:
        K.text(cr, label, cx, h / 2 + 5, 15, TEXT, 1, anchor="center", spacing=1.6)
    surf.write_to_png(path)


def grill(cr, cx, cy, r):
    g = cairo.LinearGradient(cx - r, cy - r, cx + r, cy + r)
    g.add_color_stop_rgb(0, 0.85, 0.86, 0.88); g.add_color_stop_rgb(0.5, 0.35, 0.36, 0.38); g.add_color_stop_rgb(1, 0.75, 0.76, 0.78)
    cr.arc(cx, cy, r, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.arc(cx, cy, r - 7, 0, 2 * math.pi); cr.set_source_rgb(0.05, 0.05, 0.06); cr.fill()
    rg = cairo.RadialGradient(cx - r * 0.2, cy - r * 0.25, r * 0.05, cx, cy, r * 0.9)
    rg.add_color_stop_rgb(0, 0.30, 0.30, 0.32); rg.add_color_stop_rgb(1, 0.06, 0.06, 0.07)
    cr.arc(cx, cy, r * 0.86, 0, 2 * math.pi); cr.set_source(rg); cr.fill()
    for k in range(1, 6):
        cr.arc(cx, cy, r * (0.86 - k * 0.11), 0, 2 * math.pi); cr.set_source_rgba(1, 1, 1, 0.05 + 0.01 * k); cr.set_line_width(1.2); cr.stroke()
    rg = cairo.RadialGradient(cx - 6, cy - 8, 2, cx, cy, r * 0.25)
    rg.add_color_stop_rgb(0, 0.55, 0.55, 0.58); rg.add_color_stop_rgb(1, 0.12, 0.12, 0.13)
    cr.arc(cx, cy, r * 0.24, 0, 2 * math.pi); cr.set_source(rg); cr.fill()
    cr.save(); cr.arc(cx, cy, r - 8, 0, 2 * math.pi); cr.clip()
    for yy in range(int(cy - r), int(cy + r), 9):
        off = 4.5 if (yy // 9) % 2 else 0
        for xx in range(int(cx - r), int(cx + r), 9):
            cr.arc(xx + off, yy, 1.6, 0, 2 * math.pi)
    cr.set_source_rgba(0, 0, 0, 0.45); cr.fill()
    cr.restore()


def background(path, tab):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, 0.13, 0.13, 0.14); g.add_color_stop_rgb(1, 0.05, 0.05, 0.055)
    cr.set_source(g); cr.paint()
    K.rrect(cr, 8, 6, W - 16, TOP_H - 6, 20)
    g = cairo.LinearGradient(0, 6, 0, TOP_H)
    g.add_color_stop_rgb(0, 0.22, 0.22, 0.235); g.add_color_stop_rgb(1, 0.10, 0.10, 0.11)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(0.85, 0.86, 0.88, 0.35); cr.set_line_width(2); cr.stroke()
    for cx, cy, r in GRILLS:
        grill(cr, cx, cy, r)
    x, y, w, h = LCDR
    K.rrect(cr, x - 4, y - 4, w + 8, h + 8, 14); cr.set_source_rgb(0.55, 0.56, 0.58); cr.fill()
    K.rrect(cr, x, y, w, h, 11)
    g = cairo.LinearGradient(0, y, 0, y + h); g.add_color_stop_rgb(0, 0.03, 0.06, 0.07); g.add_color_stop_rgb(1, 0.01, 0.02, 0.03)
    cr.set_source(g); cr.fill()
    rg = cairo.RadialGradient(x + w / 2, y + h / 2, 10, x + w / 2, y + h / 2, w * 0.6)
    rg.add_color_stop_rgba(0, *LCD, 0.07); rg.add_color_stop_rgba(1, *LCD, 0)
    cr.set_source(rg); cr.rectangle(x, y, w, h); cr.fill()
    # LCD bottom row captions
    for cx, cap in ((x + 24, "BPM"), (x + 214, "PHONE VOL"), (x + 444, "SLICES")):
        K.text(cr, cap, cx, y + h - 14, 11, LCD, 0.7, spacing=1.6)
    cr.select_font_face(K.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(20)
    cr.move_to(x + w - 128, y + h - 12); cr.text_path("MELT BOX")
    g = cairo.LinearGradient(0, y + h - 30, 0, y + h - 10); g.add_color_stop_rgb(0, 1, 1, 1); g.add_color_stop_rgb(1, *LCD)
    cr.set_source(g); cr.fill()
    cr.set_source_rgba(*LCD, 0.15); cr.set_line_width(1); cr.move_to(x + 16, y + h - 40); cr.line_to(x + w - 16, y + h - 40); cr.stroke()
    K.text(cr, "MELTDOWN EMPIRE", W - 24, H - 10, 10, MUTED, 0.7, spacing=1.8, anchor="right")
    if tab == 1:
        K.glass_panel(cr, *SPK_PANEL, r=16)
        px, py, pw, ph = SPK_PANEL
        K.rrect(cr, px + 18, py + 16, 6, 18, 3); cr.set_source_rgb(*BLUE); cr.fill()
        K.text(cr, "SPEAKER", px + 32, py + 31, 14, TEXT, 0.95, spacing=2.2)
        for i, nm in enumerate(SPK_KNOBS):
            kx = px + 250 + i * 160
            K.text(cr, nm.upper(), kx + K_SPK / 2, py + 72 + K_SPK + 22, 13, MUTED, 1, anchor="center", spacing=1.2)
            K.inset_box(cr, kx + K_SPK / 2 - 60, py + 72 + K_SPK + 32, 120, 36, r=9)
        K.text(cr, "Listen: hear the phone through the MPC", px + 24, py + 300, 13, MUTED, 0.9, weight=cairo.FONT_WEIGHT_NORMAL)
        K.text(cr, "Mono: sum to mono (handy on a single speaker)", px + 24, py + 324, 13, MUTED, 0.9, weight=cairo.FONT_WEIGHT_NORMAL)
        K.glass_panel(cr, *HOW_PANEL, r=16)
        hx, hy, hw, hh = HOW_PANEL
        K.rrect(cr, hx + 18, hy + 16, 6, 18, 3); cr.set_source_rgb(*TEAL); cr.fill()
        K.text(cr, "CONNECT YOUR PHONE", hx + 32, hy + 31, 14, TEXT, 0.95, spacing=2.2)
        lines = ["1  Press PAIR (pairing stays open 3 min)",
                 "2  Phone: Settings > Bluetooth, pick the",
                 "    name shown on the screen above",
                 "3  Play music on your phone",
                 "4  Hear something? Press GRAB, then",
                 "    play the chops on the pads",
                 "",
                 "Paired once = it reconnects by itself.",
                 "EXPERIMENTAL: if it won't connect, read",
                 "the top line of the screen - it says why."]
        for i, t in enumerate(lines):
            K.text(cr, t, hx + 26, hy + 72 + i * 27, 15 if i < 6 else 13, TEXT if i < 6 else MUTED, 0.95, weight=cairo.FONT_WEIGHT_NORMAL)
    else:
        for (title, rgb, names), pr in zip(SAMP, samp_panels()):
            K.glass_panel(cr, *pr, r=16)
            K.rrect(cr, pr[0] + 18, pr[1] + 16, 6, 18, 3); cr.set_source_rgb(*rgb); cr.fill()
            K.text(cr, title, pr[0] + 32, pr[1] + 31, 14, TEXT, 0.95, spacing=2.2)
            step = pr[2] / 4
            for i, nm in enumerate(names):
                kx = pr[0] + step * i + (step - K_SMP) / 2
                K.text(cr, nm.upper(), kx + K_SMP / 2, pr[1] + 46 + K_SMP + 22, 12, MUTED, 1, anchor="center", spacing=1.2)
                K.inset_box(cr, kx + K_SMP / 2 - VB / 2, pr[1] + 46 + K_SMP + 32, VB, 34, r=9)
        tips = ["Pads: slice 1 is pad A01 = C1. For slices past bank A, set Pad Perform to Chromatic from C1.",
                "Start Beat: if pad A01 isn't 'the one', rotate it.   BPM Fix: if the BPM reads double or half, fix it, then GRAB again.",
                "Keys: plays the Key Slice across the keyboard (C3 = original pitch)."]
        for i, t in enumerate(tips):
            K.text(cr, t, 32, 540 + i * 26, 14, MUTED, 0.95, weight=cairo.FONT_WEIGHT_NORMAL)
    surf.write_to_png(path + ".tmp.png")
    img = cv2.imread(path + ".tmp.png"); os.remove(path + ".tmp.png")
    noise = np.random.default_rng(4 + tab).normal(0, 1.5, img.shape).astype(np.float32)
    cv2.imwrite(path, np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])


# ------------------------------------------------------------------------------------------------
def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    background(os.path.join(OUT, "bg1.jpg"), 1)
    background(os.path.join(OUT, "bg2.jpg"), 2)
    for name, lab, rgb in KEYS:            # press keys: same picture both states
        tag = name.replace("/", "").lower()
        key_png(os.path.join(OUT, "key_%s.png" % tag), lab, False, rgb)
    for name, lab in SPK_TOGGLES:
        tag = name.lower()
        key_png(os.path.join(OUT, "tg_%s_on.png" % tag), lab, True, BLUE)
        key_png(os.path.join(OUT, "tg_%s_off.png" % tag), lab, False, BLUE)
    key_png(os.path.join(OUT, "tg_keys_on.png"), "KEYS", True, VIOLET, KEYS_W, KEY_H)
    key_png(os.path.join(OUT, "tg_keys_off.png"), "KEYS", False, VIOLET, KEYS_W, KEY_H)
    K.knob_strip(os.path.join(OUT, "k_spk_bi.png"), K_SPK, BLUE, bipolar=True)
    K.knob_strip(os.path.join(OUT, "k_coral.png"), K_SMP, CORAL)
    K.knob_strip(os.path.join(OUT, "k_amber.png"), K_SMP, AMBER)
    K.knob_strip(os.path.join(OUT, "k_amber_bi.png"), K_SMP, AMBER, bipolar=True)
    K.knob_strip(os.path.join(OUT, "k_violet.png"), K_SMP, VIOLET)
    K.knob_strip(os.path.join(OUT, "k_violet_bi.png"), K_SMP, VIOLET, bipolar=True)

    defs = [("kSpk", K.knob_def("k_spk_bi.png", K_SPK, BLUE, "knob overlay bipolar")),
            ("kCoral", K.knob_def("k_coral.png", K_SMP, CORAL, "knob overlay")),
            ("kAmber", K.knob_def("k_amber.png", K_SMP, AMBER, "knob overlay")),
            ("kAmberBi", K.knob_def("k_amber_bi.png", K_SMP, AMBER, "knob overlay bipolar")),
            ("kViolet", K.knob_def("k_violet.png", K_SMP, VIOLET, "knob overlay")),
            ("kVioletBi", K.knob_def("k_violet_bi.png", K_SMP, VIOLET, "knob overlay bipolar"))]

    def button_def(on_img, off_img, rgb, w=KEY_W):
        kids = [K.focus(w, KEY_H, rgb, 0.0),
                G.entry("b", "Button", G.button_data(on_img, off_img, 0, 1), "0 0 %d %d" % (w, KEY_H), "No", "Show", "Always")]
        return G.component_definition(G.control_actions("menu overlay", double_click=False), kids, "00000000")
    for name, _, rgb in KEYS:
        tag = name.replace("/", "").lower()
        defs.append(("key%s" % tag, button_def("key_%s.png" % tag, "key_%s.png" % tag, rgb)))
    for name, _ in SPK_TOGGLES:
        tag = name.lower()
        defs.append(("tg%s" % tag, button_def("tg_%s_on.png" % tag, "tg_%s_off.png" % tag, BLUE)))
    defs.append(("tgkeys", button_def("tg_keys_on.png", "tg_keys_off.png", VIOLET, KEYS_W)))
    defs += [("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), "ff0e0e10")),
             ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), "ff0e0e10")),
             ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), "ff0e0e10"))]

    def ctl(kids, name, comp, x, y, w, h):
        kids.append(G.entry(name, comp, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h),
                            "Yes", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def lab(kids, name, x, y, w, h, rgb, size, just="horizontallyCentred verticallyCentred", style="Medium"):
        kids.append(G.entry(name + " text", "Label", K.label("Value", rgb, size, just, style=style),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def header(kids):
        x, y, w, h = LCDR
        lab(kids, "Status", x + 22, y + 12, w - 44, 28, LCD, 19.0, "left verticallyCentred")
        lab(kids, "Title", x + 22, y + 44, w - 44, 44, TEXT, 34.0, "left verticallyCentred", "Bold")
        lab(kids, "Artist", x + 22, y + 88, w - 44, 28, MUTED, 21.0, "left verticallyCentred")
        lab(kids, "Song BPM", x + 64, y + h - 32, 120, 26, LCD, 20.0, "left verticallyCentred")
        lab(kids, "Phone Vol", x + 300, y + h - 32, 110, 26, LCD, 20.0, "left verticallyCentred")
        lab(kids, "Slices", x + 510, y + h - 32, 100, 26, LCD, 20.0, "left verticallyCentred")
        for i, (name, _, _) in enumerate(KEYS):
            ctl(kids, name, "key%s" % name.replace("/", "").lower(), key_x(i), KEY_Y, KEY_W, KEY_H)

    def base(bg):
        return [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", bg)),
                        "0 0 1280 628", "No", "Show", "Always")]

    # tab 1: SPEAKER
    k1 = base("bg1.jpg"); header(k1)
    px, py, pw, ph = SPK_PANEL
    for i, (name, _) in enumerate(SPK_TOGGLES):
        ctl(k1, name, "tg%s" % name.lower(), px + 40, py + 96 + i * 64, KEY_W, KEY_H)
    for i, nm in enumerate(SPK_KNOBS):
        kx = px + 250 + i * 160
        ctl(k1, nm, "kSpk", kx, py + 72, K_SPK, K_SPK)
        lab(k1, nm, kx + K_SPK / 2 - 60, py + 72 + K_SPK + 32, 120, 36, TEXT, 20.0)
    tab1 = G.obj(("version", 1), ("tabName", "SPEAKER"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                 ("componentDefinition", G.component_definition([], k1, "ff0e0e10")),
                 ("qlinkBoundsData", ["%d %d %d %d" % (px - 2, py - 2, pw + 4, ph + 4)]))
    # tab 2: SAMPLER
    k2 = base("bg2.jpg"); header(k2)
    rects = []
    for (title, rgb, names), pr in zip(SAMP, samp_panels()):
        rects.append("%d %d %d %d" % (pr[0] - 2, pr[1] - 2, pr[2] + 4, pr[3] + 4))
        step = pr[2] / 4
        for i, nm in enumerate(names):
            kx = pr[0] + step * i + (step - K_SMP) / 2
            ky = pr[1] + 46
            if nm == "Keys":
                ctl(k2, nm, "tgkeys", kx + K_SMP / 2 - KEYS_W / 2, ky + 24, KEYS_W, KEY_H)
            else:
                tag = {CORAL: "kCoral", AMBER: "kAmber", VIOLET: "kViolet"}[rgb] + ("Bi" if nm in BIPOLAR and rgb != CORAL else "")
                ctl(k2, nm, tag, kx, ky, K_SMP, K_SMP)
            lab(k2, nm, kx + K_SMP / 2 - VB / 2, ky + K_SMP + 32, VB, 34, TEXT, 17.0)
    tab2 = G.obj(("version", 1), ("tabName", "SAMPLER"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                 ("componentDefinition", G.component_definition([], k2, "ff0e0e10")),
                 ("qlinkBoundsData", rects))
    choice = ["Grab Bars", "Chop", "Start Beat", "BPM Fix", "Pad Mode"]
    repl = [G.obj(("key", by[n].handle), ("value", list(by[n].choices))) for n in choice]
    page = G.obj(("version", 1),
                 ("componentDefinitions", G.obj(("version", 2), ("importFiles", []),
                                                ("localComponentDefinitions", [G.obj(("key", k), ("value", v)) for k, v in defs]))),
                 ("replacementStrings", repl),
                 ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
                 ("tabs", [tab1, tab2]))
    with open(os.path.join(OUT, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(G.obj(("pageData", page))) + "\n")

    def qmap(groups):
        m = {}
        for gi, names in enumerate(groups):
            for i, n in enumerate(names):
                if n: m[13 - 4 * gi + i] = by[n].index
        return G.Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))
    t1 = [["Bass", "Treble", "Output", None]]
    t2 = [["Grab Bars", "Chop", "Start Beat", "BPM Fix"], ["Pad Mode", "Pitch", "Attack", "Release"], [None, "Key Slice", "Sampler", None]]
    order = [13, 9, 5, 1, 14, 10, 6, 2, 15, 11, 7, 3, 16, 12, 8, 4]
    plist = [by[n].index for n in ["Bass", "Treble", "Output", "Sampler", "Grab Bars", "Chop", "Start Beat", "BPM Fix",
                                   "Pad Mode", "Pitch", "Attack", "Release", "Key Slice"]]
    prog = {q: (plist[i] if i < len(plist) else -1) for i, q in enumerate(order)}
    ql = G.obj(("version", 4), ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", G.obj(("version", 4), ("map", [
                   G.obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap(t1))),
                   G.obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap(t2)))]))),
               ("Program Mode Q-Links", G.Obj(("Q-Link %d" % q, prog[q]) for q in range(1, 17))))
    with open(os.path.join(OUT, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(ql) + "\n")
    print("Melt Box skin written to", OUT)


if __name__ == "__main__":
    build()
