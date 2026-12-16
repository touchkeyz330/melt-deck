#!/usr/bin/env python3
"""Melt Box skin: a graphite 'boombox' with two speaker cones, a live slice LCD, FLIP/GRAB/RE-FLIP/LOCK keys,
and knob panels on two tabs (FLIP and PERFORM).

Writes plugins/Melt Box/skins/ (copied verbatim by build.py). Needs cairocffi, numpy, opencv.
Run from the SDK root after a build (needs build/params.json):  python "plugins/Melt Box/skin/make_skin.py"
"""
import colorsys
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
AMBER, CORAL, TEAL, VIOLET, MINT = (1.0, 0.72, 0.30), (1.0, 0.45, 0.42), (0.30, 0.85, 0.95), (0.70, 0.55, 1.0), (0.45, 0.95, 0.70)

GRILLS = [(130, 128, 104), (1150, 128, 104)]
LCDR = (262, 20, 756, 160)
STEP_S = (300, 58, 680, 30)
SLICE_S = (300, 112, 680, 30)
GRAB_S = (300, 150, 420, 24)
KEYS = [("Flip", 266, "FLIP", "toggle"), ("Grab", 412, "GRAB", "press"), ("Reflip", 558, "RE-FLIP", "press"), ("Lock", 704, "LOCK", "toggle")]
KEY_W, KEY_H, KEY_Y = 136, 46, 194
TOP_H = 250

TAB1 = [("FLIP", AMBER, ["Amount", "Swap", "Rolls", "Reverse"]),
        ("FLIP FX", CORAL, ["Pitch", "Filter", "Short", "Tape Stop"]),
        ("FLIP RULES", TEAL, ["Keep", "Swap From", "Auto Flip", "Grab Bars"])]
TAB2 = [("PERFORM", VIOLET, ["Stutter", "DJ Filter", "Duck", "Slices"]),
        ("SPEAKER", MINT, ["Speaker", "Spk Drive", "Blend", "Output"])]
BIPOLAR = {"DJ Filter", "Output"}
P1_Y, P1_H, K1 = 258, 244, 92
P2_Y, P2_H, K2 = 258, 358, 120
VB1, VB2 = 94, 120


def panels(groups, y, h):
    n = len(groups)
    gap = 12
    w = (W - 32 - gap * (n - 1)) / n
    return [(16 + i * (w + gap), y, w, h) for i in range(n)]


def knob_layout(panel, size, top):
    x, y, w, h = panel
    step = w / 4
    return [(x + step * i + (step - size) / 2, y + top) for i in range(4)]


# ------------------------------------------------------------------------------------------------
def cells_strip(path, w, h, hue0, label_on):
    """32 slice cells; frame n (1..32) lights cell n-1, frame 0 = idle."""
    frames = 33
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    n = 32; gap = 3; cw = (w - gap * (n - 1)) / n
    for f in range(frames):
        cr.save(); cr.translate(0, f * h)
        for i in range(n):
            x = i * (cw + gap)
            rgb = colorsys.hsv_to_rgb((hue0 + i / n * 0.8) % 1.0, 0.65, 1.0)
            on = (i == f - 1)
            if on:
                for k, al in ((5, 0.12), (2.5, 0.25)):
                    K.rrect(cr, x - k, -k + 2, cw + 2 * k, h - 4 + 2 * k, 3 + k); cr.set_source_rgba(*rgb, al); cr.fill()
            K.rrect(cr, x, 2, cw, h - 4, 3)
            cr.set_source_rgba(*rgb, 1.0 if on else (0.18 if f > 0 else 0.10)); cr.fill()
        cr.restore()
    surf.write_to_png(path)


