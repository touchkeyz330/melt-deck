import os, sys, cairocffi as cairo, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_skin as M
K = M.K; S = M.OUT
def png(n): return cairo.ImageSurface.create_from_png(os.path.join(S, n))
def strip(cr, n, w, h, frames, v, x, y):
    f = int(round(max(0, min(1, v)) * (frames - 1))); cr.save(); cr.rectangle(x, y, w, h); cr.clip(); cr.set_source_surface(png(n), x, y - f * h); cr.paint(); cr.restore()
def lab(cr, s, r, rgb=K.TEXT, size=22): K.text(cr, s, r[0] + r[2] / 2, r[1] + r[3] / 2 + size * 0.36, size, rgb, 1, weight=cairo.FONT_WEIGHT_NORMAL, anchor="center")
def main(out, gate=-80, energy=-9.5, comp=-15.4, gr=-12.7, gain=-0.2, outl=-1.1, outr=-1.0):
    cv2.imwrite("/tmp/_bgp.png", cv2.imread(os.path.join(S, "bg.jpg")))
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.08, 0.09); cr.paint(); cr.set_source_surface(cairo.ImageSurface.create_from_png("/tmp/_bgp.png"), 0, 110); cr.paint()
    K.text(cr, "MPC  ·  Melt Press", 24, 62, 22, (0.8, 0.8, 0.8))
    cr.set_source_rgb(0.12, 0.12, 0.13); cr.rectangle(0, 738, 1280, 62); cr.fill()
    K.rrect(cr, 12, 748, 200, 44, 8); cr.set_source_rgb(0.25, 0.25, 0.27); cr.fill(); K.text(cr, "PRESS", 26, 778, 20, (1, 1, 1))
    cr.translate(0, 110)
    strip(cr, "energy.png", M.ENERGY[2], M.ENERGY[3], M.METER_FRAMES, (energy + 80) / 80, M.ENERGY[0], M.ENERGY[1])
    strip(cr, "fader.png", M.FADER_W, M.FH, M.FADER_FRAMES, (gate + 80) / 80, M.GATE_X, M.FY)
    strip(cr, "gr.png", M.CW[2], M.CW[3], M.COMP_FRAMES, (gr + 36) / 36, M.CW[0], M.CW[1])
    strip(cr, "thresh.png", M.CW[2], M.CW[3], M.COMP_FRAMES, (comp + 36) / 36, M.CW[0], M.CW[1])
    for (x, y, w, h), v in zip(M.OUTM, (outl, outr)): strip(cr, "outm.png", w, h, M.METER_FRAMES, (v + 80) / 80, x, y)
    strip(cr, "fader.png", M.FADER_W, M.FH, M.FADER_FRAMES, (gain + 24) / 36, M.GAIN_X, M.FY)
    gcx, ocx = M.GATE_X + M.FADER_W / 2 - 20, M.GAIN_X + M.FADER_W / 2 + 20
    lab(cr, "-Inf" if gate <= -79.5 else "%.1f dB" % gate, (gcx - 60, M.VAL_Y, 120, 40), M.GOLD2, 24)
    lab(cr, "%.1f dB" % comp, (580, M.VAL_Y, 120, 40), M.GOLD2, 24)
    lab(cr, "%.1f dB" % gain, (ocx - 60, M.VAL_Y, 120, 40), M.GOLD2, 24)
    lab(cr, "%.1f" % energy, (M.ENERGY[0] + 34, 568, 96, 34), size=19)
    lab(cr, "%.1f" % gr, (612, 568, 96, 34), (1.0, 0.6, 0.55), 19)
    lab(cr, "%.1f" % outl, (1010, 568, 96, 34), size=19); lab(cr, "%.1f" % outr, (1112, 568, 96, 34), size=19)
    surf.write_to_png(out)
if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/press_preview.png")
