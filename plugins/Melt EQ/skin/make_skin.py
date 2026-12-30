#!/usr/bin/env python3
"""Melt EQ skin: near-black studio glass with a gold curve. Two tabs. Original artwork.

EQ     - the graph: the analyzer's shape and the EQ curve's shape, both made of Meter widgets (they fill smoothly to any
         height; the SDK has no line drawing), frequency zones (Sub ... High), a dot per band, and the selected band's
         draggable node (an XY pad on Freq x Node Y, one per band colour, shown only for the selected band);
         dB scale that follows Range; L/R output meters. Below: band select, On, Shape, FREQ / GAIN / Q,
         Slope, Stereo, Output, Gain Scale. Top: A/B, Copy, Analyzer, Range.
BANDS  - all six bands side by side: On, Shape, Freq, Gain, Q, Slope, Stereo.

Writes plugins/Melt EQ/skins/ (copied verbatim by build.py). Run from the SDK root after a build:
    python "plugins/Melt EQ/skin/make_skin.py"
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
GOLD = (1.0, 0.76, 0.10)
GOLD2 = (1.0, 0.88, 0.45)
TEXT = (0.93, 0.93, 0.94)
MUTED = (0.58, 0.58, 0.62)
BGHEX = "ff0b0b0d"
BAND_RGB = [(1.0, 0.84, 0.25), (1.0, 0.30, 0.36), (0.30, 0.72, 1.0), (0.78, 0.42, 1.0), (0.24, 0.86, 0.52), (0.22, 0.88, 0.88)]

# graph
GX, GY, GW, GH = 12, 60, 1200, 380
FRAMES = 86                      # 86 x 380 px = 32680 px, under the MPC's 32767 px image limit
NCOL, NSPEC = 120, 200
NLINE, LDOT = 640, 11            # the curve line: XY-pad dots spread along the curve
CW, SW = GW // NCOL, GW // NSPEC
MX, MW = 1222, 20                # meters
DOT, NODE = 22, 40               # band dot, selected node

# parameter indices (must match MeltEQ.cpp)
P_OUT, P_SEL, P_SON, P_SSHAPE, P_SFREQ, P_SGAIN, P_SQ, P_SSLOPE, P_SPLACE, P_NODEY = range(10)
P_ANLZ, P_RANGE, P_GSCALE, P_AB, P_COPY = range(10, 15)
P_BAND0 = 15
P_CURVE0 = P_BAND0 + 42          # boost columns
P_CUT0 = P_CURVE0 + NCOL          # cut columns
P_SPEC0 = P_CUT0 + NCOL
P_LX0 = P_SPEC0 + NSPEC           # line dot x
P_LY0 = P_LX0 + NLINE             # line dot y
P_MARK0 = P_LY0 + NLINE
P_METER_L = P_MARK0 + 6
P_METER_R = P_METER_L + 1
F_ON, F_SHAPE, F_FREQ, F_GAIN, F_Q, F_SLOPE, F_PLACE = range(7)


def bp(b, f):
    return P_BAND0 + 7 * b + f


def ypx(db, rng):
    return GY + GH / 2 - db / (2 * rng) * GH


# ------------------------------------------------------------------------------------------------ drawing helpers
def surface(w, h):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    return s, cairo.Context(s)


def button(path, w, h, caption, on, rgb, size=14, dot=None):
    surf, cr = surface(w, h)
    p, r = 2, 9
    if on:
        K.rrect(cr, p - 2, p - 2, w - 2 * p + 4, h - 2 * p + 4, r + 2); cr.set_source_rgba(*rgb, 0.16); cr.fill()
    K.rrect(cr, p, p, w - 2 * p, h - 2 * p, r)
    g = cairo.LinearGradient(0, p, 0, h - p)
    if on:
        g.add_color_stop_rgb(0, *(min(1, c * 0.85 + 0.1) for c in rgb)); g.add_color_stop_rgb(1, *(c * 0.55 for c in rgb))
    else:
        g.add_color_stop_rgb(0, 0.16, 0.16, 0.18); g.add_color_stop_rgb(1, 0.085, 0.085, 0.095)
    cr.set_source(g); cr.fill_preserve()
    cr.set_source_rgba(*(rgb if on else (1, 1, 1)), 0.95 if on else 0.10); cr.set_line_width(1.2); cr.stroke()
    tx = w / 2
    if dot is not None:          # a coloured dot before the caption (band buttons)
        cr.set_source_rgba(*dot, 1); cr.arc(p + 15, h / 2, 6, 0, 2 * math.pi); cr.fill()
        tx += 8
    K.text(cr, caption, tx, h / 2 + size * 0.36, size, (0.06, 0.05, 0.04) if on else TEXT, 1 if on else 0.85, anchor="center", spacing=0.6)
    surf.write_to_png(path)


def power_button(path, size, on):
    surf, cr = surface(size, size)
    c = size / 2
    K.rrect(cr, 2, 2, size - 4, size - 4, 12)
    g = cairo.LinearGradient(0, 0, 0, size); g.add_color_stop_rgb(0, 0.15, 0.15, 0.17); g.add_color_stop_rgb(1, 0.07, 0.07, 0.08)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(*(GOLD if on else (1, 1, 1)), 0.9 if on else 0.12); cr.set_line_width(1.4); cr.stroke()
    rgb = GOLD if on else (0.35, 0.35, 0.38)
    if on:
        rg = cairo.RadialGradient(c, c, 0, c, c, size * 0.45); rg.add_color_stop_rgba(0, *GOLD, 0.25); rg.add_color_stop_rgba(1, *GOLD, 0)
        cr.set_source(rg); cr.paint()
    cr.set_source_rgba(*rgb, 1); cr.set_line_width(size * 0.075); cr.set_line_cap(cairo.LINE_CAP_ROUND)
    rr = size * 0.22
    cr.arc(c, c + 2, rr, -math.pi / 2 + 0.6, 3 * math.pi / 2 - 0.6); cr.stroke()
    cr.move_to(c, c - rr - 2); cr.line_to(c, c + 1); cr.stroke()
    surf.write_to_png(path)


def dot_png(path, d, rgb, num, ring=False):
    surf, cr = surface(d, d)
    c = d / 2
    if ring:      # the selected node: glow + white ring
        rg = cairo.RadialGradient(c, c, 0, c, c, c); rg.add_color_stop_rgba(0, *rgb, 0.55); rg.add_color_stop_rgba(1, *rgb, 0)
        cr.set_source(rg); cr.paint()
        cr.set_source_rgba(*rgb, 1); cr.arc(c, c, d * 0.24, 0, 2 * math.pi); cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.95); cr.set_line_width(2.5); cr.arc(c, c, d * 0.24, 0, 2 * math.pi); cr.stroke()
    else:
        cr.set_source_rgba(0, 0, 0, 0.55); cr.arc(c, c + 1, d * 0.45, 0, 2 * math.pi); cr.fill()
        cr.set_source_rgba(*rgb, 1); cr.arc(c, c, d * 0.40, 0, 2 * math.pi); cr.fill()
        K.text(cr, str(num), c, c + d * 0.17, d * 0.46, (0.05, 0.05, 0.05), 1, anchor="center")
    surf.write_to_png(path)


def strip(path, w, frames, draw):
    """vertical film strip, frame k (0..frames-1) drawn by draw(cr, k, frame_top)"""
    surf, cr = surface(w, GH * frames)
    for k in range(frames):
        cr.save(); cr.rectangle(0, k * GH, w, GH); cr.clip()
        draw(cr, k, k * GH)
        cr.restore()
    surf.write_to_png(path)


def fill_png(path, w, h, rgb, a_far, a_near, near_bottom):
    """a column of fill for a Meter: brighter away from the 0 dB line (or the floor), fainter near it"""
    surf, cr = surface(w, h)
    g = cairo.LinearGradient(0, 0, 0, h)
    if near_bottom:
        g.add_color_stop_rgba(0, *rgb, a_far); g.add_color_stop_rgba(1, *rgb, a_near)
    else:
        g.add_color_stop_rgba(0, *rgb, a_near); g.add_color_stop_rgba(1, *rgb, a_far)
    cr.rectangle(0, 0, w, h); cr.set_source(g); cr.fill()
    surf.write_to_png(path)


def line_dot(path, d):
    """one piece of the curve line: a SOLID round core (no fade, so overlapping pieces read as one unbroken line)
    with a faint glow outside it"""
    surf, cr = surface(d, d)
    c = d / 2
    rg = cairo.RadialGradient(c, c, 3.4, c, c, c)
    rg.add_color_stop_rgba(0.0, *GOLD, 0.30); rg.add_color_stop_rgba(1.0, *GOLD, 0.0)
    cr.set_source(rg); cr.arc(c, c, c, 0, 2 * math.pi); cr.fill()
    cr.set_source_rgba(1.0, 0.86, 0.34, 1.0); cr.arc(c, c, 3.6, 0, 2 * math.pi); cr.fill()
    surf.write_to_png(path)


def blank_png(path, w, h):
    surf, cr = surface(w, h)
    surf.write_to_png(path)


ZONES = [(20, 60, "SUB"), (60, 250, "LOW"), (250, 500, "LOW MID"), (500, 2000, "MID"), (2000, 6000, "HIGH MID"), (6000, 20000, "HIGH")]


def meter_strip(path):
    def draw(cr, k, top):
        h = k / (FRAMES - 1) * GH
        g = cairo.LinearGradient(0, top, 0, top + GH)
        g.add_color_stop_rgb(0, 1.0, 0.25, 0.2); g.add_color_stop_rgb(0.1, 1.0, 0.82, 0.1); g.add_color_stop_rgb(0.35, 0.65, 0.9, 0.2)
        g.add_color_stop_rgb(1, 0.15, 0.65, 0.25)
        cr.set_source_rgba(1, 1, 1, 0.05); cr.rectangle(2, top, MW / 2 - 3, GH); cr.fill()
        if h > 0:
            cr.rectangle(2, top + GH - h, MW / 2 - 3, h); cr.set_source(g); cr.fill()
    strip(path, MW // 2, FRAMES, draw)


def db_scale(path):
    """two frames: the dB labels for the 12 dB and 30 dB ranges"""
    surf, cr = surface(44, GH * 2)
    for f, rng in enumerate((12, 30)):
        step = 3 if rng == 12 else 6
        for db in range(-rng + step, rng, step):
            y = f * GH + GH / 2 - db / (2 * rng) * GH
            s = ("+%d" % db) if db > 0 else str(db)
            K.text(cr, s, 40, y + 4.5, 12, GOLD2 if db == 0 else (0.85, 0.72, 0.35), 0.9 if db == 0 else 0.65, anchor="right")
    surf.write_to_png(path)


def finish(surf, path, seed):
    surf.write_to_png(path + ".tmp.png")
    img = cv2.imread(path + ".tmp.png"); os.remove(path + ".tmp.png")
    noise = np.random.default_rng(seed).normal(0, 1.2, img.shape).astype(np.float32)
    cv2.imwrite(path, np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])


def paper(cr):
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, 0.06, 0.06, 0.07); g.add_color_stop_rgb(1, 0.025, 0.025, 0.03)
    cr.set_source(g); cr.paint()


# ------------------------------------------------------------------------------------------------ layout: EQ tab
TOP_Y = 10
AB_X, COPY_X, AN_X, RG_X = 300, 412, 640, 1012
BTN_H = 36
PANEL_Y = 462
BANDBTN = (66, 38)
BB_X, BB_Y = 20, 486
ON_X, ON_Y, ON_S = 258, 478, 56
SHAPE_X, SHAPE_Y, MENU_W, MENU_H = 236, 562, 160, 44
KN = 86
KN_X = [440, 580, 720]
KN_Y = 470
SLOPE_X, SLOPE_Y, PLACE_Y = 858, 488, 562
OUTK = 70
OUT_X, GS_X, SMALL_Y = 1066, 1172, 480


def background_eq(path):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    paper(cr)
    # top bar
    cr.select_font_face(K.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(30)
    cr.move_to(22, 40); cr.text_path("MELT EQ")
    g = cairo.LinearGradient(0, 14, 0, 42); g.add_color_stop_rgb(0, *GOLD2); g.add_color_stop_rgb(1, *GOLD); cr.set_source(g); cr.fill()
    K.text(cr, "PARAMETRIC", 158, 38, 11, MUTED, 1, spacing=2.4)
    K.text(cr, "ANALYZER", AN_X - 12, TOP_Y + 24, 11, MUTED, 1, anchor="right", spacing=1.6)
    K.text(cr, "RANGE", RG_X - 12, TOP_Y + 24, 11, MUTED, 1, anchor="right", spacing=1.6)
    cr.set_source_rgba(*GOLD, 0.6); cr.rectangle(276, 16, 2, 26); cr.fill()
    # graph well
    K.rrect(cr, GX - 4, GY - 4, GW + 8, GH + 8, 10); cr.set_source_rgb(0.035, 0.035, 0.04); cr.fill()
    cr.save(); cr.rectangle(GX, GY, GW, GH); cr.clip()
    rg = cairo.RadialGradient(GX + GW / 2, GY + GH * 0.45, 0, GX + GW / 2, GY + GH * 0.45, GW * 0.6)
    rg.add_color_stop_rgba(0, *GOLD, 0.05); rg.add_color_stop_rgba(1, *GOLD, 0); cr.set_source(rg); cr.paint()
    # frequency grid
    def fx(f):
        return GX + math.log(f / 20.0) / math.log(1000.0) * GW
    for dec in (10, 100, 1000, 10000):
        for m in range(1, 10):
            f = dec * m
            if 20 <= f <= 20000:
                major = m == 1 or (m in (2, 5))
                cr.set_source_rgba(1, 1, 1, 0.085 if major else 0.04); cr.rectangle(int(fx(f)), GY, 1, GH); cr.fill()
    for i in range(1, 8):
        cr.set_source_rgba(1, 1, 1, 0.045); cr.rectangle(GX, int(GY + i * GH / 8), GW, 1); cr.fill()
    cr.set_source_rgba(*GOLD, 0.45); cr.rectangle(GX, GY + GH / 2 - 0.5, GW, 1.5); cr.fill()
    # frequency zones: alternate faint bands, a divider and a name at the top of each
    for zi, (lo, hi, name) in enumerate(ZONES):
        x0, x1 = fx(lo), fx(hi)
        if zi % 2 == 1:
            cr.set_source_rgba(1, 1, 1, 0.018); cr.rectangle(x0, GY, x1 - x0, GH); cr.fill()
        if zi > 0:
            cr.set_source_rgba(*GOLD, 0.16)
            for yy in range(int(GY), int(GY + GH), 8):
                cr.rectangle(int(x0), yy, 1, 4)
            cr.fill()
        K.text(cr, name, (x0 + x1) / 2, GY + 18, 11, (0.80, 0.70, 0.45), 0.55, anchor="center", spacing=2.0)
    cr.restore()
    for f, s in ((20, "20"), (50, "50"), (100, "100"), (200, "200"), (500, "500"), (1000, "1k"), (2000, "2k"), (5000, "5k"),
                 (10000, "10k"), (20000, "20k")):
        x = min(max(fx(f), GX + 10), GX + GW - 14)
        K.text(cr, s, x, GY + GH + 18, 12, MUTED, 0.95, anchor="center")
    # meter wells
    for i in range(2):
        K.rrect(cr, MX + i * (MW // 2) - 1, GY - 1, MW // 2 + 1, GH + 2, 3); cr.set_source_rgb(0.03, 0.03, 0.035); cr.fill()
    K.text(cr, "L R", MX + MW / 2, GY + GH + 18, 10, MUTED, 0.9, anchor="center")
    # bottom panel
    K.glass_panel(cr, 10, PANEL_Y, W - 20, H - PANEL_Y - 8, r=16)
    cr.set_source_rgba(*GOLD, 0.85); cr.rectangle(10, PANEL_Y, W - 20, 2); cr.fill()
    K.text(cr, "BAND", BB_X + 2, BB_Y - 8, 11, MUTED, 1, spacing=1.8)
    K.text(cr, "ON", ON_X + ON_S / 2, ON_Y - 2, 11, MUTED, 1, anchor="center", spacing=1.8)
    K.text(cr, "MELTDOWN EMPIRE", W - 24, H - 18, 9, MUTED, 0.6, anchor="right", spacing=1.6)
    K.text(cr, "SHAPE", SHAPE_X + 2, SHAPE_Y - 6, 11, MUTED, 1, spacing=1.8)
    for x, cap in zip(KN_X, ("FREQ", "GAIN", "Q")):
        K.text(cr, cap, x + KN / 2, KN_Y + KN + 16, 13, TEXT, 0.95, anchor="center", spacing=1.6)
        K.inset_box(cr, x + KN / 2 - 60, KN_Y + KN + 22, 120, 30, r=8, glow=GOLD)
    K.text(cr, "SLOPE", SLOPE_X + 2, SLOPE_Y - 6, 11, MUTED, 1, spacing=1.8)
    K.text(cr, "STEREO", SLOPE_X + 2, PLACE_Y - 6, 11, MUTED, 1, spacing=1.8)
    for x, cap in ((SHAPE_X, None), (SLOPE_X, None)):
        pass
    for x, y in ((SHAPE_X, SHAPE_Y), (SLOPE_X, SLOPE_Y), (SLOPE_X, PLACE_Y)):
        menu_box(cr, x, y, MENU_W + (14 if x == SLOPE_X else 0), MENU_H)
    for x, cap in ((OUT_X, "OUTPUT"), (GS_X, "GAIN SCALE")):
        K.text(cr, cap, x + OUTK / 2, SMALL_Y + OUTK + 16, 11, MUTED, 1, anchor="center", spacing=1.4)
        K.inset_box(cr, x + OUTK / 2 - 50, SMALL_Y + OUTK + 24, 100, 28, r=8)
    finish(surf, path, 11)


def menu_box(cr, x, y, w, h):
    K.inset_box(cr, x, y, w, h, r=9, glow=GOLD)
    cr.set_source_rgba(*GOLD, 0.95)
    cr.move_to(x + w - 24, y + h / 2 - 3); cr.line_to(x + w - 12, y + h / 2 - 3); cr.line_to(x + w - 18, y + h / 2 + 4); cr.close_path(); cr.fill()


# ------------------------------------------------------------------------------------------------ layout: BANDS tab
COLW = 205
COL_X0 = 20
BK = 74


def bands_col_x(b):
    return COL_X0 + b * COLW


def background_bands(path):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    paper(cr)
    for b in range(6):
        x = bands_col_x(b)
        K.glass_panel(cr, x, 10, COLW - 12, H - 20, r=14)
        cr.set_source_rgba(*BAND_RGB[b], 0.95); cr.rectangle(x + 10, 12, COLW - 32, 3); cr.fill()
        cr.set_source_rgba(*BAND_RGB[b], 1); cr.arc(x + 24, 34, 9, 0, 2 * math.pi); cr.fill()
        K.text(cr, str(b + 1), x + 24, 39, 13, (0.05, 0.05, 0.05), 1, anchor="center")
        K.text(cr, "BAND %d" % (b + 1), x + 42, 39, 13, TEXT, 0.95, spacing=1.4)
        cx = x + (COLW - 12) / 2
        menu_box(cr, x + 12, 104, COLW - 36, 40)
        for y, cap in ((156, "FREQ"), (262, "GAIN"), (368, "Q")):
            K.text(cr, cap, x + 16, y + 10, 10, MUTED, 1, spacing=1.6)
            K.inset_box(cr, cx - 54, y + BK + 6, 108, 26, r=7)
        menu_box(cr, x + 12, 486, COLW - 36, 40)
        menu_box(cr, x + 12, 548, COLW - 36, 40)
        K.text(cr, "SLOPE", x + 16, 482, 10, MUTED, 1, spacing=1.6)
        K.text(cr, "STEREO", x + 16, 544, 10, MUTED, 1, spacing=1.6)
    finish(surf, path, 12)


# ------------------------------------------------------------------------------------------------ build
def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    assert (by["Meter R"].index == P_METER_R and by["Boost 1"].index == P_CURVE0 and by["Cut 1"].index == P_CUT0
            and by["Spectrum 1"].index == P_SPEC0 and by["Line X 1"].index == P_LX0 and by["Line Y 1"].index == P_LY0
            and by["Dot 1"].index == P_MARK0), "parameter layout changed"

    background_eq(os.path.join(OUT, "bg.jpg"))
    background_bands(os.path.join(OUT, "bg2.jpg"))
    fill_png(os.path.join(OUT, "boost.png"), CW, GH // 2, GOLD, 0.42, 0.10, True)
    fill_png(os.path.join(OUT, "cut.png"), CW, GH // 2, GOLD, 0.42, 0.10, False)
    fill_png(os.path.join(OUT, "spec.png"), SW, GH, (0.78, 0.78, 0.84), 0.24, 0.03, True)
    blank_png(os.path.join(OUT, "blank_half.png"), CW, GH // 2)
    line_dot(os.path.join(OUT, "ln.png"), LDOT)
    blank_png(os.path.join(OUT, "blank_full.png"), SW, GH)
    meter_strip(os.path.join(OUT, "meter.png"))
    db_scale(os.path.join(OUT, "dbscale.png"))
    K.knob_strip(os.path.join(OUT, "k_big.png"), KN, GOLD)
    K.knob_strip(os.path.join(OUT, "k_bigB.png"), KN, GOLD, True)
    K.knob_strip(os.path.join(OUT, "k_sm.png"), OUTK, GOLD)
    K.knob_strip(os.path.join(OUT, "k_smB.png"), OUTK, GOLD, True)
    K.knob_strip(os.path.join(OUT, "k_b.png"), BK, GOLD)
    K.knob_strip(os.path.join(OUT, "k_bB.png"), BK, GOLD, True)
    for b in range(6):
        dot_png(os.path.join(OUT, "dot%d.png" % (b + 1)), DOT, BAND_RGB[b], b + 1)
        dot_png(os.path.join(OUT, "node%d.png" % (b + 1)), NODE, BAND_RGB[b], b + 1, ring=True)
        for on in (True, False):
            button(os.path.join(OUT, "band%d_%s.png" % (b + 1, "on" if on else "off")), *BANDBTN, str(b + 1), on, BAND_RGB[b], 15, dot=None)
            button(os.path.join(OUT, "bon%d_%s.png" % (b + 1, "on" if on else "off")), COLW - 36, 38, "ON" if on else "OFF", on, BAND_RGB[b], 14)
    for on in (True, False):
        s = "on" if on else "off"
        power_button(os.path.join(OUT, "power_%s.png" % s), ON_S, on)
        for cap, nm, w in (("A", "a", 52), ("B", "b", 52), ("COPY", "copy", 84), ("OFF", "anoff", 70), ("POST", "anpost", 70),
                           ("PRE", "anpre", 70), ("12 dB", "r12", 74), ("30 dB", "r30", 74)):
            button(os.path.join(OUT, "%s_%s.png" % (nm, s)), w, BTN_H, cap, on, GOLD, 13)

    def menu_def(w, h, size=21.0):
        kids = [K.focus(w, h, GOLD), G.entry("value", "Label", K.label("Value", TEXT, size, "left verticallyCentred"),
                                             "14 3 %d %d" % (w - 44, h - 6), "No", "Show", "Always")]
        return G.component_definition(G.control_actions("menu overlay"), kids, "00000000")

    defs = [("knobBig", K.knob_def("k_big.png", KN, GOLD, "knob overlay")),
            ("knobBigB", K.knob_def("k_bigB.png", KN, GOLD, "knob overlay bipolar")),
            ("knobSm", K.knob_def("k_sm.png", OUTK, GOLD, "knob overlay")),
            ("knobSmB", K.knob_def("k_smB.png", OUTK, GOLD, "knob overlay bipolar")),
            ("knobB", K.knob_def("k_b.png", BK, GOLD, "knob overlay")),
            ("knobBB", K.knob_def("k_bB.png", BK, GOLD, "knob overlay bipolar")),
            ("menuP", menu_def(MENU_W, MENU_H)),
            ("menuW", menu_def(MENU_W + 14, MENU_H)),
            ("menuB", menu_def(COLW - 36, 40, 18.0)),
            ("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), BGHEX)),
            ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), BGHEX)),
            ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), BGHEX))]

    def radio_def(prefix_names, w, h, gap, n):
        kids = []
        for i, nm in enumerate(prefix_names):
            kids.append(G.entry("r%d" % i, "Button", G.button_data("%s_on.png" % nm, "%s_off.png" % nm, i, n),
                                "%d 0 %d %d" % (i * (w + gap), w, h), "No", "Show", "Always"))
        return G.component_definition(G.control_actions("menu overlay", double_click=False), kids, "00000000")

    defs += [("radioAB", radio_def(["a", "b"], 52, BTN_H, 6, 2)),
             ("radioAn", radio_def(["anoff", "anpost", "anpre"], 70, BTN_H, 6, 3)),
             ("radioRg", radio_def(["r12", "r30"], 74, BTN_H, 6, 2))]
    bandkids = []
    for b in range(6):
        bx = (b % 3) * (BANDBTN[0] + 8)
        byy = (b // 3) * (BANDBTN[1] + 10)
        bandkids.append(G.entry("b%d" % b, "Button", G.button_data("band%d_on.png" % (b + 1), "band%d_off.png" % (b + 1), b, 6),
                                "%d %d %d %d" % (bx, byy, *BANDBTN), "No", "Show", "Always"))
    defs.append(("radioBand", G.component_definition(G.control_actions("menu overlay", double_click=False), bandkids, "00000000")))

    def img(name, x, y, w, h, file):
        return G.entry(name, "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", file)),
                       "%d %d %d %d" % (x, y, w, h), "No", "Show", "Always")

    def film(name, x, y, w, h, file, frames, param):
        return G.entry(name, "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", file),
                                            ("numFrames", frames), ("handleName", "Data")),
                       "%d %d %d %d" % (x, y, w, h), "No", "Show", "Always", remap=[("Data", "Parameter %d" % param)])

    def ctl(kids, name, comp, x, y, w, h):
        kids.append(G.entry(name, comp, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h),
                            "Yes", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def btn(kids, name, on, off, x, y, w, h):
        kids.append(G.entry(name, "Button", G.button_data(on, off, 1, 1), "%d %d %d %d" % (x, y, w, h),
                            "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def value(kids, name, x, y, w, h, rgb=TEXT, size=20.0, tag=""):
        kids.append(G.entry(name + " value" + tag, "Label", K.label("Value", rgb, size, "horizontallyCentred verticallyCentred"),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def xy(name, xparam, yparam, image, size, show_if):
        # the pad covers the graph plus half a dot on each side, so the dot's centre can reach the edges
        return G.entry(name, "XYPad", G.obj(("version", 1), ("xPositionHandle", "Parameter %d" % xparam),
                                            ("yPositionHandle", "Parameter %d" % yparam), ("image", image)),
                       "%d %d %d %d" % (GX - size // 2, GY - size // 2, GW + size, GH + size), "No", "Hide", "Always",
                       invalidating=show_if)

    def meter(name, x, y, w, h, direction, inactive, image, param, hold_size, hold_colour):
        # SDK 6.15: a Meter reveals its image up to the value (smoothly) and draws a peak-hold bar there
        h_ = "Parameter %d" % param
        return G.entry(name, "Meter", G.obj(("version", 3), ("direction", direction), ("invert", False),
                                            ("inactiveImage", inactive), ("peakImage", image), ("rmsImage", image),
                                            ("peakHandle", h_), ("rmsHandle", h_), ("peakHoldHandle", h_),
                                            ("peakHoldSize", hold_size), ("peakHoldColour", hold_colour)),
                       "%d %d %d %d" % (x, y, w, h), "No", "Show", "Always")

    # ---- EQ tab
    k1 = [img("background", 0, 0, W, H, "bg.jpg")]
    for j in range(NSPEC):       # the analyzer's shape, rising from the floor
        k1.append(meter("spec%d" % j, GX + j * SW, GY, SW, GH, "Up", "blank_full.png", "spec.png", P_SPEC0 + j, 1, "00000000"))
    for c in range(NCOL):        # the EQ's shape: boosts rise from the 0 dB line, cuts fall from it
        k1.append(meter("boost%d" % c, GX + c * CW, GY, CW, GH // 2, "Up", "blank_half.png", "boost.png", P_CURVE0 + c, 1, "00000000"))
        k1.append(meter("cut%d" % c, GX + c * CW, GY + GH // 2, CW, GH // 2, "Down", "blank_half.png", "cut.png", P_CUT0 + c, 1, "00000000"))
    for k in range(NLINE):       # the smooth curve line
        k1.append(xy("line%d" % k, P_LX0 + k, P_LY0 + k, "ln.png", LDOT, None))
    k1.append(film("dbscale", GX + GW - 48, GY, 44, GH, "dbscale.png", 2, P_RANGE))
    k1.append(film("meterL", MX, GY, MW // 2, GH, "meter.png", FRAMES, P_METER_L))
    k1.append(film("meterR", MX + MW // 2, GY, MW // 2, GH, "meter.png", FRAMES, P_METER_R))
    # every band's dot (shown while the band is on), then the selected band's node on top
    for b in range(6):
        k1.append(xy("dot%d" % (b + 1), bp(b, F_FREQ), P_MARK0 + b, "dot%d.png" % (b + 1), DOT, ["NonZero/Parameter %d" % bp(b, F_ON)]))
    for b in range(6):
        k1.append(xy("node%d" % (b + 1), P_SFREQ, P_NODEY, "node%d.png" % (b + 1), NODE, ["IndexedEnabling/%d/6/Parameter %d" % (b, P_SEL)]))
    # top bar
    ctl(k1, "A/B", "radioAB", AB_X, TOP_Y + 2, 52 * 2 + 6, BTN_H)
    btn(k1, "Copy", "copy_on.png", "copy_off.png", COPY_X, TOP_Y + 2, 84, BTN_H)
    ctl(k1, "Analyzer", "radioAn", AN_X, TOP_Y + 2, 70 * 3 + 12, BTN_H)
    ctl(k1, "Range", "radioRg", RG_X, TOP_Y + 2, 74 * 2 + 6, BTN_H)
    # bottom panel
    ctl(k1, "Band", "radioBand", BB_X, BB_Y, 3 * BANDBTN[0] + 16, 2 * BANDBTN[1] + 10)
    btn(k1, "Band On", "power_on.png", "power_off.png", ON_X, ON_Y + 6, ON_S, ON_S)
    ctl(k1, "Shape", "menuP", SHAPE_X, SHAPE_Y, MENU_W, MENU_H)
    ctl(k1, "Freq", "knobBig", KN_X[0], KN_Y, KN, KN)
    ctl(k1, "Gain", "knobBigB", KN_X[1], KN_Y, KN, KN)
    ctl(k1, "Q", "knobBig", KN_X[2], KN_Y, KN, KN)
    for x, nm in zip(KN_X, ("Freq", "Gain", "Q")):
        value(k1, nm, x + KN / 2 - 60, KN_Y + KN + 22, 120, 30, GOLD2, 19.0)
    ctl(k1, "Slope", "menuW", SLOPE_X, SLOPE_Y, MENU_W + 14, MENU_H)
    ctl(k1, "Stereo", "menuW", SLOPE_X, PLACE_Y, MENU_W + 14, MENU_H)
    ctl(k1, "Output", "knobSmB", OUT_X, SMALL_Y, OUTK, OUTK)
    ctl(k1, "Gain Scale", "knobSmB", GS_X, SMALL_Y, OUTK, OUTK)
    value(k1, "Output", OUT_X + OUTK / 2 - 50, SMALL_Y + OUTK + 24, 100, 28, TEXT, 16.0)
    value(k1, "Gain Scale", GS_X + OUTK / 2 - 50, SMALL_Y + OUTK + 24, 100, 28, TEXT, 16.0)

    # ---- BANDS tab
    k2 = [img("background", 0, 0, W, H, "bg2.jpg")]
    for b in range(6):
        x = bands_col_x(b)
        cx = x + (COLW - 12) // 2
        n = "B%d " % (b + 1)
        btn(k2, n + "On", "bon%d_on.png" % (b + 1), "bon%d_off.png" % (b + 1), x + 12, 54, COLW - 36, 38)
        ctl(k2, n + "Shape", "menuB", x + 12, 104, COLW - 36, 40)
        for y, f, comp in ((156, "Freq", "knobB"), (262, "Gain", "knobBB"), (368, "Q", "knobB")):
            ctl(k2, n + f, comp, cx - BK // 2, y + 4, BK, BK)
            value(k2, n + f, cx - 54, y + BK + 6, 108, 26, TEXT, 15.0)
        ctl(k2, n + "Slope", "menuB", x + 12, 486, COLW - 36, 40)
        ctl(k2, n + "Stereo", "menuB", x + 12, 548, COLW - 36, 40)

    repl = [G.obj(("key", by[n].handle), ("value", list(by[n].choices or [str(i + 1) for i in range(6)])))
            for n in ["Band", "Shape", "Slope", "Stereo", "Analyzer", "Range", "A/B"] +
                     ["B%d %s" % (b + 1, f) for b in range(6) for f in ("Shape", "Slope", "Stereo")]]
    tab1_q = [(13, ["Freq", "Gain", "Q", "Band"]), (9, ["Shape", "Slope", "Stereo", "Band On"]), (5, ["Output", "Gain Scale", "Range", "Analyzer"])]
    tab2_q = [(13, ["B%d Freq" % (b + 1) for b in range(4)]), (9, ["B%d Gain" % (b + 1) for b in range(4)]),
              (5, ["B%d Q" % (b + 1) for b in range(4)]), (1, ["B5 Freq", "B5 Gain", "B6 Freq", "B6 Gain"])]
    tabs = []
    for fn, (nm, kids, bounds) in enumerate((("EQ", k1, ["10 %d 1260 156" % PANEL_Y, "%d %d %d %d" % (GX, GY, GW, GH)]),
                                              ("BANDS", k2, ["%d 10 %d 608" % (bands_col_x(b), COLW - 12) for b in range(6)]))):
        tabs.append(G.obj(("version", 1), ("tabName", nm), ("fnKeyIndex", fn), ("fnKeySubIndex", 0),
                          ("componentDefinition", G.component_definition([], kids, BGHEX)), ("qlinkBoundsData", bounds)))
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
    print("Melt EQ skin written to", OUT)


if __name__ == "__main__":
    build()