def grabbed_strip(path, w, h):
    frames = 9
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    for f in range(frames):
        cr.save(); cr.translate(0, f * h)
        if f == 0:
            s, col = "NOTHING GRABBED  -  PLAY MUSIC IN, PRESS GRAB", (1.0, 0.55, 0.45)
        else:
            s, col = ("%d BAR%s IN THE BOX" % (f, "" if f == 1 else "S")) if f in (1, 2, 4, 8) else "", LCD
        if s:
            cr.arc(8, h / 2, 5, 0, 2 * math.pi); cr.set_source_rgb(*col); cr.fill()
            K.text(cr, s, 22, h / 2 + 5, 14, col, 0.95, spacing=1.4)
        cr.restore()
    surf.write_to_png(path)


def key_png(path, label, lit, rgb):
    w, h = KEY_W, KEY_H
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    for i in range(6, 0, -1):
        K.rrect(cr, 3 - i * 0.3, 4 + i * 0.6, w - 6, h - 6, 8); cr.set_source_rgba(0, 0, 0, 0.07); cr.fill()
    K.rrect(cr, 3, 2, w - 6, h - 6, 8)
    g = cairo.LinearGradient(0, 2, 0, h - 4)
    g.add_color_stop_rgb(0, 0.30, 0.30, 0.32); g.add_color_stop_rgb(1, 0.12, 0.12, 0.13)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(1, 1, 1, 0.18); cr.set_line_width(1.2); cr.stroke()
    # LED bar
    led = (16, h / 2 - 9, 5, 16)
    if lit:
        for k, al in ((6, 0.12), (3, 0.3)):
            K.rrect(cr, led[0] - k, led[1] - k, led[2] + 2 * k, led[3] + 2 * k, 3 + k); cr.set_source_rgba(*rgb, al); cr.fill()
    K.rrect(cr, *led, 2); cr.set_source_rgba(*(rgb if lit else (0.35, 0.35, 0.37)), 1.0); cr.fill()
    K.text(cr, label, w / 2 + 8, h / 2 + 4, 15, TEXT if lit else (0.80, 0.80, 0.82), 1, anchor="center", spacing=1.6)
    surf.write_to_png(path)


