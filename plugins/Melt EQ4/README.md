# Melt EQ4

A six-band tone-shaping EQ for the Akai MPC (insert effect), by Meltdown Empire. Its character is broad and musical, with a very high "air" shelf for sheen on vocals, mixes and drums. The code and artwork are original and released under the MIT licence.

## Controls

| Control | What it does |
|---|---|
| **SUB** (10 Hz) | Wide bell for sub weight. Left = -4.5 dB, centre = 0, right = +15 dB |
| **LOW** (40 Hz) | Wide bell for low end / 808 body |
| **LOW MID** (160 Hz) | Wide bell for warmth or mud removal |
| **MID** (650 Hz) | Wide bell for presence or boxiness |
| **HIGH** (2.5 kHz) | Gentle high shelf. Left = -8 dB, right = +15 dB |
| **AIR** frequency | OFF, 2.5k, 5k, 10k, 15k, 20k, 40k. Picks where the air shelf starts |
| **AIR GAIN** | 0 to 10, which gives 0 to +15 dB of smooth top-end lift |
| **IN / OUT** | Compare with the dry sound. It crossfades, so it doesn't click |
| **LEVEL TRIM** | ±12 dB output level |
| IN / OUT meters, PEAK, SIGNAL | PEAK lights near 0 dBFS; SIGNAL lights when audio is present |

Changing any knob or AIR setting while audio plays glides smoothly, with no zipper noise or clicks. The 20k and 40k AIR settings still act on what you can hear: they tilt the very top in, even at 44.1/48 kHz.

## Presets

Flat, Vocal Air, Vocal Body, Master Sheen, 808 Weight, Kick Thump, Drum Bus Open, Dark to Bright.

## Q-Links

- Row 1: SUB, LOW, LOW MID, MID
- Row 2: HIGH, AIR GAIN, AIR freq, LEVEL TRIM
- Row 3: IN/OUT

## Turning it on (MPC OS 3.11)

Preferences → Enhancements (Beta) → turn on **Enable Enhancements** and **External Plugin Support**. Then copy the plugin folder as described in HOW TO INSTALL.txt.

## About the name

"EQ4" is a generic model-style number, used here alongside the Meltdown Empire / Melt name. The plugin uses no other company's name, logo, colours or panel design, and the top band is labelled simply **AIR**. It is inspired by the *kind* of EQ producers love for air and sheen. It copies no product.

## Build

```
python tools/build.py "plugins/Melt EQ4"
python "plugins/Melt EQ4/skin/make_skin.py"   # regenerates the screen artwork
```
