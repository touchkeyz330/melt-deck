"""Render the two Melt EQ pages from the skin images and a dump of real plugin values (see README).
    python preview.py state.json out_eq.png out_bands.png"""
import json
import os
import sys

import cairocffi as cairo
import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_skin as M  # noqa: E402

K = M.K
S = M.OUT
st = {int(k): v for k, v in json.load(open(sys.argv[1])).items()}
N = lambda i: st[i][0]          # noqa: E731  normalised value
T = lambda i: st[i][1]          # noqa: E731  display text
_cache = {}


def png(n):
    if n not in _cache:
        if n.endswith(".jpg"):
            cv2.imwrite("/tmp/_mq.png", cv2.imread(os.path.join(S, n)))
            _cache[n] = cairo.ImageSurface.create_from_png("/tmp/_mq.png")
        else:
            _cache[n] = cairo.ImageSurface.create_from_png(os.path.join(S, n))
    return _cache[n]


def frame(cr, n, frames, v, x, y, w, h):
    img = png(n)
    fh = img.get_height() / frames
    f = int(round(max(0, min(1, v)) * (frames - 1)))
    cr.save(); cr.rectangle(x, y, w, h); cr.clip()
    cr.translate(x, y); cr.scale(w / img.get_width(), h / fh)
    cr.set_source_surface(img, 0, -f * fh); cr.paint(); cr.restore()


def meter(cr, n, v, x, y, w, h, up, hold, hold_rgba):
    """SDK Meter: reveal the image from the anchored edge up to v, then a peak-hold bar at v"""
    img = png(n)
    v = max(0.0, min(1.0, v))
    hh = v * h
    cr.save()
    if up:
        cr.rectangle(x, y + h - hh, w, hh)
    else:
        cr.rectangle(x, y, w, hh)
    cr.clip(); cr.translate(x, y); cr.scale(w / img.get_width(), h / img.get_height()); cr.set_source_surface(img, 0, 0); cr.paint()
    cr.restore()
    yy = (y + h - hh) if up else (y + hh)
    cr.set_source_rgba(*hold_rgba)
    cr.rectangle(x, yy - (hold if up else 0) if up else yy - hold, w, hold); cr.fill()


def put(cr, n, x, y):
    cr.set_source_surface(png(n), x, y); cr.paint()


def lab(cr, s, x, y, w, h, rgb=M.TEXT, size=20, left=False):
    K.text(cr, s, x + (14 if left else w / 2), y + h / 2 + size * 0.36, size, rgb, 1, weight=cairo.FONT_WEIGHT_NORMAL,
           anchor="left" if left else "center")


def chrome(cr, tab):
    cr.set_source_rgb(0.08, 0.08, 0.09); cr.paint()
    K.text(cr, "MPC  ·  Melt EQ", 24, 62, 22, (0.8, 0.8, 0.8))
    cr.set_source_rgb(0.12, 0.12, 0.13); cr.rectangle(0, 738, 1280, 62); cr.fill()
    for i, nm in enumerate(("EQ", "BANDS")):
        K.rrect(cr, 12 + i * 212, 748, 200, 44, 8); cr.set_source_rgb(*((0.32, 0.30, 0.34) if nm == tab else (0.18, 0.18, 0.2))); cr.fill()
        K.text(cr, nm, 26 + i * 212, 778, 20, (1, 1, 1))
    cr.translate(0, 110)


