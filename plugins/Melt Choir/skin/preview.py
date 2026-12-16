import os, sys, cairocffi as cairo, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_skin as M
K = M.K; S = M.OUT
def png(n): return cairo.ImageSurface.create_from_png(os.path.join(S, n))
def strip(cr, n, w, h, frames, v, x, y):
    f = int(round(v * (frames - 1))); cr.save(); cr.rectangle(x, y, w, h); cr.clip(); cr.set_source_surface(png(n), x, y - f * h); cr.paint(); cr.restore()
def put(cr, n, x, y): cr.set_source_surface(png(n), x, y); cr.paint()
def lab(cr, s, x, y, w, h, rgb=K.TEXT, size=24): K.text(cr, s, x + w / 2, y + h / 2 + size * 0.36, size, rgb, 1, weight=cairo.FONT_WEIGHT_NORMAL, anchor="center")
def main(out, size=3, vals=(40, 50, 45), spread=70, side=("50%", "120 Hz", "0.0 dB"), sidev=(0.5, 0.56, 0.67)):
    cv2.imwrite("/tmp/_bgc.png", cv2.imread(os.path.join(S, "bg.jpg")))
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.08, 0.09); cr.paint(); cr.set_source_surface(cairo.ImageSurface.create_from_png("/tmp/_bgc.png"), 0, 110); cr.paint()
    K.text(cr, "MPC  ·  Melt Choir", 24, 62, 22, (0.8, 0.8, 0.8))
    cr.set_source_rgb(0.12, 0.12, 0.13); cr.rectangle(0, 738, 1280, 62); cr.fill()
    K.rrect(cr, 12, 748, 200, 44, 8); cr.set_source_rgb(0.25, 0.25, 0.27); cr.fill(); K.text(cr, "CHOIR", 26, 778, 20, (1, 1, 1))
    cr.translate(0, 110)
    put(cr, "logo.png", M.MAIN[0] + 24, M.MAIN[1] + 14)
    for i in range(5): put(cr, "size%d_%s.png" % (i, "on" if i == size else "off"), M.size_x(i), M.SIZE_Y)
    strip(cr, "choir.png", M.CLOUD[2], M.CLOUD[3], 5, size / 4, M.CLOUD[0], M.CLOUD[1])
    for x, n, v, rgb in zip(M.VAR_X, ("vib", "pitch", "timing"), vals, (K.VIOLET, K.MINT, K.AMBER)):
        strip(cr, "knob_%s.png" % n, M.VAR_S, M.VAR_S, 127, v / 100, x, M.VAR_Y); lab(cr, str(v), x + M.VAR_S // 2 - 48, M.VAR_Y + M.VAR_S + 8, 96, 36, rgb, 26)
    strip(cr, "fader.png", M.FADER[2], M.FADER[3], 127, spread / 100, M.FADER[0], M.FADER[1]); lab(cr, str(spread), M.FADER[0] + M.FADER[2] + 10, M.SPREAD_Y + 4, 66, 36, M.SKY, 22)
    strip(cr, "spread.png", M.SPREAD_DISP[2], M.SPREAD_DISP[3], 101, spread / 100, M.SPREAD_DISP[0], M.SPREAD_DISP[1])
    for (name, kx, ky, bi), s, v in zip(M.SIDE_KNOBS, side, sidev):
        strip(cr, "knob_side_bi.png" if bi else "knob_side.png", M.SIDE_S, M.SIDE_S, 127, v, kx + 40, ky + 30); lab(cr, s, M.SIDE[0] + 22, ky + 64, 92, 36, size=22)
    surf.write_to_png(out)
if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/choir_preview.png", size=int(sys.argv[2]) if len(sys.argv) > 2 else 3)
