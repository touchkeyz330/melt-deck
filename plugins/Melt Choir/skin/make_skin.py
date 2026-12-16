#!/usr/bin/env python3
"""Melt Choir skin: glass panels, choir-size selector, live 'choir' picture, variation knobs, spread.

Writes plugins/Melt Choir/skins/ (copied verbatim by build.py). Needs cairocffi, numpy, opencv.
Run from the SDK root:  python "plugins/Melt Choir/skin/make_skin.py"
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
import glasskit as K  # noqa: E402  (shared glass drawing helpers, from the Melt-Tune skin)

OUT = os.path.join(PROJ, "skins")
W, H = 1280, 628
MINT, VIOLET, AMBER, TEXT, MUTED = K.MINT, K.VIOLET, K.AMBER, K.TEXT, K.MUTED
SKY = (0.36, 0.72, 1.0)

MAIN = (16, 12, 920, 604)
SIDE = (952, 12, 312, 604)
SIZE_BTN = (96, 50, 8)                # w, h, gap
SIZE_Y = 60
CLOUD = (196, 120, 560, 120)
VAR_Y, VAR_S = 282, 150
VAR_X = [111, 401, 691]               # knob left edges (centres 186, 476, 766)
SPREAD_Y = 536
FADER = (150, SPREAD_Y, 320, 44)
SPREAD_DISP = (560, SPREAD_Y, 330, 44)
SIDE_KNOBS = [("Mix", 1046, 64, False), ("Low Cut", 1046, 256, False), ("Output", 1046, 448, True)]
SIDE_S = 124

def size_x(i):
    return 330 + i * (SIZE_BTN[0] + SIZE_BTN[2])

# ------------------------------------------------------------------------------------------------
def cloud_strip(path, w, h):
    counts = [2, 4, 8, 16, 32]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * 5)
    cr = cairo.Context(surf)
    rng = np.random.default_rng(3)
    jit = rng.normal(0, 1, (64, 2))
    for f, n in enumerate(counts):
        cr.save(); cr.translate(0, f * h); cr.rectangle(0, 0, w, h); cr.clip()
        rows = 1 if n <= 4 else (2 if n <= 8 else (3 if n <= 16 else 4))
        per = [n // rows + (1 if r < n % rows else 0) for r in range(rows)]
        k = 0
        for r in range(rows):
            m = per[r]
            span = w * (0.30 + 0.14 * r + 0.04 * rows)
            y = h * (0.20 + 0.52 * (r / max(1, rows - 1) if rows > 1 else 0.5))
            for j in range(m):
                x = w / 2 + (j - (m - 1) / 2) * (span / max(1, m - 1) if m > 1 else 0) + jit[k, 0] * 2
                yy = y + jit[k, 1] * 2 - 7 * math.cos((j - (m - 1) / 2) / max(1, m) * math.pi)
                t = j / max(1, m - 1)
                col = tuple(MINT[i] * (1 - t) + SKY[i] * t for i in range(3))
                rad = 8.5 - r * 1.1
                for g, al in ((3.0, 0.07), (2.0, 0.14), (1.4, 0.28)):
                    cr.arc(x, yy, rad * g, 0, 2 * math.pi); cr.set_source_rgba(*col, al); cr.fill()
                rg = cairo.RadialGradient(x - rad * 0.3, yy - rad * 0.3, 0, x, yy, rad)
                rg.add_color_stop_rgb(0, 1, 1, 1); rg.add_color_stop_rgb(1, *col)
                cr.arc(x, yy, rad, 0, 2 * math.pi); cr.set_source(rg); cr.fill()
                # shoulders
                cr.save(); cr.translate(x, yy + rad * 2.1); cr.scale(1.0, 0.55)
                cr.arc(0, 0, rad * 1.5, math.pi, 2 * math.pi); cr.restore()
                cr.set_source_rgba(*col, 0.55); cr.fill()
                k += 1
        cr.restore()
    surf.write_to_png(path)

def spread_strip(path, w, h, frames=101):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    for f in range(frames):
        v = f / (frames - 1)
        cr.save(); cr.translate(0, f * h)
        K.rrect(cr, 1, 1, w - 2, h - 2, 10)
        g = cairo.LinearGradient(0, 0, 0, h)
        g.add_color_stop_rgba(0, 0.02, 0.03, 0.04, 0.95); g.add_color_stop_rgba(1, 0.07, 0.08, 0.10, 0.95)
        cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1); cr.stroke()
        # stereo field glow
        cx = w / 2; half = (w / 2 - 40) * v
        lg = cairo.LinearGradient(cx - half - 30, 0, cx + half + 30, 0)
        lg.add_color_stop_rgba(0, *SKY, 0); lg.add_color_stop_rgba(0.5, *SKY, 0.22); lg.add_color_stop_rgba(1, *SKY, 0)
        cr.set_source(lg); cr.rectangle(cx - half - 30, 6, 2 * half + 60, h - 12); cr.fill()
        bw = 30
        for side in (-1, 1):
            x = cx + side * max(bw / 2 + 1, half) - bw / 2
            for i, al in ((4, 0.10), (2, 0.18)):
                K.rrect(cr, x - i, 8 - i, bw + 2 * i, h - 16 + 2 * i, 4); cr.set_source_rgba(*SKY, al); cr.fill()
            K.rrect(cr, x, 8, bw, h - 16, 3)
            g = cairo.LinearGradient(0, 8, 0, h - 8)
            g.add_color_stop_rgb(0, 0.75, 0.90, 1.0); g.add_color_stop_rgb(1, 0.20, 0.50, 0.85)
            cr.set_source(g); cr.fill()
        K.text(cr, "L", 12, h / 2 + 6, 15, MUTED, 0.9)
        K.text(cr, "R", w - 12, h / 2 + 6, 15, MUTED, 0.9, anchor="right")
        cr.restore()
    surf.write_to_png(path)

def fader_strip(path, w, h, frames=127):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    x0, x1 = 22, w - 22
    for f in range(frames):
        v = f / (frames - 1)
        cr.save(); cr.translate(0, f * h)
        cy = h / 2
        K.rrect(cr, x0 - 6, cy - 6, x1 - x0 + 12, 12, 6)
        cr.set_source_rgba(0, 0, 0, 0.6); cr.fill_preserve(); cr.set_source_rgba(1, 1, 1, 0.08); cr.set_line_width(1); cr.stroke()
        xv = x0 + (x1 - x0) * v
        if xv - x0 > 1:
            for i, al in ((4, 0.08), (2, 0.15)):
                K.rrect(cr, x0 - i, cy - 3 - i, xv - x0 + 2 * i, 6 + 2 * i, 3); cr.set_source_rgba(*SKY, al); cr.fill()
            K.rrect(cr, x0, cy - 3, xv - x0, 6, 3); cr.set_source_rgb(*SKY); cr.fill()
        # cap: glass puck with a bright centre line
        for i in range(6, 0, -1):
            K.rrect(cr, xv - 13 - i * 0.5, 4 + i * 0.6, 26 + i, h - 8, 7); cr.set_source_rgba(0, 0, 0, 0.06); cr.fill()
        K.rrect(cr, xv - 13, 3, 26, h - 6, 7)
        g = cairo.LinearGradient(0, 3, 0, h - 3)
        g.add_color_stop_rgb(0, 0.42, 0.46, 0.52); g.add_color_stop_rgb(1, 0.12, 0.13, 0.16)
        cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(1, 1, 1, 0.3); cr.set_line_width(1); cr.stroke()
        K.rrect(cr, xv - 2, 9, 4, h - 18, 2); cr.set_source_rgb(0.85, 0.95, 1.0); cr.fill()
        cr.restore()
    surf.write_to_png(path)

def background(path):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, W, H)
    g.add_color_stop_rgb(0, 0.03, 0.04, 0.06); g.add_color_stop_rgb(1, 0.02, 0.025, 0.04)
    cr.set_source(g); cr.paint()
    for cx, cy, r, rgb, a in ((420, 160, 560, SKY, 0.16), (1150, 520, 520, VIOLET, 0.15), (300, 620, 420, MINT, 0.10)):
        rg = cairo.RadialGradient(cx, cy, 0, cx, cy, r)
        rg.add_color_stop_rgba(0, *rgb, a); rg.add_color_stop_rgba(1, *rgb, 0)
        cr.set_source(rg); cr.paint()
    K.glass_panel(cr, *MAIN)
    K.glass_panel(cr, *SIDE)
    mx, my, mw, mh = MAIN
    # header
    K.text(cr, "CHOIR SIZE", 330 + (5 * SIZE_BTN[0] + 4 * SIZE_BTN[2]) / 2, SIZE_Y - 14, 13, MUTED, 1, anchor="center", spacing=1.8)
    # choir picture well
    cx, cy, cw, ch = CLOUD
    rg = cairo.RadialGradient(cx + cw / 2, cy + ch * 0.7, 0, cx + cw / 2, cy + ch * 0.7, cw * 0.6)
    rg.add_color_stop_rgba(0, *SKY, 0.10); rg.add_color_stop_rgba(1, *SKY, 0)
    cr.set_source(rg); cr.rectangle(cx - 40, cy - 10, cw + 80, ch + 30); cr.fill()
    # VARIATION title with rule lines
    ty = VAR_Y - 22
    tw = K.text(cr, "VARIATION", mx + mw / 2, ty + 6, 17, TEXT, 0.95, anchor="center", spacing=2.4)
    cr.set_source_rgba(1, 1, 1, 0.18); cr.set_line_width(1.5)
    for x0, x1 in ((mx + 40, mx + mw / 2 - tw / 2 - 18), (mx + mw / 2 + tw / 2 + 18, mx + mw - 40)):
        cr.move_to(x0, ty); cr.line_to(x1, ty); cr.stroke()
    for x, up in ((mx + 40, 1), (mx + mw - 40, 1)):
        cr.move_to(x, ty); cr.line_to(x, ty + 14); cr.stroke()
    # variation knobs: caption + value badge
    for x, name, rgb in zip(VAR_X, ("VIBRATO", "PITCH", "TIMING"), (VIOLET, MINT, AMBER)):
        K.inset_box(cr, x + VAR_S / 2 - 48, VAR_Y + VAR_S + 8, 96, 36, r=10, glow=rgb)
        K.text(cr, name, x + VAR_S / 2, VAR_Y + VAR_S + 70, 15, TEXT, 0.92, anchor="center", spacing=1.8)
    # spread row
    cr.set_source_rgba(1, 1, 1, 0.08); cr.set_line_width(1); cr.move_to(mx + 40, SPREAD_Y - 18); cr.line_to(mx + mw - 40, SPREAD_Y - 18); cr.stroke()
    K.text(cr, "STEREO", mx + 32, SPREAD_Y + 18, 13, MUTED, 1, spacing=1.6)
    K.text(cr, "SPREAD", mx + 32, SPREAD_Y + 36, 13, MUTED, 1, spacing=1.6)
    K.inset_box(cr, FADER[0] + FADER[2] + 10, SPREAD_Y + 4, 66, 36, r=9, glow=SKY)
    # side panel
    sx, sy, sw, sh = SIDE
    for name, kx, ky, _ in SIDE_KNOBS:
        K.text(cr, name.upper(), sx + 28, ky + 18, 13, MUTED, 1, spacing=1.6)
        K.inset_box(cr, sx + 22, ky + 64, 92, 36, r=10)
    K.text(cr, "MELTDOWN EMPIRE", sx + sw - 24, sy + sh - 14, 10, MUTED, 0.8, spacing=1.6, anchor="right")
    surf.write_to_png(path + ".tmp.png")
    img = cv2.imread(path + ".tmp.png"); os.remove(path + ".tmp.png")
    noise = np.random.default_rng(9).normal(0, 1.6, img.shape).astype(np.float32)
    cv2.imwrite(path, np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])

def logo_png(path):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 240, 44)
    cr = cairo.Context(surf)
    cr.select_font_face(K.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(28)
    cr.move_to(4, 32); cr.text_path("MELT CHOIR")
    g = cairo.LinearGradient(0, 8, 0, 34)
    g.add_color_stop_rgb(0, 1, 1, 1); g.add_color_stop_rgb(1, *SKY)
    cr.set_source(g); cr.fill()
    surf.write_to_png(path)

# ------------------------------------------------------------------------------------------------
def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    background(os.path.join(OUT, "bg.jpg"))
    logo_png(os.path.join(OUT, "logo.png"))
    cloud_strip(os.path.join(OUT, "choir.png"), CLOUD[2], CLOUD[3])
    spread_strip(os.path.join(OUT, "spread.png"), SPREAD_DISP[2], SPREAD_DISP[3])
    fader_strip(os.path.join(OUT, "fader.png"), FADER[2], FADER[3])
    for name, rgb in (("vib", VIOLET), ("pitch", MINT), ("timing", AMBER)):
        K.knob_strip(os.path.join(OUT, "knob_%s.png" % name), VAR_S, rgb)
    K.knob_strip(os.path.join(OUT, "knob_side.png"), SIDE_S, SKY)
    K.knob_strip(os.path.join(OUT, "knob_side_bi.png"), SIDE_S, SKY, bipolar=True)
    for i, lab in enumerate(("2", "4", "8", "16", "32")):
        for on in (True, False):
            K.button_png(os.path.join(OUT, "size%d_%s.png" % (i, "on" if on else "off")), SIZE_BTN[0], SIZE_BTN[1], lab, on, SKY, "rect", 20)

    defs = [("knobVib", K.knob_def("knob_vib.png", VAR_S, VIOLET, "knob overlay")),
            ("knobPitch", K.knob_def("knob_pitch.png", VAR_S, MINT, "knob overlay")),
            ("knobTiming", K.knob_def("knob_timing.png", VAR_S, AMBER, "knob overlay")),
            ("knobSide", K.knob_def("knob_side.png", SIDE_S, SKY, "knob overlay")),
            ("knobSideBi", K.knob_def("knob_side_bi.png", SIDE_S, SKY, "knob overlay bipolar"))]
    # spread fader: a film-strip knob dragged sideways
    fk = [K.focus(FADER[2], FADER[3], SKY, 0.0),
          G.entry("fader", "Knob", G.knob_filmstrip_data("fader.png", 127, "Horizontal"), "0 0 %d %d" % (FADER[2], FADER[3]), "No", "Show", "Always")]
    defs.append(("faderSpread", G.component_definition(G.control_actions("knob overlay"), fk, "00000000")))
    total = 5 * SIZE_BTN[0] + 4 * SIZE_BTN[2]
    sk = [K.focus(total, SIZE_BTN[1], SKY, 0.0)]
    for i in range(5):
        sk.append(G.entry("b%d" % i, "Button", G.button_data("size%d_on.png" % i, "size%d_off.png" % i, i, 5),
                          "%d 0 %d %d" % (i * (SIZE_BTN[0] + SIZE_BTN[2]), SIZE_BTN[0], SIZE_BTN[1]), "No", "Show", "Always"))
    defs.append(("radioSize", G.component_definition(G.control_actions("menu overlay", double_click=False), sk, "00000000")))
    defs += [("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), "ff07090c")),
             ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), "ff07090c")),
             ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), "ff07090c"))]

    kids = [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "bg.jpg")),
                    "0 0 1280 628", "No", "Show", "Always"),
            G.entry("logo", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "logo.png")),
                    "%d %d 240 44" % (MAIN[0] + 24, MAIN[1] + 14), "No", "Show", "Always")]

    def ctl(name, comp, x, y, w, h):
        kids.append(G.entry(name, comp, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h),
                            "Yes", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def value_label(name, x, y, w, h, rgb=TEXT, size=24.0):
        kids.append(G.entry(name + " value", "Label", K.label("Value", rgb, size, "horizontallyCentred verticallyCentred"),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    ctl("Choir Size", "radioSize", size_x(0), SIZE_Y, total, SIZE_BTN[1])
    kids.append(G.entry("choir picture", "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", "choir.png"),
                                                        ("numFrames", 5), ("handleName", "Data")),
                        "%d %d %d %d" % CLOUD, "No", "Hide", "Always", remap=[("Data", by["Choir Size"].handle)]))
    for x, name, comp, rgb in zip(VAR_X, ("Vibrato", "Pitch", "Timing"), ("knobVib", "knobPitch", "knobTiming"), (VIOLET, MINT, AMBER)):
        ctl(name, comp, x, VAR_Y, VAR_S, VAR_S)
        value_label(name, x + VAR_S // 2 - 48, VAR_Y + VAR_S + 8, 96, 36, rgb, 26.0)
    ctl("Stereo Spread", "faderSpread", *FADER)
    value_label("Stereo Spread", FADER[0] + FADER[2] + 10, SPREAD_Y + 4, 66, 36, SKY, 22.0)
    kids.append(G.entry("spread picture", "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", "spread.png"),
                                                         ("numFrames", 101), ("handleName", "Data")),
                        "%d %d %d %d" % SPREAD_DISP, "No", "Hide", "Always", remap=[("Data", by["Stereo Spread"].handle)]))
    sx = SIDE[0]
    for name, kx, ky, bi in SIDE_KNOBS:
        ctl(name, "knobSideBi" if bi else "knobSide", kx + 40, ky + 30, SIDE_S, SIDE_S)
        value_label(name, sx + 22, ky + 64, 92, 36, TEXT, 22.0)

    repl = [G.obj(("key", by["Choir Size"].handle), ("value", list(by["Choir Size"].choices)))]
    groups = [(13, ["Vibrato", "Pitch", "Timing", "Stereo Spread"]), (9, ["Choir Size", "Mix", "Low Cut", "Output"])]
    tab = G.obj(("version", 1), ("tabName", "CHOIR"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", G.component_definition([], kids, "ff07090c")),
                ("qlinkBoundsData", ["24 %d 904 %d" % (VAR_Y - 40, SPREAD_Y + 52 - (VAR_Y - 40)),
                                     "%d %d %d %d" % (SIDE[0] - 4, SIDE[1] - 4, SIDE[2] + 8, SIDE[3] + 8)]))
    page = G.obj(("version", 1),
                 ("componentDefinitions", G.obj(("version", 2), ("importFiles", []),
                                                ("localComponentDefinitions", [G.obj(("key", k), ("value", v)) for k, v in defs]))),
                 ("replacementStrings", repl),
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
    print("Melt Choir skin written to", OUT)

if __name__ == "__main__":
    build()
