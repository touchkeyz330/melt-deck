#!/usr/bin/env python3
"""Melt EQ4 skin: graphite faceplate with ember accents. Original artwork (no third-party names, logos or trade dress).

One page: five band knobs (SUB 10 Hz, 40 Hz, 160 Hz, 650 Hz, 2.5 kHz shelf) with dB scales, the AIR section
(frequency buttons + AIR GAIN), and a bottom strip with IN/OUT, input/output meters, PEAK / SIGNAL lights, LEVEL TRIM.

Writes plugins/Melt EQ4/skins/ (copied verbatim by build.py). Run from the SDK root after a build:
    python "plugins/Melt EQ4/skin/make_skin.py"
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
EMBER = (1.0, 0.47, 0.14)
EMBER2 = (1.0, 0.70, 0.42)
IVORY = (0.95, 0.92, 0.86)
MUTED = (0.62, 0.60, 0.58)
BGHEX = "ff101012"

BANDS = [("SUB", "10 Hz", "bell", -4.5), ("LOW", "40 Hz", "bell", -4.5), ("LOW MID", "160 Hz", "bell", -4.5),
         ("MID", "650 Hz", "bell", -4.5), ("HIGH", "2.5 kHz", "shelf", -8.0)]
KN = 132
BX0, BDX = 46, 178            # band columns
KY = 178                       # knob top
VAL_Y = KY + KN + 34
AIRX, AIRW = 946, 316
AIR_BTN = (68, 38)
AIRK = 100
AIR_KY = 266
STRIP_Y = 452
METER_X, METER_W, METER_H = 262, 520, 22
A0, A1 = math.radians(135), math.radians(405)    # glasskit knob travel


def surface(w, h):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    return s, cairo.Context(s)


def finish(surf, path, seed):
    surf.write_to_png(path + ".tmp.png")
    img = cv2.imread(path + ".tmp.png"); os.remove(path + ".tmp.png")
    noise = np.random.default_rng(seed).normal(0, 1.6, img.shape).astype(np.float32)
    cv2.imwrite(path, np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])


def button(path, w, h, caption, on, rgb=EMBER, size=14):
    surf, cr = surface(w, h)
    p, r = 2, 8
    if on:
        K.rrect(cr, 0, 0, w, h, r + 2); cr.set_source_rgba(*rgb, 0.18); cr.fill()
    K.rrect(cr, p, p, w - 2 * p, h - 2 * p, r)
    g = cairo.LinearGradient(0, p, 0, h - p)
    if on:
        g.add_color_stop_rgb(0, *(min(1, c * 0.9 + 0.08) for c in rgb)); g.add_color_stop_rgb(1, *(c * 0.6 for c in rgb))
    else:
        g.add_color_stop_rgb(0, 0.19, 0.19, 0.20); g.add_color_stop_rgb(1, 0.10, 0.10, 0.11)
    cr.set_source(g); cr.fill_preserve()
    cr.set_source_rgba(*(rgb if on else (1, 1, 1)), 0.95 if on else 0.10); cr.set_line_width(1.2); cr.stroke()
    K.text(cr, caption, w / 2, h / 2 + size * 0.36, size, (0.08, 0.05, 0.03) if on else IVORY, 1 if on else 0.85, anchor="center", spacing=0.5)
    surf.write_to_png(path)


def inout_button(path, w, h, on):
    surf, cr = surface(w, h)
    K.rrect(cr, 2, 2, w - 4, h - 4, 12)
    g = cairo.LinearGradient(0, 0, 0, h); g.add_color_stop_rgb(0, 0.20, 0.20, 0.21); g.add_color_stop_rgb(1, 0.09, 0.09, 0.10)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(1, 1, 1, 0.12); cr.set_line_width(1.2); cr.stroke()
    lx, ly = 30, h / 2
    if on:
        rg = cairo.RadialGradient(lx, ly, 0, lx, ly, 18); rg.add_color_stop_rgba(0, *EMBER, 0.6); rg.add_color_stop_rgba(1, *EMBER, 0)
        cr.set_source(rg); cr.arc(lx, ly, 18, 0, 2 * math.pi); cr.fill()
    cr.set_source_rgba(*(EMBER2 if on else (0.30, 0.28, 0.27)), 1); cr.arc(lx, ly, 7, 0, 2 * math.pi); cr.fill()
    K.text(cr, "IN" if on else "OUT", 64, h / 2 + 7, 19, IVORY if on else MUTED, 1)
    surf.write_to_png(path)


def led_strip(path, rgb, label):
    """2-frame strip: off, on"""
    d = 30
    surf, cr = surface(d, d * 2)
    for f in range(2):
        c = d / 2; y = f * d + c
        if f:
            rg = cairo.RadialGradient(c, y, 0, c, y, c); rg.add_color_stop_rgba(0, *rgb, 0.7); rg.add_color_stop_rgba(1, *rgb, 0)
            cr.set_source(rg); cr.arc(c, y, c, 0, 2 * math.pi); cr.fill()
        cr.set_source_rgba(*(rgb if f else tuple(x * 0.25 for x in rgb)), 1); cr.arc(c, y, 6, 0, 2 * math.pi); cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.5 if f else 0.08); cr.arc(c - 2, y - 2, 2, 0, 2 * math.pi); cr.fill()
    surf.write_to_png(path)


def meter_png(path, lit):
    n = 40
    surf, cr = surface(METER_W, METER_H)
    sw = METER_W / n
    for i in range(n):
        t = i / (n - 1)
        rgb = (0.25, 0.85, 0.35) if t < 0.66 else ((1.0, 0.82, 0.15) if t < 0.88 else (1.0, 0.25, 0.18))
        a = 1.0 if lit else 0.13
        K.rrect(cr, i * sw + 1.5, 2, sw - 3, METER_H - 4, 2); cr.set_source_rgba(*rgb, a); cr.fill()
    surf.write_to_png(path)


def band_icon(cr, x, y, kind):
    cr.set_source_rgba(*EMBER2, 0.9); cr.set_line_width(2.2); cr.set_line_cap(cairo.LINE_CAP_ROUND)
    w = 30
    if kind == "bell":
        cr.move_to(x - w / 2, y)
        for i in range(41):
            t = i / 40; xx = x - w / 2 + t * w
            cr.line_to(xx, y - 7 * math.exp(-((t - 0.5) / 0.18) ** 2))
    elif kind == "shelf":
        cr.move_to(x - w / 2, y)
        for i in range(41):
            t = i / 40; xx = x - w / 2 + t * w
            cr.line_to(xx, y - 7 / (1 + math.exp(-(t - 0.5) * 12)))
    cr.stroke()


def knob_scale(cr, cx, cy, r, ticks, labels):
    for v in [i / 20 for i in range(21)]:
        a = A0 + v * (A1 - A0)
        major = any(abs(v - lv) < 1e-6 for lv, _ in labels)
        r1, r2 = r + 6, r + (14 if major else 10)
        cr.set_source_rgba(*(IVORY if major else MUTED), 0.9 if major else 0.55); cr.set_line_width(2.0 if major else 1.2)
        cr.move_to(cx + r1 * math.cos(a), cy + r1 * math.sin(a)); cr.line_to(cx + r2 * math.cos(a), cy + r2 * math.sin(a)); cr.stroke()
    for v, s in labels:
        a = A0 + v * (A1 - A0); rr = r + 28
        K.text(cr, s, cx + rr * math.cos(a), cy + rr * math.sin(a) + 5, 13, IVORY, 0.85, anchor="center")


def background(path):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, 0.085, 0.085, 0.09); g.add_color_stop_rgb(1, 0.035, 0.035, 0.04)
    cr.set_source(g); cr.paint()
    # header
    cr.select_font_face(K.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(40)
    cr.move_to(34, 58); cr.text_path("MELT"); cr.set_source_rgb(*IVORY); cr.fill()
    cr.move_to(34 + 122, 58); cr.text_path("EQ4"); gg = cairo.LinearGradient(0, 24, 0, 60)
    gg.add_color_stop_rgb(0, *EMBER2); gg.add_color_stop_rgb(1, *EMBER); cr.set_source(gg); cr.fill()
    K.text(cr, "SIX-BAND AIR EQUALIZER", 262, 56, 12, MUTED, 1, spacing=2.6)
    K.text(cr, "MELTDOWN EMPIRE", W - 34, 56, 12, MUTED, 0.9, anchor="right", spacing=2.2)
    cr.set_source_rgba(*EMBER, 0.75); cr.rectangle(34, 78, W - 68, 2); cr.fill()
    # faceplate
    K.glass_panel(cr, 22, 94, 904, 344, r=18)
    K.glass_panel(cr, AIRX - 10, 94, AIRW + 20, 344, r=18)
    for i, (name, hz, kind, cut) in enumerate(BANDS):
        cx = BX0 + i * BDX + KN / 2
        K.text(cr, name, cx, 120, 15, IVORY, 0.95, anchor="center", spacing=1.8)
        band_icon(cr, cx - 34, 141, kind)
        K.text(cr, hz, cx + 12, 141, 13, EMBER2, 0.95, anchor="center", spacing=0.8)
        cut_s = "%.1f" % cut if cut != int(cut) else "%d" % cut
        knob_scale(cr, cx, KY + KN / 2, KN / 2, 21, [(0.0, cut_s), (0.5, "0"), (0.8, "+9"), (1.0, "+15")])
        K.inset_box(cr, cx - 62, VAL_Y, 124, 32, r=8, glow=EMBER)
    # air section
    ax = AIRX + AIRW / 2
    K.text(cr, "AIR", ax, 124, 17, IVORY, 0.95, anchor="center", spacing=3.0)
    K.text(cr, "BOOST SHELF", ax, 144, 11, EMBER2, 0.9, anchor="center", spacing=1.8)
    K.text(cr, "GAIN", ax, AIR_KY + AIRK + 28, 11, MUTED, 1, anchor="center", spacing=1.8)
    akx, aky = ax, AIR_KY + AIRK / 2
    knob_scale(cr, akx, aky, AIRK / 2, 21, [(0.0, "0"), (0.2, "2"), (0.4, "4"), (0.6, "6"), (0.8, "8"), (1.0, "10")])
    K.inset_box(cr, ax - 56, AIR_KY + AIRK + 36, 112, 28, r=8, glow=EMBER)
    # bottom strip
    K.glass_panel(cr, 22, STRIP_Y, W - 44, H - STRIP_Y - 16, r=16)
    K.text(cr, "IN", METER_X - 14, STRIP_Y + 56, 13, MUTED, 1, anchor="right", spacing=1.4)
    K.text(cr, "OUT", METER_X - 14, STRIP_Y + 104, 13, MUTED, 1, anchor="right", spacing=1.4)
    for yy in (STRIP_Y + 40, STRIP_Y + 88):
        K.rrect(cr, METER_X - 4, yy - 4, METER_W + 8, METER_H + 8, 6); cr.set_source_rgb(0.03, 0.03, 0.035); cr.fill()
    for k, s in enumerate(("-48", "-24", "-12", "-6", "0", "+6")):
        db = [-48, -24, -12, -6, 0, 6][k]
        x = METER_X + (db + 48) / 54 * METER_W
        K.text(cr, s, x, STRIP_Y + 140, 10, MUTED, 0.8, anchor="center")
    K.text(cr, "PEAK", 876, STRIP_Y + 58, 12, MUTED, 1, spacing=1.4)
    K.text(cr, "SIGNAL", 876, STRIP_Y + 106, 12, MUTED, 1, spacing=1.4)
    K.text(cr, "LEVEL TRIM", 1120, STRIP_Y + 150, 11, MUTED, 1, anchor="center", spacing=1.6)
    K.inset_box(cr, 1166, STRIP_Y + 46, 84, 30, r=8)
    finish(surf, path, 21)


AIR_FREQS = ["OFF", "2.5k", "5k", "10k", "15k", "20k", "40k"]


def air_button_pos(i):
    # row 1: OFF 2.5k 5k 10k ; row 2: 15k 20k 40k
    row = 0 if i < 4 else 1
    col = i if i < 4 else i - 4
    n = 4 if row == 0 else 3
    total = n * AIR_BTN[0] + (n - 1) * 8
    x0 = AIRX + (AIRW - total) / 2 - AIRX
    return x0 + col * (AIR_BTN[0] + 8), row * (AIR_BTN[1] + 8)


def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    background(os.path.join(OUT, "bg.jpg"))
    K.knob_strip(os.path.join(OUT, "k_band.png"), KN, EMBER, True)
    K.knob_strip(os.path.join(OUT, "k_air.png"), AIRK, EMBER)
    K.knob_strip(os.path.join(OUT, "k_trim.png"), 76, EMBER, True)
    for on in (True, False):
        s = "on" if on else "off"
        for i, f in enumerate(AIR_FREQS):
            button(os.path.join(OUT, "af%d_%s.png" % (i, s)), *AIR_BTN, f, on, EMBER, 14)
        inout_button(os.path.join(OUT, "inout_%s.png" % s), 150, 64, on)
    led_strip(os.path.join(OUT, "led_peak.png"), (1.0, 0.22, 0.16), "PEAK")
    led_strip(os.path.join(OUT, "led_sig.png"), (0.30, 0.95, 0.40), "SIGNAL")
    meter_png(os.path.join(OUT, "meter_on.png"), True)
    meter_png(os.path.join(OUT, "meter_off.png"), False)

    defs = [("knobBand", K.knob_def("k_band.png", KN, EMBER, "knob overlay bipolar")),
            ("knobAir", K.knob_def("k_air.png", AIRK, EMBER, "knob overlay")),
            ("knobTrim", K.knob_def("k_trim.png", 76, EMBER, "knob overlay bipolar")),
            ("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), BGHEX)),
            ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), BGHEX)),
            ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), BGHEX))]
    kids = []
    for i in range(7):
        x, y = air_button_pos(i)
        kids.append(G.entry("a%d" % i, "Button", G.button_data("af%d_on.png" % i, "af%d_off.png" % i, i, 7),
                            "%d %d %d %d" % (x, y, *AIR_BTN), "No", "Show", "Always"))
    defs.append(("radioAir", G.component_definition(G.control_actions("menu overlay", double_click=False), kids, "00000000")))

    def ctl(kids, name, comp, x, y, w, h):
        kids.append(G.entry(name, comp, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h),
                            "Yes", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def value(kids, name, x, y, w, h, rgb=IVORY, size=19.0):
        kids.append(G.entry(name + " value", "Label", K.label("Value", rgb, size, "horizontallyCentred verticallyCentred"),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def film(name, x, y, w, h, file, frames, param):
        return G.entry(name, "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", file),
                                            ("numFrames", frames), ("handleName", "Data")),
                       "%d %d %d %d" % (x, y, w, h), "No", "Show", "Always", remap=[("Data", "Parameter %d" % param)])

    def meter(name, x, y, param):
        h_ = "Parameter %d" % param
        return G.entry(name, "Meter", G.obj(("version", 3), ("direction", "Right"), ("invert", False),
                                            ("inactiveImage", "meter_off.png"), ("peakImage", "meter_on.png"), ("rmsImage", "meter_on.png"),
                                            ("peakHandle", h_), ("rmsHandle", h_), ("peakHoldHandle", h_),
                                            ("peakHoldSize", 1), ("peakHoldColour", "00000000")),
                       "%d %d %d %d" % (x, y, METER_W, METER_H), "No", "Show", "Always")

    k = [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "bg.jpg")),
                 "0 0 %d %d" % (W, H), "No", "Show", "Always")]
    for i, nm in enumerate(["Sub", "40 Hz", "160 Hz", "650 Hz", "2.5 kHz"]):
        x = BX0 + i * BDX
        ctl(k, nm, "knobBand", x, KY, KN, KN)
        value(k, nm, x + KN / 2 - 62, VAL_Y, 124, 32, EMBER2, 19.0)
    ax0 = air_button_pos(0)
    ctl(k, "Air Freq", "radioAir", AIRX, 160, AIRW, 2 * AIR_BTN[1] + 8)
    ctl(k, "Air Gain", "knobAir", AIRX + AIRW / 2 - AIRK / 2, AIR_KY, AIRK, AIRK)
    value(k, "Air Gain", AIRX + AIRW / 2 - 56, AIR_KY + AIRK + 36, 112, 28, EMBER2, 18.0)
    k.append(G.entry("In", "Button", G.button_data("inout_on.png", "inout_off.png", 1, 1), "%d %d 150 64" % (52, STRIP_Y + 40),
                     "No", "Hide", "Always", remap=[("Data", by["In"].handle)]))
    k.append(meter("meterIn", METER_X, STRIP_Y + 40, by["Meter In"].index))
    k.append(meter("meterOut", METER_X, STRIP_Y + 88, by["Meter Out"].index))
    k.append(film("peak", 836, STRIP_Y + 38, 30, 30, "led_peak.png", 2, by["Peak"].index))
    k.append(film("signal", 836, STRIP_Y + 86, 30, 30, "led_sig.png", 2, by["Signal"].index))
    ctl(k, "Level Trim", "knobTrim", 1082, STRIP_Y + 26, 76, 76)
    value(k, "Level Trim", 1166, STRIP_Y + 46, 84, 30, IVORY, 16.0)

    repl = [G.obj(("key", by["Air Freq"].handle), ("value", list(by["Air Freq"].choices)))]
    q = [(13, ["Sub", "40 Hz", "160 Hz", "650 Hz"]), (9, ["2.5 kHz", "Air Gain", "Air Freq", "Level Trim"]), (5, ["In"])]
    tabs = [G.obj(("version", 1), ("tabName", "EQ4"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                  ("componentDefinition", G.component_definition([], k, BGHEX)),
                  ("qlinkBoundsData", ["22 94 904 344", "%d 94 %d 344" % (AIRX - 10, AIRW + 20), "22 %d %d %d" % (STRIP_Y, W - 44, H - STRIP_Y - 16)]))]
    page = G.obj(("version", 1),
                 ("componentDefinitions", G.obj(("version", 2), ("importFiles", []),
                                                ("localComponentDefinitions", [G.obj(("key", a), ("value", b)) for a, b in defs]))),
                 ("replacementStrings", repl),
                 ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
                 ("tabs", tabs))
    with open(os.path.join(OUT, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(G.obj(("pageData", page))) + "\n")
    m = {start + i: by[n].index for start, names in q for i, n in enumerate(names)}
    order = [13, 9, 5, 1, 14, 10, 6, 2, 15, 11, 7, 3, 16, 12, 8, 4]
    plist = [by[n].index for _, names in q for n in names]
    prog = {qq: (plist[i] if i < len(plist) else -1) for i, qq in enumerate(order)}
    maps = [G.obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                  ("Q-Links", G.Obj(("Q-Link %d" % qq, m.get(qq, -1)) for qq in range(1, 17))))]
    ql = G.obj(("version", 4), ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", G.obj(("version", 4), ("map", maps))),
               ("Program Mode Q-Links", G.Obj(("Q-Link %d" % qq, prog[qq]) for qq in range(1, 17))))
    with open(os.path.join(OUT, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(ql) + "\n")
    print("Melt EQ4 skin written to", OUT)


if __name__ == "__main__":
    build()
