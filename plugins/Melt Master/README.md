# Melt Master: by Meltdown Empire

Melt Master is a two-stage mastering processor for Akai MPC standalone hardware (MPC OS 3.10.1 or
later). It puts a glue compressor, transient shaping, density, a true-peak limiter, dither and meters
on one screen, laid out like three rack units. The design and code are original. The limiter is the
Melt Max engine.

## The rack

**DYNAMICS** (POWER button turns it on or off): a glue compressor, stereo-linked.

| Control | Range | What it does |
|---|---|---|
| Attack | 0.1–100 ms | How fast it grabs. Slower lets the drums' punch through. |
| Release | 20–1000 ms | How fast it lets go. **AUTO** recovers fast from single hits and slowly from long passages, so it doesn't pump. |
| Ratio | 1:1–20:1 | How hard it compresses. 1.5–3:1 is typical for mastering. |
| Threshold | −40–0 dB | Where it starts. The needle shows how much it is turning down. |

The knee is a soft 6 dB.

**LEVEL** (POWER button): loudness and punch.

| Control | Range | What it does |
|---|---|---|
| Enhance | −10–+10 | Transient shaper for the lows (below 150 Hz). + = more kick and bass punch, − = softer. |
| Detail | −10–+10 | Transient shaper for the highs (above 4 kHz). + = crisper snares and hats, − = smoother. |
| Gain | 0–18 dB | Pushes the mix into the limiter. This is the "louder" knob. |
| Impact | 0–10 | Parallel compression. Quiet parts come up and loud parts stay put, so the mix gets denser. |

- **MATCH LOUD** turns the output down by the loudness that Gain added, so you hear only the change in sound. Switch it off before you bounce.
- **DITHER** has three settings: Off, 24-bit, and 16 SH (16-bit with noise shaping). Use it only on the very last bounce.

**METERS**
- **Ceiling** (−3–0 dB) is the highest true peak that can ever come out. Use −1 dB for streaming.
- **Out Trim** sets the final output level.
- **Needles** show the limiter's gain reduction (the top-right needle shows the compressor's).
- **Ladders** show the output peaks for left and right.

**Q-Links** work a whole rack unit at a time: touch a control and the MPC's 4 knobs take over its row.

| Row | Knobs |
|---|---|
| Dynamics | Attack, Release, Ratio, Threshold |
| Level | Enhance, Detail, Gain, Impact |
| Meters | Ceiling, Out Trim, Match Loud, Dither |

**Presets:** Clean Master, Loud & Punchy, Trap Slam, Gentle Glue, Smooth Vocal Bus, Streaming Safe, 16-bit Bounce.

## Measured (desktop, 44.1 kHz, a synthetic drum + bass mix)

| Test | Result |
|---|---|
| Both units off | Exact pass-through, delayed by the reported latency (143 samples, 3.2 ms) |
| Gain +6 / +12 / +18 dB | Loudness +5.9 / +10.3 / +13.1 dB, true peak never above −0.57 dBTP with Ceiling at −0.3 (0.5 dB true-peak safety margin) |
| Compressor, threshold −20 dB, 4:1, tone at −6 dBFS | 10.2 dB of gain reduction (theory: 10.5) |
| Enhance −10 / 0 / +10 | Kick attack vs. body −8.5 / −7.2 / −6.0 dB |
| Detail −10 / 0 / +10 | Hat attack vs. ring −8.5 / −6.0 / −4.4 dB |
| Impact 0 / 5 / 10 | Gap between quiet and loud parts 28.0 / 23.7 / 21.1 dB |
| Match Loud with Gain +12 | Output within 1 dB of the input loudness |

**CPU:** about 1 % of a desktop core.

## Building

1. `python "plugins/Melt Master/skin/make_skin.py"` redraws the rack. It needs `pip install cairocffi`.
2. `python tools/build.py "plugins/Melt Master"` builds the plugin.

## License

MIT, © Meltdown Empire. Built with the inMusic MPC Plugin SDK (MIT).
