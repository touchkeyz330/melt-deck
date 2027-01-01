#!/usr/bin/env python3
"""Melt EQ4 skin, built from Tony's own EQ4 face-panel artwork (panel.png, made by prep_panel.py).

The panel keeps the artwork's fonts, knobs, screws and layout. The knobs are cut from the same artwork with their
pointers removed; the skin draws the pointer for every position so they turn. Third-party marks were removed in
prep_panel.py. Output is sized to the MPC plugin area (1280 x 628).

    python "plugins/Melt EQ4/skin/make_skin.py"     (from the SDK root, after a build)
"""
import math
import os
import sys

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(PROJ))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)
import gen_ui as G  # noqa: E402
import glasskit as K  # noqa: E402
import prep_panel as P  # noqa: E402

OUT = os.path.join(PROJ, "skins")
W, H = 1280, 628
SC = W / float(P.PW)
BGHEX = "ff1c63d6"
AA = 4   # supersampling for pointers


def XY(x, y):
    """mockup pixel -> skin pixel"""
    return (x - P.X0) * SC, (y - P.Y0 + P.TOP) * SC


def deg_range(a0, a1, n):
    return [math.radians(a0 + (a1 - a0) * i / (n - 1)) for i in range(n)]


NF = 101                                 # knob positions (frames)
BAND_ANG = deg_range(120, 420, NF)      # 0 dB at 12 o'clock, "3" at 9 / 3 o'clock, "5" near the bottom
KNOBSPEC = {n: (BAND_ANG, (245, 245, 245)) for n in ("Sub", "160 Hz", "2.5 kHz", "40 Hz", "650 Hz")}
KNOBSPEC["Air Gain"] = (deg_range(115, 435, NF), (15, 15, 15))
KNOBSPEC["Air Freq"] = ([math.radians(d) for d in P.AIRF_DEG], (245, 245, 245))
TRIM_C, TRIM_R = (1530, 516), 27
PEAK_C, SIG_C = (1443, 454), (1443, 555)
INOUT_BOX = (88, 498, 190, 116)          # mockup x y w h around the LED + button
LED_IN = (122, 547)


def knob_frames(cap, angles, colour, r_mock, cap_frac=62.0 / 80.0, width_frac=11.0 / 160.0):
    """cap: BGR crop (2R x 2R mockup px) with no pointer. Returns an RGBA film strip at skin scale."""
    size = int(round(2 * r_mock * SC))
    big = size * AA
    capb = cv2.resize(cap, (big, big), interpolation=cv2.INTER_CUBIC)
    c = big / 2.0
    alpha = np.zeros((big, big), np.float32)
    cv2.circle(alpha, (int(c), int(c)), int(big * 0.49), 1.0, -1, lineType=cv2.LINE_AA)
    alpha = (cv2.GaussianBlur(alpha, (0, 0), AA * 0.8) * 255).astype(np.uint8)
    rc = big / 2.0 * cap_frac
    wid = max(2, int(big * width_frac))
    frames = []
    for a in angles:
        f = capb.copy()
        x1, y1 = c + rc * 1.12 * math.cos(a), c + rc * 1.12 * math.sin(a)
        sh = AA * 2
        shadow = f.copy()
        cv2.line(shadow, (int(c + sh), int(c + sh)), (int(x1 + sh), int(y1 + sh)), (20, 15, 10), wid, cv2.LINE_AA)
        f = cv2.addWeighted(shadow, 0.45, f, 0.55, 0)
        cv2.line(f, (int(c), int(c)), (int(x1), int(y1)), colour, wid, cv2.LINE_AA)
        frames.append(cv2.resize(np.dstack([f, alpha]), (size, size), interpolation=cv2.INTER_AREA))
    return np.vstack(frames), size


def led_frames(panel, c, col):
    """2 frames: as painted (off) / lit."""
    x, y = XY(*c)
    d = int(round(44 * SC)) | 1
    x0, y0 = int(round(x - d / 2)), int(round(y - d / 2))
    off = panel[y0:y0 + d, x0:x0 + d].copy()
    yy, xx = np.mgrid[0:d, 0:d]
    rr = np.hypot(xx - d / 2 + 0.5, yy - d / 2 + 0.5)
    core = np.clip(1.3 - rr / (d * 0.16), 0, 1)[..., None]
    glow = (np.exp(-(rr / (d * 0.30)) ** 2) * 0.8)[..., None]
    colv = np.array(col, np.float32)
    on = off.astype(np.float32) * (1 - glow) + colv * glow
    on = on * (1 - core) + (colv * 0.45 + 140) * core
    a = np.full((d, d, 1), 255, np.uint8)
    strip = np.vstack([np.dstack([off, a]), np.dstack([np.clip(on, 0, 255).astype(np.uint8), a])])
    return strip, x0, y0, d


def save_strip(path, bgra):
    """palette PNG (256 colours + alpha) keeps the knob strips small"""
    im = Image.fromarray(cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGBA), "RGBA")
    im.quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(path, optimize=True)


