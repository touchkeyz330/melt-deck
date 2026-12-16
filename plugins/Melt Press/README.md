# Melt Press — one-fader vocal compressor for the MPC

By **Meltdown Empire**. Original code, MIT licence.

Three faders. Pull **COMP** down and the vocal gets thicker, louder and more upfront, with nothing to set up. It also works well on bass, drum loops and samples.

## Controls

| Fader | What it does |
|---|---|
| **GATE** | Turns the background down between lines (breaths, headphone bleed, room noise). All the way down = off (**-Inf**). Watch the **ENERGY** meter beside it: put the gate cap just **above** where the meter sits when nobody is singing. |
| **COMP** | The gold line is the threshold. Pull it down for more squeeze. The red bar shows how much is being taken off (**REDUCTION**). Make-up gain is automatic, and a fast look-ahead limiter catches peaks, so the level stays up while the dynamics shrink. |
| **GAIN** | Output level (−24 to +12 dB), with L/R output meters. |

**Q-Links:** Gate, Comp, Gain on the first three knobs.

**Presets:** Vocal Upfront, Rap Lead, Smooth Singer, Background Vox, Podcast Voice, Squash It, Bass Glue.

## What's inside

- **Gate:** a downward expander. Below the threshold it drops 4 dB for every 1 dB (to −60 dB max). It opens in 1 ms, holds for 30 ms and closes over about 40 ms, with 6 dB of hysteresis so it doesn't chatter.
- **Compressor:** RMS detector, 4:1 ratio with a soft 10 dB knee, 3 ms attack. Release follows the material: quick after short peaks, slower (up to about 400 ms) when it has been squeezing for a while, so it doesn't pump.
- **Auto make-up:** about 0.6 dB of gain per dB of threshold.
- **Limiter:** 1.5 ms look-ahead, ceiling −1 dBFS before the Gain fader.

## Measured

| Test | Result |
|---|---|
| Vocal phrase with lines 17.5 dB apart in level | Spread shrinks to 13 dB (Comp −12), 6 dB (−24), 4 dB (−36), and the vocal gets about 7 dB louder |
| Peaks | Never above −1 dBFS at Gain 0, tested from 22 to 192 kHz |
| Gate at −30 on a vocal with −50 dB background noise | Noise between lines drops from −43 to −87 dB; word starts and endings untouched |
| Latency | 1.5 ms (66 samples at 44.1 kHz), reported to the MPC |
| CPU | 0.25 % of one desktop core |

## Install

1. Copy the folder `Meltdown Empire - VST - Melt Press` into a folder named **VST2 Plugins** on your MPC's drive.
2. Requires **MPC OS 3.10.1 or later**, with **Preferences → Enhancements (Beta) → Enable Enhancements** and **External Plugin Support** turned on.
3. On a vocal: put it after any cleanup (Melt Voice, Melt Clean, Melt Dry, Melt-Tune) and before reverb.

## Rebuild

```
python3 tools/build.py "plugins/Melt Press"
python3 "plugins/Melt Press/skin/make_skin.py"     # regenerates skins/ (needs cairocffi, numpy, opencv)
```

The look, name and code are original Meltdown Empire work, and it is not affiliated with any other vocal-compressor product.
