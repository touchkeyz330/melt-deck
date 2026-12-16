#!/usr/bin/env python3
"""Melt-Tune skin: hand-laid glass panels, glossy knobs, big note display, note keyboard.

Writes plugins/Melt-Tune/skins/ (TUI.json, Q-Links.json, artwork). build.py copies that folder
verbatim into "Plugin Skins/". Needs: python3, cairocffi (pip install cairocffi), numpy, opencv.
Run from the SDK root:  python plugins/Melt-Tune/skin/make_skin.py [--preview out.png]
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

OUT = os.path.join(PROJ, "skins")
W, H = 1280, 628

MINT = (0.31, 0.94, 0.78)
VIOLET = (0.66, 0.48, 1.0)
AMBER = (1.0, 0.80, 0.30)
TEXT = (0.93, 0.95, 0.97)
MUTED = (0.55, 0.60, 0.66)
FONT = "Inter"

def hexa(rgb, a=1.0):
    return "%02x%02x%02x%02x" % (int(a * 255), int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255))

# ------------------------------------------------------------------------------------------------
# Layout (tab coordinates, 1280 x 628)
# ------------------------------------------------------------------------------------------------
LEFT = (16, 12, 796, 604)
RIGHT = (828, 12, 436, 604)
KEY_BOX = (36, 40, 150, 68)
SCALE_BOX = (200, 40, 214, 68)
VOICE = (430, 52, 3, 60, 44, 6)          # x, y, n, w, h, gap
STYLE = (636, 52, 2, 80, 44, 6)
NOTE_DISP = (220, 118, 360, 170)
METER = (138, 296, 524, 34)
NAT_Y, NAT_W, NAT_H, NAT_GAP = 420, 62, 86, 10
SH_Y, SH_D = 362, 52
SMALL = [("Transpose", True), ("Mix", False), ("Output", True), ("Detune", True)]
SMALL_Y, SMALL_S = 532, 72
BIG = (926, 78, 240)
HUM = (872, 370, 118)
FLX = (1102, 370, 118)
AMT = (858, 540, 62)

def small_x(i):
    return 36 + i * 194

NAT_NAMES = ["C", "D", "E", "F", "G", "A", "B"]
NAT_PC = [0, 2, 4, 5, 7, 9, 11]
SHARPS = [(1, 0.5), (3, 1.5), (6, 3.5), (8, 4.5), (10, 5.5)]   # pitch class, position between naturals
NAT_X0 = 16 + (796 - (7 * NAT_W + 6 * NAT_GAP)) // 2

def nat_rect(i):
    return (NAT_X0 + i * (NAT_W + NAT_GAP), NAT_Y, NAT_W, NAT_H)

def sharp_rect(pos):
    cx = NAT_X0 + pos * (NAT_W + NAT_GAP) + NAT_W / 2
    return (int(cx - SH_D / 2), SH_Y, SH_D, SH_D)

# ------------------------------------------------------------------------------------------------
# Drawing helpers
# ------------------------------------------------------------------------------------------------
def rrect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()

def text(cr, s, x, y, size, rgb, alpha=1.0, weight=cairo.FONT_WEIGHT_BOLD, anchor="left", spacing=0.0):
    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, weight)
    cr.set_font_size(size)
    w = sum(cr.text_extents(ch)[4] for ch in s) + spacing * max(0, len(s) - 1)
    if anchor == "center": x -= w / 2
    elif anchor == "right": x -= w
    cr.set_source_rgba(*rgb, alpha)
    for ch in s:
        cr.move_to(x, y); cr.show_text(ch); x += cr.text_extents(ch)[4] + spacing
    return w

def glass_panel(cr, x, y, w, h, r=22):
    # drop shadow
    for i in range(10, 0, -1):
        rrect(cr, x - i + 2, y - i + 8, w + 2 * i - 4, h + 2 * i - 4, r + i)
        cr.set_source_rgba(0, 0, 0, 0.035); cr.fill()
    rrect(cr, x, y, w, h, r)
    g = cairo.LinearGradient(x, y, x, y + h)
    g.add_color_stop_rgba(0, 0.16, 0.19, 0.23, 0.92)
    g.add_color_stop_rgba(0.5, 0.10, 0.12, 0.15, 0.92)
    g.add_color_stop_rgba(1, 0.07, 0.08, 0.10, 0.94)
    cr.set_source(g); cr.fill_preserve()
    # rim: bright on top, fading down
    g = cairo.LinearGradient(x, y, x, y + h)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.30); g.add_color_stop_rgba(0.25, 1, 1, 1, 0.08); g.add_color_stop_rgba(1, 1, 1, 1, 0.04)
    cr.set_source(g); cr.set_line_width(1.4); cr.stroke()
    # sheen: a soft diagonal band of light across the glass
    cr.save(); rrect(cr, x, y, w, h, r); cr.clip()
    g = cairo.LinearGradient(x + w * 0.25, y, x + w * 0.62, y + h)
    for t, a in ((0, 0), (0.42, 0), (0.5, 0.075), (0.56, 0.02), (0.62, 0.05), (0.7, 0), (1, 0)):
        g.add_color_stop_rgba(t, 1, 1, 1, a)
    cr.set_source(g); cr.paint()
    g = cairo.LinearGradient(x, y, x, y + 60)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.07); g.add_color_stop_rgba(1, 1, 1, 1, 0)
    cr.set_source(g); cr.rectangle(x, y, w, 60); cr.fill()
    cr.restore()

def inset_box(cr, x, y, w, h, r=12, glow=None):
    rrect(cr, x, y, w, h, r)
    g = cairo.LinearGradient(x, y, x, y + h)
    g.add_color_stop_rgba(0, 0.02, 0.03, 0.04, 0.85); g.add_color_stop_rgba(1, 0.06, 0.07, 0.09, 0.85)
    cr.set_source(g); cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, 0.07); cr.set_line_width(1); cr.stroke()
    rrect(cr, x + 1, y + h - 2, w - 2, 1.5, 1); cr.set_source_rgba(1, 1, 1, 0.08); cr.fill()
    if glow:
        rrect(cr, x + 10, y + 1, w - 20, 1.6, 1); cr.set_source_rgba(*glow, 0.35); cr.fill()

def glow_arc(cr, cx, cy, r, a0, a1, rgb, width):
    for i, (wm, al) in enumerate(((5.0, 0.04), (3.4, 0.07), (2.2, 0.12), (1.5, 0.22))):
        cr.set_line_width(width * wm); cr.set_source_rgba(*rgb, al)
        cr.arc(cx, cy, r, a0, a1); cr.stroke()
    g = cairo.LinearGradient(cx - r, cy + r, cx + r, cy - r)
    g.add_color_stop_rgba(0, rgb[0] * 0.7, rgb[1] * 0.7, rgb[2] * 0.7, 1)
    g.add_color_stop_rgba(1, min(1, rgb[0] * 1.15 + 0.1), min(1, rgb[1] * 1.15 + 0.1), min(1, rgb[2] * 1.15 + 0.1), 1)
    cr.set_source(g); cr.set_line_width(width); cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.arc(cx, cy, r, a0, a1); cr.stroke()
    cr.set_line_cap(cairo.LINE_CAP_BUTT)

# ------------------------------------------------------------------------------------------------
# Knob film strip
# ------------------------------------------------------------------------------------------------
def knob_strip(path, size, rgb, bipolar=False, frames=127):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size * frames)
    cr = cairo.Context(surf)
    c = size / 2
    r_ring, ring_w = size * 0.445, max(2.5, size * 0.034)
    r_body, r_cap = size * 0.355, size * 0.300
    A0, A1 = math.radians(135), math.radians(405)
    for f in range(frames):
        v = f / (frames - 1)
        cr.save(); cr.translate(0, f * size)
        # ring track
        cr.set_line_width(ring_w * 1.9); cr.set_source_rgba(0, 0, 0, 0.55); cr.arc(c, c, r_ring, A0, A1); cr.stroke()
        cr.set_line_width(ring_w); cr.set_source_rgba(1, 1, 1, 0.07); cr.arc(c, c, r_ring, A0, A1); cr.stroke()
        # value arc with glow
        av = A0 + (A1 - A0) * v
        a0, a1 = (math.radians(270), av) if bipolar else (A0, av)
        if a1 < a0: a0, a1 = a1, a0
        if a1 - a0 > 0.01:
            glow_arc(cr, c, c, r_ring, a0, a1, rgb, ring_w)
        # end-stop ticks
        for a in (A0, A1, math.radians(270)):
            cr.set_source_rgba(1, 1, 1, 0.35); cr.set_line_width(max(1.0, size * 0.008))
            cr.move_to(c + (r_ring + ring_w * 1.4) * math.cos(a), c + (r_ring + ring_w * 1.4) * math.sin(a))
            cr.line_to(c + (r_ring + ring_w * 2.4) * math.cos(a), c + (r_ring + ring_w * 2.4) * math.sin(a)); cr.stroke()
        # body shadow
        for i in range(8, 0, -1):
            cr.arc(c, c + size * 0.025, r_body + i * size * 0.006, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, 0.06); cr.fill()
        # body (skirt)
        g = cairo.LinearGradient(c, c - r_body, c, c + r_body)
        g.add_color_stop_rgb(0, 0.30, 0.33, 0.38); g.add_color_stop_rgb(1, 0.07, 0.08, 0.10)
        cr.arc(c, c, r_body, 0, 2 * math.pi); cr.set_source(g); cr.fill()
        # fine grip lines turning with the knob
        cr.set_line_width(max(0.6, size * 0.004))
        for i in range(60):
            a = av + i * 2 * math.pi / 60
            cr.set_source_rgba(0, 0, 0, 0.35)
            cr.move_to(c + r_cap * 1.03 * math.cos(a), c + r_cap * 1.03 * math.sin(a))
            cr.line_to(c + r_body * 0.98 * math.cos(a), c + r_body * 0.98 * math.sin(a)); cr.stroke()
        # cap: dark glossy dome
        g = cairo.RadialGradient(c - r_cap * 0.3, c - r_cap * 0.45, r_cap * 0.1, c, c, r_cap * 1.05)
        g.add_color_stop_rgb(0, 0.36, 0.39, 0.44); g.add_color_stop_rgb(0.55, 0.16, 0.18, 0.21); g.add_color_stop_rgb(1, 0.06, 0.07, 0.08)
        cr.arc(c, c, r_cap, 0, 2 * math.pi); cr.set_source(g); cr.fill()
        # sheen: soft highlight on the upper half + crisp rim light
        cr.save(); cr.arc(c, c, r_cap, 0, 2 * math.pi); cr.clip()
        g = cairo.LinearGradient(c, c - r_cap, c, c + r_cap * 0.1)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.30); g.add_color_stop_rgba(1, 1, 1, 1, 0.0)
        cr.save(); cr.translate(c, c - r_cap * 0.38); cr.scale(1.0, 0.62); cr.arc(0, 0, r_cap * 0.82, 0, 2 * math.pi); cr.restore()
        cr.set_source(g); cr.fill()
        cr.restore()
        cr.set_line_width(max(1.0, size * 0.01))
        g = cairo.LinearGradient(c, c - r_cap, c, c + r_cap)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.45); g.add_color_stop_rgba(0.5, 1, 1, 1, 0.05); g.add_color_stop_rgba(1, 1, 1, 1, 0.12)
        cr.arc(c, c, r_cap - 0.5, 0, 2 * math.pi); cr.set_source(g); cr.stroke()
        # pointer: glowing dot near the cap edge
        px, py = c + r_cap * 0.74 * math.cos(av), c + r_cap * 0.74 * math.sin(av)
        dr = max(2.0, size * 0.03)
        for i, al in ((3.2, 0.10), (2.2, 0.18), (1.5, 0.35)):
            cr.arc(px, py, dr * i, 0, 2 * math.pi); cr.set_source_rgba(*rgb, al); cr.fill()
        cr.arc(px, py, dr, 0, 2 * math.pi); cr.set_source_rgba(1, 1, 1, 0.95); cr.fill()
        cr.restore()
    surf.write_to_png(path)

# ------------------------------------------------------------------------------------------------
# Buttons, note display, meter
# ------------------------------------------------------------------------------------------------
def button_png(path, w, h, label, on, rgb, shape="pill", size=None, outline=False):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    pad = 3
    if shape == "circle":
        cx, cy, r = w / 2, h / 2, min(w, h) / 2 - pad
        path_fn = lambda: cr.arc(cx, cy, r, 0, 2 * math.pi)
    else:
        rad = min(18, (h - 2 * pad) / 2) if shape == "pill" else 10
        path_fn = lambda: rrect(cr, pad, pad, w - 2 * pad, h - 2 * pad, rad)
    if outline:
        if on:
            for i, al in ((3, 0.06), (2, 0.10), (1, 0.16)):
                cr.save(); cr.translate(w / 2, h / 2); sc = 1 + i * 0.03; cr.scale(sc, sc); cr.translate(-w / 2, -h / 2)
                path_fn(); cr.set_source_rgba(*rgb, al); cr.fill(); cr.restore()
        g = cairo.LinearGradient(0, 0, 0, h)
        g.add_color_stop_rgba(0, 0.17, 0.20, 0.23, 0.97 if on else 0.6); g.add_color_stop_rgba(1, 0.06, 0.07, 0.09, 0.97 if on else 0.6)
        path_fn(); cr.set_source(g); cr.fill()
        cr.save(); path_fn(); cr.clip()
        g = cairo.LinearGradient(0, 0, 0, h * 0.5)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.16 if on else 0.05); g.add_color_stop_rgba(1, 1, 1, 1, 0)
        cr.set_source(g); cr.rectangle(0, 0, w, h * 0.5); cr.fill(); cr.restore()
        path_fn(); cr.set_line_width(2.0 if on else 1.0)
        cr.set_source_rgba(*(rgb if on else (1, 1, 1)), 0.95 if on else 0.10); cr.stroke()
        fs = size or (h * 0.36)
        text(cr, label, w / 2, h / 2 + fs * 0.36, fs, rgb if on else MUTED, 1.0 if on else 0.45, anchor="center")
        surf.write_to_png(path)
        return
    if on:
        for i, al in ((3, 0.10), (2, 0.16), (1, 0.25)):
            cr.save(); cr.translate(w / 2, h / 2); s = 1 + i * 0.03; cr.scale(s, s); cr.translate(-w / 2, -h / 2)
            path_fn(); cr.set_source_rgba(*rgb, al); cr.fill(); cr.restore()
        g = cairo.LinearGradient(0, 0, 0, h)
        g.add_color_stop_rgb(0, min(1, rgb[0] * 1.1 + 0.08), min(1, rgb[1] * 1.1 + 0.08), min(1, rgb[2] * 1.1 + 0.08))
        g.add_color_stop_rgb(1, rgb[0] * 0.62, rgb[1] * 0.62, rgb[2] * 0.62)
    else:
        g = cairo.LinearGradient(0, 0, 0, h)
        g.add_color_stop_rgba(0, 0.20, 0.23, 0.27, 0.95); g.add_color_stop_rgba(1, 0.09, 0.10, 0.12, 0.95)
    path_fn(); cr.set_source(g); cr.fill()
    # glass highlight on the top half
    cr.save(); path_fn(); cr.clip()
    g = cairo.LinearGradient(0, 0, 0, h * 0.55)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.38 if on else 0.16); g.add_color_stop_rgba(1, 1, 1, 1, 0)
    cr.set_source(g); cr.rectangle(0, 0, w, h * 0.55); cr.fill()
    cr.restore()
    path_fn(); cr.set_line_width(1.2)
    cr.set_source_rgba(1, 1, 1, 0.35 if on else 0.14); cr.stroke()
    fs = size or (h * 0.36)
    col = (0.04, 0.07, 0.08) if on else (0.80, 0.84, 0.88)
    text(cr, label, w / 2, h / 2 + fs * 0.36, fs, col, 1.0, anchor="center")
    surf.write_to_png(path)

def note_display(path, w, h, frames=13):
    names = ["--", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    for f, nm in enumerate(names):
        cr.save(); cr.translate(0, f * h)
        if nm == "--":
            text(cr, "—", w / 2, h * 0.70, h * 0.50, MUTED, 0.6, anchor="center")
        else:
            base, sharp = nm[0], len(nm) > 1
            fs = h * 0.86
            cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(fs)
            bw = cr.text_extents(base)[4]
            x = w / 2 - (bw + (fs * 0.30 if sharp else 0)) / 2
            y = h * 0.82
            # glow
            for dx, al in ((6, 0.05), (4, 0.08), (2, 0.12)):
                for ox, oy in ((-dx, 0), (dx, 0), (0, -dx), (0, dx)):
                    text(cr, base, x + ox, y + oy, fs, MINT, al)
            # body: white with a mint-tinted gradient sheen
            cr.move_to(x, y); cr.text_path(base)
            g = cairo.LinearGradient(0, y - fs * 0.75, 0, y)
            g.add_color_stop_rgb(0, 1, 1, 1); g.add_color_stop_rgb(0.55, 0.92, 0.98, 0.96); g.add_color_stop_rgb(1, 0.62, 0.93, 0.83)
            cr.set_source(g); cr.fill()
            if sharp:
                text(cr, "#", x + bw + fs * 0.02, y - fs * 0.42, fs * 0.36, MINT, 1.0)
        cr.restore()
    surf.write_to_png(path)

def meter_strip(path, w, h, frames=101):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    for f in range(frames):
        v = f / (frames - 1)            # 0 = -100 c, 0.5 = in tune, 1 = +100 c
        cr.save(); cr.translate(0, f * h)
        rrect(cr, 1, 1, w - 2, h - 2, h / 2 - 1)
        g = cairo.LinearGradient(0, 0, 0, h)
        g.add_color_stop_rgba(0, 0.02, 0.03, 0.04, 0.95); g.add_color_stop_rgba(1, 0.07, 0.08, 0.10, 0.95)
        cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1); cr.stroke()
        # in-tune window markers
        for xm in (w * 0.40, w * 0.60):
            cr.set_source_rgba(*AMBER, 0.9); rrect(cr, xm - 1.5, 4, 3, h - 8, 1.5); cr.fill()
        # bar from centre to value
        xc, xv = w / 2, 4 + (w - 8) * v
        x0, x1 = min(xc, xv), max(xc, xv)
        off = abs(v - 0.5) * 2
        col = tuple(MINT[i] * (1 - off) + AMBER[i] * off for i in range(3))
        if x1 - x0 > 1:
            for i, al in ((5, 0.08), (3, 0.14)):
                rrect(cr, x0 - i, 6 - i, x1 - x0 + 2 * i, h - 12 + 2 * i, 6); cr.set_source_rgba(*col, al); cr.fill()
            rrect(cr, x0, 6, x1 - x0, h - 12, 5)
            g = cairo.LinearGradient(0, 6, 0, h - 6)
            g.add_color_stop_rgb(0, min(1, col[0] + 0.25), min(1, col[1] + 0.2), min(1, col[2] + 0.2)); g.add_color_stop_rgb(1, col[0] * 0.6, col[1] * 0.6, col[2] * 0.6)
            cr.set_source(g); cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.85); rrect(cr, xc - 1, 3, 2, h - 6, 1); cr.fill()
        cr.restore()
    surf.write_to_png(path)

# ------------------------------------------------------------------------------------------------
# Background
# ------------------------------------------------------------------------------------------------
def background(path):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, W, H)
    g.add_color_stop_rgb(0, 0.035, 0.04, 0.06); g.add_color_stop_rgb(1, 0.02, 0.025, 0.035)
    cr.set_source(g); cr.paint()
    # aurora light behind the glass
    for cx, cy, r, rgb, a in ((260, 120, 520, MINT, 0.16), (1100, 520, 560, VIOLET, 0.16), (700, 640, 420, (0.15, 0.45, 0.9), 0.12)):
        rg = cairo.RadialGradient(cx, cy, 0, cx, cy, r)
        rg.add_color_stop_rgba(0, *rgb, a); rg.add_color_stop_rgba(1, *rgb, 0)
        cr.set_source(rg); cr.paint()
    glass_panel(cr, *LEFT)
    glass_panel(cr, *RIGHT)
    # ---- left: header controls
    text(cr, "KEY", KEY_BOX[0] + 2, KEY_BOX[1] - 10, 13, MUTED, 1, spacing=1.6)
    text(cr, "SCALE", SCALE_BOX[0] + 2, SCALE_BOX[1] - 10, 13, MUTED, 1, spacing=1.6)
    inset_box(cr, *KEY_BOX, glow=MINT)
    inset_box(cr, *SCALE_BOX, glow=MINT)
    for bx in (KEY_BOX, SCALE_BOX):   # dropdown chevron
        x, y = bx[0] + bx[2] - 26, bx[1] + bx[3] / 2
        cr.move_to(x - 6, y - 3); cr.line_to(x, y + 3); cr.line_to(x + 6, y - 3)
        cr.set_source_rgba(*MINT, 0.9); cr.set_line_width(2); cr.stroke()
    vx, vy, n, vw, vh, gap = VOICE
    text(cr, "VOICE", vx + 2, vy - 22, 13, MUTED, 1, spacing=1.6)
    sx, sy, sn, sw, shh, sgap = STYLE
    text(cr, "STYLE", sx + 2, sy - 22, 13, MUTED, 1, spacing=1.6)
    # ---- note display area
    text(cr, "SINGING", 40, 146, 12, MUTED, 1, spacing=1.6)
    text(cr, "CENTS", 652, 146, 12, MUTED, 1, spacing=1.6)
    mx, my, mw, mh = METER
    for i, lab in enumerate(("-100", "-50", "0", "+50", "+100")):
        x = mx + 4 + (mw - 8) * i / 4
        text(cr, lab, x, my + mh + 22, 12, MUTED, 0.9, weight=cairo.FONT_WEIGHT_NORMAL, anchor="center")
    for i in range(21):
        x = mx + 4 + (mw - 8) * i / 20
        cr.set_source_rgba(1, 1, 1, 0.30 if i % 5 == 0 else 0.13); cr.set_line_width(1)
        cr.move_to(x, my + mh + 3); cr.line_to(x, my + mh + (9 if i % 5 == 0 else 6)); cr.stroke()
    # ---- edit notes
    text(cr, "EDIT NOTES", 40, SH_Y + 8, 13, MUTED, 1, spacing=1.6)
    cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1)
    cr.move_to(150, SH_Y + 3); cr.line_to(776, SH_Y + 3); cr.stroke()
    # ---- small knobs row
    cr.set_source_rgba(1, 1, 1, 0.08); cr.move_to(36, SMALL_Y - 12); cr.line_to(792, SMALL_Y - 12); cr.stroke()
    for i, (name, _) in enumerate(SMALL):
        x = small_x(i)
        text(cr, name.upper(), x + SMALL_S + 14, SMALL_Y + 22, 12, MUTED, 1, spacing=1.4)
        inset_box(cr, x + SMALL_S + 10, SMALL_Y + 32, 92, 34, r=9)
    # ---- right panel
    rx, ry, rw, rh = RIGHT
    text(cr, "RETUNE SPEED", rx + 30, ry + 42, 15, TEXT, 0.95, spacing=1.8)
    inset_box(cr, rx + rw - 120, ry + 18, 92, 36, r=10, glow=MINT)
    for (kx, ky, ks), name, rgb in ((HUM, "HUMANIZE", VIOLET), (FLX, "FLEX TUNE", AMBER)):
        text(cr, name, kx + ks / 2, ky - 14, 13, TEXT, 0.9, anchor="center", spacing=1.6)
        inset_box(cr, kx + ks / 2 - 46, ky + ks + 10, 92, 34, r=9, glow=rgb)
    ax, ay, asz = AMT
    text(cr, "AMOUNT", ax + asz + 14, ay + 12, 12, MUTED, 1, spacing=1.4)
    inset_box(cr, ax + asz + 12, ay + 22, 86, 34, r=9)
    # ---- logo
    lx, ly = rx + rw - 30, ry + rh - 14
    text(cr, "MELTDOWN EMPIRE", lx, ly, 10, MUTED, 0.8, spacing=1.6, anchor="right")
    surf.write_to_png(path + ".tmp.png")
    img = cv2.imread(path + ".tmp.png"); os.remove(path + ".tmp.png")
    # a little grain so the gradients do not band on the MPC screen
    noise = np.random.default_rng(7).normal(0, 1.6, img.shape).astype(np.float32)
    img = np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 93])

def logo_png(path):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 40)
    cr = cairo.Context(surf)
    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(26)
    w = cr.text_extents("MELT-TUNE")[4]
    cr.move_to(196 - w, 30); cr.text_path("MELT-TUNE")
    g = cairo.LinearGradient(0, 8, 0, 32)
    g.add_color_stop_rgb(0, 1, 1, 1); g.add_color_stop_rgb(1, *MINT)
    cr.set_source(g); cr.fill()
    surf.write_to_png(path)

# ------------------------------------------------------------------------------------------------
# TUI.json
# ------------------------------------------------------------------------------------------------
def label(kind, rgb, height, just="left verticallyCentred", font="Roboto", style="Medium", text_=None, alpha=1.0):
    pairs = [("version", 1),
             ("textStyle", G.obj(("version", 1), ("font", G.obj(("version", 1), ("name", font), ("style", style), ("height", float(height)))),
                                 ("colour", hexa(rgb, alpha)), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", "Data")]
    if text_ is not None:
        pairs.append(("text", text_))
    return G.Obj(pairs)

def focus(w, h, rgb, inset=2.0):
    return G.entry("focus", "Focus", G.obj(("version", 1), ("backgroundColour", "12ffffff"), ("outlineColour", hexa(rgb)),
                                           ("backgroundInset", inset), ("outlineThickness", 2.0)),
                   "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")

def knob_def(image, size, rgb, overlay):
    kids = [focus(size, size, rgb, 6.0), G.entry("knob", "Knob", G.knob_filmstrip_data(image, 127), "0 0 %d %d" % (size, size), "No", "Show", "Always")]
    return G.component_definition(G.control_actions(overlay), kids, "00000000")

def menu_def(w, h):
    kids = [focus(w, h, MINT), G.entry("value", "Label", label("Value", TEXT, 30.0, font="Roboto", style="Medium"),
                                       "16 6 %d %d" % (w - 48, h - 12), "No", "Show", "Always")]
    return G.component_definition(G.control_actions("menu overlay"), kids, "00000000")

def radio_def(prefix, n, bw, bh, gap):
    w = n * bw + (n - 1) * gap
    kids = [focus(w, bh, MINT, 0.0)]
    for i in range(n):
        kids.append(G.entry("b%d" % i, "Button", G.button_data("%s%d_on.png" % (prefix, i), "%s%d_off.png" % (prefix, i), i, n),
                            "%d 0 %d %d" % (i * (bw + gap), bw, bh), "No", "Show", "Always"))
    return G.component_definition(G.control_actions("menu overlay", double_click=False), kids, "00000000")

def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    # artwork
    background(os.path.join(OUT, "bg.jpg"))
    logo_png(os.path.join(OUT, "logo.png"))
    knob_strip(os.path.join(OUT, "knob_retune.png"), BIG[2], MINT)
    knob_strip(os.path.join(OUT, "knob_human.png"), HUM[2], VIOLET)
    knob_strip(os.path.join(OUT, "knob_flex.png"), FLX[2], AMBER)
    knob_strip(os.path.join(OUT, "knob_amt.png"), AMT[2], MINT)
    knob_strip(os.path.join(OUT, "knob_s_uni.png"), SMALL_S, MINT)
    knob_strip(os.path.join(OUT, "knob_s_bi.png"), SMALL_S, MINT, bipolar=True)
    note_display(os.path.join(OUT, "note_display.png"), NOTE_DISP[2], NOTE_DISP[3])
    meter_strip(os.path.join(OUT, "cents_meter.png"), METER[2], METER[3])
    for i, lab in enumerate(("LOW", "MID", "HIGH")):
        for on in (True, False):
            button_png(os.path.join(OUT, "voice%d_%s.png" % (i, "on" if on else "off")), VOICE[3], VOICE[4], lab, on, MINT, "rect", 15)
    for i, lab in enumerate(("MODERN", "CLASSIC")):
        for on in (True, False):
            button_png(os.path.join(OUT, "style%d_%s.png" % (i, "on" if on else "off")), STYLE[3], STYLE[4], lab, on, MINT, "rect", 14)
    for i, nm in enumerate(NAT_NAMES):
        for on in (True, False):
            button_png(os.path.join(OUT, "nat_%s_%s.png" % (nm, "on" if on else "off")), NAT_W, NAT_H, nm, on, MINT, "pill", 22, outline=True)
    sharp_names = {1: "C#", 3: "D#", 6: "F#", 8: "G#", 10: "A#"}
    for pc, nm in sharp_names.items():
        for on in (True, False):
            button_png(os.path.join(OUT, "sh_%d_%s.png" % (pc, "on" if on else "off")), SH_D, SH_D, nm, on, MINT, "circle", 15, outline=True)

    # component definitions
    defs = [("knobRetune", knob_def("knob_retune.png", BIG[2], MINT, "knob overlay")),
            ("knobHuman", knob_def("knob_human.png", HUM[2], VIOLET, "knob overlay")),
            ("knobFlex", knob_def("knob_flex.png", FLX[2], AMBER, "knob overlay")),
            ("knobAmt", knob_def("knob_amt.png", AMT[2], MINT, "knob overlay")),
            ("knobSmallUni", knob_def("knob_s_uni.png", SMALL_S, MINT, "knob overlay")),
            ("knobSmallBi", knob_def("knob_s_bi.png", SMALL_S, MINT, "knob overlay bipolar")),
            ("menuKey", menu_def(KEY_BOX[2], KEY_BOX[3])),
            ("menuScale", menu_def(SCALE_BOX[2], SCALE_BOX[3])),
            ("radioVoice", radio_def("voice", 3, VOICE[3], VOICE[4], VOICE[5])),
            ("radioStyle", radio_def("style", 2, STYLE[3], STYLE[4], STYLE[5])),
            ("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), "ff07090c")),
            ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), "ff07090c")),
            ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), "ff07090c"))]

    kids = [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "bg.jpg")),
                    "0 0 1280 628", "No", "Show", "Always"),
            G.entry("logo", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "logo.png")),
                    "%d %d 200 40" % (RIGHT[0] + RIGHT[2] - 226, RIGHT[1] + RIGHT[3] - 70), "No", "Show", "Always")]

    def ctl(name, comp, x, y, w, h):
        p = by[name]
        kids.append(G.entry(name, comp, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h),
                            "Yes", "Hide", "Always", remap=[("Data", p.handle)]))

    def value_label(name, x, y, w, h, rgb=TEXT, size=24.0, just="horizontallyCentred verticallyCentred", font="Roboto", style="Medium"):
        kids.append(G.entry(name + " value", "Label", label("Value", rgb, size, just, font, style), "%d %d %d %d" % (x, y, w, h),
                            "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    # header
    ctl("Key", "menuKey", *KEY_BOX)
    ctl("Scale", "menuScale", *SCALE_BOX)
    vx, vy, n, vw, vh, gap = VOICE
    ctl("Voice", "radioVoice", vx, vy, n * vw + (n - 1) * gap, vh)
    sx, sy, sn, sw, shh, sgap = STYLE
    ctl("Style", "radioStyle", sx, sy, sn * sw + (sn - 1) * sgap, shh)
    # note display + meter + read-outs
    kids.append(G.entry("note", "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", "note_display.png"),
                                               ("numFrames", 13), ("handleName", "Data")),
                        "%d %d %d %d" % NOTE_DISP, "No", "Hide", "Always", remap=[("Data", by["Note"].handle)]))
    kids.append(G.entry("meter", "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", "cents_meter.png"),
                                                ("numFrames", 101), ("handleName", "Data")),
                        "%d %d %d %d" % METER, "No", "Hide", "Always", remap=[("Data", by["Cents"].handle)]))
    value_label("Pitch", 40, 152, 170, 34, TEXT, 24.0, "left verticallyCentred")
    value_label("Cents", 600, 152, 112, 34, TEXT, 24.0, "right verticallyCentred")
    # note keyboard
    note_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    for i, (nm, pc) in enumerate(zip(NAT_NAMES, NAT_PC)):
        x, y, w, h = nat_rect(i)
        kids.append(G.entry("note " + nm, "Button", G.button_data("nat_%s_on.png" % nm, "nat_%s_off.png" % nm, 1, 1),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=[("Data", by["Note " + nm].handle)]))
    for pc, pos in SHARPS:
        x, y, w, h = sharp_rect(pos)
        kids.append(G.entry("note " + note_names[pc], "Button", G.button_data("sh_%d_on.png" % pc, "sh_%d_off.png" % pc, 1, 1),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=[("Data", by["Note " + note_names[pc]].handle)]))
    # small knobs
    for i, (name, bi) in enumerate(SMALL):
        x = small_x(i)
        ctl(name, "knobSmallBi" if bi else "knobSmallUni", x, SMALL_Y, SMALL_S, SMALL_S)
        value_label(name, x + SMALL_S + 10, SMALL_Y + 32, 92, 34, TEXT, 22.0)
    # right panel
    rx, ry, rw, rh = RIGHT
    ctl("Retune", "knobRetune", BIG[0], BIG[1], BIG[2], BIG[2])
    value_label("Retune", rx + rw - 120, ry + 18, 92, 36, MINT, 26.0)
    for (kx, ky, ks), name, rgb, comp in ((HUM, "Humanize", VIOLET, "knobHuman"), (FLX, "Flex Tune", AMBER, "knobFlex")):
        ctl(name, comp, kx, ky, ks, ks)
        value_label(name, kx + ks // 2 - 46, ky + ks + 10, 92, 34, rgb, 22.0)
    ax, ay, asz = AMT
    ctl("Amount", "knobAmt", ax, ay, asz, asz)
    value_label("Amount", ax + asz + 12, ay + 22, 86, 34, TEXT, 22.0)

    # replacement strings for the discrete controls
    discrete = ["Key", "Scale", "Voice", "Style"] + ["Note " + n for n in note_names]
    repl = [G.obj(("key", by[n].handle), ("value", list(by[n].choices))) for n in discrete]

    groups = [("13", ["Retune", "Humanize", "Flex Tune", "Amount"]), ("9", ["Key", "Scale", "Voice", "Style"]),
              ("5", ["Transpose", "Mix", "Output", "Detune"])]
    tab = G.obj(("version", 1), ("tabName", "TUNE"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", G.component_definition([], kids, "ff07090c")),
                ("qlinkBoundsData", ["%d %d %d %d" % (RIGHT[0] - 4, RIGHT[1] - 4, RIGHT[2] + 8, RIGHT[3] + 8),
                                     "24 14 784 104", "24 %d 784 %d" % (SMALL_Y - 8, SMALL_S + 16), "24 330 784 186"]))
    page = G.obj(("version", 1),
                 ("componentDefinitions", G.obj(("version", 2), ("importFiles", []),
                                                ("localComponentDefinitions", [G.obj(("key", k), ("value", v)) for k, v in defs]))),
                 ("replacementStrings", repl),
                 ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
                 ("tabs", [tab]))
    with open(os.path.join(OUT, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(G.obj(("pageData", page))) + "\n")

    # Q-Links: rows of four, top row first
    qmap = {}
    for start, names in groups:
        for i, nm in enumerate(names):
            qmap[int(start) + i] = by[nm].index
    prog_order = [13, 9, 5, 1, 14, 10, 6, 2, 15, 11, 7, 3, 16, 12, 8, 4]
    prog_list = [by[n].index for _, names in groups for n in names]
    prog = {q: (prog_list[i] if i < len(prog_list) else -1) for i, q in enumerate(prog_order)}
    ql = G.obj(("version", 4), ("info", G.obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", G.obj(("version", 4), ("map", [
                   G.obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                         ("Q-Links", G.Obj(("Q-Link %d" % q, qmap.get(q, -1)) for q in range(1, 17))))]))),
               ("Program Mode Q-Links", G.Obj(("Q-Link %d" % q, prog[q]) for q in range(1, 17))))
    with open(os.path.join(OUT, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(G.dump_json(ql) + "\n")
    print("Melt-Tune skin written to", OUT)

if __name__ == "__main__":
    build()
