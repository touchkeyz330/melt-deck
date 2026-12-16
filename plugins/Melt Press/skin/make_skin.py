#!/usr/bin/env python3
"""Melt Press skin: black glass + gold. Gate fader beside an energy meter, a big COMP window where a gold
threshold line rides over the gain-reduction bar, and an output fader with L/R meters.

Writes plugins/Melt Press/skins/ (copied verbatim by build.py). Needs cairocffi, numpy, opencv.
Run from the SDK root after a build (needs build/params.json):  python "plugins/Melt Press/skin/make_skin.py"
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
GOLD = (0.96, 0.76, 0.36)
GOLD2 = (1.0, 0.90, 0.62)
RED = (0.92, 0.22, 0.20)
TEXT = (0.93, 0.93, 0.92)
MUTED = (0.60, 0.60, 0.62)

PLATE = (14, 10, 1252, 608)
FY, FH = 184, 372                     # fader / meter column top and height
FADER_W, FADER_FRAMES = 100, 65
CAP_W, CAP_H = 86, 54
GATE_X, ENERGY = 236, (190, FY, 30, FH)
GAIN_X = 966
OUTM = [(1086, FY, 14, FH), (1106, FY, 14, FH)]
METER_FRAMES = 61
WIN = (466, 176, 348, 388)
CW = (486, 190, 308, 360)             # comp meter + threshold handle area
COMP_FRAMES = 73                      # 0.5 dB steps over 36 dB
VAL_W, VAL_H, VAL_Y = 120, 40, 128
TITLE_Y = 118


def fy(v, h=FH, cap=CAP_H):
    """y of the cap centre for v 0..1 in a fader image of height h."""
    top, bot = cap / 2 + 4, h - cap / 2 - 4
    return bot - (bot - top) * v


def comp_y(v):
    """threshold / GR position in the comp window: v=1 (0 dB) at the top, v=0 (-36 dB) at the bottom."""
    return 14 + (CW[3] - 28) * (1 - v)


# ------------------------------------------------------------------------------------------------
def fader_strip(path):
    w, h = FADER_W, FH
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * FADER_FRAMES)
    cr = cairo.Context(surf)
    cx = w / 2
    for f in range(FADER_FRAMES):
        v = f / (FADER_FRAMES - 1)
        cy = fy(v)
        cr.save(); cr.translate(0, f * h)
        K.rrect(cr, cx - 6, 6, 12, h - 12, 6); cr.set_source_rgba(0, 0, 0, 0.85); cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1); cr.stroke()
        y0 = fy(0) + CAP_H / 2 - 2
        if y0 - cy > 2:
            g = cairo.LinearGradient(0, cy, 0, y0)
            g.add_color_stop_rgba(0, *GOLD, 0.95); g.add_color_stop_rgba(1, *GOLD, 0.35)
            K.rrect(cr, cx - 2, cy, 4, y0 - cy, 2); cr.set_source(g); cr.fill()
        for i in range(10, 0, -1):
            K.rrect(cr, cx - CAP_W / 2 + i * 0.5, cy - CAP_H / 2 + i * 1.2, CAP_W, CAP_H, 9); cr.set_source_rgba(0, 0, 0, 0.05); cr.fill()
        x0, y1 = cx - CAP_W / 2, cy - CAP_H / 2
        K.rrect(cr, x0, y1, CAP_W, CAP_H, 9)
        g = cairo.LinearGradient(0, y1, 0, y1 + CAP_H)
        g.add_color_stop_rgb(0, 0.30, 0.29, 0.27); g.add_color_stop_rgb(0.15, 0.10, 0.10, 0.10)
        g.add_color_stop_rgb(0.85, 0.06, 0.06, 0.06); g.add_color_stop_rgb(1, 0.24, 0.23, 0.21)
        cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(*GOLD, 0.55); cr.set_line_width(1.4); cr.stroke()
        for i in (-3, -2, -1, 1, 2, 3):
            y = cy + i * 6.5
            cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1); cr.move_to(x0 + 10, y - 0.7); cr.line_to(x0 + CAP_W - 10, y - 0.7); cr.stroke()
            cr.set_source_rgba(0, 0, 0, 0.5); cr.move_to(x0 + 10, y + 0.6); cr.line_to(x0 + CAP_W - 10, y + 0.6); cr.stroke()
        for wd, al in ((7, 0.12), (4, 0.25)):
            cr.set_line_width(wd); cr.set_source_rgba(*GOLD, al); cr.move_to(x0 + 5, cy); cr.line_to(x0 + CAP_W - 5, cy); cr.stroke()
        cr.set_line_width(2); cr.set_source_rgb(*GOLD2); cr.move_to(x0 + 5, cy); cr.line_to(x0 + CAP_W - 5, cy); cr.stroke()
        cr.restore()
    surf.write_to_png(path)


def vmeter_strip(path, w, h, frames, rgb_lo, rgb_hi, aligned=False):
    """Vertical bar meter, fills from the bottom (v 0..1). aligned=True follows the fader travel (fy) so the
    gate cap sits exactly on the level it will cut at."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    for f in range(frames):
        v = f / (frames - 1)
        cr.save(); cr.translate(0, f * h)
        K.rrect(cr, 0, 0, w, h, w / 2); cr.set_source_rgba(0, 0, 0, 0.75); cr.fill()
        if aligned:
            top, base = fy(v, h), h - 3
            bh = max(0.0, base - top) if v > 0.001 else 0.0
        else:
            bh = (h - 6) * v
        if bh > 1:
            g = cairo.LinearGradient(0, h, 0, 0)
            g.add_color_stop_rgb(0, *rgb_lo); g.add_color_stop_rgb(1, *rgb_hi)
            K.rrect(cr, 3, h - 3 - bh, w - 6, bh, (w - 6) / 2); cr.set_source(g); cr.fill()
            K.rrect(cr, 3 + (w - 6) * 0.2, h - 3 - bh + 2, (w - 6) * 0.2, max(0, bh - 4), 1); cr.set_source_rgba(1, 1, 1, 0.25); cr.fill()
        cr.restore()
    surf.write_to_png(path)


