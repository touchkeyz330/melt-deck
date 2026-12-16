import os, sys, cairocffi as cairo, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_skin as M
K = M.K; S = M.OUT
def png(n): return cairo.ImageSurface.create_from_png(os.path.join(S, n))
def strip(cr, n, w, h, frames, v, x, y):
    f = int(round(v * (frames - 1))); cr.save(); cr.rectangle(x, y, w, h); cr.clip(); cr.set_source_surface(png(n), x, y - f * h); cr.paint(); cr.restore()
def put(cr, n, x, y): cr.set_source_surface(png(n), x, y); cr.paint()
def lab(cr, s, x, y, w, h, rgb=K.TEXT, size=24): K.text(cr, s, x + w / 2, y + h / 2 + size * 0.36, size, rgb, 1, weight=cairo.FONT_WEIGHT_NORMAL, anchor="center")
def main(out, dry=50, room_left=10, removed=-13.5, mode=0, an=0, side=(("1.20 s", 0.6), ("50%", 0.5), ("100%", 1.0)), outv=("0.0 dB", 0.5)):
    cv2.imwrite("/tmp/_bgd.png", cv2.imread(os.path.join(S, "bg.jpg")))
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.08, 0.09); cr.paint(); cr.set_source_surface(cairo.ImageSurface.create_from_png("/tmp/_bgd.png"), 0, 110); cr.paint()
    K.text(cr, "MPC  ·  Melt Dry", 24, 62, 22, (0.8, 0.8, 0.8))
    cr.set_source_rgb(0.12, 0.12, 0.13); cr.rectangle(0, 738, 1280, 62); cr.fill()
    K.rrect(cr, 12, 748, 200, 44, 8); cr.set_source_rgb(0.25, 0.25, 0.27); cr.fill(); K.text(cr, "DRY", 26, 778, 20, (1, 1, 1))
    cr.translate(0, 110)
    put(cr, "logo.png", M.LEFT[0] + 20, M.LEFT[1] + 22)
    strip(cr, "mist.png", M.MIST_D, M.MIST_D, 101, room_left / 100, M.MIST[0], M.MIST[1])
    strip(cr, "lens.png", M.LENS[2], M.LENS[2], M.LENS_FRAMES, dry / 100, M.LENS[0], M.LENS[1])
    lab(cr, "%d%%" % dry, *M.DRY_VAL, M.ICE, 28)
    strip(cr, "removed.png", M.METER[2], M.METER[3], 101, (removed + 30) / 30, M.METER[0], M.METER[1])
    for (name, y), (s, v) in zip(M.SIDE, side):
        strip(cr, "knob_side.png", M.SIDE_S, M.SIDE_S, 127, v, M.RIGHT_X + 150, y + 30); lab(cr, s, M.RIGHT_X + 10, y + 58, 118, 40, size=22)
    for i in range(3): put(cr, "mode%d_%s.png" % (i, "on" if i == mode else "off"), M.LEFT[0] + 24, M.MODE_Y + i * (M.MODE_BTN[1] + M.MODE_BTN[2]))
    for i in range(2): put(cr, "an%d_%s.png" % (i, "on" if i == an else "off"), M.LEFT[0] + 24 + i * (M.AN_BTN[0] + M.AN_BTN[2]), M.AN_Y)
    strip(cr, "knob_out.png", M.OUT_K[2], M.OUT_K[2], 127, outv[1], M.OUT_K[0], M.OUT_K[1]); lab(cr, outv[0], M.OUT_K[0] + M.OUT_K[2] + 18, M.OUT_K[1] + 60, 120, 40, size=22)
    surf.write_to_png(out)
if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/dry_preview.png")
