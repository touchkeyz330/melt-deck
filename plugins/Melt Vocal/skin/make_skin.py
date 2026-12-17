#!/usr/bin/env python3
"""Melt Vocal skin: dark studio glass with a coral/violet glow. Two tabs.

VOCAL  - left: the VIBE buttons, Key/Scale menus, Output + Mix.
         right: the message screen ("ON IT."), tuner note + comp GR readouts, the six section switches,
         the five big knobs (Tune, Clarity, Compression, Reverb, Delay) and the four quick buttons.
DETAIL - every section setting: Transpose, Low Cut, Gate, De-Ess / Warmth, Grit, Doubler, Width /
         Reverb Size, Pre-Delay, Delay Time, Lo-Fi, Ping-Pong.

Original artwork (no mascot, no TV) - nothing copied from any other product.
Writes plugins/Melt Vocal/skins/ (copied verbatim by build.py). Needs cairocffi, numpy, opencv.
Run from the SDK root after a build (needs build/params.json):  python "plugins/Melt Vocal/skin/make_skin.py"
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
CORAL = (1.0, 0.45, 0.40)
CORAL2 = (1.0, 0.72, 0.62)
VIOLET = (0.62, 0.46, 1.0)
TEXT = (0.94, 0.93, 0.94)
MUTED = (0.62, 0.60, 0.66)
BGHEX = "ff0e0b10"

# ---- VOCAL tab layout
LEFT = (14, 10, 322, 608)
MAIN = (348, 10, 918, 608)
VIBE_BTN = (140, 54)
VIBE_X = (32, 184)
VIBE_Y0, VIBE_DY = 124, 64
MENU = (140, 50)
MENU_Y = 418
SMALL = 84                                   # Output / Mix knobs on the left
SMALL_Y = 500
SCREEN = (368, 28, 600, 104)
READ = [(984, 28, 130, 104), (1122, 28, 124, 104)]   # NOTE, GR
CHIP = (136, 46)
CHIP_GAP = 10
CHIP_Y = 156
BIG = 148
BIG_Y = 248
BIG_VAL_Y = 404
QUICK = (196, 62)
QUICK_GAP = 18
QUICK_Y = 500

# ---- DETAIL tab layout
DK = 104
D_ROWS = (70, 252, 434)
D_COLS = [80 + i * 230 for i in range(5)]

VIBES = ["Astro Rage", "Silky Melodic", "Triplet Flow", "Bell Rage", "Clean Pop", "Rap Lead", "R&B Smooth", "Spacey Ad-Libs"]
VIBE_CAPS = ["ASTRO RAGE", "SILKY MELODIC", "TRIPLET FLOW", "BELL RAGE", "CLEAN POP", "RAP LEAD", "R&B SMOOTH", "SPACEY AD-LIBS"]
SECTIONS = [("Tune On", "TUNE"), ("Cleanup On", "CLEANUP"), ("Tone On", "TONE"), ("Dynamics On", "DYNAMICS"),
            ("Space On", "SPACE"), ("FX On", "FX")]
BIGS = [("Tune", "TUNE"), ("Clarity", "CLARITY"), ("Compression", "COMPRESSION"), ("Reverb", "REVERB"), ("Delay", "DELAY")]
QUICKS = [("More Tune", "MORE TUNE"), ("More Space", "MORE SPACE"), ("Brighter", "BRIGHTER"), ("Drier", "DRIER")]


def big_x(i):
    return int(MAIN[0] + MAIN[2] * (i + 0.5) / 5 - BIG / 2)


def chip_x(i):
    total = 6 * CHIP[0] + 5 * CHIP_GAP
    return int(MAIN[0] + (MAIN[2] - total) / 2 + i * (CHIP[0] + CHIP_GAP))


def quick_x(i):
    total = 4 * QUICK[0] + 3 * QUICK_GAP
    return int(MAIN[0] + (MAIN[2] - total) / 2 + i * (QUICK[0] + QUICK_GAP))


# ------------------------------------------------------------------------------------------------
def button(path, w, h, caption, on, rgb, size=15, lamp=False):
    """Glass key: dark when off, lit coloured face with glow when on. lamp=True adds a small LED dot."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    p, r = 3, 12
    if on:
        for i, a in ((3, 0.10), (1.5, 0.18)):
            K.rrect(cr, p - i, p - i, w - 2 * p + 2 * i, h - 2 * p + 2 * i, r + i); cr.set_source_rgba(*rgb, a); cr.fill()
    K.rrect(cr, p, p, w - 2 * p, h - 2 * p, r)
    g = cairo.LinearGradient(0, p, 0, h - p)
    if on:
        g.add_color_stop_rgb(0, *(min(1, c * 0.75 + 0.18) for c in rgb)); g.add_color_stop_rgb(1, *(c * 0.48 for c in rgb))
    else:
        g.add_color_stop_rgb(0, 0.17, 0.16, 0.19); g.add_color_stop_rgb(1, 0.08, 0.075, 0.09)
    cr.set_source(g); cr.fill_preserve()
    cr.set_source_rgba(*(rgb if on else (1, 1, 1)), 0.9 if on else 0.12); cr.set_line_width(1.3); cr.stroke()
    K.rrect(cr, p + 6, p + 2, w - 2 * p - 12, 1.5, 1); cr.set_source_rgba(1, 1, 1, 0.25 if on else 0.08); cr.fill()
    tx = w / 2
    if lamp:
        lx, ly = p + 16, h / 2
        if on:
            rg = cairo.RadialGradient(lx, ly, 0, lx, ly, 10); rg.add_color_stop_rgba(0, 1, 1, 1, 0.9); rg.add_color_stop_rgba(1, 1, 1, 1, 0)
            cr.set_source(rg); cr.arc(lx, ly, 10, 0, 2 * math.pi); cr.fill()
        cr.set_source_rgba(*((1, 1, 1) if on else (0.35, 0.33, 0.38)), 1); cr.arc(lx, ly, 4, 0, 2 * math.pi); cr.fill()
        tx += 9
    K.text(cr, caption, tx, h / 2 + size * 0.36, size, (0.08, 0.05, 0.07) if on else TEXT, 1 if on else 0.82, anchor="center", spacing=1.0)
    surf.write_to_png(path)


