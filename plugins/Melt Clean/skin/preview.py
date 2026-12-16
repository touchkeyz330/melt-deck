import os, sys, cairocffi as cairo, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_skin as M
K = M.K; S = M.OUT
def png(n): return cairo.ImageSurface.create_from_png(os.path.join(S, n))
def strip(cr, n, w, h, frames, v, x, y):
    f = int(round(v * (frames - 1))); cr.save(); cr.rectangle(x, y, w, h); cr.clip(); cr.set_source_surface(png(n), x, y - f * h); cr.paint(); cr.restore()
def lab(cr, s, r, rgb, size=24): K.text(cr, s, r[0] + r[2] / 2, r[1] + r[3] / 2 + size * 0.36, size, rgb, 1, weight=cairo.FONT_WEIGHT_NORMAL, anchor="center")
def main(out, clean=41, removed=-17.5):
    cv2.imwrite("/tmp/_bgcl.png", cv2.imread(os.path.join(S, "bg.jpg")))
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.08, 0.09); cr.paint(); cr.set_source_surface(cairo.ImageSurface.create_from_png("/tmp/_bgcl.png"), 0, 110); cr.paint()
    K.text(cr, "MPC  ·  Melt Clean", 24, 62, 22, (0.8, 0.8, 0.8))
    cr.set_source_rgb(0.12, 0.12, 0.13); cr.rectangle(0, 738, 1280, 62); cr.fill()
    K.rrect(cr, 12, 748, 200, 44, 8); cr.set_source_rgb(0.25, 0.25, 0.27); cr.fill(); K.text(cr, "CLEAN", 26, 778, 20, (1, 1, 1))
    cr.translate(0, 110)
    strip(cr, "meter.png", M.METER[2], M.METER[3], M.METER_FRAMES, (removed + 30) / 30, M.METER[0], M.METER[1])
    lab(cr, "%.1f" % removed, M.METER_VAL, M.CYAN)
    strip(cr, "fader.png", M.FADER[2], M.FADER[3], M.FADER_FRAMES, clean / 100, M.FADER[0], M.FADER[1])
    lab(cr, "%d" % clean, M.FADER_VAL, M.CYAN)
    surf.write_to_png(out)
if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/clean_preview.png")
