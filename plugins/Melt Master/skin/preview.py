import os, sys, cairocffi as cairo, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_skin as M
K = M.K; S = M.OUT
def png(n): return cairo.ImageSurface.create_from_png(os.path.join(S, n))
def strip(cr, n, w, h, frames, v, x, y):
    f = int(round(v * (frames - 1))); cr.save(); cr.rectangle(x, y, w, h); cr.clip(); cr.set_source_surface(png(n), x, y - f * h); cr.paint(); cr.restore()
def put(cr, n, x, y): cr.set_source_surface(png(n), x, y); cr.paint()
VALS = {"Attack": (0.6, "10.0 ms"), "Release": (0.42, "150 ms"), "Ratio": (0.23, "2.0:1"), "Threshold": (0.75, "-10.0 dB"),
        "Enhance": (0.7, "4.0"), "Detail": (0.6, "2.0"), "Gain": (0.39, "7.0 dB"), "Impact": (0.3, "3.0"),
        "Ceiling": (0.9, "-0.3 dB"), "Out Trim": (0.67, "0.0 dB")}
def main(out):
    cv2.imwrite("/tmp/_bgm.png", cv2.imread(os.path.join(S, "bg.jpg")))
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.08, 0.09); cr.paint(); cr.set_source_surface(cairo.ImageSurface.create_from_png("/tmp/_bgm.png"), 0, 110); cr.paint()
    K.text(cr, "MPC  ·  Melt Master", 24, 62, 22, (0.8, 0.8, 0.8))
    cr.set_source_rgb(0.12, 0.12, 0.13); cr.rectangle(0, 738, 1280, 62); cr.fill()
    K.rrect(cr, 12, 748, 200, 44, 8); cr.set_source_rgb(0.25, 0.25, 0.27); cr.fill(); K.text(cr, "MASTER", 26, 778, 20, (1, 1, 1))
    cr.translate(0, 110)
    for name, (x, y, s, bi, cap) in M.KNOBS.items():
        v, t = VALS[name]; strip(cr, "knob%d%s.png" % (s, "_bi" if bi else ""), s, s, 127, v, x, y)
        lw = 96 if s >= M.MED else 84
        K.text(cr, t, x + s / 2, y + s + (6 if s >= M.BIG else 12) + 20, 18, M.AMBER, 1, weight=cairo.FONT_WEIGHT_NORMAL, anchor="center")
    for name, (px, py) in M.POWER.items(): put(cr, "power_on.png", px, py)
    put(cr, "auto_on.png", M.AUTO_BTN[0], M.AUTO_BTN[1]); put(cr, "match_off.png", M.MATCH_BTN[0], M.MATCH_BTN[1])
    dx, dy, dn, dw, dh, dg = M.DITHER
    for i in range(3): put(cr, "dith%d_%s.png" % (i, "on" if i == 0 else "off"), dx + i * (dw + dg), dy)
    strip(cr, "vu.png", M.VU1[2], M.VU1[3], 101, 0.78, M.VU1[0], M.VU1[1])
    strip(cr, "vu.png", M.VU2[2], M.VU2[3], 101, 0.88, M.VU2[0], M.VU2[1])
    strip(cr, "ladder.png", M.LADDER_L[2], M.LADDER_L[3], 81, 0.9, M.LADDER_L[0], M.LADDER_L[1])
    strip(cr, "ladder.png", M.LADDER_R[2], M.LADDER_R[3], 81, 0.86, M.LADDER_R[0], M.LADDER_R[1])
    surf.write_to_png(out)
main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/master_preview.png")
