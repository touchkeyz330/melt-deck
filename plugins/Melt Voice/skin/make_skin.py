#!/usr/bin/env python3
"""Melt Voice skin: charcoal + ember glow; ISOLATE ring with a live voice aura, voice-detect LEDs, removed meter.

Writes plugins/Melt Voice/skins/ (copied verbatim by build.py). Needs cairocffi, numpy, opencv.
Run from the SDK root after a build (needs build/params.json):  python "plugins/Melt Voice/skin/make_skin.py"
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
TEXT, MUTED = K.TEXT, K.MUTED
ICE = (1.00, 0.62, 0.30)              # ember (named ICE so the shared lens code reads the same)
DEEP = (0.95, 0.25, 0.30)             # coral-red start of the arc
SAND = (1.00, 0.78, 0.45)             # meter gold
GOLD = SAND

LEFT = (16, 12, 330, 604)
MAIN = (362, 12, 902, 604)
LENS = (440, 34, 404)
AURA_D = 250
AURA = (LENS[0] + (LENS[2] - AURA_D) // 2, LENS[1] + (LENS[2] - AURA_D) // 2, AURA_D, AURA_D)
ISO_VAL = (LENS[0] + LENS[2] // 2 - 60, 448, 120, 44)
METER = (412, 548, 460, 30)
RIGHT_X = 916
OUT_S = 124
OUT_Y = 40
LEDS = (RIGHT_X + 10, 300, 318, 40)
TYPE_BTN = (282, 46, 8)
TYPE_Y = 150
AN_BTN = (137, 46, 8)
AN_Y = 360
WIDTH_K = (LEFT[0] + 30, 452, 120)


LENS_FRAMES = 81                      # 404 px x 81 frames stays under the 32767 px image-height limit


def lens_strip(path, size, frames=LENS_FRAMES):
    """DRY knob: machined dark bezel, ice value arc, glowing bead; transparent centre for the mist."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size * frames)
    cr = cairo.Context(surf)
    c = size / 2
    r_out, r_in = size * 0.455, size * 0.325
    r_arc = size * 0.392
    A0, A1 = math.radians(135), math.radians(405)
    for f in range(frames):
        v = f / (frames - 1)
        cr.save(); cr.translate(0, f * size)
        # soft drop shadow
        for i in range(10, 0, -1):
            cr.arc(c, c + 6, r_out + i * 1.2, 0, 2 * math.pi); cr.arc_negative(c, c + 6, r_in, 2 * math.pi, 0)
            cr.set_source_rgba(0, 0, 0, 0.05); cr.fill()
        # bezel body (annulus), turned-metal gradient
        cr.arc(c, c, r_out, 0, 2 * math.pi); cr.arc_negative(c, c, r_in, 2 * math.pi, 0)
        g = cairo.LinearGradient(c - r_out, c - r_out, c + r_out, c + r_out)
        g.add_color_stop_rgb(0, 0.24, 0.27, 0.33); g.add_color_stop_rgb(0.5, 0.09, 0.10, 0.13); g.add_color_stop_rgb(1, 0.18, 0.20, 0.25)
        cr.set_source(g); cr.fill()
        # fine knurl turning with the value
        av = A0 + (A1 - A0) * v
        cr.set_line_width(1.0)
        for i in range(120):
            a = av + i * 2 * math.pi / 120
            cr.set_source_rgba(1, 1, 1, 0.05 if i % 2 else 0.10)
            cr.move_to(c + (r_out - 6) * math.cos(a), c + (r_out - 6) * math.sin(a))
            cr.line_to(c + (r_out - 1) * math.cos(a), c + (r_out - 1) * math.sin(a)); cr.stroke()
        # recessed track
        cr.set_line_width(16); cr.set_source_rgba(0, 0, 0, 0.6); cr.arc(c, c, r_arc, A0, A1); cr.stroke()
        cr.set_line_width(10); cr.set_source_rgba(1, 1, 1, 0.05); cr.arc(c, c, r_arc, A0, A1); cr.stroke()
        # scale ticks
        for i in range(11):
            a = A0 + (A1 - A0) * i / 10
            on = i / 10 <= v + 1e-6
            cr.set_source_rgba(*(ICE if on else (1, 1, 1)), 0.85 if on else 0.25); cr.set_line_width(2.0)
            cr.move_to(c + (r_in + 6) * math.cos(a), c + (r_in + 6) * math.sin(a))
            cr.line_to(c + (r_in + 14) * math.cos(a), c + (r_in + 14) * math.sin(a)); cr.stroke()
        # value arc: deep blue -> ice, with glow
        if av - A0 > 0.01:
            for wdt, al in ((26, 0.06), (18, 0.12), (12, 0.22)):
                cr.set_line_width(wdt); cr.set_source_rgba(*ICE, al); cr.arc(c, c, r_arc, A0, av); cr.stroke()
            steps = max(2, int((av - A0) / 0.03))
            cr.set_line_width(7); cr.set_line_cap(cairo.LINE_CAP_ROUND)
            for s in range(steps):
                t0 = A0 + (av - A0) * s / steps; t1 = A0 + (av - A0) * (s + 1) / steps
                u = (s + 0.5) / steps
                col = tuple(DEEP[i] * (1 - u) + ICE[i] * u for i in range(3))
                cr.set_source_rgb(*col); cr.arc(c, c, r_arc, t0, t1 + 0.004); cr.stroke()
            cr.set_line_cap(cairo.LINE_CAP_BUTT)
        # bead
        px, py = c + r_arc * math.cos(av), c + r_arc * math.sin(av)
        for i, al in ((22, 0.08), (15, 0.16), (10, 0.35)):
            cr.arc(px, py, i, 0, 2 * math.pi); cr.set_source_rgba(*ICE, al); cr.fill()
        rg = cairo.RadialGradient(px - 2, py - 2, 0, px, py, 8)
        rg.add_color_stop_rgb(0, 1, 1, 1); rg.add_color_stop_rgb(1, *ICE)
        cr.arc(px, py, 7.5, 0, 2 * math.pi); cr.set_source(rg); cr.fill()
        # inner lip (glass edge) and outer rim light
        cr.set_line_width(3)
        g = cairo.LinearGradient(c, c - r_in, c, c + r_in)
        g.add_color_stop_rgba(0, 0, 0, 0, 0.7); g.add_color_stop_rgba(1, 1, 1, 1, 0.25)
        cr.arc(c, c, r_in, 0, 2 * math.pi); cr.set_source(g); cr.stroke()
        cr.set_line_width(1.5)
        g = cairo.LinearGradient(c, c - r_out, c, c + r_out)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.45); g.add_color_stop_rgba(0.5, 1, 1, 1, 0.04); g.add_color_stop_rgba(1, 1, 1, 1, 0.15)
        cr.arc(c, c, r_out - 0.8, 0, 2 * math.pi); cr.set_source(g); cr.stroke()
        cr.restore()
    surf.write_to_png(path)



