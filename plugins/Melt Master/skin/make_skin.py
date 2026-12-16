#!/usr/bin/env python3
"""Melt Master skin: three rack units (Dynamics, Level, Meters) on brushed black metal, machined
aluminium knobs with copper value rings, back-lit VU needles and LED output ladders.

Writes plugins/Melt Master/skins/ (copied verbatim by build.py). Needs cairocffi, numpy, opencv.
Run from the SDK root:  python "plugins/Melt Master/skin/make_skin.py"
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
COPPER = (0.95, 0.55, 0.25)
AMBER = (1.0, 0.72, 0.30)
ENGRAVE = (0.86, 0.86, 0.84)
DIM = (0.55, 0.55, 0.54)
FONT = K.FONT

UNITS = [(36, 6, 1208, 200), (36, 212, 1208, 200), (36, 418, 1208, 204)]
U1, U2, U3 = [u[1] for u in UNITS]
MED, BIG, SMALL = 104, 136, 88
# name -> (x, y, size, bipolar, caption)
KNOBS = {
    "Attack":    (236, U1 + 44, MED, False, "ATTACK"),
    "Release":   (384, U1 + 44, MED, False, "RELEASE"),
    "Ratio":     (584, U1 + 22, BIG, False, "RATIO"),
    "Threshold": (778, U1 + 44, MED, False, "THRESHOLD"),
    "Enhance":   (236, U2 + 44, MED, True, "ENHANCE"),
    "Detail":    (384, U2 + 44, MED, True, "DETAIL"),
    "Gain":      (584, U2 + 22, BIG, False, "GAIN"),
    "Impact":    (778, U2 + 44, MED, False, "IMPACT"),
    "Ceiling":   (66, U3 + 50, SMALL, False, "CEILING"),
    "Out Trim":  (190, U3 + 50, SMALL, True, "OUT TRIM"),
}
POWER = {"Comp On": (78, U1 + 112), "Level On": (78, U2 + 112)}
AUTO_BTN = (496, U1 + 92, 72, 34)
MATCH_BTN = (930, U2 + 52, 140, 40)
DITHER = (930, U2 + 128, 3, 92, 40, 6)
VU1 = (920, U1 + 22, 300, 150)
VU2 = (300, U3 + 22, 300, 150)
LADDER_L = (640, U3 + 52, 570, 26)
LADDER_R = (640, U3 + 96, 570, 26)

# ------------------------------------------------------------------------------------------------
def brushed(w, h, base, seed, amount=9.0):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, 1, (h, w)).astype(np.float32)
    n = cv2.blur(n, (91, 1)) * amount + cv2.blur(rng.normal(0, 1, (h, w)).astype(np.float32), (7, 1)) * 2.0
    img = np.dstack([np.full((h, w), c * 255, np.float32) for c in base[::-1]]) + n[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)    # BGR

def cairo_layer(w, h):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    return surf, cairo.Context(surf)

def composite(base_bgr, surf):
    surf.flush()
    a = np.ndarray((surf.get_height(), surf.get_width(), 4), np.uint8, surf.get_data(), strides=(surf.get_stride(), 4, 1))
    bgr = a[..., :3].astype(np.float32); al = a[..., 3:4].astype(np.float32) / 255.0
    return np.clip(base_bgr.astype(np.float32) * (1 - al) + bgr, 0, 255).astype(np.uint8)   # cairo is premultiplied

def screw(cr, x, y, r=7):
    g = cairo.RadialGradient(x - 2, y - 2, 1, x, y, r)
    g.add_color_stop_rgb(0, 0.75, 0.75, 0.74); g.add_color_stop_rgb(1, 0.25, 0.25, 0.25)
    cr.arc(x, y, r, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.set_source_rgba(0, 0, 0, 0.8); cr.set_line_width(2); cr.move_to(x - r * 0.6, y - r * 0.3); cr.line_to(x + r * 0.6, y + r * 0.3); cr.stroke()
    cr.arc(x, y, r, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, 0.6); cr.set_line_width(1); cr.stroke()

def recess(cr, x, y, w, h, r=6):
    K.rrect(cr, x - 2, y - 2, w + 4, h + 4, r + 2); cr.set_source_rgba(0, 0, 0, 0.55); cr.fill()
    K.rrect(cr, x, y, w, h, r)
    g = cairo.LinearGradient(0, y, 0, y + h)
    g.add_color_stop_rgb(0, 0.02, 0.02, 0.02); g.add_color_stop_rgb(1, 0.07, 0.07, 0.07)
    cr.set_source(g); cr.fill()
    cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1); cr.move_to(x + r, y + h + 1.5); cr.line_to(x + w - r, y + h + 1.5); cr.stroke()

def knob_scale(cr, cx, cy, r, bipolar):
    for i in range(11):
        a = math.radians(135 + 27 * i)
        r0, r1 = r + 6, r + (13 if i in (0, 5, 10) else 10)
        cr.set_source_rgba(*ENGRAVE, 0.85 if i in (0, 5, 10) else 0.5); cr.set_line_width(1.6 if i in (0, 5, 10) else 1.1)
        cr.move_to(cx + r0 * math.cos(a), cy + r0 * math.sin(a)); cr.line_to(cx + r1 * math.cos(a), cy + r1 * math.sin(a)); cr.stroke()

def background(path):
    base = brushed(W, H, (0.075, 0.075, 0.08), 1)
    surf, cr = cairo_layer(W, H)
    # rack rails
    for x0 in (0, W - 36):
        g = cairo.LinearGradient(x0, 0, x0 + 36, 0)
        g.add_color_stop_rgba(0, 0.18, 0.18, 0.19, 0.95); g.add_color_stop_rgba(0.5, 0.30, 0.30, 0.31, 0.95); g.add_color_stop_rgba(1, 0.14, 0.14, 0.15, 0.95)
        cr.rectangle(x0, 0, 36, H); cr.set_source(g); cr.fill()
    for (x, y, w, h) in UNITS:
        # unit faceplate: bevel + shadow
        K.rrect(cr, x - 1, y + 3, w + 2, h, 4); cr.set_source_rgba(0, 0, 0, 0.7); cr.fill()
        K.rrect(cr, x, y, w, h, 4)
        g = cairo.LinearGradient(0, y, 0, y + h)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.06); g.add_color_stop_rgba(0.08, 1, 1, 1, 0.015); g.add_color_stop_rgba(1, 0, 0, 0, 0.18)
        cr.set_source(g); cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.16); cr.set_line_width(1); cr.move_to(x + 4, y + 0.5); cr.line_to(x + w - 4, y + 0.5); cr.stroke()
        for sy in (y + 22, y + h - 22):
            screw(cr, 18, sy); screw(cr, W - 18, sy)
    # unit names
    for (x, y, w, h), (t1, t2) in zip(UNITS, (("MELT", "DYNAMICS"), ("MELT", "LEVEL"), ("", ""))):
        if t1:
            K.text(cr, t1, 54, y + 40, 15, DIM, 1, spacing=3)
            K.text(cr, t2, 54, y + 64, 20, ENGRAVE, 1, weight=cairo.FONT_WEIGHT_BOLD, spacing=1.5)
    for name, (px, py) in POWER.items():
        K.text(cr, "POWER", px + 28, py - 10, 10, DIM, 1, anchor="center", spacing=1.5)
    # knobs: engraved caption, scale, value window
    for name, (x, y, s, bi, cap) in KNOBS.items():
        cx, cy = x + s / 2, y + s / 2
        knob_scale(cr, cx, cy, s * 0.445, bi)
        K.text(cr, cap, cx, y - 10 if name not in ("Ceiling", "Out Trim") else y - 10, 11 if s < BIG else 12, ENGRAVE, 0.95, anchor="center", spacing=1.6)
        lw = 96 if s >= MED else 84
        recess(cr, cx - lw / 2, y + s + (6 if s >= BIG else 12), lw, 28, 5)
    # transient bracket over Enhance + Detail
    x0, x1, by = KNOBS["Enhance"][0] + 10, KNOBS["Detail"][0] + MED - 10, U2 + 14
    cr.set_source_rgba(*ENGRAVE, 0.7); cr.set_line_width(1.2)
    cr.move_to(x0, by + 8); cr.line_to(x0, by); cr.line_to(x0 + 70, by); cr.stroke()
    cr.move_to(x1, by + 8); cr.line_to(x1, by); cr.line_to(x1 - 70, by); cr.stroke()
    K.text(cr, "TRANSIENT", (x0 + x1) / 2, by + 4, 11, ENGRAVE, 0.9, anchor="center", spacing=1.6)
    # buttons captions
    ax, ay, aw, ah = AUTO_BTN
    K.text(cr, "REL MODE", ax + aw / 2, ay - 10, 10, DIM, 1, anchor="center", spacing=1.4)
    mx, my, mw, mh = MATCH_BTN
    K.text(cr, "MONITOR", mx + mw / 2, my - 10, 11, ENGRAVE, 0.95, anchor="center", spacing=1.6)
    dx, dy, dn, dw, dh, dg = DITHER
    K.text(cr, "DITHER", dx + (dn * dw + (dn - 1) * dg) / 2, dy - 10, 11, ENGRAVE, 0.95, anchor="center", spacing=1.6)
    # VU bezels
    for (vx, vy, vw, vh), cap in ((VU1, "COMP  GAIN REDUCTION"), (VU2, "LIMITER  GAIN REDUCTION")):
        K.rrect(cr, vx - 8, vy - 8, vw + 16, vh + 16, 10); cr.set_source_rgba(0, 0, 0, 0.75); cr.fill()
        K.rrect(cr, vx - 6, vy - 6, vw + 12, vh + 12, 9)
        g = cairo.LinearGradient(0, vy - 6, 0, vy + vh + 6)
        g.add_color_stop_rgb(0, 0.32, 0.32, 0.33); g.add_color_stop_rgb(1, 0.10, 0.10, 0.11)
        cr.set_source(g); cr.set_line_width(3); cr.stroke()
        K.text(cr, cap, vx + vw / 2, vy + vh + 24, 10, DIM, 1, anchor="center", spacing=1.4)
    # ladders
    for (lx, ly, lw, lh), ch in ((LADDER_L, "L"), (LADDER_R, "R")):
        recess(cr, lx - 4, ly - 4, lw + 8, lh + 8, 6)
        K.text(cr, ch, lx - 16, ly + lh / 2 + 5, 13, ENGRAVE, 0.9, anchor="center")
    lx, ly, lw, lh = LADDER_R
    for db in (-40, -30, -24, -18, -12, -9, -6, -3, 0):
        x = lx + 4 + (lw - 8) * (db + 40) / 40
        K.text(cr, str(db), x, ly + lh + 22, 10, DIM, 1, anchor="center")
    K.text(cr, "OUTPUT", LADDER_L[0], LADDER_L[1] - 14, 11, ENGRAVE, 0.95, spacing=1.6)
    # brand plate
    bx, by2 = W - 66, U3 + H - U3 - 30
    K.text(cr, "MELTDOWN EMPIRE", bx, U3 + 186, 10, DIM, 1, anchor="right", spacing=2)
    surf_logo, crl = cairo_layer(W, H)
    crl.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); crl.set_font_size(26)
    w = sum(crl.text_extents(ch)[4] for ch in "MELT MASTER") + 2.5 * 10
    x = bx - w; y = U3 + 168
    for ch in "MELT MASTER":
        crl.move_to(x, y); crl.text_path(ch); x += crl.text_extents(ch)[4] + 2.5
    g = cairo.LinearGradient(0, y - 22, 0, y)
    g.add_color_stop_rgb(0, 1.0, 0.85, 0.65); g.add_color_stop_rgb(1, *COPPER)
    crl.set_source(g); crl.fill()
    cr.set_source_surface(surf_logo, 0, 0); cr.paint()
    img = composite(base, surf)
    cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 93])

# ------------------------------------------------------------------------------------------------
def metal_cap(size):
    """A machined aluminium cap with a black skirt (static part of the knob), as a cairo surface."""
    s, c = size, size / 2
    surf, cr = cairo_layer(s, s)
    r_sk, r_cap = s * 0.40, s * 0.33
    for i in range(10, 0, -1):
        cr.arc(c, c + s * 0.03, r_sk + i * s * 0.006, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, 0.07); cr.fill()
    g = cairo.LinearGradient(0, c - r_sk, 0, c + r_sk)
    g.add_color_stop_rgb(0, 0.24, 0.24, 0.25); g.add_color_stop_rgb(1, 0.04, 0.04, 0.05)
    cr.arc(c, c, r_sk, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    for i in range(48):   # skirt grip
        a = i * 2 * math.pi / 48
        cr.set_source_rgba(1, 1, 1, 0.07); cr.set_line_width(max(0.8, s * 0.006))
        cr.move_to(c + r_cap * 1.06 * math.cos(a), c + r_cap * 1.06 * math.sin(a)); cr.line_to(c + r_sk * 0.97 * math.cos(a), c + r_sk * 0.97 * math.sin(a)); cr.stroke()
    # brushed radial cap: thin wedges of slightly different brightness
    rng = np.random.default_rng(int(size))
    steps = 180
    for i in range(steps):
        a0, a1 = i * 2 * math.pi / steps, (i + 1.1) * 2 * math.pi / steps
        v = 0.68 + 0.10 * math.cos(2 * (a0 - 0.7)) + rng.normal(0, 0.025)
        cr.move_to(c, c); cr.arc(c, c, r_cap, a0, a1); cr.close_path(); cr.set_source_rgb(v, v, v * 1.01); cr.fill()
    g = cairo.RadialGradient(c - r_cap * 0.35, c - r_cap * 0.4, 0, c, c, r_cap)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.35); g.add_color_stop_rgba(0.6, 1, 1, 1, 0.0); g.add_color_stop_rgba(1, 0, 0, 0, 0.25)
    cr.arc(c, c, r_cap, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.arc(c, c, r_cap, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, 0.55); cr.set_line_width(max(1, s * 0.012)); cr.stroke()
    cr.arc(c, c, r_cap - s * 0.012, math.pi * 1.05, math.pi * 1.85); cr.set_source_rgba(1, 1, 1, 0.5); cr.set_line_width(max(1, s * 0.01)); cr.stroke()
    return surf

def knob_strip(path, size, bipolar, frames=127):
    cap = metal_cap(size)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size * frames)
    cr = cairo.Context(surf)
    c = size / 2
    r_ring = size * 0.445
    A0, A1 = math.radians(135), math.radians(405)
    for f in range(frames):
        v = f / (frames - 1)
        cr.save(); cr.translate(0, f * size)
        cr.set_line_width(size * 0.035); cr.set_source_rgba(0, 0, 0, 0.75); cr.arc(c, c, r_ring, A0, A1); cr.stroke()
        av = A0 + (A1 - A0) * v
        a0, a1 = (math.radians(270), av) if bipolar else (A0, av)
        if a1 < a0: a0, a1 = a1, a0
        if a1 - a0 > 0.01:
            K.glow_arc(cr, c, c, r_ring, a0, a1, COPPER, size * 0.022)
        cr.set_source_surface(cap, 0, 0); cr.paint()
        # engraved pointer
        r0, r1 = size * 0.08, size * 0.31
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_source_rgba(0.05, 0.05, 0.05, 0.95); cr.set_line_width(max(2, size * 0.028))
        cr.move_to(c + r0 * math.cos(av), c + r0 * math.sin(av)); cr.line_to(c + r1 * math.cos(av), c + r1 * math.sin(av)); cr.stroke()
        cr.set_line_cap(cairo.LINE_CAP_BUTT)
        cr.restore()
    surf.write_to_png(path)

def vu_strip(path, w, h, frames=101):
    """Back-lit GR meter: 0 dB at the right, -20 at the left; the needle follows the value."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    face, fcr = cairo_layer(w, h)
    g = cairo.RadialGradient(w / 2, h * 0.9, 10, w / 2, h * 0.7, w * 0.7)
    g.add_color_stop_rgb(0, 1.0, 0.93, 0.74); g.add_color_stop_rgb(0.6, 0.93, 0.80, 0.55); g.add_color_stop_rgb(1, 0.55, 0.42, 0.25)
    K.rrect(fcr, 0, 0, w, h, 6); fcr.set_source(g); fcr.fill()
    px, py, R = w / 2, h * 1.18, h * 0.98
    amin, amax = math.radians(-138), math.radians(-42)
    ang = lambda db: amin + (amax - amin) * (db + 20) / 20
    fcr.set_source_rgba(0.12, 0.08, 0.05, 0.9); fcr.set_line_width(1.6)
    fcr.arc(px, py, R * 0.82, amin, amax); fcr.stroke()
    fcr.set_source_rgba(0.75, 0.12, 0.08, 0.9); fcr.set_line_width(4)
    fcr.arc(px, py, R * 0.84, ang(-3), amax); fcr.stroke()
    for db in range(-20, 1):
        a = ang(db); major = db % 5 == 0 or db in (-1, -2, -3)
        r0, r1 = R * 0.82, R * (0.90 if major else 0.86)
        fcr.set_source_rgba(0.12, 0.08, 0.05, 0.9); fcr.set_line_width(1.4 if major else 0.9)
        fcr.move_to(px + r0 * math.cos(a), py + r0 * math.sin(a)); fcr.line_to(px + r1 * math.cos(a), py + r1 * math.sin(a)); fcr.stroke()
        if major:
            K.text(fcr, str(abs(db)) if db else "0", px + R * 0.98 * math.cos(a), py + R * 0.98 * math.sin(a) + 4, 11, (0.15, 0.10, 0.06), 1, anchor="center")
    K.text(fcr, "dB GR", w / 2, h * 0.70, 11, (0.25, 0.17, 0.10), 0.9, anchor="center", spacing=1.5)
    K.text(fcr, "MELT", 14, h - 12, 9, (0.3, 0.2, 0.12), 0.8, spacing=1.5)
    for f in range(frames):
        v = f / (frames - 1)
        cr.save(); cr.translate(0, f * h)
        cr.rectangle(0, 0, w, h); cr.clip()
        cr.set_source_surface(face, 0, 0); cr.paint()
        a = amin + (amax - amin) * v
        cr.set_source_rgba(0, 0, 0, 0.25); cr.set_line_width(2.4)
        cr.move_to(px + 3, py + 4); cr.line_to(px + 3 + R * 0.93 * math.cos(a), py + 4 + R * 0.93 * math.sin(a)); cr.stroke()
        cr.set_source_rgb(0.08, 0.06, 0.05); cr.set_line_width(1.8)
        cr.move_to(px, py); cr.line_to(px + R * 0.93 * math.cos(a), py + R * 0.93 * math.sin(a)); cr.stroke()
        # glass reflection
        g2 = cairo.LinearGradient(0, 0, w, h)
        g2.add_color_stop_rgba(0, 1, 1, 1, 0.0); g2.add_color_stop_rgba(0.45, 1, 1, 1, 0.12); g2.add_color_stop_rgba(0.5, 1, 1, 1, 0.0)
        K.rrect(cr, 0, 0, w, h, 6); cr.set_source(g2); cr.fill()
        cr.restore()
    surf.write_to_png(path)

