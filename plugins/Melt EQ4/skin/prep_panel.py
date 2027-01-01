#!/usr/bin/env python3
"""One-off: turn Tony's EQ4 mockup into a clean face-panel image for the skin.

    python prep_panel.py <mockup.png>

- crops the blue face panel (drops the black frame and top/bottom bars)
- removes third-party marks: the red "E" becomes white, the round logo and the word "BAND" are painted out
- paints out the knob pointers (the skin draws them, so the knobs can turn)
- repaints the AIR frequency labels so the extra 15 kHz step fits (same narrow bold font)
- extends the panel to the MPC plugin area's shape (1280 x 628) and moves the corner screws to the new corners
Writes panel.png (mockup pixel scale) next to this script; make_skin.py cuts the knobs from it.
"""
import math
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf"

X0, Y0, X1, Y1 = 22, 162, 1650, 684          # inner blue panel in the mockup
PW = X1 - X0
PH_OUT = round(PW * 628 / 1280)             # panel height after extension (mockup px)
TOP = (PH_OUT - (Y1 - Y0)) // 2             # rows added above

# knob cap centres (mockup px) and the radius that covers cap + skirt
KNOBS = {"Sub": (229, 333), "160 Hz": (606, 333), "2.5 kHz": (985, 333), "40 Hz": (422, 522), "650 Hz": (795, 522),
         "Air Gain": (1178, 520), "Air Freq": (1374, 332)}
KNOB_R = 80
AIRF_C = KNOBS["Air Freq"]
AIRF_DEG = (180, 211, 237, 263, 289, 315, 341)
AIRF_LBL = ("OFF", "2.5", "5", "10", "15", "20", "40")


def inpaint(img, mask, r=7):
    return cv2.inpaint(img, (mask > 0).astype(np.uint8) * 255, r, cv2.INPAINT_TELEA)


def brushed(shape, seed, amt=1.0):
    rng = np.random.default_rng(seed)
    rows = cv2.GaussianBlur(rng.normal(0, 1, (shape[0], 1)).astype(np.float32), (1, 3), 0).reshape(-1, 1, 1) * 3.0
    fine = cv2.blur(rng.normal(0, 5, shape).astype(np.float32), (31, 1))
    return (rows + fine) * amt


