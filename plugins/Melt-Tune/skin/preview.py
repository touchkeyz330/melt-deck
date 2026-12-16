"""Mock-up of the Melt-Tune page as the MPC will draw it (the MPC draws the value text itself)."""
import os, sys, cairocffi as cairo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_skin as M
S = M.OUT
def png(name): return cairo.ImageSurface.create_from_png(os.path.join(S, name))
def strip(cr, name, size_w, size_h, frames, v, x, y):
    img = png(name); f = int(round(v * (frames - 1)))
    cr.save(); cr.rectangle(x, y, size_w, size_h); cr.clip(); cr.set_source_surface(img, x, y - f * size_h); cr.paint(); cr.restore()
def put(cr, name, x, y):
    cr.set_source_surface(png(name), x, y); cr.paint()
def main(out, state):
    import cv2
    bg = cv2.imread(os.path.join(S, "bg.jpg")); cv2.imwrite("/tmp/_bg.png", bg)
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800); cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.08, 0.09); cr.paint()
    cr.set_source_surface(cairo.ImageSurface.create_from_png("/tmp/_bg.png"), 0, 110); cr.paint()
    M.text(cr, "MPC  ·  Melt-Tune", 24, 62, 22, (0.8, 0.8, 0.8))
    cr.set_source_rgb(0.12, 0.12, 0.13); cr.rectangle(0, 738, 1280, 62); cr.fill()
    M.rrect(cr, 12, 748, 200, 44, 8); cr.set_source_rgb(0.25, 0.25, 0.27); cr.fill(); M.text(cr, "TUNE", 26, 778, 20, (1, 1, 1))
    cr.translate(0, 110)
    put(cr, "logo.png", M.RIGHT[0] + M.RIGHT[2] - 226, M.RIGHT[1] + M.RIGHT[3] - 70)
    def lab(s, x, y, w, h, rgb=M.TEXT, size=24, just="center"):
        M.text(cr, s, x + (w / 2 if just == "center" else (w if just == "right" else 0)), y + h / 2 + size * 0.36, size, rgb, 1, weight=cairo.FONT_WEIGHT_NORMAL, anchor=just)
    lab(state["key"], M.KEY_BOX[0] + 16, M.KEY_BOX[1], 120, M.KEY_BOX[3], size=30, just="left")
    lab(state["scale"], M.SCALE_BOX[0] + 16, M.SCALE_BOX[1], 160, M.SCALE_BOX[3], size=30, just="left")
    vx, vy, n, vw, vh, gap = M.VOICE
    for i in range(3): put(cr, "voice%d_%s.png" % (i, "on" if i == state["voice"] else "off"), vx + i * (vw + gap), vy)
    sx, sy, sn, sw, sh, sg = M.STYLE
    for i in range(2): put(cr, "style%d_%s.png" % (i, "on" if i == state["style"] else "off"), sx + i * (sw + sg), sy)
    strip(cr, "note_display.png", M.NOTE_DISP[2], M.NOTE_DISP[3], 13, state["note"] / 12, M.NOTE_DISP[0], M.NOTE_DISP[1])
    strip(cr, "cents_meter.png", M.METER[2], M.METER[3], 101, (state["cents"] + 100) / 200, M.METER[0], M.METER[1])
    lab(state["pitch"], 40, 152, 170, 34, just="left"); lab("%+dc" % state["cents"], 600, 152, 112, 34, just="right")
    for i, nm in enumerate(M.NAT_NAMES):
        x, y, w, h = M.nat_rect(i); put(cr, "nat_%s_%s.png" % (nm, "on" if nm in state["on"] else "off"), x, y)
    names = {1: "C#", 3: "D#", 6: "F#", 8: "G#", 10: "A#"}
    for pc, pos in M.SHARPS:
        x, y, w, h = M.sharp_rect(pos); put(cr, "sh_%d_%s.png" % (pc, "on" if names[pc] in state["on"] else "off"), x, y)
    for i, (name, bi) in enumerate(M.SMALL):
        x = M.small_x(i); v, s = state["small"][i]
        strip(cr, "knob_s_bi.png" if bi else "knob_s_uni.png", M.SMALL_S, M.SMALL_S, 127, v, x, M.SMALL_Y)
        lab(s, x + M.SMALL_S + 10, M.SMALL_Y + 32, 92, 34, size=22)
    strip(cr, "knob_retune.png", M.BIG[2], M.BIG[2], 127, state["retune"][0], M.BIG[0], M.BIG[1])
    rx, ry, rw, rh = M.RIGHT
    lab(state["retune"][1], rx + rw - 120, ry + 18, 92, 36, M.MINT, 26)
    for (kx, ky, ks), img, (v, s), rgb in ((M.HUM, "knob_human.png", state["hum"], M.VIOLET), (M.FLX, "knob_flex.png", state["flex"], M.AMBER)):
        strip(cr, img, ks, ks, 127, v, kx, ky); lab(s, kx + ks // 2 - 46, ky + ks + 10, 92, 34, rgb, 22)
    ax, ay, asz = M.AMT
    strip(cr, "knob_amt.png", asz, asz, 127, 1.0, ax, ay); lab("100%", ax + asz + 12, ay + 22, 86, 34, size=22)
    surf.write_to_png(out)
if __name__ == "__main__":
    st = dict(key="C", scale="Chromatic", voice=1, style=0, note=7, cents=12, pitch="F#3 +12c",
              on={"C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "B"},
              small=[(0.5, "0 st"), (1.0, "100%"), (0.67, "0.0 dB"), (0.49, "440.0 Hz")],
              retune=(0.33, "20"), hum=(0.35, "35"), flex=(0.35, "35"))
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/tune_preview.png", st)