def ladder_strip(path, w, h, frames=81):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    nseg = 40
    sw = (w - 8) / nseg
    for f in range(frames):
        lvl = -40 + 40 * f / (frames - 1)
        cr.save(); cr.translate(0, f * h)
        for i in range(nseg):
            db = -40 + (i + 1)
            col = (0.25, 0.95, 0.45) if db <= -9 else ((1.0, 0.75, 0.2) if db <= -2 else (1.0, 0.22, 0.15))
            on = db <= lvl + 0.01
            x = 4 + i * sw
            if on:
                K.rrect(cr, x - 1, 1, sw + 1, h - 2, 3); cr.set_source_rgba(*col, 0.18); cr.fill()
            K.rrect(cr, x + 1, 4, sw - 3, h - 8, 2)
            cr.set_source_rgba(*col, 1.0 if on else 0.10); cr.fill()
        cr.restore()
    surf.write_to_png(path)

def power_png(path, on, s=56):
    surf, cr = cairo_layer(s, s)
    c = s / 2
    if on:
        for r, al in ((c, 0.12), (c * 0.85, 0.2)):
            cr.arc(c, c, r, 0, 2 * math.pi); cr.set_source_rgba(*AMBER, al); cr.fill()
    g = cairo.LinearGradient(0, 4, 0, s - 4)
    g.add_color_stop_rgb(0, 0.55, 0.55, 0.56); g.add_color_stop_rgb(1, 0.15, 0.15, 0.16)
    cr.arc(c, c, c * 0.68, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    g = cairo.RadialGradient(c - 4, c - 6, 1, c, c, c * 0.5)
    if on:
        g.add_color_stop_rgb(0, 1, 0.95, 0.8); g.add_color_stop_rgb(1, *AMBER)
    else:
        g.add_color_stop_rgb(0, 0.35, 0.3, 0.25); g.add_color_stop_rgb(1, 0.12, 0.10, 0.08)
    cr.arc(c, c, c * 0.48, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.arc(c, c, c * 0.48, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, 0.6); cr.set_line_width(1.2); cr.stroke()
    surf.write_to_png(path)

def hw_button(path, w, h, label, on):
    surf, cr = cairo_layer(w, h)
    K.rrect(cr, 1, 2, w - 2, h - 2, 6); cr.set_source_rgba(0, 0, 0, 0.6); cr.fill()
    K.rrect(cr, 1, 1, w - 2, h - 3, 6)
    g = cairo.LinearGradient(0, 0, 0, h)
    g.add_color_stop_rgb(0, 0.36, 0.36, 0.37); g.add_color_stop_rgb(1, 0.13, 0.13, 0.14)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(1, 1, 1, 0.18); cr.set_line_width(1); cr.stroke()
    lx, ly = 13, h / 2
    if on:
        cr.arc(lx, ly, 8, 0, 2 * math.pi); cr.set_source_rgba(*AMBER, 0.25); cr.fill()
    cr.arc(lx, ly, 4, 0, 2 * math.pi); cr.set_source_rgb(*(AMBER if on else (0.25, 0.18, 0.1))); cr.fill()
    K.text(cr, label, (w + 18) / 2, h / 2 + 4.5, 12, (1, 1, 1) if on else (0.75, 0.75, 0.75), 1, anchor="center", spacing=1.0)
    surf.write_to_png(path)

# ------------------------------------------------------------------------------------------------
def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    background(os.path.join(OUT, "bg.jpg"))
    for s in (MED, BIG, SMALL):
        knob_strip(os.path.join(OUT, "knob%d.png" % s), s, False)
        knob_strip(os.path.join(OUT, "knob%d_bi.png" % s), s, True)
    vu_strip(os.path.join(OUT, "vu.png"), VU1[2], VU1[3])
    ladder_strip(os.path.join(OUT, "ladder.png"), LADDER_L[2], LADDER_L[3])
    power_png(os.path.join(OUT, "power_on.png"), True); power_png(os.path.join(OUT, "power_off.png"), False)
    hw_button(os.path.join(OUT, "auto_on.png"), AUTO_BTN[2], AUTO_BTN[3], "AUTO", True)
    hw_button(os.path.join(OUT, "auto_off.png"), AUTO_BTN[2], AUTO_BTN[3], "AUTO", False)
    hw_button(os.path.join(OUT, "match_on.png"), MATCH_BTN[2], MATCH_BTN[3], "MATCH LOUD", True)
    hw_button(os.path.join(OUT, "match_off.png"), MATCH_BTN[2], MATCH_BTN[3], "MATCH LOUD", False)
    for i, lab in enumerate(("OFF", "24-BIT", "16 SH")):
        hw_button(os.path.join(OUT, "dith%d_on.png" % i), DITHER[3], DITHER[4], lab, True)
        hw_button(os.path.join(OUT, "dith%d_off.png" % i), DITHER[3], DITHER[4], lab, False)

    defs = []
    for s in (MED, BIG, SMALL):
        for bi in (False, True):
            nm = "knob%d%s" % (s, "Bi" if bi else "")
            defs.append((nm, K.knob_def("knob%d%s.png" % (s, "_bi" if bi else ""), s, COPPER, "knob overlay bipolar" if bi else "knob overlay")))
    def toggle_def(img, w, h):
        kids = [K.focus(w, h, COPPER, 0.0), G.entry("b", "Button", G.button_data(img + "_on.png", img + "_off.png", 1, 1), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
        return G.component_definition(G.control_actions("menu overlay", double_click=False), kids, "00000000")
    defs += [("power", toggle_def("power", 56, 56)), ("autoBtn", toggle_def("auto", AUTO_BTN[2], AUTO_BTN[3])),
             ("matchBtn", toggle_def("match", MATCH_BTN[2], MATCH_BTN[3]))]
    dx, dy, dn, dw, dh, dg = DITHER
    dk = [K.focus(dn * dw + (dn - 1) * dg, dh, COPPER, 0.0)]
    for i in range(dn):
        dk.append(G.entry("d%d" % i, "Button", G.button_data("dith%d_on.png" % i, "dith%d_off.png" % i, i, dn),
                          "%d 0 %d %d" % (i * (dw + dg), dw, dh), "No", "Show", "Always"))
    defs.append(("ditherRadio", G.component_definition(G.control_actions("menu overlay", double_click=False), dk, "00000000")))
    defs += [("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), "ff0b0b0c")),
             ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), "ff0b0b0c")),
             ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), "ff0b0b0c"))]

    kids = [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "bg.jpg")),
                    "0 0 1280 628", "No", "Show", "Always")]

    def ctl(name, comp, x, y, w, h):
        kids.append(G.entry(name, comp, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h),
                            "Yes", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def lcd(name, x, y, w, h):
        kids.append(G.entry(name + " value", "Label", K.label("Value", AMBER, 20.0, "horizontallyCentred verticallyCentred", "Roboto", "Medium"),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def strip_img(name, img, frames, rect):
        kids.append(G.entry(name + " meter", "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", img),
                                                            ("numFrames", frames), ("handleName", "Data")),
                            "%d %d %d %d" % rect, "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    for name, (x, y, s, bi, cap) in KNOBS.items():
        ctl(name, "knob%d%s" % (s, "Bi" if bi else ""), x, y, s, s)
        lw = 96 if s >= MED else 84
        lcd(name, int(x + s / 2 - lw / 2), y + s + (6 if s >= BIG else 12), lw, 28)
    for name, (px, py) in POWER.items():
        ctl(name, "power", px, py, 56, 56)
    ctl("Auto Rel", "autoBtn", *AUTO_BTN)
    ctl("Match Loud", "matchBtn", *MATCH_BTN)
    ctl("Dither", "ditherRadio", dx, dy, dn * dw + (dn - 1) * dg, dh)
    strip_img("Comp GR", "vu.png", 101, VU1)
    strip_img("Limit GR", "vu.png", 101, VU2)
    strip_img("Out L", "ladder.png", 81, LADDER_L)
    strip_img("Out R", "ladder.png", 81, LADDER_R)

    repl = [G.obj(("key", by[n].handle), ("value", list(by[n].choices))) for n in ("Comp On", "Auto Rel", "Level On", "Dither", "Match Loud")]
    groups = [(13, ["Attack", "Release", "Ratio", "Threshold"]), (9, ["Enhance", "Detail", "Gain", "Impact"]),
              (5, ["Ceiling", "Out Trim", "Match Loud", "Dither"])]
    tab = G.obj(("version", 1), ("tabName", "MASTER"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", G.component_definition([], kids, "ff0b0b0c")),
                ("qlinkBoundsData", ["%d %d %d %d" % (x - 2, y - 2, w + 4, h + 4) for (x, y, w, h) in UNITS]))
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
    print("Melt Master skin written to", OUT)

if __name__ == "__main__":
    build()
