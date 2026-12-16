# Melt Voice — low-latency voice isolator for the MPC

By **Meltdown Empire**. Original code, MIT licence.

One big **ISOLATE** knob keeps the voice and pushes everything else back. It handles steady noise (hiss, hum, fans, air-con) **and** noise that keeps changing (traffic, crowd, clatter). The delay is only about **12 ms**, so you can record through it.

## Controls

| Control | What it does |
|---|---|
| **ISOLATE** (big ring) | How hard the background is pushed back. 30 % = polish, 60 % = solid clean-up (default), 90 % = maximum. Higher settings also gate harder between words. |
| **Voice Type** | **Broad** (default): any voice, full range. **Speech**: tight gate between words, trims rumble below 70 Hz and fizz above 12 kHz. **Singing**: gentle gate with a long release, so held notes, breaths and tails aren't chopped. |
| **Analysis** | **Single** (default): both sides get the same treatment, so the stereo image never moves. **Dual**: each side is treated on its own. |
| **Width** | Stereo width of the result: 0 = mono, 100 % = as recorded. |
| **Output** | Level trim (±12 dB). |

**Display:**
- The **voice aura** in the ring ripples and glows when it hears a voice, and sits calm when nobody is singing or talking.
- **Voice Detect** LEDs show the same thing.
- **Noise Removed** shows how many dB are coming out.

**Q-Links:**
- Main: Isolate, Output
- Left panel: Voice Type, Analysis, Width

**Presets:** Clean Vocal Take, Noisy Room Vocal, Phone / Street Voice, Podcast Speech, Live Singer, Gentle Polish, Mono Vocal Focus.

## How it works (honest version)

This is classic signal processing, not a neural network. It needs no model files and runs live on the MPC.

1. **Noise tracker that follows changing noise.** In each of 257 frequency bands it estimates how likely it is that voice is present. Where voice is unlikely, the noise estimate updates fast (tens of ms); where voice is likely, it holds.
2. **Gain per band.** A decision-directed Wiener filter, the standard method that avoids "watery" artefacts, pushed harder as ISOLATE goes up.
3. **Voice detector.** Voices are pitched, meaning they repeat at a steady period; noise isn't. A pitch-periodicity detector (whitened, 75–600 Hz) tells voice from clatter, traffic and crowd. When nobody is singing or talking, an extra gate pulls the background down between phrases. A sudden lift in the speech band cracks the gate open, so word-start consonants (s, t, k) aren't clipped.

**Measured** on a synthetic sung phrase with three kinds of background (noise reduction):

| Isolate | Steady hiss: between words / during words | Changing clatter: between / during | Traffic + passing car: between / during |
|---|---|---|---|
| 30 | −15 / −8 dB | −10 / −3 dB | −10 / −6 dB |
| 60 | −27 / −8 dB | −15 / −3 dB | −14 / −6 dB |
| 90 | −37 / −7 dB | −24 / −4 dB | −18 / −6 dB |

A clean vocal with no noise loses only about 0.2–0.4 dB. Word-start consonants come through at about −2 to −4 dB in Broad and Singing (Speech trims them more).

**Limits, so you know what to expect:**
- **Between words it's strong; during words it's moderate.** Noise that sits in the same frequencies as the voice, while the voice is singing, can't be pulled out cleanly without a trained AI model. Expect 3–8 dB there.
- **It isolates voices from noise, not from music.** A guitar or synth is pitched too, so it counts as "voice". Use it on vocal recordings, not on full mixes.
- **Whispering and very breathy singing** aren't pitched, so they're treated more like consonants: the gate opens partly. Use Singing mode or lower Isolate.
- **Latency is 512 samples** (11.6 ms at 44.1 kHz, 10.7 ms at 48 kHz), reported to the MPC.
- **CPU** is about 1.5 % of one desktop core (the pitch detector is the main cost). Expect noticeably more on the MPC, roughly like Melt-Tune.

## Install

1. Copy the folder `Meltdown Empire - VST - Melt Voice` into a folder named **VST2 Plugins** on your MPC's drive.
2. Requires **MPC OS 3.10.1 or later**, with **Preferences → Enhancements (Beta) → Enable Enhancements** and **External Plugin Support** turned on.
3. Load it as the first insert on a vocal or mic track.

## Rebuild

```
python3 tools/build.py "plugins/Melt Voice"
python3 "plugins/Melt Voice/skin/make_skin.py"     # regenerates skins/ (needs cairocffi, numpy, opencv)
```

The look, name and code are original Meltdown Empire work, and it is not affiliated with any other voice-isolation product.
