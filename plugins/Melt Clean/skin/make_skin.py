#!/usr/bin/env python3
"""Melt Clean skin: console-style faceplate - one tall CLEAN fader and a big NOISE REMOVED meter.

Writes plugins/Melt Clean/skins/ (copied verbatim by build.py). Needs cairocffi, numpy, opencv.
Run from the SDK root after a build (needs build/params.json):  python "plugins/Melt Clean/skin/make_skin.py"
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
CYAN = (0.25, 0.85, 1.0)
TEXT = (0.92, 0.94, 0.96)
MUTED = (0.62, 0.66, 0.70)

PLATE = (14, 10, 1252, 608)
WELL = (452, 34, 330, 560)
METER = (570, 92, 94, 420)            # x, y, w, h of the bar
METER_FRAMES = 61                     # 0.5 dB steps over 30 dB (420 x 61 stays under the image-height limit)
METER_VAL = (549, 532, 136, 44)
FADER = (930, 36, 200, 500)           # knob film strip covering the whole travel
FADER_FRAMES = 65
CAP_H = 92
FADER_VAL = (962, 552, 136, 44)


def travel(v):
    """y (inside the fader image) of the cap centre for value v 0..1."""
    top, bot = CAP_H / 2 + 6, FADER[3] - CAP_H / 2 - 6
    return bot - (bot - top) * v


def brushed(w, h, seed, base, spread):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, 1, (h // 2, w // 2)).astype(np.float32)
    n = cv2.blur(n, (61, 1))
    n = cv2.resize(n, (w, h), interpolation=cv2.INTER_LINEAR)
    n = n / (np.abs(n).max() + 1e-6)
    return np.clip(base + spread * n, 0, 255)


# ------------------------------------------------------------------------------------------------
def fader_strip(path):
    w, h = FADER[2], FADER[3]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * FADER_FRAMES)
    cr = cairo.Context(surf)
    cx = w / 2
    for f in range(FADER_FRAMES):
        v = f / (FADER_FRAMES - 1)
        cy = travel(v)
        cr.save(); cr.translate(0, f * h)
        # slot
        K.rrect(cr, cx - 9, 8, 18, h - 16, 9)
        cr.set_source_rgba(0, 0, 0, 0.85); cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1); cr.stroke()
        # cyan glow in the slot below the cap: how hard it's cleaning
        if v > 0.005:
            y0 = travel(0) + CAP_H / 2 - 4
            for i, al in ((7, 0.06), (4, 0.12)):
                K.rrect(cr, cx - 3 - i, cy, 6 + 2 * i, y0 - cy, 3 + i); cr.set_source_rgba(*CYAN, al); cr.fill()
            g = cairo.LinearGradient(0, cy, 0, y0)
            g.add_color_stop_rgba(0, *CYAN, 0.95); g.add_color_stop_rgba(1, *CYAN, 0.35)
            K.rrect(cr, cx - 3, cy, 6, y0 - cy, 3); cr.set_source(g); cr.fill()
        # cap shadow (falls down-right)
        for i in range(12, 0, -1):
            K.rrect(cr, cx - 66 + i * 0.8, cy - CAP_H / 2 + i * 1.6, 132, CAP_H, 10)
            cr.set_source_rgba(0, 0, 0, 0.045); cr.fill()
        # cap body
        x0, y0 = cx - 66, cy - CAP_H / 2
        K.rrect(cr, x0, y0, 132, CAP_H, 10)
        g = cairo.LinearGradient(0, y0, 0, y0 + CAP_H)
        g.add_color_stop_rgb(0, 0.34, 0.36, 0.40); g.add_color_stop_rgb(0.12, 0.13, 0.14, 0.16)
        g.add_color_stop_rgb(0.5, 0.06, 0.065, 0.075); g.add_color_stop_rgb(0.88, 0.12, 0.13, 0.15); g.add_color_stop_rgb(1, 0.30, 0.32, 0.36)
        cr.set_source(g); cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.22); cr.set_line_width(1.2); cr.stroke()
        # grip ridges
        for i in range(-5, 6):
            if i == 0:
                continue
            y = cy + i * 6.6
            cr.set_source_rgba(1, 1, 1, 0.12); cr.set_line_width(1); cr.move_to(x0 + 10, y - 0.8); cr.line_to(x0 + 122, y - 0.8); cr.stroke()
            cr.set_source_rgba(0, 0, 0, 0.55); cr.move_to(x0 + 10, y + 0.6); cr.line_to(x0 + 122, y + 0.6); cr.stroke()
        # glowing centre line
        for wd, al in ((8, 0.10), (5, 0.22)):
            cr.set_line_width(wd); cr.set_source_rgba(*CYAN, al); cr.move_to(x0 + 6, cy); cr.line_to(x0 + 126, cy); cr.stroke()
        cr.set_line_width(2.2); cr.set_source_rgb(*CYAN); cr.move_to(x0 + 6, cy); cr.line_to(x0 + 126, cy); cr.stroke()
        # top sheen
        g = cairo.LinearGradient(0, y0, 0, y0 + 16)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.25); g.add_color_stop_rgba(1, 1, 1, 1, 0)
        K.rrect(cr, x0 + 2, y0 + 2, 128, 14, 8); cr.set_source(g); cr.fill()
        cr.restore()
    surf.write_to_png(path)


def meter_strip(path):
    """Noise Removed, -30..0 dB: the bar hangs from the top and grows down as more noise is taken out."""
    w, h = METER[2], METER[3]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * METER_FRAMES)
    cr = cairo.Context(surf)
    for f in range(METER_FRAMES):
        v = f / (METER_FRAMES - 1)      # 1 = 0 dB (nothing removed), 0 = -30 dB
        depth = 1 - v
        cr.save(); cr.translate(0, f * h)
        K.rrect(cr, 0, 0, w, h, 12)
        g = cairo.LinearGradient(0, 0, w, 0)
        g.add_color_stop_rgb(0, 0.02, 0.025, 0.03); g.add_color_stop_rgb(0.5, 0.06, 0.07, 0.08); g.add_color_stop_rgb(1, 0.02, 0.025, 0.03)
        cr.set_source(g); cr.fill()
        ix, iy, iw, ih = 10, 10, w - 20, h - 20
        if depth > 0.002:
            bh = ih * depth
            for i, al in ((6, 0.07), (3, 0.14)):
                K.rrect(cr, ix - i, iy - i, iw + 2 * i, bh + 2 * i, 6); cr.set_source_rgba(*CYAN, al); cr.fill()
            g = cairo.LinearGradient(ix, 0, ix + iw, 0)
            g.add_color_stop_rgb(0, 0.10, 0.55, 0.75); g.add_color_stop_rgb(0.45, 0.55, 0.93, 1.0); g.add_color_stop_rgb(1, 0.10, 0.55, 0.75)
            K.rrect(cr, ix, iy, iw, bh, 5); cr.set_source(g); cr.fill()
            # glassy highlight stripe
            K.rrect(cr, ix + iw * 0.18, iy + 3, iw * 0.16, max(0, bh - 6), 3); cr.set_source_rgba(1, 1, 1, 0.22); cr.fill()
        # glass cover over the whole tube
        K.rrect(cr, 4, 4, w - 8, h - 8, 9)
        g = cairo.LinearGradient(0, 0, w, 0)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.10); g.add_color_stop_rgba(0.3, 1, 1, 1, 0.02); g.add_color_stop_rgba(1, 1, 1, 1, 0.06)
        cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(1, 1, 1, 0.18); cr.set_line_width(1.2); cr.stroke()
        cr.restore()
    surf.write_to_png(path)


def background(path):
    # brushed gunmetal plate (numpy/opencv), then the engraving in cairo
    base = brushed(W, H, 4, 58, 10)
    yy = np.linspace(0, 1, H)[:, None]
    base = base * (1.08 - 0.35 * yy)                       # light from above
    img = np.dstack([base * 1.07, base * 1.0, base * 0.95]).clip(0, 255).astype(np.uint8)   # OpenCV is B,G,R: cool gunmetal
    cv2.imwrite(path + ".tex.png", img)
    surf = cairo.ImageSurface.create_from_png(path + ".tex.png"); os.remove(path + ".tex.png")
    cr = cairo.Context(surf)
    # vignette + plate border
    rg = cairo.RadialGradient(W * 0.55, H * 0.35, 100, W * 0.55, H * 0.4, 900)
    rg.add_color_stop_rgba(0, 0, 0, 0, 0); rg.add_color_stop_rgba(1, 0, 0, 0, 0.55)
    cr.set_source(rg); cr.paint()
    K.rrect(cr, *PLATE, 18); cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1.5); cr.stroke()
    K.rrect(cr, PLATE[0] + 3, PLATE[1] + 3, PLATE[2] - 6, PLATE[3] - 6, 16); cr.set_source_rgba(0, 0, 0, 0.5); cr.set_line_width(2); cr.stroke()
    # screws
    for sx, sy in ((36, 32), (W - 36, 32), (36, H - 32), (W - 36, H - 32)):
        g = cairo.RadialGradient(sx - 2, sy - 2, 0, sx, sy, 8)
        g.add_color_stop_rgb(0, 0.75, 0.77, 0.80); g.add_color_stop_rgb(1, 0.20, 0.21, 0.23)
        cr.arc(sx, sy, 7.5, 0, 2 * math.pi); cr.set_source(g); cr.fill()
        cr.set_source_rgba(0, 0, 0, 0.7); cr.set_line_width(1.6); cr.move_to(sx - 4.5, sy + 2); cr.line_to(sx + 4.5, sy - 2); cr.stroke()
    # ---- left: name plate
    cr.select_font_face(K.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    for word, y, size in (("MELT", 150, 78), ("CLEAN", 236, 78)):
        cr.set_font_size(size)
        cr.move_to(72, y + 2); cr.text_path(word); cr.set_source_rgba(0, 0, 0, 0.55); cr.fill()
        cr.move_to(70, y); cr.text_path(word)
        g = cairo.LinearGradient(0, y - size * 0.75, 0, y)
        g.add_color_stop_rgb(0, 0.98, 0.99, 1.0); g.add_color_stop_rgb(1, 0.62, 0.66, 0.72)
        cr.set_source(g); cr.fill()
    cr.set_source_rgb(*CYAN); K.rrect(cr, 72, 262, 56, 4, 2); cr.fill()
    K.text(cr, "NOISE SUPPRESSOR", 72, 298, 19, TEXT, 0.95, spacing=3.0)
    for i, line in enumerate(("Push the fader up until the hiss,",
                              "hum or room tone is gone.",
                              "It learns the noise by itself.")):
        K.text(cr, line, 72, 352 + i * 28, 17, MUTED, 0.95, weight=cairo.FONT_WEIGHT_NORMAL)
    K.text(cr, "MELTDOWN EMPIRE", 72, 566, 12, MUTED, 0.85, spacing=2.4)
    # ---- meter well
    x, y, w, h = WELL
    for i in range(10, 0, -1):
        K.rrect(cr, x - i * 0.4, y + i * 0.8, w + i * 0.8, h, 16); cr.set_source_rgba(0, 0, 0, 0.05); cr.fill()
    K.rrect(cr, x, y, w, h, 16)
    g = cairo.LinearGradient(0, y, 0, y + h)
    g.add_color_stop_rgb(0, 0.10, 0.11, 0.12); g.add_color_stop_rgb(1, 0.05, 0.055, 0.06)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1.2); cr.stroke()
    K.text(cr, "NOISE REMOVED", x + w / 2, y + 36, 13, MUTED, 1, anchor="center", spacing=2.2)
    mx, my, mw, mh = METER
    for db in range(0, 31, 3):
        ty = my + 10 + (mh - 20) * db / 30
        major = db % 6 == 0
        for side in (-1, 1):
            xa = mx - 10 if side < 0 else mx + mw + 10
            xb = xa + side * (16 if major else 9)
            cr.set_source_rgba(1, 1, 1, 0.55 if major else 0.28); cr.set_line_width(1.4)
            cr.move_to(xa, ty); cr.line_to(xb, ty); cr.stroke()
            if major:
                s = "0" if db == 0 else "-%d" % db
                K.text(cr, s, xb + side * 10, ty + 5, 14, TEXT, 0.8, anchor="right" if side < 0 else "left", weight=cairo.FONT_WEIGHT_NORMAL)
    K.inset_box(cr, *METER_VAL, r=10, glow=CYAN)
    K.text(cr, "dB", METER_VAL[0] + METER_VAL[2] + 8, METER_VAL[1] + 28, 13, MUTED, 0.9)
    # ---- fader scale
    fx, fy, fw, fh = FADER
    cx = fx + fw / 2
    for val in range(0, 101, 5):
        ty = fy + travel(val / 100)
        major = val % 10 == 0
        for side in (-1, 1):
            xa = cx + side * 80
            xb = xa + side * (26 if major else 14)
            cr.set_source_rgba(1, 1, 1, 0.55 if major else 0.25); cr.set_line_width(1.6 if major else 1.1)
            cr.move_to(xa, ty); cr.line_to(xb, ty); cr.stroke()
            if major:
                K.text(cr, str(val), xb + side * 10, ty + 6, 17, TEXT, 0.85, anchor="right" if side < 0 else "left", weight=cairo.FONT_WEIGHT_NORMAL)
    K.inset_box(cr, *FADER_VAL, r=10, glow=CYAN)
    K.text(cr, "CLEAN", FADER_VAL[0] - 14, FADER_VAL[1] + 28, 14, MUTED, 1, anchor="right", spacing=2.0)
    surf.write_to_png(path + ".tmp.png")
    img = cv2.imread(path + ".tmp.png"); os.remove(path + ".tmp.png")
    cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 93])


# ------------------------------------------------------------------------------------------------
def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    background(os.path.join(OUT, "bg.jpg"))
    fader_strip(os.path.join(OUT, "fader.png"))
    meter_strip(os.path.join(OUT, "meter.png"))

    fk = [K.focus(FADER[2], FADER[3], CYAN, 0.0),
          G.entry("fader", "Knob", G.knob_filmstrip_data("fader.png", FADER_FRAMES, "Vertical"), "0 0 %d %d" % (FADER[2], FADER[3]),
                  "No", "Show", "Always")]
    defs = [("faderClean", G.component_definition(G.control_actions("knob overlay"), fk, "00000000")),
            ("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), "ff0c0e10"))]

    kids = [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "bg.jpg")),
                    "0 0 1280 628", "No", "Show", "Always"),
            G.entry("meter", "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", "meter.png"),
                                            ("numFrames", METER_FRAMES), ("handleName", "Data")),
                    "%d %d %d %d" % METER, "No", "Hide", "Always", remap=[("Data", by["Noise Removed"].handle)]),
            G.entry("meter value", "Label", K.label("Value", CYAN, 24.0, "horizontallyCentred verticallyCentred"),
                    "%d %d %d %d" % METER_VAL, "No", "Hide", "Always", remap=[("Data", by["Noise Removed"].handle)]),
            G.entry("Clean", "faderClean", G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % FADER,
                    "Yes", "Hide", "Always", remap=[("Data", by["Clean"].handle)]),
            G.entry("Clean value", "Label", K.label("Value", CYAN, 24.0, "horizontallyCentred verticallyCentred"),
                    "%d %d %d %d" % FADER_VAL, "No", "Hide", "Always", remap=[("Data", by["Clean"].handle)])]

    tab = G.obj(("version", 1), ("tabName", "CLEAN"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", G.component_definition([], kids, "ff0c0e10")),
                ("qlinkBoundsData", ["%d %d %d %d" % (FADER[0] - 70, FADER[1] - 6, FADER[2] + 140, FADER[3] + 64)]))
    page = G.obj(("version", 1),
                 ("componentDefinitions", G.obj(("version", 2), ("importFiles", []),
                                                ("localComponentDefinitions", [G.obj(("key", k), ("value", v)) for k, v in defs]))),
                 ("replacementStrings", []),
                 ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
                 ("tabs", [tab]))
    with open(os.path.join(OUT, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(G.obj(("pageData", page))) + "\n")
    # first Q-Link of the top bank works the fader
    qmap = {13: by["Clean"].index}
    prog = {q: (by["Clean"].index if q == 13 else -1) for q in range(1, 17)}
    ql = G.obj(("version", 4), ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", G.obj(("version", 4), ("map", [
                   G.obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                         ("Q-Links", G.Obj(("Q-Link %d" % q, qmap.get(q, -1)) for q in range(1, 17))))]))),
               ("Program Mode Q-Links", G.Obj(("Q-Link %d" % q, prog[q]) for q in range(1, 17))))
    with open(os.path.join(OUT, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(ql) + "\n")
    print("Melt Clean skin written to", OUT)


if __name__ == "__main__":
    build()
