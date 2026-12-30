# Melt EQ 1.2, by Meltdown Empire

A six-band parametric EQ for the MPC with a live curve, a spectrum analyzer and draggable band nodes. Original name,
design and code (MIT licence).

## The EQ page

| Control | What it does |
|---|---|
| **Graph** | The solid gold line is the EQ curve, with a soft gold shape under it: above the 0 dB line where you boost, below where you cut. The grey shape behind it is the analyzer, showing where your sound hits. The graph is marked SUB, LOW, LOW MID, MID, HIGH MID and HIGH. Each band that is on shows a coloured, numbered dot. |
| **Drag the node** | The big glowing node is the selected band. Drag it anywhere on the graph: left/right is frequency, up/down is gain. Grabbing a band that is off turns it on. |
| **BAND 1–6** | Picks the band the node and the controls below work on. |
| **ON** | Turns the selected band on or off (with a quick crossfade, so no click). |
| **SHAPE** | Bell, Low Shelf, High Shelf, Low Cut, High Cut, Notch, Band Pass, Tilt Shelf. |
| **FREQ / GAIN / Q** | The selected band's frequency (20 Hz – 20 kHz), gain (±30 dB) and width. On a cut, Q above 0.71 adds a resonant bump at the corner. |
| **SLOPE** | For Low Cut / High Cut: 6, 12, 24, 36 or 48 dB per octave. |
| **STEREO** | Stereo, Left, Right, Mid (centre) or Side (edges) for each band. |
| **OUTPUT** | Output level, ±24 dB. |
| **GAIN SCALE** | Scales every band's gain at once: 50 % halves the whole EQ, 0 % flattens it, negative values flip it. |
| **A / B, COPY** | Keep two complete EQ settings and flip between them. COPY puts the one you're on into the other slot. Both are saved with the project. |
| **ANALYZER** | Off, Post (after the EQ) or Pre (before). |
| **RANGE** | The graph's scale: ±12 dB or ±30 dB. |
| **Meters** | Output level, left and right. |

## The BANDS page

All six bands side by side: On, Shape, Freq, Gain, Q, Slope and Stereo. The Q-Links follow the page you're on.

## Presets

Default Setting, Vocal Presence, Vocal De-Mud, Kick Punch, 808 Clean, Snare Crack, Hi-Hat Smooth, Master Air, Telephone.

## How it works

- Every band is made of standard minimum-phase filters (Robert Bristow-Johnson's EQ formulas, public domain; Butterworth
  stages for the steep cuts), so there's **no latency**. Frequency, gain and Q glide over about 30 ms, so moves don't zipper.
- The MPC's plugin screen can't draw lines (the SDK: "no way to draw arbitrary graphics from code"), so the picture is
  built from SDK parts. The **line** is 640 solid round pieces (XY pads, which can sit at any exact position) placed at
  equal distances along the curve, so they always overlap into one unbroken line, steep cuts and notches included. The
  **fill** under it and the **analyzer** are Meter parts, which fill smoothly to any height. The curve is calculated from
  the same filters you hear: it matches the real sound to within 0.01 dB.
- Measured: a +6 dB bell measures +6.00 dB, a 24 dB/oct cut is −3.01 dB at its corner, and a centred sound passes a
  Side-only band untouched.

## Things to know

- **Test on the MPC:** the touch pad for the nodes is a less-tested part of the MPC's skin system. If dragging feels
  upside down, or one drag moves two bands, tell me and I'll change it.
- The dot heights follow Gain Scale; the node you drag shows the band's own gain.
- Melt EQ has a lot of hidden display values that draw the screen (1,728 of them), named Boost, Cut, Spectrum, Line X,
  Line Y, Dot and Meter. They aren't automatable; ignore them in the MPC's parameter lists.
- The line and shapes use SDK parts marked "less tested" (XY pad, Meter). If anything looks wrong on the MPC, or the
  screen feels slow, send me a photo or tell me and I'll adjust it.
- There's no linear-phase mode or dynamic EQ.

## CPU

Average 0.11 % of a desktop core. Worst case (all six bands at 48 dB/oct while moving) 0.34 %. Expect a few percent on the MPC.

## Building

`python tools/build.py "plugins/Melt EQ"`. The skin is regenerated with `python "plugins/Melt EQ/skin/make_skin.py"`
(needs cairocffi, numpy, opencv).