def gr_strip(path):
    """Comp gain reduction (-36..0): a red bar hanging from the top of the window."""
    w, h = CW[2], CW[3]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * COMP_FRAMES)
    cr = cairo.Context(surf)
    for f in range(COMP_FRAMES):
        v = f / (COMP_FRAMES - 1)
        cr.save(); cr.translate(0, f * h)
        K.rrect(cr, 0, 0, w, h, 18)
        g = cairo.LinearGradient(0, 0, 0, h)
        g.add_color_stop_rgb(0, 0.07, 0.075, 0.09); g.add_color_stop_rgb(1, 0.03, 0.03, 0.04)
        cr.set_source(g); cr.fill()
        for db in range(6, 36, 6):
            y = comp_y(1 - db / 36)
            cr.set_source_rgba(1, 1, 1, 0.07); cr.set_line_width(1); cr.move_to(14, y); cr.line_to(w - 14, y); cr.stroke()
        bot = comp_y(v)
        if bot - 14 > 1:
            for i, al in ((8, 0.06), (4, 0.12)):
                K.rrect(cr, 14 - i, 14 - i, w - 28 + 2 * i, bot - 14 + 2 * i, 10); cr.set_source_rgba(*RED, al); cr.fill()
            g = cairo.LinearGradient(0, 14, 0, bot)
            g.add_color_stop_rgb(0, 0.55, 0.08, 0.10); g.add_color_stop_rgb(1, *RED)
            K.rrect(cr, 14, 14, w - 28, bot - 14, 10); cr.set_source(g); cr.fill()
            cr.set_source_rgba(1, 0.75, 0.7, 0.8); cr.set_line_width(2); cr.move_to(22, bot - 1); cr.line_to(w - 22, bot - 1); cr.stroke()
        # glass
        K.rrect(cr, 3, 3, w - 6, h - 6, 16)
        g = cairo.LinearGradient(0, 0, w, 0)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.06); g.add_color_stop_rgba(0.4, 1, 1, 1, 0.0); g.add_color_stop_rgba(1, 1, 1, 1, 0.04)
        cr.set_source(g); cr.fill()
        cr.restore()
    surf.write_to_png(path)