def aura_strip(path, d, frames=101):
    """Voice presence 0..100 %: a calm ember ring when nobody is talking, a rippling sound aura when a voice is there."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, d, d * frames)
    cr = cairo.Context(surf)
    c = d / 2
    rng = np.random.default_rng(7)
    phases = rng.uniform(0, 2 * math.pi, (3, 6))
    for f in range(frames):
        v = f / (frames - 1)
        cr.save(); cr.translate(0, f * d)
        cr.arc(c, c, c - 1, 0, 2 * math.pi); cr.clip()
        g = cairo.RadialGradient(c, c * 0.85, 0, c, c, c)
        g.add_color_stop_rgb(0, 0.09, 0.05, 0.04); g.add_color_stop_rgb(1, 0.02, 0.015, 0.015)
        cr.set_source(g); cr.paint()
        # inner warmth grows with the voice
        rg = cairo.RadialGradient(c, c, 0, c, c, c * 0.9)
        rg.add_color_stop_rgba(0, *ICE, 0.10 + 0.35 * v); rg.add_color_stop_rgba(1, *ICE, 0)
        cr.set_source(rg); cr.paint()
        # three rippling rings (sound spreading from the voice)
        for ring in range(3):
            base = c * (0.34 + 0.17 * ring)
            amp = c * 0.07 * v * (1.0 - 0.2 * ring)
            col = tuple(ICE[i] * (1 - ring / 3) + DEEP[i] * (ring / 3) for i in range(3))
            pts = []
            for i in range(181):
                th = 2 * math.pi * i / 180
                r = base + amp * sum(math.sin((k + 3) * th + phases[ring, k]) / (k + 1) for k in range(6))
                pts.append((c + r * math.cos(th), c + r * math.sin(th)))
            for wd, al in ((9, 0.06), (5, 0.14), (2.2, 0.55 + 0.4 * v)):
                cr.set_line_width(wd); cr.set_source_rgba(*col, al * (0.5 + 0.5 * (1 - ring / 3)))
                cr.move_to(*pts[0])
                for p in pts[1:]:
                    cr.line_to(*p)
                cr.close_path(); cr.stroke()
        # core
        core = 12 + 6 * v
        for i, al in ((3.5, 0.08), (2.3, 0.16), (1.5, 0.3)):
            cr.arc(c, c, core * i, 0, 2 * math.pi); cr.set_source_rgba(*ICE, al * (0.4 + 0.6 * v)); cr.fill()
        rg = cairo.RadialGradient(c - 3, c - 3, 0, c, c, core)
        rg.add_color_stop_rgb(0, 1, 0.97, 0.9); rg.add_color_stop_rgb(1, *ICE)
        cr.arc(c, c, core, 0, 2 * math.pi); cr.set_source(rg); cr.fill()
        # glass sheen
        g = cairo.LinearGradient(0, 0, 0, d * 0.55)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.14); g.add_color_stop_rgba(1, 1, 1, 1, 0.0)
        cr.save(); cr.translate(c, d * 0.28); cr.scale(1.0, 0.55); cr.arc(0, 0, c * 0.78, 0, 2 * math.pi); cr.restore()
        cr.set_source(g); cr.fill()
        cr.restore()
    surf.write_to_png(path)


def led_strip(path, w, h, frames=21):
    """VOICE detect: a row of 10 LEDs."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    n = 10
    for f in range(frames):
        v = f / (frames - 1)
        cr.save(); cr.translate(0, f * h)
        K.rrect(cr, 0, 0, w, h, 10); cr.set_source_rgba(0, 0, 0, 0.5); cr.fill()
        for i in range(n):
            x = 22 + i * (w - 44) / (n - 1); y = h / 2
            on = (i + 0.5) / n <= v
            col = tuple(GOLD[j] * (1 - i / n) + DEEP[j] * (i / n) for j in range(3))
            if on:
                for r, al in ((13, 0.08), (9, 0.18)):
                    cr.arc(x, y, r, 0, 2 * math.pi); cr.set_source_rgba(*col, al); cr.fill()
            cr.arc(x, y, 6, 0, 2 * math.pi); cr.set_source_rgba(*(col if on else (1, 1, 1)), 1.0 if on else 0.08); cr.fill()
        cr.restore()
    surf.write_to_png(path)


