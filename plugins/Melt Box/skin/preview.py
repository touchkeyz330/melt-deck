import os, sys, cairocffi as cairo, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_skin as M
K = M.K; S = M.OUT
def png(n): return cairo.ImageSurface.create_from_png(os.path.join(S, n))
def strip(cr, n, size, v, x, y):
    f = int(round(v * 126)); cr.save(); cr.rectangle(x, y, size, size); cr.clip(); cr.set_source_surface(png(n), x, y - f * size); cr.paint(); cr.restore()
def put(cr, n, x, y): cr.set_source_surface(png(n), x, y); cr.paint()
def txt(cr, s, x, y, w, h, rgb, size, left=True, bold=False):
    K.text(cr, s, x if left else x + w / 2, y + h / 2 + size * 0.36, size, rgb, 1, weight=cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL, anchor="left" if left else "center")
def main(out, tab, status="Playing from Tony's iPhone", title="Summer Breeze", artist="The Testers", bpm="96.0", vol="71%", slices="16", listen=True, mono=False, keys=False):
    cv2.imwrite("/tmp/_bgb.png", cv2.imread(os.path.join(S, "bg%d.jpg" % tab)))
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.08, 0.09); cr.paint(); cr.set_source_surface(cairo.ImageSurface.create_from_png("/tmp/_bgb.png"), 0, 110); cr.paint()
    K.text(cr, "MPC  ·  Melt Box", 24, 62, 22, (0.8, 0.8, 0.8))
    cr.set_source_rgb(0.12, 0.12, 0.13); cr.rectangle(0, 738, 1280, 62); cr.fill()
    for i, t in enumerate(("SPEAKER", "SAMPLER")):
        K.rrect(cr, 12 + i * 212, 748, 200, 44, 8); cr.set_source_rgb(*((0.25, 0.25, 0.27) if i + 1 == tab else (0.16, 0.16, 0.17))); cr.fill(); K.text(cr, t, 26 + i * 212, 778, 20, (1, 1, 1))
    cr.translate(0, 110)
    x, y, w, h = M.LCDR
    txt(cr, status, x + 22, y + 12, w - 44, 28, M.LCD, 19); txt(cr, title, x + 22, y + 44, w - 44, 44, M.TEXT, 34, bold=True)
    txt(cr, artist, x + 22, y + 88, w - 44, 28, M.MUTED, 21)
    txt(cr, bpm, x + 64, y + h - 32, 120, 26, M.LCD, 20); txt(cr, vol, x + 300, y + h - 32, 110, 26, M.LCD, 20); txt(cr, slices, x + 510, y + h - 32, 100, 26, M.LCD, 20)
    for i, (name, _, _) in enumerate(M.KEYS): put(cr, "key_%s.png" % name.replace("/", "").lower(), M.key_x(i), M.KEY_Y)
    if tab == 1:
        px, py, pw, ph = M.SPK_PANEL
        for i, (name, _) in enumerate(M.SPK_TOGGLES): put(cr, "tg_%s_%s.png" % (name.lower(), "on" if (listen if name == "Listen" else mono) else "off"), px + 40, py + 96 + i * 64)
        for i, (nm, v, s) in enumerate((("Bass", .5 + 3 / 24, "+3.0 dB"), ("Treble", .5, "0.0 dB"), ("Output", 24 / 36, "0.0 dB"))):
            kx = px + 250 + i * 160; strip(cr, "k_spk_bi.png", M.K_SPK, v, kx, py + 72); txt(cr, s, kx + M.K_SPK / 2 - 60, py + 72 + M.K_SPK + 32, 120, 36, M.TEXT, 20, left=False)
    else:
        vals = {"Grab Bars": ("2 Bars", .25), "Chop": ("1/8", .5), "Start Beat": ("Auto", 0), "BPM Fix": ("Auto", 0), "Pad Mode": ("One Shot", 0),
                "Pitch": ("0.0 st", .5), "Attack": ("1 ms", .005), "Release": ("40 ms", .02), "Key Slice": ("1", 0), "Sampler": ("0.0 dB", 24 / 36)}
        for (title_, rgb, names), pr in zip(M.SAMP, M.samp_panels()):
            step = pr[2] / 4
            for i, nm in enumerate(names):
                kx = pr[0] + step * i + (step - M.K_SMP) / 2; ky = pr[1] + 46
                if nm == "Keys":
                    put(cr, "tg_keys_%s.png" % ("on" if keys else "off"), kx + M.K_SMP / 2 - M.KEYS_W / 2, ky + 24); s = "On" if keys else "Off"
                else:
                    s, v = vals[nm]
                    img = {M.CORAL: "k_coral", M.AMBER: "k_amber", M.VIOLET: "k_violet"}[rgb] + ("_bi" if nm in M.BIPOLAR and rgb != M.CORAL else "") + ".png"
                    strip(cr, img, M.K_SMP, v, kx, ky)
                txt(cr, s, kx + M.K_SMP / 2 - M.VB / 2, ky + M.K_SMP + 32, M.VB, 34, M.TEXT, 17, left=False)
    surf.write_to_png(out)
if __name__ == "__main__":
    main("/tmp/bb1.png", 1); main("/tmp/bb2.png", 2)