def main(src):
    img = cv2.imread(src)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    b, g, r = [img[..., i].astype(np.int32) for i in range(3)]
    white = (r > 200) & (g > 200) & (b > 200)

    # red E -> white (keep the anti-aliased edge)
    box = (slice(212, 275), slice(30, 82))
    sub = img[box].astype(np.float32)
    red = np.clip((sub[..., 2] - np.maximum(sub[..., 1], sub[..., 0])) / 180.0, 0, 1)[..., None]
    img[box] = (sub * (1 - red) + 245 * red).astype(np.uint8)

    mask = np.zeros(img.shape[:2], np.uint8)
    # round logo bottom right + the word BAND
    yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]]
    logo = np.hypot(xx - 1585, yy - 607) < 54
    mask |= logo
    band = np.zeros_like(mask); band[362:402, 1458:1558] = 1
    panelblue = (hsv[..., 0] > 97) & (hsv[..., 0] < 122) & (hsv[..., 1] > 150) & (hsv[..., 2] > 150)
    mask |= band.astype(bool) & ~panelblue
    # AIR frequency labels and ticks (repainted below)
    ang = (np.degrees(np.arctan2(yy - AIRF_C[1], xx - AIRF_C[0])) + 360) % 360
    dist = np.hypot(xx - AIRF_C[0], yy - AIRF_C[1])
    arc = (dist > 83) & (dist < 152) & (ang > 160) & (ang < 352)
    mask |= arc & (white | (g > 190))
    # knob pointers
    for name, (cx, cy) in KNOBS.items():
        d = np.hypot(xx - cx, yy - cy)
        if name == "Air Gain":   # black pointer on yellow
            ptr = (d < 64) & (r < 90) & (g < 90)
        else:
            ptr = ((d < 64) & (r > 140) & (g > 140) & (b > 140)) | ((d < 79) & white)
        mask |= ptr
    mask = cv2.dilate(mask.astype(np.uint8), np.ones((5, 5), np.uint8))
    img = inpaint(img, mask, 6)
    # the logo spot: refill from the clean blue strip just left of it, row by row
    disc = np.hypot(xx - 1585, yy - 607) < 56
    strip = img[:, 1505:1532].astype(np.float32).mean(axis=1)
    fill = np.repeat(strip[:, None, :], img.shape[1], axis=1) + brushed(img.shape, 9, 0.8)
    dsoft = cv2.GaussianBlur(disc.astype(np.float32), (15, 15), 0)[..., None]
    img = np.clip(img * (1 - dsoft) + fill * dsoft, 0, 255).astype(np.uint8)
    # texture back onto the painted-out areas of the panel (not on knobs)
    soft = cv2.GaussianBlur(mask.astype(np.float32), (9, 9), 0)[..., None]
    for name, (cx, cy) in KNOBS.items():
        soft[np.hypot(xx - cx, yy - cy) < KNOB_R] = 0
    img = np.clip(img + brushed(img.shape, 3, 1.0) * soft, 0, 255).astype(np.uint8)

    # repaint the AIR labels + ticks in the same narrow bold face
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)); dr = ImageDraw.Draw(pil)
    f = ImageFont.truetype(FONT, 40)
    for deg, lbl in zip(AIRF_DEG, AIRF_LBL):
        a = math.radians(deg); c, s_ = math.cos(a), math.sin(a)
        dr.line([(AIRF_C[0] + 84 * c, AIRF_C[1] + 84 * s_), (AIRF_C[0] + 100 * c, AIRF_C[1] + 100 * s_)], fill=(245, 245, 245), width=5)
        rr = 124 if lbl != "OFF" else 146
        dr.text((AIRF_C[0] + rr * c, AIRF_C[1] + rr * s_), lbl, font=f, fill=(245, 245, 245), anchor="mm",
                stroke_width=1, stroke_fill=(20, 50, 110))
    img = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)

    # crop the panel, extend to the MPC shape, move the corner screws
    panel = img[Y0:Y1, X0:X1]
    out = np.zeros((PH_OUT, PW, 3), np.float32)
    out[TOP:TOP + panel.shape[0]] = panel
    top_row = panel[6:14].mean(axis=0); bot_row = panel[-14:-6].mean(axis=0)
    for row in (top_row, bot_row):
        row[:60] = row[60]; row[-60:] = row[-61]
    top_row = cv2.GaussianBlur(top_row[None], (1, 61), 0)[0]; bot_row = cv2.GaussianBlur(bot_row[None], (1, 61), 0)[0]
    for yv in range(TOP):
        out[yv] = top_row * (1.0 + 0.04 * (TOP - yv) / TOP)
    for yv in range(TOP + panel.shape[0], PH_OUT):
        t = (yv - TOP - panel.shape[0]) / max(1, PH_OUT - TOP - panel.shape[0])
        out[yv] = bot_row * (1.0 - 0.04 * t)
    # feather the seams over 24 rows
    nb = TOP + panel.shape[0]
    for i in range(24):
        t = (i + 1) / 25.0
        out[TOP + i] = out[TOP + i] * t + top_row * (1 - t)
        out[nb - 1 - i] = out[nb - 1 - i] * t + bot_row * (1 - t)
    ext = np.zeros(out.shape[:2], np.float32); ext[:TOP + 24] = 1; ext[nb - 24:] = 1
    ext = cv2.GaussianBlur(ext, (1, 15), 0)[..., None]
    out = out + brushed(out.shape, 11, 1.0) * ext
    out = np.clip(out, 0, 255).astype(np.uint8)
    # corner screws: cut, paint out, paste near the new corners
    R = 30
    dn = PH_OUT - TOP - panel.shape[0]
    L, Rx = X0 + 36, X1 - 36
    corners = [((52, 190), (L, 190 - TOP + 16)), ((1620, 190), (Rx, 190 - TOP + 16)),
               ((50, 662), (L, 662 + dn - 16)), ((1616, 662), (Rx, 662 + dn - 16))]
    m = np.zeros(out.shape[:2], np.uint8); patches = []
    for (x, y), (nx, ny) in corners:
        px, py = max(R, x - X0), y - Y0 + TOP
        px = min(px, PW - R)
        patches.append((out[py - R:py + R, px - R:px + R].copy(), nx - X0, ny - Y0 + TOP))
        cv2.circle(m, (px, py), R - 2, 255, -1)
    out = inpaint(out, m, 9)
    sm = cv2.GaussianBlur(m.astype(np.float32) / 255, (9, 9), 0)[..., None]
    out = np.clip(out + brushed(out.shape, 5, 1.0) * sm, 0, 255).astype(np.uint8)
    circ = np.zeros((2 * R, 2 * R), np.float32); cv2.circle(circ, (R, R), R - 3, 1, -1); circ = cv2.GaussianBlur(circ, (5, 5), 0)[..., None]
    for p, nx, ny in patches:
        reg = out[ny - R:ny + R, nx - R:nx + R].astype(np.float32)
        out[ny - R:ny + R, nx - R:nx + R] = (reg * (1 - circ) + p * circ).astype(np.uint8)
    cv2.imwrite(os.path.join(HERE, "panel.png"), out)
    print("panel", out.shape, "TOP", TOP)


if __name__ == "__main__":
    main(sys.argv[1])
