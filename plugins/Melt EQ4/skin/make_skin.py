#!/usr/bin/env python3
"""Melt EQ4 skin, drawn from Tony's own EQ4 design: a blue brushed panel with coloured knobs, a black top bar
and a black meter strip. The MPC / third-party logos from the mockup are NOT reproduced; the branding is Meltdown Empire.

Layout is specified in the mockup's own pixel space (1672 x 941) and scaled to the 1280 x 720 skin.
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
W, H = 1280, 720
SC = W / 1672.0
BGHEX = "ff0b0c0e"
WHITE = (0.97, 0.97, 0.97)
A0, A1 = math.radians(135), math.radians(405)   # knob travel: 7:30 -> 4:30, 0 at 12 o'clock


def S(v):
    return v * SC


# ---- layout (mockup pixels) -------------------------------------------------------------------
KR = 88                         # knob image half-size in mockup px (cap radius ~62)
BANDS = [  # param, cap colour, centre, label, label pos, icon
    ("Sub",     (0.10, 0.10, 0.11), (232, 330), "SUB",     (397, 220), "bell"),
    ("160 Hz",  (0.06, 0.52, 0.20), (605, 330), "160 Hz",  (772, 220), "bell"),
    ("2.5 kHz", (0.98, 0.45, 0.05), (985, 330), "2.5 kHz", (1144, 220), "shelf"),
    ("40 Hz",   (0.10, 0.50, 0.92), (425, 520), "40 Hz",   (583, 568), "bell"),
    ("650 Hz",  (0.88, 0.10, 0.10), (797, 520), "650 Hz",  (950, 572), "bell"),
]
AIRG = ("Air Gain", (0.98, 0.86, 0.05), (1178, 515))
AIRF_C, AIRF_R = (1372, 330), 92
AIRF_ANG = [math.radians(a) for a in (180, 205, 230, 255, 280, 305, 330)]
AIRF_LBL = ["OFF", "2.5", "5", "10", "15", "20", "40"]
TRIM_C, TRIM_R = (1530, 515), 30
INOUT = (86, 500, 200, 118)      # x y w h: LED + round button
PEAK_C, SIG_C = (1443, 455), (1443, 555)
LED_R = 24
PANEL = (14, 150, 1644, 542)
MET_X, MET_W, MET_H = 148, 398, 34
MET_Y = (752, 812)
SCREWS = [(44, 52), (1630, 52), (52, 190), (1620, 190), (54, 428), (1616, 428), (50, 662), (1616, 662), (48, 868), (1630, 878),
          (488, 245), (865, 245), (672, 582), (1044, 582)]


# ---- drawing helpers --------------------------------------------------------------------------
def surface(w, h, fmt=cairo.FORMAT_ARGB32):
    s = cairo.ImageSurface(fmt, int(w), int(h))
    return s, cairo.Context(s)


def chrome_text(cr, s, x, y, size, anchor="left", spacing=0.0):
    cr.select_font_face(K.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(size)
    wd = sum(cr.text_extents(ch)[4] for ch in s) + spacing * (len(s) - 1)
    if anchor == "center": x -= wd / 2
    elif anchor == "right": x -= wd
    xx = x
    for ch in s:
        cr.move_to(xx, y); cr.text_path(ch); xx += cr.text_extents(ch)[4] + spacing
    g = cairo.LinearGradient(0, y - size * 0.75, 0, y)
    g.add_color_stop_rgb(0, 0.98, 0.98, 0.99); g.add_color_stop_rgb(0.48, 0.70, 0.72, 0.75)
    g.add_color_stop_rgb(0.52, 0.52, 0.54, 0.57); g.add_color_stop_rgb(1, 0.90, 0.91, 0.93)
    cr.set_source(g); cr.fill_preserve(); cr.set_source_rgba(0, 0, 0, 0.5); cr.set_line_width(1.0); cr.stroke()


def screw(cr, x, y, r):
    g = cairo.RadialGradient(x - r * 0.3, y - r * 0.4, r * 0.1, x, y, r)
    g.add_color_stop_rgb(0, 0.35, 0.36, 0.38); g.add_color_stop_rgb(1, 0.05, 0.05, 0.06)
    cr.arc(x, y, r, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.arc(x, y, r, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, 0.8); cr.set_line_width(1.2); cr.stroke()
    cr.set_source_rgba(0, 0, 0, 0.85); cr.set_line_width(max(1.5, r * 0.28)); cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for dx, dy in ((0.5, 0), (0, 0.5)):
        cr.move_to(x - r * dx, y - r * dy); cr.line_to(x + r * dx, y + r * dy); cr.stroke()


def curve_icon(cr, x, y, w, kind):
    cr.set_source_rgb(*WHITE); cr.set_line_width(S(5)); cr.set_line_cap(cairo.LINE_CAP_ROUND)
    h = w * 0.22
    if kind == "bell":
        cr.move_to(x - w / 2, y)
        for i in range(61):
            t = i / 60; cr.line_to(x - w / 2 + t * w, y - h * math.exp(-((t - 0.5) / 0.16) ** 2))
        cr.stroke()
        cr.move_to(x - w / 2, y)
        for i in range(61):
            t = i / 60; cr.line_to(x - w / 2 + t * w, y + h * math.exp(-((t - 0.5) / 0.16) ** 2))
        cr.stroke()
    else:  # shelf (up and down)
        for sgn in (-1, 1):
            cr.move_to(x - w / 2, y)
            for i in range(61):
                t = i / 60; cr.line_to(x - w / 2 + t * w, y + sgn * h / (1 + math.exp(-(t - 0.5) * 14)))
            cr.stroke()


def knob_scale(cr, cx, cy, r, labels, n_ticks=21, size=S(34)):
    """ticks around a knob (mockup px already scaled) and numbers at given normalised positions"""
    for i in range(n_ticks):
        v = i / (n_ticks - 1); a = A0 + v * (A1 - A0)
        major = any(abs(v - lv) < 1e-6 for lv, _ in labels)
        r1, r2 = r + S(6), r + S(22 if major else 14)
        cr.set_source_rgb(*WHITE); cr.set_line_width(S(4.5 if major else 3))
        cr.move_to(cx + r1 * math.cos(a), cy + r1 * math.sin(a)); cr.line_to(cx + r2 * math.cos(a), cy + r2 * math.sin(a)); cr.stroke()
    for v, s in labels:
        a = A0 + v * (A1 - A0); rr = r + S(44)
        K.text(cr, s, cx + rr * math.cos(a), cy + rr * math.sin(a) + size * 0.36, size, WHITE, 1, anchor="center")


def knob_frame(cr, c, size, cap_rgb, angle, pointer=(0.96, 0.96, 0.96), skirt=True):
    rb = size * 0.43          # black skirt
    rc = size * 0.345         # coloured cap
    # shadow
    for i in range(8, 0, -1):
        cr.arc(c + size * 0.02, c + size * 0.04, rb + i * size * 0.006, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, 0.07); cr.fill()
    if skirt:
        g = cairo.LinearGradient(c, c - rb, c, c + rb)
        g.add_color_stop_rgb(0, 0.22, 0.22, 0.24); g.add_color_stop_rgb(1, 0.02, 0.02, 0.03)
        cr.arc(c, c, rb, 0, 2 * math.pi); cr.set_source(g); cr.fill()
        cr.set_line_width(max(0.6, size * 0.006))
        for i in range(48):
            a = angle + i * 2 * math.pi / 48
            cr.set_source_rgba(1, 1, 1, 0.07)
            cr.move_to(c + rc * 1.04 * math.cos(a), c + rc * 1.04 * math.sin(a)); cr.line_to(c + rb * 0.97 * math.cos(a), c + rb * 0.97 * math.sin(a)); cr.stroke()
    # coloured cap
    r_, g_, b_ = cap_rgb
    g = cairo.RadialGradient(c - rc * 0.35, c - rc * 0.45, rc * 0.05, c, c, rc * 1.05)
    g.add_color_stop_rgb(0, min(1, r_ * 1.15 + 0.25), min(1, g_ * 1.15 + 0.25), min(1, b_ * 1.15 + 0.25))
    g.add_color_stop_rgb(0.55, r_, g_, b_); g.add_color_stop_rgb(1, r_ * 0.45, g_ * 0.45, b_ * 0.45)
    cr.arc(c, c, rc, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.arc(c, c, rc - 0.5, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, 0.55); cr.set_line_width(max(1.0, size * 0.012)); cr.stroke()
    # pointer line from the centre to the rim
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    x0, y0 = c + rc * 0.02 * math.cos(angle), c + rc * 0.02 * math.sin(angle)
    x1, y1 = c + rc * 0.97 * math.cos(angle), c + rc * 0.97 * math.sin(angle)
    cr.set_source_rgba(0, 0, 0, 0.35); cr.set_line_width(size * 0.07); cr.move_to(x0 + 1, y0 + 2); cr.line_to(x1 + 1, y1 + 2); cr.stroke()
    cr.set_source_rgb(*pointer); cr.set_line_width(size * 0.052); cr.move_to(x0, y0); cr.line_to(x1, y1); cr.stroke()


def knob_strip(path, size, cap_rgb, angles, pointer=(0.96, 0.96, 0.96), skirt=True):
    surf, cr = surface(size, size * len(angles))
    for f, a in enumerate(angles):
        cr.save(); cr.translate(0, f * size); knob_frame(cr, size / 2, size, cap_rgb, a, pointer, skirt); cr.restore()
    surf.write_to_png(path)


def led(cr, x, y, r, rgb, on):
    if on:
        rg = cairo.RadialGradient(x, y, 0, x, y, r * 2.2); rg.add_color_stop_rgba(0, *rgb, 0.65); rg.add_color_stop_rgba(1, *rgb, 0)
        cr.set_source(rg); cr.arc(x, y, r * 2.2, 0, 2 * math.pi); cr.fill()
    cr.arc(x, y, r * 1.25, 0, 2 * math.pi); cr.set_source_rgb(0.05, 0.05, 0.06); cr.fill()
    g = cairo.RadialGradient(x - r * 0.3, y - r * 0.35, r * 0.05, x, y, r)
    hi = tuple(min(1, c * 0.6 + 0.5) for c in rgb) if on else (0.16, 0.16, 0.17)
    lo = rgb if on else (0.03, 0.03, 0.04)
    g.add_color_stop_rgb(0, *hi); g.add_color_stop_rgb(1, *lo)
    cr.arc(x, y, r, 0, 2 * math.pi); cr.set_source(g); cr.fill()


def led_strip(path, rgb):
    d = int(S(LED_R * 2 * 2.2)) + 2
    surf, cr = surface(d, d * 2)
    for f in range(2):
        led(cr, d / 2, f * d + d / 2, S(LED_R) * 0.55, rgb, bool(f))
    surf.write_to_png(path)
    return d


def inout_png(path, on):
    w, h = S(INOUT[2]), S(INOUT[3])
    surf, cr = surface(w, h)
    led(cr, S(122 - INOUT[0]), S(548 - INOUT[1]), S(14), (0.25, 0.95, 0.30), on)
    bx, by, br = S(222 - INOUT[0]), S(555 - INOUT[1]), S(44)
    for i in range(6, 0, -1):
        cr.arc(bx + 1, by + 3, br + i * 1.2, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, 0.09); cr.fill()
    cr.arc(bx, by, br, 0, 2 * math.pi); cr.set_source_rgb(0.04, 0.04, 0.05); cr.fill()
    g = cairo.RadialGradient(bx - br * 0.3, by - br * 0.4, br * 0.1, bx, by, br * (0.78 if on else 0.82))
    g.add_color_stop_rgb(0, 0.24, 0.24, 0.26); g.add_color_stop_rgb(1, 0.05, 0.05, 0.06)
    cr.arc(bx, by + (1.5 if on else 0), br * (0.78 if on else 0.82), 0, 2 * math.pi); cr.set_source(g); cr.fill()
    surf.write_to_png(path)


def meter_png(path, lit):
    w, h = int(S(MET_W)), int(S(MET_H))
    n = 26
    surf, cr = surface(w, h)
    sw = w / n
    for i in range(n):
        t = i / (n - 1)
        if t < 0.45: rgb = (0.35 + t, 0.95, 0.12)
        elif t < 0.78: rgb = (0.95, 0.85 - (t - 0.45), 0.08)
        else: rgb = (1.0, 0.42, 0.05)
        K.rrect(cr, i * sw + 1.2, 1, sw - 2.4, h - 2, 1.5)
        cr.set_source_rgba(*(rgb if lit else (0.22, 0.22, 0.23)), 1.0 if lit else 0.8); cr.fill()
    surf.write_to_png(path)


def background(path):
    surf, cr = surface(W, H, cairo.FORMAT_RGB24)
    # black chassis
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, 0.10, 0.10, 0.11); g.add_color_stop_rgb(1, 0.04, 0.04, 0.05)
    cr.set_source(g); cr.paint()
    K.rrect(cr, 3, 3, W - 6, H - 6, 14); cr.set_source_rgba(1, 1, 1, 0.12); cr.set_line_width(2); cr.stroke()
    # top bar: brand left, name window, brand right
    chrome_text(cr, "MELT", S(135), S(101), S(80), spacing=S(4))
    K.rrect(cr, S(410), S(28), S(902), S(88), S(12)); cr.set_source_rgb(0.02, 0.02, 0.025); cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1.5); cr.stroke()
    K.text(cr, "MELT EQ4", S(455), S(92), S(48), WHITE, 1, spacing=S(1.5))
    K.text(cr, "MELTDOWN", S(1590), S(80), S(44), WHITE, 1, anchor="right", spacing=S(1))
    K.text(cr, "EMPIRE", S(1590), S(108), S(26), (1.0, 0.45, 0.12), 1, anchor="right", spacing=S(6))
    # blue brushed panel
    px, py, pw, ph = (S(v) for v in PANEL)
    K.rrect(cr, px - 2, py - 2, pw + 4, ph + 4, S(14)); cr.set_source_rgb(0.02, 0.02, 0.03); cr.fill()
    K.rrect(cr, px, py, pw, ph, S(12))
    g = cairo.LinearGradient(0, py, 0, py + ph)
    g.add_color_stop_rgb(0, 0.16, 0.50, 0.95); g.add_color_stop_rgb(0.5, 0.10, 0.42, 0.88); g.add_color_stop_rgb(1, 0.07, 0.33, 0.76)
    cr.set_source(g); cr.fill()
    K.rrect(cr, px, py, pw, ph, S(12)); cr.set_source_rgba(0.55, 0.78, 1.0, 0.8); cr.set_line_width(S(3)); cr.stroke()
    # panel lettering
    K.text(cr, "EQ4", S(38), S(265), S(56), WHITE, 1)
    for name, rgb, (cx, cy), lbl, (lx, ly), icon in BANDS:
        knob_scale(cr, S(cx), S(cy), S(62 + 14), [(0.0, "5"), (0.25, "3"), (0.5, "0"), (0.75, "3"), (1.0, "5")])
        K.text(cr, lbl, S(lx), S(ly + 12), S(34), WHITE, 1, anchor="center")
        curve_icon(cr, S(lx), S(ly + 38), S(86), icon)
    cx, cy = AIRG[2]
    knob_scale(cr, S(cx), S(cy), S(76), [(0.0, "0"), (0.2, "2"), (0.4, "4"), (0.6, "6"), (0.8, "8"), (1.0, "10")])
    K.text(cr, "AIR", S(1335), S(580), S(32), WHITE, 1, anchor="center")
    K.text(cr, "GAIN", S(1335), S(618), S(32), WHITE, 1, anchor="center")
    # AIR frequency selector: ticks + labels at each step
    ax, ay = S(AIRF_C[0]), S(AIRF_C[1])
    for a, s in zip(AIRF_ANG, AIRF_LBL):
        r1, r2 = S(AIRF_R - 14), S(AIRF_R + 4)
        cr.set_source_rgb(*WHITE); cr.set_line_width(S(4.5))
        cr.move_to(ax + r1 * math.cos(a), ay + r1 * math.sin(a)); cr.line_to(ax + r2 * math.cos(a), ay + r2 * math.sin(a)); cr.stroke()
        rr = S(AIRF_R + 30) if s != "OFF" else S(AIRF_R + 42)
        K.text(cr, s, ax + rr * math.cos(a), ay + rr * math.sin(a) + S(12), S(32), WHITE, 1, anchor="center")
    K.text(cr, "kHz", S(1594), S(316), S(32), WHITE, 1, anchor="center")
    cr.set_source_rgb(*WHITE); cr.set_line_width(S(5)); cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.move_to(S(1558), S(345)); cr.line_to(S(1580), S(345)); cr.curve_to(S(1590), S(345), S(1594), S(333), S(1604), S(333)); cr.line_to(S(1628), S(333)); cr.stroke()
    K.text(cr, "AIR", S(1508), S(375), S(34), WHITE, 1, anchor="center")
    K.text(cr, "IN/OUT", S(122), S(607), S(28), WHITE, 1, anchor="center")
    K.text(cr, "PEAK", S(1443), S(518), S(32), WHITE, 1, anchor="center")
    K.text(cr, "SIGNAL", S(1450), S(622), S(32), WHITE, 1, anchor="center")
    K.text(cr, "LEVEL", S(1600), S(502), S(28), WHITE, 1, anchor="center")
    K.text(cr, "TRIM", S(1600), S(532), S(28), WHITE, 1, anchor="center")
    # bottom strip: meters, name display, brand
    K.rrect(cr, S(14), S(712), S(1644), S(210), S(12)); cr.set_source_rgb(0.06, 0.06, 0.07); cr.fill()
    K.rrect(cr, S(60), S(730), S(1156), S(145), S(10)); cr.set_source_rgb(0.02, 0.02, 0.025); cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, 0.08); cr.set_line_width(1.2); cr.stroke()
    K.text(cr, "IN", S(108), S(783), S(26), WHITE, 1, anchor="center")
    K.text(cr, "OUT", S(112), S(843), S(26), WHITE, 1, anchor="center")
    for xx in (585, 1086):
        cr.set_source_rgba(1, 1, 1, 0.18); cr.rectangle(S(xx), S(745), 1.5, S(115)); cr.fill()
    K.text(cr, "MELT EQ4", S(836), S(792), S(40), WHITE, 1, anchor="center", spacing=S(1.5))
    cr.set_source_rgba(1, 1, 1, 0.5); cr.rectangle(S(620), S(808), S(432), 1.5); cr.fill()
    K.text(cr, "MELTDOWN EMPIRE", S(836), S(846), S(26), (0.80, 0.80, 0.82), 1, anchor="center", spacing=S(3))
    chrome_text(cr, "EQ4", S(1448), S(840), S(104), anchor="center", spacing=S(6))
    for x, y in SCREWS:
        screw(cr, S(x), S(y), S(22))
    surf.write_to_png(path + ".tmp.png")
    img = cv2.imread(path + ".tmp.png"); os.remove(path + ".tmp.png")
    # brushed texture on the blue panel only
    rng = np.random.default_rng(7)
    streak = rng.normal(0, 1, (img.shape[0], 1, 1)).astype(np.float32)
    streak = cv2.GaussianBlur(streak[:, :, 0], (1, 5), 0).reshape(-1, 1, 1) * 5.0
    fine = cv2.blur(rng.normal(0, 6, img.shape).astype(np.float32), (41, 1))
    mask = np.zeros(img.shape[:2], np.float32)
    x0, y0, x1, y1 = int(S(PANEL[0])), int(S(PANEL[1])), int(S(PANEL[0] + PANEL[2])), int(S(PANEL[1] + PANEL[3]))
    mask[y0:y1, x0:x1] = 1.0
    out = img.astype(np.float32) + (streak + fine) * mask[..., None] + rng.normal(0, 1.2, img.shape)
    cv2.imwrite(path, np.clip(out, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])


# ---- skin JSON ---------------------------------------------------------------------------------
def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    background(os.path.join(OUT, "bg.jpg"))

    ks = int(S(KR * 2))
    cont = [A0 + i / 126 * (A1 - A0) for i in range(127)]
    knobs = {}
    for name, rgb, c, *_ in BANDS:
        f = "k_%s.png" % name.replace(" ", "").replace(".", "")
        knob_strip(os.path.join(OUT, f), ks, rgb, cont); knobs[name] = (f, ks, c, 127)
    f = "k_airgain.png"; knob_strip(os.path.join(OUT, f), ks, AIRG[1], cont); knobs[AIRG[0]] = (f, ks, AIRG[2], 127)
    fs = int(S(AIRF_R * 2 - 16))
    knob_strip(os.path.join(OUT, "k_airfreq.png"), fs, (0.12, 0.55, 0.95), AIRF_ANG); knobs["Air Freq"] = ("k_airfreq.png", fs, AIRF_C, 7)
    ts = int(S(TRIM_R * 2 + 14))
    knob_strip(os.path.join(OUT, "k_trim.png"), ts, (0.78, 0.62, 0.25), cont, pointer=(0.25, 0.18, 0.05), skirt=False)
    knobs["Level Trim"] = ("k_trim.png", ts, TRIM_C, 127)
    for on in (True, False):
        inout_png(os.path.join(OUT, "inout_%s.png" % ("on" if on else "off")), on)
    ld = led_strip(os.path.join(OUT, "led_peak.png"), (1.0, 0.15, 0.10))
    led_strip(os.path.join(OUT, "led_sig.png"), (0.25, 0.95, 0.30))
    meter_png(os.path.join(OUT, "meter_on.png"), True)
    meter_png(os.path.join(OUT, "meter_off.png"), False)

    defs = [("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), BGHEX)),
            ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), BGHEX)),
            ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), BGHEX))]
    for name, (f, size, c, frames) in knobs.items():
        bip = name not in ("Air Gain", "Air Freq")
        kids = [K.focus(size, size, (1, 1, 1), 4.0),
                G.entry("knob", "Knob", G.knob_filmstrip_data(f, frames), "0 0 %d %d" % (size, size), "No", "Show", "Always")]
        ov = "menu overlay" if name == "Air Freq" else ("knob overlay bipolar" if bip else "knob overlay")
        defs.append(("def " + name, G.component_definition(G.control_actions(ov), kids, "00000000")))

    k = [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "bg.jpg")),
                 "0 0 %d %d" % (W, H), "No", "Show", "Always")]
    for name, (f, size, c, frames) in knobs.items():
        k.append(G.entry(name, "def " + name, G.obj(("version", 1), ("handleName", "Data")),
                         "%d %d %d %d" % (round(S(c[0]) - size / 2), round(S(c[1]) - size / 2), size, size),
                         "Yes", "Hide", "Always", remap=[("Data", by[name].handle)]))
    k.append(G.entry("In", "Button", G.button_data("inout_on.png", "inout_off.png", 1, 1),
                     "%d %d %d %d" % (S(INOUT[0]), S(INOUT[1]), S(INOUT[2]), S(INOUT[3])),
                     "No", "Hide", "Always", remap=[("Data", by["In"].handle)]))

    def film(name, c, file, param):
        return G.entry(name, "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", file),
                                            ("numFrames", 2), ("handleName", "Data")),
                       "%d %d %d %d" % (round(S(c[0]) - ld / 2), round(S(c[1]) - ld / 2), ld, ld), "No", "Show", "Always",
                       remap=[("Data", "Parameter %d" % param)])

    def meter(name, y, param):
        h_ = "Parameter %d" % param
        return G.entry(name, "Meter", G.obj(("version", 3), ("direction", "Right"), ("invert", False),
                                            ("inactiveImage", "meter_off.png"), ("peakImage", "meter_on.png"), ("rmsImage", "meter_on.png"),
                                            ("peakHandle", h_), ("rmsHandle", h_), ("peakHoldHandle", h_),
                                            ("peakHoldSize", 1), ("peakHoldColour", "00000000")),
                       "%d %d %d %d" % (S(MET_X), S(y), int(S(MET_W)), int(S(MET_H))), "No", "Show", "Always")

    k.append(film("peak", PEAK_C, "led_peak.png", by["Peak"].index))
    k.append(film("signal", SIG_C, "led_sig.png", by["Signal"].index))
    k.append(meter("meterIn", MET_Y[0], by["Meter In"].index))
    k.append(meter("meterOut", MET_Y[1], by["Meter Out"].index))

    repl = [G.obj(("key", by["Air Freq"].handle), ("value", list(by["Air Freq"].choices)))]
    q = [(13, ["Sub", "40 Hz", "160 Hz", "650 Hz"]), (9, ["2.5 kHz", "Air Gain", "Air Freq", "Level Trim"]), (5, ["In"])]
    tabs = [G.obj(("version", 1), ("tabName", "EQ4"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                  ("componentDefinition", G.component_definition([], k, BGHEX)),
                  ("qlinkBoundsData", ["%d %d %d %d" % (S(120), S(160), S(1000), S(520)),
                                       "%d %d %d %d" % (S(1080), S(160), S(570), S(520)),
                                       "%d %d %d %d" % (S(60), S(490), S(240), S(140))]))]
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