def comp_handle_strip(path):
    """Threshold handle: a gold line across the window with a glowing pill in the middle (transparent elsewhere)."""
    w, h = CW[2], CW[3]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * COMP_FRAMES)
    cr = cairo.Context(surf)
    pw, ph = 120, 44
    for f in range(COMP_FRAMES):
        v = f / (COMP_FRAMES - 1)
        y = comp_y(v)
        cr.save(); cr.translate(0, f * h)
        for wd, al in ((10, 0.10), (6, 0.2)):
            cr.set_line_width(wd); cr.set_source_rgba(*GOLD, al); cr.move_to(4, y); cr.line_to(w - 4, y); cr.stroke()
        cr.set_line_width(3); cr.set_source_rgb(*GOLD); cr.move_to(4, y); cr.line_to(w - 4, y); cr.stroke()
        x0 = w / 2 - pw / 2
        for i, al in ((10, 0.08), (6, 0.16), (3, 0.3)):
            K.rrect(cr, x0 - i, y - ph / 2 - i, pw + 2 * i, ph + 2 * i, ph / 2 + i); cr.set_source_rgba(*GOLD, al); cr.fill()
        K.rrect(cr, x0, y - ph / 2, pw, ph, ph / 2)
        g = cairo.LinearGradient(0, y - ph / 2, 0, y + ph / 2)
        g.add_color_stop_rgb(0, 0.20, 0.19, 0.17); g.add_color_stop_rgb(1, 0.06, 0.06, 0.06)
        cr.set_source(g); cr.fill_preserve(); cr.set_source_rgb(*GOLD); cr.set_line_width(3); cr.stroke()
        for dx in (-14, 0, 14):
            cr.set_source_rgba(*GOLD2, 0.9); cr.arc(w / 2 + dx, y, 3.2, 0, 2 * math.pi); cr.fill()
        cr.restore()
    surf.write_to_png(path)


