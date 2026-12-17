# Melt Vocal — Meltdown Empire

A one-stop vocal chain for the MPC: **pick a vibe and every knob moves to that sound**, then fine-tune with five big knobs or tap a quick button. Built for recording and mixing rap and melodic vocals straight on the MPC.

Original code, MIT licence. Vibe names describe a *style*; they are not artist presets and use no one's name, sound files or artwork.

## The VOCAL page

| Control | What it does |
|---|---|
| **VIBE** buttons | Load a whole chain in one tap (see the table below). Every knob moves so you can see what it did. |
| **Message screen** | Answers when you press something: "ON IT.", "MORE TUNE", "MAXED OUT"... Shows the vibe name otherwise. |
| **TUNER / COMP GR** | The note the tuner hears (and how far off it is in cents), and how much the compressor is pulling down. |
| **TUNE · CLEANUP · TONE · DYNAMICS · SPACE · FX** | Switch each section of the chain on or off. |
| **TUNE** | 0 = natural, 100 = hard robotic snap. Set **KEY** and **SCALE** to your beat. |
| **CLARITY** | Cuts mud around 350 Hz, adds presence and air, and pushes the de-esser harder. |
| **COMPRESSION** | One knob: threshold, ratio and make-up gain move together. |
| **REVERB / DELAY** | How much room and echo. Delay is synced to the MPC tempo. |
| **MORE TUNE · MORE SPACE · BRIGHTER · DRIER** | Quick nudges (+15 tune, +12 reverb and +10 delay, +12 clarity, −15 reverb and delay). |
| **OUTPUT / MIX** | Level out, and dry/wet for the whole chain. |

## The DETAIL page

Transpose, Low Cut, Gate, De-Ess · Warmth, Grit, Doubler, Width, Lo-Fi (Phone / Radio / Megaphone) · Room Size, Pre-Delay, Delay Time (1/16 to 1/2, with dotted), Ping-Pong.

## Vibes

| Vibe | Style |
|---|---|
| Astro Rage | dark, hard-tuned rage vocal, wide ping-pong delay, big room (the Travis Scott lane) |
| Silky Melodic | smooth tuned melodic vocal, doubled, soft space (the Don Toliver lane) |
| Triplet Flow | tight, punchy, upfront rap with medium tune and little space (the Migos lane) |
| Bell Rage | max snap tune, bright and gritty, heavy compression (the Yeat lane) |
| Clean Pop | polished, gentle tune, short delay |
| Rap Lead | dry, loud, natural pitch |
| R&B Smooth | warm, doubled, lush reverb |
| Spacey Ad-Libs | far away, washed in delay and reverb, for the ad-lib track |

Artist names appear only in this README to tell you which lane a vibe aims at. They are not in the plugin.

## Signal flow

Input → **TUNE** (YIN pitch detection + PSOLA retune to key/scale, transpose) → **CLEANUP** (low cut, gate, de-esser) → **TONE** (warmth shelf, mud cut, presence, air, grit saturation, lo-fi band) → **DYNAMICS** (RMS compressor with soft knee) → **FX** (doubler, tempo-synced ping-pong delay) → **SPACE** (8-line FDN reverb with pre-delay, width) → Mix → Output → safety limiter (−0.5 dBFS, no latency, so the MPC never clips).

## What it doesn't do

- No voice commands: speech recognition isn't practical on the MPC. The vibe buttons and quick buttons do the same job.
- The tuner is monophonic: it's made for one voice, not harmonies or chords.
- Latency: the tuner delays the tuned voice by roughly 6–25 ms (about two sung periods), and the MPC isn't told about it. For tight timing, record dry and add Melt Vocal afterwards, or switch TUNE off while you track.

## CPU

About 1.4 % of a desktop core per instance. Expect a few percent on the MPC.

## Building

`python tools/build.py "plugins/Melt Vocal"`; the skin is regenerated with `python "plugins/Melt Vocal/skin/make_skin.py"` (needs cairocffi, numpy, opencv).
