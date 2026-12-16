import os, sys, cairocffi as cairo, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_skin as M
K = M.K; S = M.OUT
def png(n): return cairo.ImageSurface.create_from_png(os.path.join(S, n))
def strip(cr, n, w, h, frames, f, x, y):
    cr.save(); cr.rectangle(x, y, w, h); cr.clip(); cr.set_source_surface(png(n), x, y - int(f) * h); cr.paint(); cr.restore()
def put(cr, n, x, y): cr.set_source_surface(png(n), x, y); cr.paint()
def lab(cr, s, x, y, w, h, size=19): K.text(cr, s, x + w / 2, y + h / 2 + size * 0.36, size, M.TEXT, 1, weight=cairo.FONT_WEIGHT_NORMAL, anchor="center")
VAL1 = {"Amount": ("50%", .5), "Swap": ("50%", .5), "Rolls": ("40%", .4), "Reverse": ("30%", .3), "Pitch": ("25%", .25), "Filter": ("20%", .2),
        "Short": ("15%", .15), "Tape Stop": ("20%", .2), "Keep": ("1 in 8", .75), "Swap From": ("Same Beat", 0), "Auto Flip": ("4 Bars", .75), "Grab Bars": ("2 Bars", .33)}
VAL2 = {"Stutter": ("Off", 0), "DJ Filter": ("-35", .33), "Duck": ("20%", .2), "Slices": ("16", .5), "Speaker": ("Boombox", 1/6),
        "Spk Drive": ("45%", .45), "Blend": ("100%", 1), "Output": ("0.0 dB", .667)}
def main(out, tab=1, step=7, slc=13, grabbed=2, flip=True, lock=False):
    cv2.imwrite("/tmp/_bgx.png", cv2.imread(os.path.join(S, "bg%d.jpg" % tab)))
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.08, 0.09); cr.paint(); cr.set_source_surface(cairo.ImageSurface.create_from_png("/tmp/_bgx.png"), 0, 110); cr.paint()
    K.text(cr, "MPC  ·  Melt Box", 24, 62, 22, (0.8, 0.8, 0.8))
    cr.set_source_rgb(0.12, 0.12, 0.13); cr.rectangle(0, 738, 1280, 62); cr.fill()
    for i, t in enumerate(("FLIP", "PERFORM")):
        K.rrect(cr, 12 + i * 212, 748, 200, 44, 8); cr.set_source_rgb(*((0.25, 0.25, 0.27) if i + 1 == tab else (0.16, 0.16, 0.17))); cr.fill(); K.text(cr, t, 26 + i * 212, 778, 20, (1, 1, 1))
    cr.translate(0, 110)
    strip(cr, "steps.png", M.STEP_S[2], M.STEP_S[3], 33, step, M.STEP_S[0], M.STEP_S[1])
    strip(cr, "slices.png", M.SLICE_S[2], M.SLICE_S[3], 33, slc, M.SLICE_S[0], M.SLICE_S[1])
    strip(cr, "grabbed.png", M.GRAB_S[2], M.GRAB_S[3], 9, grabbed, M.GRAB_S[0], M.GRAB_S[1])
    st = {"Flip": flip, "Grab": False, "Reflip": False, "Lock": lock}
    for name, x, _, _ in M.KEYS: put(cr, "key_%s_%s.png" % (name.lower(), "on" if st[name] else "off"), x, M.KEY_Y)
    groups, py, ph, ks, vals = (M.TAB1, M.P1_Y, M.P1_H, M.K1, VAL1) if tab == 1 else (M.TAB2, M.P2_Y, M.P2_H, M.K2, VAL2)
    tag = {M.AMBER: "amber", M.CORAL: "coral", M.TEAL: "teal", M.VIOLET: "violet", M.MINT: "mint"}
    for (title, rgb, names), pr in zip(groups, M.panels(groups, py, ph)):
        for (kx, ky), nm in zip(M.knob_layout(pr, ks, 46), names):
            s, v = vals[nm]
            img = "k%d_%s%s.png" % (1 if ks == M.K1 else 2, tag[rgb], "_bi" if nm in M.BIPOLAR and ks == M.K2 else "")
            bw = M.VB1 if ks == M.K1 else M.VB2
            strip(cr, img, ks, ks, 127, round(v * 126), kx, ky); lab(cr, s, kx + ks / 2 - bw / 2, ky + ks + 32, bw, 34, 17 if ks == M.K1 else 19)
    surf.write_to_png(out)
if __name__ == "__main__":
    main("/tmp/box1.png", 1); main("/tmp/box2.png", 2)