def background(path):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, 0.075, 0.07, 0.07); g.add_color_stop_rgb(1, 0.025, 0.025, 0.028)
    cr.set_source(g); cr.paint()
    for cx, cy, r, rgb, a in ((640, 330, 560, GOLD, 0.07), (120, 620, 380, RED, 0.06), (1180, 40, 360, GOLD2, 0.05)):
        rg = cairo.RadialGradient(cx, cy, 0, cx, cy, r)
        rg.add_color_stop_rgba(0, *rgb, a); rg.add_color_stop_rgba(1, *rgb, 0)
        cr.set_source(rg); cr.paint()
    K.glass_panel(cr, *PLATE, r=22)
    # logo
    cr.select_font_face(K.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(34)
    ext = cr.text_extents("MELT PRESS"); cr.move_to(640 - ext[4] / 2, 50); cr.text_path("MELT PRESS")
    g = cairo.LinearGradient(0, 20, 0, 52); g.add_color_stop_rgb(0, *GOLD2); g.add_color_stop_rgb(1, *GOLD)
    cr.set_source(g); cr.fill()
    K.text(cr, "VOCAL COMPRESSOR", 640, 72, 12, MUTED, 1, anchor="center", spacing=3.2)
    # column dividers
    for x in (410, 870):
        cr.set_source_rgba(1, 1, 1, 0.06); cr.set_line_width(1); cr.move_to(x, 110); cr.line_to(x, 600); cr.stroke()
    # titles + value wells
    for cx, name in ((GATE_X + FADER_W / 2 - 20, "GATE"), (640, "COMP"), (GAIN_X + FADER_W / 2 + 20, "GAIN")):
        K.text(cr, name, cx, TITLE_Y - 14, 15, TEXT, 0.95, anchor="center", spacing=2.6)
        K.inset_box(cr, cx - VAL_W / 2, VAL_Y, VAL_W, VAL_H, r=10, glow=GOLD)
    # gate scale (left of the energy meter): -80 (Inf) .. 0
    ex = ENERGY[0]
    for db in (0, -12, -24, -36, -48, -60, -72):
        y = FY + fy((db + 80) / 80)
        cr.set_source_rgba(1, 1, 1, 0.35); cr.set_line_width(1.2); cr.move_to(ex - 14, y); cr.line_to(ex - 4, y); cr.stroke()
        K.text(cr, str(-db) if db else "0", ex - 20, y + 5, 14, TEXT, 0.75, anchor="right", weight=cairo.FONT_WEIGHT_NORMAL)
    K.text(cr, "Inf", ex - 20, FY + fy(0) + 5, 14, TEXT, 0.55, anchor="right", weight=cairo.FONT_WEIGHT_NORMAL)
    K.text(cr, "ENERGY", ex - 46, 590, 12, MUTED, 1, spacing=1.8)
    K.inset_box(cr, ex + 34, 568, 96, 34, r=9)
    # comp window + scale
    x, y, w, h = WIN
    for i in range(10, 0, -1):
        K.rrect(cr, x - i * 0.4, y + i * 0.9, w + i * 0.8, h, 26); cr.set_source_rgba(0, 0, 0, 0.05); cr.fill()
    K.rrect(cr, x, y, w, h, 26)
    g = cairo.LinearGradient(0, y, 0, y + h); g.add_color_stop_rgb(0, 0.20, 0.19, 0.18); g.add_color_stop_rgb(1, 0.09, 0.09, 0.09)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(*GOLD, 0.35); cr.set_line_width(1.5); cr.stroke()
    for db in range(0, 37, 6):
        yy = CW[1] + comp_y(1 - db / 36)
        cr.set_source_rgba(1, 1, 1, 0.40); cr.set_line_width(1.2); cr.move_to(x - 16, yy); cr.line_to(x - 6, yy); cr.stroke()
        K.text(cr, str(db), x - 22, yy + 5, 14, TEXT, 0.75, anchor="right", weight=cairo.FONT_WEIGHT_NORMAL)
    K.text(cr, "REDUCTION", 600, 590, 12, MUTED, 1, anchor="right", spacing=1.8)
    K.inset_box(cr, 612, 568, 96, 34, r=9, glow=RED)
    # gain scale: +12 .. -24
    gx = GAIN_X
    for db in (12, 6, 0, -6, -12, -18, -24):
        yy = FY + fy((db + 24) / 36)
        cr.set_source_rgba(1, 1, 1, 0.35); cr.set_line_width(1.2); cr.move_to(gx - 14, yy); cr.line_to(gx - 4, yy); cr.stroke()
        K.text(cr, ("+%d" % db) if db > 0 else str(db), gx - 20, yy + 5, 14, TEXT, 0.75, anchor="right", weight=cairo.FONT_WEIGHT_NORMAL)
    K.text(cr, "L", OUTM[0][0] + 7, FY - 8, 11, MUTED, 1, anchor="center")
    K.text(cr, "R", OUTM[1][0] + 7, FY - 8, 11, MUTED, 1, anchor="center")
    K.text(cr, "OUTPUT", 1000, 590, 12, MUTED, 1, anchor="right", spacing=1.8)
    K.inset_box(cr, 1010, 568, 96, 34, r=9); K.inset_box(cr, 1112, 568, 96, 34, r=9)
    K.text(cr, "MELTDOWN EMPIRE", PLATE[0] + 30, PLATE[1] + 40, 10, MUTED, 0.8, spacing=1.6)
    surf.write_to_png(path + ".tmp.png")
    img = cv2.imread(path + ".tmp.png"); os.remove(path + ".tmp.png")
    noise = np.random.default_rng(8).normal(0, 1.5, img.shape).astype(np.float32)
    cv2.imwrite(path, np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])