def meter_strip(path, w, h, frames=101):
    """Removed: segments grow from the left as more is taken out (-40..0 dB)."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h * frames)
    cr = cairo.Context(surf)
    nseg = 40
    gap = 3
    sw = (w - 12 - gap * (nseg - 1)) / nseg
    for f in range(frames):
        v = f / (frames - 1)           # 1 = nothing removed (0 dB), 0 = -30 dB
        lit = (1 - v) * nseg
        cr.save(); cr.translate(0, f * h)
        K.rrect(cr, 0, 0, w, h, 8); cr.set_source_rgba(0, 0, 0, 0.55); cr.fill()
        for i in range(nseg):
            x = 6 + i * (sw + gap)
            on = i < lit - 0.5
            u = i / (nseg - 1)
            col = tuple(SAND[j] * (1 - 0.35 * u) + (1.0, 0.40, 0.30)[j] * 0.35 * u for j in range(3))
            if on:
                K.rrect(cr, x - 2, 4, sw + 4, h - 8, 3); cr.set_source_rgba(*col, 0.18); cr.fill()
            K.rrect(cr, x, 6, sw, h - 12, 2)
            cr.set_source_rgba(*(col if on else (1, 1, 1)), 0.95 if on else 0.07); cr.fill()
        cr.restore()
    surf.write_to_png(path)



def background(path):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, 0.065, 0.055, 0.055); g.add_color_stop_rgb(1, 0.025, 0.02, 0.022)
    cr.set_source(g); cr.paint()
    lx, ly = LENS[0] + LENS[2] / 2, LENS[1] + LENS[2] / 2
    for cx, cy, r, rgb, a in ((lx, ly, 520, ICE, 0.12), (140, 600, 420, DEEP, 0.12), (1210, 60, 360, GOLD, 0.07)):
        rg = cairo.RadialGradient(cx, cy, 0, cx, cy, r)
        rg.add_color_stop_rgba(0, *rgb, a); rg.add_color_stop_rgba(1, *rgb, 0)
        cr.set_source(rg); cr.paint()
    K.glass_panel(cr, *LEFT)
    K.glass_panel(cr, *MAIN)
    # sound rays fanning from the ring (original motif)
    cr.save(); cr.rectangle(MAIN[0] + 2, MAIN[1] + 2, MAIN[2] - 4, MAIN[3] - 4); cr.clip()
    for i in range(36):
        a = 2 * math.pi * i / 36
        r0, r1 = LENS[2] * 0.50, LENS[2] * (0.62 + 0.10 * (i % 3))
        cr.set_line_width(2 if i % 3 == 0 else 1); cr.set_source_rgba(*ICE, 0.10 if i % 3 == 0 else 0.05)
        cr.move_to(lx + r0 * math.cos(a), ly + r0 * math.sin(a)); cr.line_to(lx + r1 * math.cos(a), ly + r1 * math.sin(a)); cr.stroke()
    cr.restore()
    K.text(cr, "ISOLATE", lx, ISO_VAL[1] + 60, 15, MUTED, 1, anchor="center", spacing=3.0)
    K.inset_box(cr, *ISO_VAL, r=12, glow=ICE)
    K.text(cr, "NOISE REMOVED", METER[0], METER[1] - 10, 12, MUTED, 1, spacing=1.8)
    for db in (0, 10, 20, 30, 40):
        x = METER[0] + 6 + (METER[2] - 12) * db / 40
        K.text(cr, "-%d" % db if db else "0", x, METER[1] + METER[3] + 16, 11, MUTED, 0.8, anchor="center")
    K.text(cr, "dB", METER[0] + METER[2] + 10, METER[1] + METER[3] - 8, 11, MUTED, 0.8)
    cr.set_source_rgba(1, 1, 1, 0.07); cr.set_line_width(1); cr.move_to(RIGHT_X - 16, MAIN[1] + 30); cr.line_to(RIGHT_X - 16, MAIN[1] + MAIN[3] - 30); cr.stroke()
    K.text(cr, "OUTPUT", RIGHT_X + 14, OUT_Y + 40, 13, MUTED, 1, spacing=1.6)
    K.inset_box(cr, RIGHT_X + 10, OUT_Y + 58, 118, 40, r=10)
    K.text(cr, "VOICE DETECT", LEDS[0], LEDS[1] - 12, 12, MUTED, 1, spacing=1.8)
    K.text(cr, "LOW LATENCY", RIGHT_X + 10, 440, 12, MUTED, 1, spacing=1.8)
    K.text(cr, "12 ms", RIGHT_X + 10, 478, 30, TEXT, 0.92, weight=cairo.FONT_WEIGHT_NORMAL)
    K.text(cr, "safe to record through", RIGHT_X + 10, 504, 14, MUTED, 0.9, weight=cairo.FONT_WEIGHT_NORMAL)
    K.text(cr, "VOICE TYPE", LEFT[0] + 24, TYPE_Y - 12, 12, MUTED, 1, spacing=1.8)
    K.text(cr, "ANALYSIS", LEFT[0] + 24, AN_Y - 12, 12, MUTED, 1, spacing=1.8)
    K.text(cr, "WIDTH", WIDTH_K[0] + WIDTH_K[2] + 24, WIDTH_K[1] + 44, 13, MUTED, 1, spacing=1.6)
    K.inset_box(cr, WIDTH_K[0] + WIDTH_K[2] + 18, WIDTH_K[1] + 60, 120, 40, r=10)
    K.text(cr, "VOICE ISOLATOR", LEFT[0] + 26, 92, 12, ICE, 0.95, spacing=3.0)
    K.text(cr, "MELTDOWN EMPIRE", MAIN[0] + MAIN[2] - 22, MAIN[1] + MAIN[3] - 14, 10, MUTED, 0.8, spacing=1.6, anchor="right")
    surf.write_to_png(path + ".tmp.png")
    img = cv2.imread(path + ".tmp.png"); os.remove(path + ".tmp.png")
    noise = np.random.default_rng(6).normal(0, 1.6, img.shape).astype(np.float32)
    cv2.imwrite(path, np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])


def logo_png(path):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 290, 50)
    cr = cairo.Context(surf)
    cr.select_font_face(K.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(34)
    cr.move_to(4, 38); cr.text_path("MELT VOICE")
    g = cairo.LinearGradient(0, 8, 0, 42)
    g.add_color_stop_rgb(0, 1, 0.97, 0.92); g.add_color_stop_rgb(1, *ICE)
    cr.set_source(g); cr.fill()
    surf.write_to_png(path)


TYPE_LABELS = ("BROAD", "SPEECH", "SINGING")
AN_LABELS = ("SINGLE", "DUAL")


def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    background(os.path.join(OUT, "bg.jpg"))
    logo_png(os.path.join(OUT, "logo.png"))
    lens_strip(os.path.join(OUT, "ring.png"), LENS[2])
    aura_strip(os.path.join(OUT, "aura.png"), AURA_D)
    led_strip(os.path.join(OUT, "leds.png"), LEDS[2], LEDS[3])
    meter_strip(os.path.join(OUT, "removed.png"), METER[2], METER[3])
    K.knob_strip(os.path.join(OUT, "knob_out.png"), OUT_S, ICE, bipolar=True)
    K.knob_strip(os.path.join(OUT, "knob_width.png"), WIDTH_K[2], ICE)
    for i, lab in enumerate(TYPE_LABELS):
        for on in (True, False):
            K.button_png(os.path.join(OUT, "type%d_%s.png" % (i, "on" if on else "off")), TYPE_BTN[0], TYPE_BTN[1], lab, on, ICE, "rect", 17)
    for i, lab in enumerate(AN_LABELS):
        for on in (True, False):
            K.button_png(os.path.join(OUT, "an%d_%s.png" % (i, "on" if on else "off")), AN_BTN[0], AN_BTN[1], lab, on, ICE, "rect", 15)

    rk = [K.focus(LENS[2], LENS[2], ICE, 6.0),
          G.entry("knob", "Knob", G.knob_filmstrip_data("ring.png", LENS_FRAMES), "0 0 %d %d" % (LENS[2], LENS[2]), "No", "Show", "Always")]
    defs = [("knobIsolate", G.component_definition(G.control_actions("knob overlay"), rk, "00000000")),
            ("knobOut", K.knob_def("knob_out.png", OUT_S, ICE, "knob overlay bipolar")),
            ("knobWidth", K.knob_def("knob_width.png", WIDTH_K[2], ICE, "knob overlay"))]
    th = 3 * TYPE_BTN[1] + 2 * TYPE_BTN[2]
    tk = [K.focus(TYPE_BTN[0], th, ICE, 0.0)]
    for i in range(3):
        tk.append(G.entry("b%d" % i, "Button", G.button_data("type%d_on.png" % i, "type%d_off.png" % i, i, 3),
                          "0 %d %d %d" % (i * (TYPE_BTN[1] + TYPE_BTN[2]), TYPE_BTN[0], TYPE_BTN[1]), "No", "Show", "Always"))
    defs.append(("radioType", G.component_definition(G.control_actions("menu overlay", double_click=False), tk, "00000000")))
    ak = [K.focus(2 * AN_BTN[0] + AN_BTN[2], AN_BTN[1], ICE, 0.0)]
    for i in range(2):
        ak.append(G.entry("b%d" % i, "Button", G.button_data("an%d_on.png" % i, "an%d_off.png" % i, i, 2),
                          "%d 0 %d %d" % (i * (AN_BTN[0] + AN_BTN[2]), AN_BTN[0], AN_BTN[1]), "No", "Show", "Always"))
    defs.append(("radioAn", G.component_definition(G.control_actions("menu overlay", double_click=False), ak, "00000000")))
    defs += [("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), "ff0d0b0b")),
             ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), "ff0d0b0b")),
             ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), "ff0d0b0b"))]

    kids = [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "bg.jpg")),
                    "0 0 1280 628", "No", "Show", "Always"),
            G.entry("logo", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "logo.png")),
                    "%d %d 290 50" % (LEFT[0] + 20, LEFT[1] + 22), "No", "Show", "Always")]

    def ctl(name, comp, x, y, w, h):
        kids.append(G.entry(name, comp, G.obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h),
                            "Yes", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def value_label(name, x, y, w, h, rgb=TEXT, size=24.0):
        kids.append(G.entry(name + " value", "Label", K.label("Value", rgb, size, "horizontallyCentred verticallyCentred"),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=[("Data", by[name].handle)]))

    def film(name, image, frames, rect, param):
        kids.append(G.entry(name, "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", image),
                                                 ("numFrames", frames), ("handleName", "Data")),
                            "%d %d %d %d" % rect, "No", "Hide", "Always", remap=[("Data", by[param].handle)]))

    film("aura", "aura.png", 101, AURA, "Voice")
    ctl("Isolate", "knobIsolate", LENS[0], LENS[1], LENS[2], LENS[2])
    value_label("Isolate", *ISO_VAL, ICE, 28.0)
    film("removed meter", "removed.png", 101, METER, "Removed")
    film("voice leds", "leds.png", 21, LEDS, "Voice")
    ctl("Output", "knobOut", RIGHT_X + 150, OUT_Y + 30, OUT_S, OUT_S)
    value_label("Output", RIGHT_X + 10, OUT_Y + 58, 118, 40, TEXT, 22.0)
    ctl("Voice Type", "radioType", LEFT[0] + 24, TYPE_Y, TYPE_BTN[0], th)
    ctl("Analysis", "radioAn", LEFT[0] + 24, AN_Y, 2 * AN_BTN[0] + AN_BTN[2], AN_BTN[1])
    ctl("Width", "knobWidth", WIDTH_K[0], WIDTH_K[1], WIDTH_K[2], WIDTH_K[2])
    value_label("Width", WIDTH_K[0] + WIDTH_K[2] + 18, WIDTH_K[1] + 60, 120, 40, TEXT, 22.0)

    repl = [G.obj(("key", by["Voice Type"].handle), ("value", list(by["Voice Type"].choices))),
            G.obj(("key", by["Analysis"].handle), ("value", list(by["Analysis"].choices)))]
    groups = [(13, ["Isolate", "Output"]), (9, ["Voice Type", "Analysis", "Width"])]
    tab = G.obj(("version", 1), ("tabName", "VOICE"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", G.component_definition([], kids, "ff0d0b0b")),
                ("qlinkBoundsData", ["%d %d %d %d" % (MAIN[0] - 4, MAIN[1] - 4, MAIN[2] + 8, MAIN[3] + 8),
                                     "%d %d %d %d" % (LEFT[0] - 4, LEFT[1] - 4, LEFT[2] + 8, LEFT[3] + 8)]))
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
    print("Melt Voice skin written to", OUT)


if __name__ == "__main__":
    build()