def eq(out):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    chrome(cr, "EQ")
    put(cr, "bg.jpg", 0, 0)
    for j in range(M.NSPEC):
        meter(cr, "spec.png", N(M.P_SPEC0 + j), M.GX + j * M.SW, M.GY, M.SW, M.GH, True, 0, (0, 0, 0, 0))
    for c in range(M.NCOL):
        meter(cr, "boost.png", N(M.P_CURVE0 + c), M.GX + c * M.CW, M.GY, M.CW, M.GH // 2, True, 0, (0, 0, 0, 0))
        meter(cr, "cut.png", N(M.P_CUT0 + c), M.GX + c * M.CW, M.GY + M.GH // 2, M.CW, M.GH // 2, False, 0, (0, 0, 0, 0))
    for k in range(M.NLINE):
        x = M.GX + N(M.P_LX0 + k) * M.GW; y = M.GY + (1 - N(M.P_LY0 + k)) * M.GH
        put(cr, "ln.png", x - M.LDOT / 2, y - M.LDOT / 2)
    frame(cr, "dbscale.png", 2, N(M.P_RANGE), M.GX + M.GW - 48, M.GY, 44, M.GH)
    frame(cr, "meter.png", M.FRAMES, N(M.P_METER_L), M.MX, M.GY, M.MW // 2, M.GH)
    frame(cr, "meter.png", M.FRAMES, N(M.P_METER_R), M.MX + M.MW // 2, M.GY, M.MW // 2, M.GH)
    sel = int(round(N(M.P_SEL) * 5))
    for b in range(6):
        if N(M.bp(b, M.F_ON)) > 0.5:
            x = M.GX + N(M.bp(b, M.F_FREQ)) * M.GW; y = M.GY + (1 - N(M.P_MARK0 + b)) * M.GH
            put(cr, "dot%d.png" % (b + 1), x - M.DOT / 2, y - M.DOT / 2)
    x = M.GX + N(M.P_SFREQ) * M.GW; y = M.GY + (1 - N(M.P_NODEY)) * M.GH
    put(cr, "node%d.png" % (sel + 1), x - M.NODE / 2, y - M.NODE / 2)
    # top bar
    ab = int(round(N(M.P_AB)))
    put(cr, "a_%s.png" % ("on" if ab == 0 else "off"), M.AB_X, M.TOP_Y + 2); put(cr, "b_%s.png" % ("on" if ab == 1 else "off"), M.AB_X + 58, M.TOP_Y + 2)
    put(cr, "copy_off.png", M.COPY_X, M.TOP_Y + 2)
    an = int(round(N(M.P_ANLZ) * 2))
    for i, nm in enumerate(("anoff", "anpost", "anpre")):
        put(cr, "%s_%s.png" % (nm, "on" if an == i else "off"), M.AN_X + i * 76, M.TOP_Y + 2)
    rg = int(round(N(M.P_RANGE)))
    for i, nm in enumerate(("r12", "r30")):
        put(cr, "%s_%s.png" % (nm, "on" if rg == i else "off"), M.RG_X + i * 80, M.TOP_Y + 2)
    # bottom panel
    for b in range(6):
        put(cr, "band%d_%s.png" % (b + 1, "on" if b == sel else "off"), M.BB_X + (b % 3) * (M.BANDBTN[0] + 8), M.BB_Y + (b // 3) * (M.BANDBTN[1] + 10))
    put(cr, "power_%s.png" % ("on" if N(M.P_SON) > 0.5 else "off"), M.ON_X, M.ON_Y + 6)
    lab(cr, T(M.P_SSHAPE), M.SHAPE_X, M.SHAPE_Y, M.MENU_W, M.MENU_H, size=21, left=True)
    for x, i, f, bip in ((M.KN_X[0], M.P_SFREQ, "k_big.png", False), (M.KN_X[1], M.P_SGAIN, "k_bigB.png", True), (M.KN_X[2], M.P_SQ, "k_big.png", False)):
        frame(cr, f, 127, N(i), x, M.KN_Y, M.KN, M.KN)
        lab(cr, T(i), x + M.KN / 2 - 60, M.KN_Y + M.KN + 22, 120, 30, M.GOLD2, 19)
    lab(cr, T(M.P_SSLOPE), M.SLOPE_X, M.SLOPE_Y, M.MENU_W + 14, M.MENU_H, size=21, left=True)
    lab(cr, T(M.P_SPLACE), M.SLOPE_X, M.PLACE_Y, M.MENU_W + 14, M.MENU_H, size=21, left=True)
    for x, i in ((M.OUT_X, M.P_OUT), (M.GS_X, M.P_GSCALE)):
        frame(cr, "k_smB.png", 127, N(i), x, M.SMALL_Y, M.OUTK, M.OUTK)
        lab(cr, T(i), x + M.OUTK / 2 - 50, M.SMALL_Y + M.OUTK + 24, 100, 28, size=16)
    surf.write_to_png(out)


def bands(out):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    chrome(cr, "BANDS")
    put(cr, "bg2.jpg", 0, 0)
    for b in range(6):
        x = M.bands_col_x(b); cx = x + (M.COLW - 12) // 2
        put(cr, "bon%d_%s.png" % (b + 1, "on" if N(M.bp(b, M.F_ON)) > 0.5 else "off"), x + 12, 54)
        lab(cr, T(M.bp(b, M.F_SHAPE)), x + 12, 104, M.COLW - 36, 40, size=18, left=True)
        for y, f, img in ((156, M.F_FREQ, "k_b.png"), (262, M.F_GAIN, "k_bB.png"), (368, M.F_Q, "k_b.png")):
            frame(cr, img, 127, N(M.bp(b, f)), cx - M.BK // 2, y + 4, M.BK, M.BK)
            lab(cr, T(M.bp(b, f)), cx - 54, y + M.BK + 6, 108, 26, size=15)
        lab(cr, T(M.bp(b, M.F_SLOPE)), x + 12, 486, M.COLW - 36, 40, size=18, left=True)
        lab(cr, T(M.bp(b, M.F_PLACE)), x + 12, 548, M.COLW - 36, 40, size=18, left=True)
    surf.write_to_png(out)


if __name__ == "__main__":
    eq(sys.argv[2])
    bands(sys.argv[3])