def knob(path, size, rgb, bipolar=False):
    K.knob_strip(path, size, rgb, bipolar=bipolar)


def background_vocal(path):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, 0.075, 0.06, 0.08); g.add_color_stop_rgb(1, 0.025, 0.02, 0.03)
    cr.set_source(g); cr.paint()
    for cx, cy, r, rgb, a in ((700, 330, 560, VIOLET, 0.10), (120, 600, 420, CORAL, 0.09), (1200, 40, 380, CORAL2, 0.06)):
        rg = cairo.RadialGradient(cx, cy, 0, cx, cy, r)
        rg.add_color_stop_rgba(0, *rgb, a); rg.add_color_stop_rgba(1, *rgb, 0)
        cr.set_source(rg); cr.paint()
    K.glass_panel(cr, *LEFT)
    K.glass_panel(cr, *MAIN)
    # logo
    cr.select_font_face(K.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(36)
    cr.move_to(LEFT[0] + 20, 62); cr.text_path("MELT VOCAL")
    g = cairo.LinearGradient(0, 30, 0, 64); g.add_color_stop_rgb(0, *CORAL2); g.add_color_stop_rgb(1, *CORAL)
    cr.set_source(g); cr.fill()
    K.text(cr, "VOCAL CHAIN", LEFT[0] + 22, 84, 11, MUTED, 1, spacing=3.0)
    K.text(cr, "PICK A VIBE", LEFT[0] + 22, VIBE_Y0 - 12, 12, CORAL2, 0.95, spacing=2.2)
    K.text(cr, "KEY", VIBE_X[0] + 2, MENU_Y - 10, 12, MUTED, 1, spacing=1.8)
    K.text(cr, "SCALE", VIBE_X[1] + 2, MENU_Y - 10, 12, MUTED, 1, spacing=1.8)
    for x in VIBE_X:
        K.inset_box(cr, x, MENU_Y, MENU[0], MENU[1], r=10, glow=VIOLET)
        cr.set_source_rgba(*VIOLET, 0.9); cr.move_to(x + MENU[0] - 26, MENU_Y + 21); cr.line_to(x + MENU[0] - 14, MENU_Y + 21)
        cr.line_to(x + MENU[0] - 20, MENU_Y + 30); cr.close_path(); cr.fill()
    for i, nm in enumerate(("OUTPUT", "MIX")):
        x = VIBE_X[i] + 2
        K.text(cr, nm, x, SMALL_Y - 10, 12, MUTED, 1, spacing=1.8)
        K.inset_box(cr, x + SMALL + 4, SMALL_Y + 22, 52, 36, r=8)
    # message screen
    x, y, w, h = SCREEN
    K.rrect(cr, x, y, w, h, 18)
    g = cairo.LinearGradient(0, y, 0, y + h); g.add_color_stop_rgb(0, 0.05, 0.03, 0.06); g.add_color_stop_rgb(1, 0.09, 0.06, 0.11)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(*CORAL, 0.45); cr.set_line_width(1.5); cr.stroke()
    cr.save(); K.rrect(cr, x, y, w, h, 18); cr.clip()
    for yy in range(int(y) + 3, int(y + h), 4):                # faint scan lines
        cr.set_source_rgba(1, 1, 1, 0.018); cr.rectangle(x, yy, w, 1); cr.fill()
    rg = cairo.RadialGradient(x + w / 2, y + h / 2, 0, x + w / 2, y + h / 2, w * 0.55)
    rg.add_color_stop_rgba(0, *CORAL, 0.10); rg.add_color_stop_rgba(1, *CORAL, 0); cr.set_source(rg); cr.paint()
    cr.restore()
    K.text(cr, "MELT VOCAL SAYS", x + 18, y + 22, 10, MUTED, 0.9, spacing=2.0)
    for (rx, ry, rw, rh), nm in zip(READ, ("TUNER", "COMP GR")):
        K.inset_box(cr, rx, ry, rw, rh, r=14, glow=VIOLET if nm == "TUNER" else CORAL)
        K.text(cr, nm, rx + rw / 2, ry + 22, 10, MUTED, 0.9, anchor="center", spacing=1.8)
    # big knob labels + value wells
    for i, (_, cap) in enumerate(BIGS):
        cx = big_x(i) + BIG / 2
        K.text(cr, cap, cx, BIG_Y - 12, 14, TEXT, 0.92, anchor="center", spacing=2.0)
        K.inset_box(cr, cx - 54, BIG_VAL_Y, 108, 38, r=10, glow=CORAL)
    K.text(cr, "QUICK", MAIN[0] + MAIN[2] / 2, QUICK_Y - 14, 12, MUTED, 1, anchor="center", spacing=3.0)
    cr.set_source_rgba(1, 1, 1, 0.06); cr.set_line_width(1)
    cr.move_to(MAIN[0] + 40, QUICK_Y - 36); cr.line_to(MAIN[0] + MAIN[2] - 40, QUICK_Y - 36); cr.stroke()
    K.text(cr, "MELTDOWN EMPIRE", MAIN[0] + MAIN[2] - 22, MAIN[1] + MAIN[3] - 14, 10, MUTED, 0.8, spacing=1.6, anchor="right")
    finish(surf, path, 4)


def background_detail(path, groups):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, 0.075, 0.06, 0.08); g.add_color_stop_rgb(1, 0.025, 0.02, 0.03)
    cr.set_source(g); cr.paint()
    for cx, cy, r, rgb, a in ((640, 320, 600, VIOLET, 0.08), (1180, 600, 360, CORAL, 0.07)):
        rg = cairo.RadialGradient(cx, cy, 0, cx, cy, r)
        rg.add_color_stop_rgba(0, *rgb, a); rg.add_color_stop_rgba(1, *rgb, 0)
        cr.set_source(rg); cr.paint()
    K.glass_panel(cr, 14, 10, 1252, 608)
    K.text(cr, "MELT VOCAL", 36, 46, 20, CORAL2, 1, spacing=1.0)
    K.text(cr, "DETAIL", 196, 46, 12, MUTED, 1, spacing=3.0)
    for ri, (title, items) in enumerate(groups):
        y = D_ROWS[ri]
        K.text(cr, title, 36, y + 14, 11, CORAL2, 0.9, spacing=2.4)
        for ci, (name, kind, cap) in enumerate(items):
            cx = D_COLS[ci] + DK / 2 + 60
            K.text(cr, cap, cx, y + 30, 12, TEXT, 0.9, anchor="center", spacing=1.6)
            if kind in ("knob", "knobB"):
                K.inset_box(cr, cx - 54, y + 42 + DK + 6, 108, 32, r=9)
            elif kind == "menu":
                K.inset_box(cr, cx - 80, y + 70, 160, 54, r=10, glow=VIOLET)
                cr.set_source_rgba(*VIOLET, 0.9); cr.move_to(cx + 52, y + 93); cr.line_to(cx + 64, y + 93); cr.line_to(cx + 58, y + 102)
                cr.close_path(); cr.fill()
        if ri < 2:
            cr.set_source_rgba(1, 1, 1, 0.05); cr.set_line_width(1); cr.move_to(36, D_ROWS[ri + 1] - 8); cr.line_to(1244, D_ROWS[ri + 1] - 8); cr.stroke()
    finish(surf, path, 5)