# ------------------------------------------------------------------------------------------------
def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    background(os.path.join(OUT, "bg.jpg"))
    fader_strip(os.path.join(OUT, "fader.png"))
    vmeter_strip(os.path.join(OUT, "energy.png"), ENERGY[2], ENERGY[3], METER_FRAMES, (0.55, 0.40, 0.15), GOLD2, aligned=True)
    vmeter_strip(os.path.join(OUT, "outm.png"), OUTM[0][2], OUTM[0][3], METER_FRAMES, (0.55, 0.40, 0.15), GOLD2)
    gr_strip(os.path.join(OUT, "gr.png"))
    comp_handle_strip(os.path.join(OUT, "thresh.png"))

    def fader_def(img, frames, w, h, overlay):
        k = [K.focus(w, h, GOLD, 0.0), G.entry("fader", "Knob", G.knob_filmstrip_data(img, frames, "Vertical"), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
        return G.component_definition(G.control_actions(overlay), k, "00000000")

    defs = [("faderV", fader_def("fader.png", FADER_FRAMES, FADER_W, FH, "knob overlay")),
            ("faderGain", fader_def("fader.png", FADER_FRAMES, FADER_W, FH, "knob overlay bipolar")),
            ("compHandle", fader_def("thresh.png", COMP_FRAMES, CW[2], CW[3], "knob overlay")),
            ("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), "ff0c0b0b")),
            ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), "ff0c0b0b"))]

    kids = [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "bg.jpg")),
                    "0 0 1280 628", "No", "Show", "Always")]

    def film(name, image, frames, rect, param):
        kids.append(G.entry(name, "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", image),
                                                 ("numFrames", frames), ("handleName", "Data")),
                            "%d %d %d %d" % tuple(rect), "No", "Hide", "Always", remap=[("Data", by[param].handle)]))

    def ctl(name, comp, rect):
        kids.append(G.entry(name, comp, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % tuple(rect),
                            "Yes", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def value_label(param, rect, rgb=TEXT, size=22.0, nm=None):
        kids.append(G.entry((nm or param) + " value", "Label", K.label("Value", rgb, size, "horizontallyCentred verticallyCentred"),
                            "%d %d %d %d" % tuple(rect), "No", "Hide", "Always", remap=[("Data", by[param].handle)]))

    film("energy meter", "energy.png", METER_FRAMES, ENERGY, "Energy")
    ctl("Gate", "faderV", (GATE_X, FY, FADER_W, FH))
    film("gr meter", "gr.png", COMP_FRAMES, CW, "Comp GR")
    ctl("Comp", "compHandle", CW)
    film("out L", "outm.png", METER_FRAMES, OUTM[0], "Out L")
    film("out R", "outm.png", METER_FRAMES, OUTM[1], "Out R")
    ctl("Gain", "faderGain", (GAIN_X, FY, FADER_W, FH))
    gcx, ccx, ocx = GATE_X + FADER_W / 2 - 20, 640, GAIN_X + FADER_W / 2 + 20
    value_label("Gate", (gcx - VAL_W / 2, VAL_Y, VAL_W, VAL_H), GOLD2, 24.0)
    value_label("Comp", (ccx - VAL_W / 2, VAL_Y, VAL_W, VAL_H), GOLD2, 24.0)
    value_label("Gain", (ocx - VAL_W / 2, VAL_Y, VAL_W, VAL_H), GOLD2, 24.0)
    value_label("Energy", (ENERGY[0] + 34, 568, 96, 34), TEXT, 19.0)
    value_label("Comp GR", (612, 568, 96, 34), (1.0, 0.6, 0.55), 19.0)
    value_label("Out L", (1010, 568, 96, 34), TEXT, 19.0)
    value_label("Out R", (1112, 568, 96, 34), TEXT, 19.0)

    groups = [(13, ["Gate", "Comp", "Gain"])]
    tab = G.obj(("version", 1), ("tabName", "PRESS"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", G.component_definition([], kids, "ff0c0b0b")),
                ("qlinkBoundsData", ["%d %d %d %d" % (PLATE[0] + 6, 100, PLATE[2] - 12, 512)]))
    page = G.obj(("version", 1),
                 ("componentDefinitions", G.obj(("version", 2), ("importFiles", []),
                                                ("localComponentDefinitions", [G.obj(("key", k), ("value", v)) for k, v in defs]))),
                 ("replacementStrings", []),
                 ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
                 ("tabs", [tab]))
    with open(os.path.join(OUT, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(G.obj(("pageData", page))) + "\n")
    qmap = {start + i: by[n].index for start, names in groups for i, n in enumerate(names)}
    order = [13, 9, 5, 1, 14, 10, 6, 2, 15, 11, 7, 3, 16, 12, 8, 4]
    plist = [by[n].index for _, names in groups for n in names]
    prog = {q: (plist[i] if i < len(plist) else -1) for i, q in enumerate(order)}
    ql = G.obj(("version", 4), ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", G.obj(("version", 4), ("map", [
                   G.obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                         ("Q-Links", G.Obj(("Q-Link %d" % q, qmap.get(q, -1)) for q in range(1, 17))))]))),
               ("Program Mode Q-Links", G.Obj(("Q-Link %d" % q, prog[q]) for q in range(1, 17))))
    with open(os.path.join(OUT, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(ql) + "\n")
    print("Melt Press skin written to", OUT)


if __name__ == "__main__":
    build()
