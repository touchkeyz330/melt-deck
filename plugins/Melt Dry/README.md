# Melt Dry — one-knob de-reverb for the MPC

By **Meltdown Empire**. Original code, MIT licence.

Turn **DRY** up and the room comes off a recording: bathroom echo, bedroom reflections, the "far away" tail on a phone or sampled vocal. The voice itself stays in front.

## Controls

| Control | What it does |
|---|---|
| **DRY** (big lens) | How much room to remove. 0 % = untouched, 50 % = a solid clean-up, 100 % = as dry as it gets. |
| **Mode** | **Singing** (default) protects the first 50 ms of each sound, so voices stay natural. **Speech** protects 35 ms and works harder, for podcasts and spoken samples. **Instrument** protects 70 ms and is gentler, for guitars, keys and drums. |
| **Room Size** | How long the room rings (0.2–4 s). Match it to what you hear: small room about 0.5 s, bedroom about 0.8 s, hall about 2 s. If tails are left behind, raise it; if notes get chopped, lower it. |
| **Analysis** | **Linked** (default): both sides get the same treatment, so the stereo image never moves. **Dual Mono**: each side is treated on its own, for two different mics. |
| **Smooth** | Higher is smoother with fewer "watery" artefacts; lower is sharper and removes slightly more. |
| **Mix** | Blends the original back in (phase-aligned). |
| **Output** | Level trim (±12 dB). De-reverb takes energy out, so you may want +2 to +4 dB. |

**The mist in the lens** shows how much room is still left in the output. A roomy vocal fills it with fog. As you turn DRY up the fog clears down to the bright core, which is the voice. **Room Removed** (amber meter) shows how many dB came out.

**Q-Links** (touch a control and the 4 knobs take over its row):
- Main: Dry, Room Size, Smooth, Mix
- Left panel: Mode, Analysis, Output

**Presets:** Vocal Booth Fix, Bedroom Vocal, Big Room Vocal, Podcast / Speech, Instrument Dry-Up, Sample De-Room, Subtle Tighten.

## How it works (honest version)

This is classic signal processing, not a neural network. It needs no model files and runs live on the MPC.

1. The sound is split into 513 frequency bands (75 %-overlap FFT, 1024 points).
2. In each band the plugin looks for reverb's fingerprint: energy that keeps **fading at the room's own rate** (set by Room Size) after the sound that caused it has stopped. Bands that fade like that are pulled down hard; DRY sets how far, down to about −24 dB. A "flagged" band stays down until something new starts in it.
3. Steady and rising sound (held notes, new words) gets only a light touch: a small model of the reverb that builds up under a held note.
4. The gain is smoothed across neighbouring bands and over time: it opens instantly on new sound and closes gently.

**Measured** on a synthetic sung phrase in rooms of 0.5–2.5 s, with the room 6 dB quieter than the voice, as loud as it, and 6 dB louder:

| Setting | Tail between notes | Voice level |
|---|---|---|
| Dry 50 | 9–11 dB quieter | −3.3 to −4.4 dB |
| Dry 100 | 11–15 dB quieter | −4.2 to −5.5 dB |
| Already-dry vocal, Dry 50 | — | −1.8 dB, no audible damage |

**Limits, so you know what to expect:**
- **It cleans tails, not the reverb hidden under a held note.** Nothing removes 100 % of a room. Very washy recordings get better, not studio-dry.
- **Early reflections are kept.** The first 35–70 ms after each sound is on purpose: that is what keeps the voice natural.
- **Push it too hard and it gets "watery".** At very high DRY on noisy or very roomy material you can hear artefacts; raise Smooth or back off.
- **Latency is 1024 samples** (about 23 ms at 44.1 kHz), reported to the MPC so it stays in time. Use it on recorded tracks, not for live monitoring.
- **CPU** is about 0.6 % of one desktop core, so it should be light on the MPC.

## Install

1. Copy the folder `Meltdown Empire - VST - Melt Dry` into a folder named **VST2 Plugins** on your MPC's drive.
2. Requires **MPC OS 3.10.1 or later**, with **Preferences → Enhancements (Beta) → Enable Enhancements** and **External Plugin Support** turned on.
3. Load Melt Dry as an insert on the vocal track, **before** compression and before any reverb you add yourself.

## Rebuild

```
python3 tools/build.py "plugins/Melt Dry"
python3 "plugins/Melt Dry/skin/make_skin.py"     # regenerates skins/ (needs cairocffi, numpy, opencv)
```

The look, name and code are original Meltdown Empire work, and it is not affiliated with any other de-reverb product. The FFT is a plain radix-2 routine written for this project (MIT).
