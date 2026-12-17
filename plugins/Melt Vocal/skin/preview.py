"""Render a mock MPC screen of both Melt Vocal tabs (for the README / checking the layout)."""
import os, sys, cairocffi as cairo, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_skin as M
K = M.K; S = M.OUT


def png(n): return cairo.ImageSurface.create_from_png(os.path.join(S, n))


def jpg(n):
    cv2.imwrite("/tmp/_mv.png", cv2.imread(os.path.join(S, n))); return cairo.ImageSurface.create_from_png("/tmp/_mv.png")


def strip(cr, n, size, v, x, y, frames=127):
    f = int(round(max(0, min(1, v)) * (frames - 1)))
    cr.save(); cr.rectangle(x, y, size, size); cr.clip(); cr.set_source_surface(png(n), x, y - f * size); cr.paint(); cr.restore()


def img(cr, n, x, y):
    cr.set_source_surface(png(n), x, y); cr.paint()


def lab(cr, s, r, rgb=K.TEXT, size=22, anchor="center"):
    x = r[0] + r[2] / 2 if anchor == "center" else r[0] + 14
    K.text(cr, s, x, r[1] + r[3] / 2 + size * 0.36, size, rgb, 1, weight=cairo.FONT_WEIGHT_NORMAL, anchor=anchor)


def frame(cr, tab):
    cr.set_source_rgb(0.08, 0.08, 0.09); cr.paint()
    K.text(cr, "MPC  ·  Melt Vocal", 24, 62, 22, (0.8, 0.8, 0.8))
    cr.set_source_rgb(0.12, 0.12, 0.13); cr.rectangle(0, 738, 1280, 62); cr.fill()
    for i, nm in enumerate(("VOCAL", "DETAIL")):
        K.rrect(cr, 12 + i * 212, 748, 200, 44, 8); cr.set_source_rgb(*((0.32, 0.30, 0.34) if nm == tab else (0.18, 0.18, 0.2))); cr.fill()
        K.text(cr, nm, 26 + i * 212, 778, 20, (1, 1, 1))


def vocal(out):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    frame(cr, "VOCAL"); cr.translate(0, 110)
    cr.set_source_surface(jpg("bg.jpg"), 0, 0); cr.paint()
    for i in range(8):
        img(cr, "vibe%d_%s.png" % (i + 1, "on" if i == 0 else "off"), M.VIBE_X[i % 2], M.VIBE_Y0 + (i // 2) * M.VIBE_DY)
    lab(cr, "E", (M.VIBE_X[0], M.MENU_Y, *M.MENU), size=24, anchor="left")
    lab(cr, "Minor", (M.VIBE_X[1], M.MENU_Y, *M.MENU), size=24, anchor="left")
    strip(cr, "k_smallB.png", M.SMALL, 0.667, M.VIBE_X[0], M.SMALL_Y); strip(cr, "k_small.png", M.SMALL, 1.0, M.VIBE_X[1], M.SMALL_Y)
    lab(cr, "0.0", (M.VIBE_X[0] + 2 + M.SMALL + 4, M.SMALL_Y + 22, 52, 36), size=15)
    lab(cr, "100%", (M.VIBE_X[1] + 2 + M.SMALL + 4, M.SMALL_Y + 22, 52, 36), size=15)
    sx, sy, sw, sh = M.SCREEN
    lab(cr, "ON IT.", (sx + 10, sy + 26, sw - 20, sh - 34), M.CORAL2, 46)
    rx, ry, rw, rh = M.READ[0]
    lab(cr, "G", (rx, ry + 30, rw, 44), size=38); lab(cr, "-3 ct", (rx, ry + 72, rw, 26), M.MUTED, 15)
    rx, ry, rw, rh = M.READ[1]
    lab(cr, "-6.8 dB", (rx, ry + 34, rw, 56), (1.0, 0.62, 0.56), 26)
    for i in range(6):
        img(cr, "sec%d_%s.png" % (i, "on"), M.chip_x(i), M.CHIP_Y)
    vals = [95, 55, 65, 55, 45]
    for i, v in enumerate(vals):
        strip(cr, "k_big.png", M.BIG, v / 100, M.big_x(i), M.BIG_Y)
        lab(cr, "%d%%" % v, (M.big_x(i) + M.BIG / 2 - 54, M.BIG_VAL_Y, 108, 38), M.CORAL2, 22)
    for i in range(4):
        img(cr, "q%d_%s.png" % (i, "on" if i == 1 else "off"), M.quick_x(i), M.QUICK_Y)
    surf.write_to_png(out)


def detail(out):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    frame(cr, "DETAIL"); cr.translate(0, 110)
    cr.set_source_surface(jpg("bg2.jpg"), 0, 0); cr.paint()
    demo = {"Transpose": (0.5, "0 st"), "Low Cut": (0.45, "120 Hz"), "Gate": (0.0, "Off"), "De-Ess": (0.4, "40%"),
            "Warmth": (0.4, "-20"), "Grit": (0.18, "18%"), "Doubler": (0.3, "30%"), "Width": (0.9, "90%"),
            "Reverb Size": (0.8, "80%"), "Pre-Delay": (0.21, "25 ms"), "Delay Time": (0, "1/4"), "Lo-Fi": (0, "Off"),
            "Ping-Pong": (1, "")}
    for ri, (_, items) in enumerate(M.DETAIL):
        y = M.D_ROWS[ri]
        for ci, (name, kind, _) in enumerate(items):
            cx = M.D_COLS[ci] + M.DK / 2 + 60
            v, t = demo[name]
            if kind in ("knob", "knobB"):
                strip(cr, "k_det.png" if kind == "knob" else "k_detB.png", M.DK, v, cx - M.DK / 2, y + 42)
                lab(cr, t, (cx - 54, y + 42 + M.DK + 6, 108, 32), size=17)
            elif kind == "menu":
                lab(cr, t, (cx - 80, y + 70, 160, 54), size=24, anchor="left")
            else:
                img(cr, "pp_on.png", cx - 80, y + 70)
    surf.write_to_png(out)


if __name__ == "__main__":
    vocal("/tmp/vocal_main.png"); detail("/tmp/vocal_detail.png")