def build():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    params = G.load_params(os.path.join(PROJ, "build", "params.json"))
    by = {p.name: p for p in params}
    src = cv2.imread(os.path.join(HERE, "panel.png"))
    panel = cv2.resize(src, (W, H), interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join(OUT, "bg.jpg"), panel, [cv2.IMWRITE_JPEG_QUALITY, 94])

    knobs = {}
    for name, (angles, col) in KNOBSPEC.items():
        cx, cy = P.KNOBS[name]
        px, py = cx - P.X0, cy - P.Y0 + P.TOP
        cap = src[py - P.KNOB_R:py + P.KNOB_R, px - P.KNOB_R:px + P.KNOB_R]
        strip, size = knob_frames(cap, angles, col, P.KNOB_R)
        fn = "k_%s.png" % name.replace(" ", "").replace(".", "")
        save_strip(os.path.join(OUT, fn), strip)
        knobs[name] = (fn, size, (cx, cy), len(angles))
    px, py = TRIM_C[0] - P.X0, TRIM_C[1] - P.Y0 + P.TOP
    cap = src[py - TRIM_R:py + TRIM_R, px - TRIM_R:px + TRIM_R]
    strip, size = knob_frames(cap, deg_range(135, 405, NF), (25, 45, 70), TRIM_R, cap_frac=0.62, width_frac=0.07)
    save_strip(os.path.join(OUT, "k_trim.png"), strip)
    knobs["Level Trim"] = ("k_trim.png", size, TRIM_C, NF)

    leds = {}
    for name, c, col in (("peak", PEAK_C, (40, 40, 255)), ("signal", SIG_C, (70, 240, 70))):
        strip, x0, y0, d = led_frames(panel, c, col)
        cv2.imwrite(os.path.join(OUT, "led_%s.png" % name), strip)
        leds[name] = (x0, y0, d)

    # IN/OUT: the artwork shows the LED lit; "off" darkens it
    bx, by_ = (int(round(v)) for v in XY(INOUT_BOX[0], INOUT_BOX[1]))
    bw, bh = int(INOUT_BOX[2] * SC), int(INOUT_BOX[3] * SC)
    on = panel[by_:by_ + bh, bx:bx + bw].copy()
    lx, ly = XY(*LED_IN)
    yy, xx = np.mgrid[0:bh, 0:bw]
    rr = np.hypot(xx - (lx - bx), yy - (ly - by_))
    hsv = cv2.cvtColor(on, cv2.COLOR_BGR2HSV)
    greenish = ((hsv[..., 0] > 40) & (hsv[..., 0] < 90) & (hsv[..., 1] > 60)).astype(np.float32)
    m = np.clip(1.0 - rr / (30 * SC), 0, 1) * np.maximum(greenish, (rr < 10 * SC).astype(np.float32))
    m = cv2.GaussianBlur(m, (5, 5), 0)[..., None]
    body = (rr < 9 * SC)[..., None].astype(np.float32)
    dark = np.array([30, 34, 30], np.float32)
    blue = panel[by_ + 4, bx + 4].astype(np.float32)
    off = on.astype(np.float32) * (1 - m) + (dark * body + blue * (1 - body)) * m
    a = np.full((bh, bw, 1), 255, np.uint8)
    cv2.imwrite(os.path.join(OUT, "inout_on.png"), np.dstack([on, a]))
    cv2.imwrite(os.path.join(OUT, "inout_off.png"), np.dstack([np.clip(off, 0, 255).astype(np.uint8), a]))

    # ---- TUI.json
    defs = [("knob overlay", G.overlay_component("KnobOverlay", G.knob_overlay_data(False), BGHEX)),
            ("knob overlay bipolar", G.overlay_component("KnobOverlay", G.knob_overlay_data(True), BGHEX)),
            ("menu overlay", G.overlay_component("MenuOverlay", G.menu_overlay_data(), BGHEX))]
    for name, (fn, size, c, frames) in knobs.items():
        ov = "menu overlay" if name == "Air Freq" else ("knob overlay" if name == "Air Gain" else "knob overlay bipolar")
        kids = [K.focus(size, size, (1, 1, 1), 4.0),
                G.entry("knob", "Knob", G.knob_filmstrip_data(fn, frames), "0 0 %d %d" % (size, size), "No", "Show", "Always")]
        defs.append(("def " + name, G.component_definition(G.control_actions(ov), kids, "00000000")))
    k = [G.entry("background", "Image", G.obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", "bg.jpg")),
                 "0 0 %d %d" % (W, H), "No", "Show", "Always")]
    for name, (fn, size, c, frames) in knobs.items():
        x, y = XY(*c)
        k.append(G.entry(name, "def " + name, G.obj(("version", 1), ("handleName", "Data")),
                         "%d %d %d %d" % (round(x - size / 2), round(y - size / 2), size, size),
                         "Yes", "Hide", "Always", remap=[("Data", by[name].handle)]))
    k.append(G.entry("In", "Button", G.button_data("inout_on.png", "inout_off.png", 1, 1), "%d %d %d %d" % (bx, by_, bw, bh),
                     "No", "Hide", "Always", remap=[("Data", by["In"].handle)]))
    for name, pname in (("peak", "Peak"), ("signal", "Signal")):
        x0, y0, d = leds[name]
        k.append(G.entry(name, "Image", G.obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"),
                                              ("image", "led_%s.png" % name), ("numFrames", 2), ("handleName", "Data")),
                         "%d %d %d %d" % (x0, y0, d, d), "No", "Show", "Always", remap=[("Data", "Parameter %d" % by[pname].index)]))

    repl = [G.obj(("key", by["Air Freq"].handle), ("value", list(by["Air Freq"].choices)))]
    q = [(13, ["Sub", "40 Hz", "160 Hz", "650 Hz"]), (9, ["2.5 kHz", "Air Gain", "Air Freq", "Level Trim"]), (5, ["In"])]
    xa = int(XY(130, 0)[0]); xb = int(XY(1090, 0)[0])
    tabs = [G.obj(("version", 1), ("tabName", "EQ4"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                  ("componentDefinition", G.component_definition([], k, BGHEX)),
                  ("qlinkBoundsData", ["%d 60 %d %d" % (xa, xb - xa, H - 120), "%d 60 %d %d" % (xb, W - xb - 8, H - 120),
                                       "%d %d %d %d" % (bx - 6, by_ - 6, bw + 12, bh + 12)]))]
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