def grill(cr, cx, cy, r):
    # chrome ring
    g = cairo.LinearGradient(cx - r, cy - r, cx + r, cy + r)
    g.add_color_stop_rgb(0, 0.85, 0.86, 0.88); g.add_color_stop_rgb(0.5, 0.35, 0.36, 0.38); g.add_color_stop_rgb(1, 0.75, 0.76, 0.78)
    cr.arc(cx, cy, r, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.arc(cx, cy, r - 7, 0, 2 * math.pi); cr.set_source_rgb(0.05, 0.05, 0.06); cr.fill()
    # cone
    rg = cairo.RadialGradient(cx - r * 0.2, cy - r * 0.25, r * 0.05, cx, cy, r * 0.9)
    rg.add_color_stop_rgb(0, 0.30, 0.30, 0.32); rg.add_color_stop_rgb(1, 0.06, 0.06, 0.07)
    cr.arc(cx, cy, r * 0.86, 0, 2 * math.pi); cr.set_source(rg); cr.fill()
    for k in range(1, 6):
        cr.arc(cx, cy, r * (0.86 - k * 0.11), 0, 2 * math.pi); cr.set_source_rgba(1, 1, 1, 0.05 + 0.01 * k); cr.set_line_width(1.2); cr.stroke()
    # dust cap
    rg = cairo.RadialGradient(cx - 6, cy - 8, 2, cx, cy, r * 0.25)
    rg.add_color_stop_rgb(0, 0.55, 0.55, 0.58); rg.add_color_stop_rgb(1, 0.12, 0.12, 0.13)
    cr.arc(cx, cy, r * 0.24, 0, 2 * math.pi); cr.set_source(rg); cr.fill()
    # perforated grille dots over the cone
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
    # body top + chrome trim
    K.rrect(cr, 8, 6, W - 16, TOP_H - 6, 20)
    g = cairo.LinearGradient(0, 6, 0, TOP_H)
    g.add_color_stop_rgb(0, 0.22, 0.22, 0.235); g.add_color_stop_rgb(1, 0.10, 0.10, 0.11)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(0.85, 0.86, 0.88, 0.35); cr.set_line_width(2); cr.stroke()
    for cx, cy, r in GRILLS:
        grill(cr, cx, cy, r)
    # LCD
    x, y, w, h = LCDR
    K.rrect(cr, x - 4, y - 4, w + 8, h + 8, 14); cr.set_source_rgb(0.55, 0.56, 0.58); cr.fill()
    K.rrect(cr, x, y, w, h, 11)
    g = cairo.LinearGradient(0, y, 0, y + h); g.add_color_stop_rgb(0, 0.03, 0.06, 0.07); g.add_color_stop_rgb(1, 0.01, 0.02, 0.03)
    cr.set_source(g); cr.fill()
    rg = cairo.RadialGradient(x + w / 2, y + h / 2, 10, x + w / 2, y + h / 2, w * 0.6)
    rg.add_color_stop_rgba(0, *LCD, 0.07); rg.add_color_stop_rgba(1, *LCD, 0)
    cr.set_source(rg); cr.rectangle(x, y, w, h); cr.fill()
    K.text(cr, "STEP", STEP_S[0] - 14, STEP_S[1] - 6, 11, LCD, 0.75, spacing=1.6)
    K.text(cr, "PLAYING SLICE", SLICE_S[0] - 14, SLICE_S[1] - 6, 11, LCD, 0.75, spacing=1.6)
    cr.select_font_face(K.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(26)
    cr.move_to(x + w - 186, y + h - 14); cr.text_path("MELT BOX")
    g = cairo.LinearGradient(0, y + h - 36, 0, y + h - 12); g.add_color_stop_rgb(0, 1, 1, 1); g.add_color_stop_rgb(1, *LCD)
    cr.set_source(g); cr.fill()
    K.text(cr, "FLIP SAMPLER", x + w - 186, y + 24, 11, LCD, 0.7, spacing=2.4)
    K.text(cr, "MELTDOWN EMPIRE", 862, KEY_Y + 30, 11, MUTED, 0.85, spacing=1.8)
    # panels
    groups = TAB1 if tab == 1 else TAB2
    py, ph = (P1_Y, P1_H) if tab == 1 else (P2_Y, P2_H)
    ks = K1 if tab == 1 else K2
    for (title, rgb, names), pr in zip(groups, panels(groups, py, ph)):
        K.glass_panel(cr, *pr, r=16)
        K.rrect(cr, pr[0] + 18, pr[1] + 16, 6, 18, 3); cr.set_source_rgb(*rgb); cr.fill()
        K.text(cr, title, pr[0] + 32, pr[1] + 31, 14, TEXT, 0.95, spacing=2.2)
        for (kx, ky), nm in zip(knob_layout(pr, ks, 46), names):
            K.text(cr, nm.upper(), kx + ks / 2, ky + ks + 22, 12 if tab == 1 else 13, MUTED, 1, anchor="center", spacing=1.2)
            bw = VB1 if tab == 1 else VB2
            K.inset_box(cr, kx + ks / 2 - bw / 2, ky + ks + 32, bw, 34, r=9)
    if tab == 1:
        tips = ["1  Play music into this track", "2  Press GRAB (takes the last bars, on the beat)", "3  Turn up AMOUNT, hit RE-FLIP for a new pattern"]
        for i, t in enumerate(tips):
            K.text(cr, t, 32 + i * 412, 560, 15, MUTED, 0.95, weight=cairo.FONT_WEIGHT_NORMAL)
        K.text(cr, "PERFORM tab: stutter, DJ filter, duck, speaker sounds", 32, 596, 13, MUTED, 0.7, weight=cairo.FONT_WEIGHT_NORMAL)
    if tab == 2:
        p1, p2 = panels(TAB2, P2_Y, P2_H)
        for i, t in enumerate(("STUTTER repeats the slice that's playing.", "DJ FILTER: left = muffle, right = thin out.",
                               "DUCK pumps on every beat.  SLICES: 8 / 16 / 32 chops.")):
            K.text(cr, t, p1[0] + 24, p1[1] + 270 + i * 26, 14, MUTED, 0.9, weight=cairo.FONT_WEIGHT_NORMAL)
        for i, t in enumerate(("SPEAKER: Boombox, Pocket Radio, Cassette Deck,", "Phone, Car Trunk or Laptop - level matched.",
                               "BLEND mixes the flip with the live input.")):
            K.text(cr, t, p2[0] + 24, p2[1] + 270 + i * 26, 14, MUTED, 0.9, weight=cairo.FONT_WEIGHT_NORMAL)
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
    cells_strip(os.path.join(OUT, "steps.png"), STEP_S[2], STEP_S[3], 0.08, True)
    cells_strip(os.path.join(OUT, "slices.png"), SLICE_S[2], SLICE_S[3], 0.45, True)
    grabbed_strip(os.path.join(OUT, "grabbed.png"), GRAB_S[2], GRAB_S[3])
    for name, _, lab, kind in KEYS:
        rgb = AMBER if name in ("Flip", "Lock") else CORAL
        key_png(os.path.join(OUT, "key_%s_on.png" % name.lower()), lab, True if kind == "toggle" else False, rgb)
        key_png(os.path.join(OUT, "key_%s_off.png" % name.lower()), lab, False, rgb)
    colours = {}
    for groups in (TAB1, TAB2):
        for _, rgb, names in groups:
            for n in names:
                colours[n] = rgb
    tagof = {AMBER: "amber", CORAL: "coral", TEAL: "teal", VIOLET: "violet", MINT: "mint"}
    defs = []
    for _, rgb, _ in TAB1:      # tab 1: small knobs
        tg = tagof[rgb]
        K.knob_strip(os.path.join(OUT, "k1_%s.png" % tg), K1, rgb)
        defs.append(("k1%s" % tg, K.knob_def("k1_%s.png" % tg, K1, rgb, "knob overlay")))
    for _, rgb, _ in TAB2:      # tab 2: big knobs, plus a bipolar version
        tg = tagof[rgb]
        K.knob_strip(os.path.join(OUT, "k2_%s.png" % tg), K2, rgb)
        K.knob_strip(os.path.join(OUT, "k2_%s_bi.png" % tg), K2, rgb, bipolar=True)
        defs.append(("k2%s" % tg, K.knob_def("k2_%s.png" % tg, K2, rgb, "knob overlay")))
        defs.append(("k2%sbi" % tg, K.knob_def("k2_%s_bi.png" % tg, K2, rgb, "knob overlay bipolar")))
    for name, _, _, _ in KEYS:
        kids = [K.focus(KEY_W, KEY_H, AMBER, 0.0),
                G.entry("b", "Button", G.button_data("key_%s_on.png" % name.lower(), "key_%s_off.png" % name.lower(), 0, 1),
                        "0 0 %d %d" % (KEY_W, KEY_H), "No", "Show", "Always")]
        defs.append(("key%s" % name, G.component_definition(G.control_actions("menu overlay", double_click=False), kids, "00000000")))
    defs += [("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), "ff0e0e10")),
             ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), "ff0e0e10")),
             ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), "ff0e0e10"))]

    pname = {"Reflip": "Re-Flip"}

    def header(kids):
        def film(nm, image, frames, rect, param):
            kids.append(G.entry(nm, "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", image),
                                                   ("numFrames", frames), ("handleName", "Data")),
                                "%d %d %d %d" % rect, "No", "Hide", "Always", remap=[("Data", by[param].handle)]))
        film("step cells", "steps.png", 33, STEP_S, "Step")
        film("slice cells", "slices.png", 33, SLICE_S, "Slice")
        film("grabbed", "grabbed.png", 9, GRAB_S, "Grabbed")
        for name, x, _, _ in KEYS:
            p = pname.get(name, name)
            kids.append(G.entry(p, "key%s" % name, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, KEY_Y, KEY_W, KEY_H),
                                "Yes", "Hide", "Always", remap=[("Data", by[p].handle)]))

    def tab(tabname, idx, groups, py, ph, ks, bg):
        kids = [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", bg)),
                        "0 0 1280 628", "No", "Show", "Always")]
        header(kids)
        rects = []
        for (title, rgb, names), pr in zip(groups, panels(groups, py, ph)):
            rects.append("%d %d %d %d" % (pr[0] - 2, pr[1] - 2, pr[2] + 4, pr[3] + 4))
            for (kx, ky), nm in zip(knob_layout(pr, ks, 46), names):
                comp = ("k%d%s" % (1 if ks == K1 else 2, tagof[rgb])) + ("bi" if nm in BIPOLAR and ks == K2 else "")
                kids.append(G.entry(nm, comp, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (kx, ky, ks, ks),
                                    "Yes", "Hide", "Always", remap=[("Data", by[nm].handle)]))
                bw = VB1 if ks == K1 else VB2
                kids.append(G.entry(nm + " value", "Label", K.label("Value", TEXT, 17.0 if ks == K1 else 19.0, "horizontallyCentred verticallyCentred"),
                                    "%d %d %d %d" % (kx + ks / 2 - bw / 2, ky + ks + 32, bw, 34), "No", "Hide", "Always",
                                    remap=[("Data", by[nm].handle)]))
        return G.obj(("version", 1), ("tabName", tabname), ("fnKeyIndex", idx), ("fnKeySubIndex", 0),
                     ("componentDefinition", G.component_definition([], kids, "ff0e0e10")),
                     ("qlinkBoundsData", rects))

    tabs = [tab("FLIP", 0, TAB1, P1_Y, P1_H, K1, "bg1.jpg"), tab("PERFORM", 1, TAB2, P2_Y, P2_H, K2, "bg2.jpg")]
    choice = [n for n in ("Grab Bars", "Slices", "Keep", "Swap From", "Auto Flip", "Stutter", "Speaker")]
    repl = [G.obj(("key", by[n].handle), ("value", list(by[n].choices))) for n in choice]
    page = G.obj(("version", 1),
                 ("componentDefinitions", G.obj(("version", 2), ("importFiles", []),
                                                ("localComponentDefinitions", [G.obj(("key", k), ("value", v)) for k, v in defs]))),
                 ("replacementStrings", repl),
                 ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
                 ("tabs", tabs))
    with open(os.path.join(OUT, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(G.obj(("pageData", page))) + "\n")

    def qmap(groups):
        m = {}
        for gi, (_, _, names) in enumerate(groups):
            start = 13 - 4 * gi
            for i, n in enumerate(names):
                m[start + i] = by[n].index
        return G.Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))
    order = [13, 9, 5, 1, 14, 10, 6, 2, 15, 11, 7, 3, 16, 12, 8, 4]
    plist = [by[n].index for n in ["Amount", "Swap", "Rolls", "Reverse", "Pitch", "Filter", "Short", "Tape Stop",
                                   "Stutter", "DJ Filter", "Duck", "Slices", "Speaker", "Spk Drive", "Blend", "Output"]]
    prog = {q: plist[i] for i, q in enumerate(order)}
    ql = G.obj(("version", 4), ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", G.obj(("version", 4), ("map", [
                   G.obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap(TAB1))),
                   G.obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap(TAB2)))]))),
               ("Program Mode Q-Links", G.Obj(("Q-Link %d" % q, prog[q]) for q in range(1, 17))))
    with open(os.path.join(OUT, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(ql) + "\n")
    print("Melt Box skin written to", OUT)


if __name__ == "__main__":
    build()