def finish(surf, path, seed):
    surf.write_to_png(path + ".tmp.png")
    img = cv2.imread(path + ".tmp.png"); os.remove(path + ".tmp.png")
    noise = np.random.default_rng(seed).normal(0, 1.5, img.shape).astype(np.float32)
    cv2.imwrite(path, np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])


DETAIL = [("CLEANUP + PITCH", [("Transpose", "knobB", "TRANSPOSE"), ("Low Cut", "knob", "LOW CUT"), ("Gate", "knob", "GATE"),
                               ("De-Ess", "knob", "DE-ESS")]),
          ("TONE", [("Warmth", "knobB", "WARMTH"), ("Grit", "knob", "GRIT"), ("Doubler", "knob", "DOUBLER"), ("Width", "knob", "WIDTH"),
                    ("Lo-Fi", "menu", "LO-FI")]),
          ("SPACE", [("Reverb Size", "knob", "ROOM SIZE"), ("Pre-Delay", "knob", "PRE-DELAY"), ("Delay Time", "menu", "DELAY TIME"),
                     ("Ping-Pong", "toggle", "PING-PONG")])]


# ------------------------------------------------------------------------------------------------
def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    background_vocal(os.path.join(OUT, "bg.jpg"))
    background_detail(os.path.join(OUT, "bg2.jpg"), DETAIL)
    knob(os.path.join(OUT, "k_big.png"), BIG, CORAL)
    knob(os.path.join(OUT, "k_small.png"), SMALL, VIOLET)
    knob(os.path.join(OUT, "k_smallB.png"), SMALL, VIOLET, True)
    knob(os.path.join(OUT, "k_det.png"), DK, CORAL)
    knob(os.path.join(OUT, "k_detB.png"), DK, CORAL, True)
    for i, cap in enumerate(VIBE_CAPS):
        for on in (True, False):
            button(os.path.join(OUT, "vibe%d_%s.png" % (i + 1, "on" if on else "off")), VIBE_BTN[0], VIBE_BTN[1], cap, on, CORAL, 12.5)
    for i, (_, cap) in enumerate(SECTIONS):
        for on in (True, False):
            button(os.path.join(OUT, "sec%d_%s.png" % (i, "on" if on else "off")), CHIP[0], CHIP[1], cap, on, VIOLET, 13, lamp=True)
    for i, (_, cap) in enumerate(QUICKS):
        for on in (True, False):
            button(os.path.join(OUT, "q%d_%s.png" % (i, "on" if on else "off")), QUICK[0], QUICK[1], cap, on, CORAL2, 16)
    for on in (True, False):
        button(os.path.join(OUT, "pp_%s.png" % ("on" if on else "off")), 160, 54, "PING-PONG", on, VIOLET, 14, lamp=True)

    def menu_def(w, h, size=24.0):
        kids = [K.focus(w, h, VIOLET), G.entry("value", "Label", K.label("Value", TEXT, size, "left verticallyCentred"),
                                               "14 4 %d %d" % (w - 46, h - 8), "No", "Show", "Always")]
        return G.component_definition(G.control_actions("menu overlay"), kids, "00000000")

    vk = [K.focus(VIBE_X[1] + VIBE_BTN[0] - VIBE_X[0], 3 * VIBE_DY + VIBE_BTN[1], CORAL, 0.0)]
    for i in range(8):
        bx = VIBE_X[i % 2] - VIBE_X[0]
        byy = (i // 2) * VIBE_DY
        vk.append(G.entry("v%d" % (i + 1), "Button", G.button_data("vibe%d_on.png" % (i + 1), "vibe%d_off.png" % (i + 1), i + 1, 9),
                          "%d %d %d %d" % (bx, byy, VIBE_BTN[0], VIBE_BTN[1]), "No", "Show", "Always"))
    defs = [("radioVibe", G.component_definition(G.control_actions("menu overlay", double_click=False), vk, "00000000")),
            ("knobBig", K.knob_def("k_big.png", BIG, CORAL, "knob overlay")),
            ("knobSmall", K.knob_def("k_small.png", SMALL, VIOLET, "knob overlay")),
            ("knobSmallB", K.knob_def("k_smallB.png", SMALL, VIOLET, "knob overlay bipolar")),
            ("knobDet", K.knob_def("k_det.png", DK, CORAL, "knob overlay")),
            ("knobDetB", K.knob_def("k_detB.png", DK, CORAL, "knob overlay bipolar")),
            ("menuL", menu_def(MENU[0], MENU[1])),
            ("menuD", menu_def(160, 54)),
            ("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), BGHEX)),
            ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), BGHEX)),
            ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), BGHEX))]

    def new_kids(bg):
        return [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", bg)),
                        "0 0 1280 628", "No", "Show", "Always")]

    def ctl(kids, name, comp, x, y, w, h):
        kids.append(G.entry(name, comp, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h),
                            "Yes", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def btn(kids, name, on, off, x, y, w, h):
        kids.append(G.entry(name, "Button", G.button_data(on, off, 1, 1), "%d %d %d %d" % (x, y, w, h),
                            "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def value_label(kids, name, x, y, w, h, rgb=TEXT, size=22.0, just="horizontallyCentred verticallyCentred", tag=""):
        kids.append(G.entry(name + " value" + tag, "Label", K.label("Value", rgb, size, just),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    # ---- VOCAL tab
    k1 = new_kids("bg.jpg")
    ctl(k1, "Vibe", "radioVibe", VIBE_X[0], VIBE_Y0, VIBE_X[1] + VIBE_BTN[0] - VIBE_X[0], 3 * VIBE_DY + VIBE_BTN[1])
    ctl(k1, "Key", "menuL", VIBE_X[0], MENU_Y, *MENU)
    ctl(k1, "Scale", "menuL", VIBE_X[1], MENU_Y, *MENU)
    ctl(k1, "Output", "knobSmallB", VIBE_X[0], SMALL_Y, SMALL, SMALL)
    ctl(k1, "Mix", "knobSmall", VIBE_X[1], SMALL_Y, SMALL, SMALL)
    value_label(k1, "Output", VIBE_X[0] + 2 + SMALL + 4, SMALL_Y + 22, 52, 36, TEXT, 15.0)
    value_label(k1, "Mix", VIBE_X[1] + 2 + SMALL + 4, SMALL_Y + 22, 52, 36, TEXT, 15.0)
    sx, sy, sw, sh = SCREEN
    value_label(k1, "Message", sx + 10, sy + 26, sw - 20, sh - 34, CORAL2, 46.0)
    rx, ry, rw, rh = READ[0]
    value_label(k1, "Note", rx, ry + 30, rw, 44, TEXT, 38.0)
    value_label(k1, "Cents", rx, ry + 72, rw, 26, MUTED, 15.0)
    rx, ry, rw, rh = READ[1]
    value_label(k1, "Comp GR", rx, ry + 34, rw, 56, (1.0, 0.62, 0.56), 26.0)
    for i, (name, _) in enumerate(SECTIONS):
        btn(k1, name, "sec%d_on.png" % i, "sec%d_off.png" % i, chip_x(i), CHIP_Y, *CHIP)
    for i, (name, _) in enumerate(BIGS):
        ctl(k1, name, "knobBig", big_x(i), BIG_Y, BIG, BIG)
        value_label(k1, name, big_x(i) + BIG / 2 - 54, BIG_VAL_Y, 108, 38, CORAL2, 22.0)
    for i, (name, _) in enumerate(QUICKS):
        btn(k1, name, "q%d_on.png" % i, "q%d_off.png" % i, quick_x(i), QUICK_Y, *QUICK)

    # ---- DETAIL tab
    k2 = new_kids("bg2.jpg")
    for ri, (_, items) in enumerate(DETAIL):
        y = D_ROWS[ri]
        for ci, (name, kind, _) in enumerate(items):
            cx = D_COLS[ci] + DK / 2 + 60
            if kind in ("knob", "knobB"):
                ctl(k2, name, "knobDet" if kind == "knob" else "knobDetB", cx - DK / 2, y + 42, DK, DK)
                value_label(k2, name, cx - 54, y + 42 + DK + 6, 108, 32, TEXT, 17.0)
            elif kind == "menu":
                ctl(k2, name, "menuD", cx - 80, y + 70, 160, 54)
            else:
                btn(k2, name, "pp_on.png", "pp_off.png", cx - 80, y + 70, 160, 54)

    repl = [G.obj(("key", by[n].handle), ("value", list(by[n].choices))) for n in ("Vibe", "Key", "Scale", "Lo-Fi", "Delay Time")]
    tab1_q = [(13, ["Tune", "Clarity", "Compression", "Reverb"]), (9, ["Delay", "Vibe", "Key", "Scale"]), (5, ["Output", "Mix"])]
    tab2_q = [(13, ["Transpose", "Low Cut", "Gate", "De-Ess"]), (9, ["Warmth", "Grit", "Doubler", "Width"]),
              (5, ["Reverb Size", "Pre-Delay", "Delay Time", "Lo-Fi"])]
    tabs = []
    for fn, (nm, kids, bounds) in enumerate((("VOCAL", k1, ["%d %d %d %d" % (MAIN[0] - 4, MAIN[1] - 4, MAIN[2] + 8, MAIN[3] + 8),
                                             "%d %d %d %d" % (LEFT[0] - 4, LEFT[1] - 4, LEFT[2] + 8, LEFT[3] + 8)]),
                             ("DETAIL", k2, ["%d %d %d %d" % (20, D_ROWS[r] - 6, 1240, 176) for r in range(3)]))):
        tabs.append(G.obj(("version", 1), ("tabName", nm), ("fnKeyIndex", fn), ("fnKeySubIndex", 0),
                          ("componentDefinition", G.component_definition([], kids, BGHEX)),
                          ("qlinkBoundsData", bounds)))
    page = G.obj(("version", 1),
                 ("componentDefinitions", G.obj(("version", 2), ("importFiles", []),
                                                ("localComponentDefinitions", [G.obj(("key", k), ("value", v)) for k, v in defs]))),
                 ("replacementStrings", repl),
                 ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
                 ("tabs", tabs))
    with open(os.path.join(OUT, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(G.obj(("pageData", page))) + "\n")

    def qmap(groups):
        return {start + i: by[n].index for start, names in groups for i, n in enumerate(names)}
    order = [13, 9, 5, 1, 14, 10, 6, 2, 15, 11, 7, 3, 16, 12, 8, 4]
    plist = [by[n].index for _, names in tab1_q for n in names]
    prog = {q: (plist[i] if i < len(plist) else -1) for i, q in enumerate(order)}
    maps = [G.obj(("Tab", t + 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                  ("Q-Links", G.Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))))
            for t, m in enumerate((qmap(tab1_q), qmap(tab2_q)))]
    ql = G.obj(("version", 4), ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", G.obj(("version", 4), ("map", maps))),
               ("Program Mode Q-Links", G.Obj(("Q-Link %d" % q, prog[q]) for q in range(1, 17))))
    with open(os.path.join(OUT, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(ql) + "\n")
    print("Melt Vocal skin written to", OUT)


if __name__ == "__main__":
    build()
