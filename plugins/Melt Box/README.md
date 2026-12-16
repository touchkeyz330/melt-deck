# Melt Box — live flip-sampler for the MPC

By **Meltdown Empire**. Original code, MIT licence.

Play music into a track, press **GRAB**, and Melt Box chops the last few bars on the beat and **flips** them live, in time with your MPC: swaps, rolls, reverses, pitch jumps, tape stops and stutters. There's no slicing or planning to do; just vibe to your songs. A **speaker** section makes it sound like a boombox, pocket radio, cassette deck, phone, car trunk or laptop.

## How to use it

1. Put Melt Box on any track that has audio coming through: an audio input track, an audio track with a song on it, or a program playing a sample. It is always recording the last ~30 seconds in the background.
2. Press play on the MPC, then press **GRAB**. It takes the last **Grab Bars** (1, 2, 4 or 8), cut on the bar line, and starts playing them back flipped.
3. Turn up **AMOUNT** for more changes. Press **RE-FLIP** for a new pattern, or let **AUTO FLIP** make a new one every few bars. **LOCK** keeps a pattern you like.
4. **FLIP** off = you hear the live input again. Press GRAB again any time to grab something new.

If the MPC is stopped, GRAB takes the last bars ending "now" (at the MPC's tempo), and the loop free-runs.

## Controls

**FLIP tab**

| Panel | Control | What it does |
|---|---|---|
| Keys | FLIP / GRAB / RE-FLIP / LOCK | Flip on/off · grab the last bars · new pattern now · freeze the pattern |
| FLIP | Amount | How many steps get changed (0 = the loop plays straight) |
| | Swap | Chance a changed step plays a different slice |
| | Rolls | Chance of a 2x or 4x retrigger |
| | Reverse | Chance of playing the slice backwards |
| FLIP FX | Pitch | Chance of an octave, fifth or fourth jump (varispeed, like a record) |
| | Filter | Chance the step goes muffled |
| | Short | Chance the step is cut in half |
| | Tape Stop | Chance the last step of a bar slows to a halt |
| FLIP RULES | Keep | Every Nth step always stays original, so the groove holds (Off, 1 in 2 … 1 in 16) |
| | Swap From | Where swapped slices come from: **Same Beat** (same position in a beat, which keeps the groove), **Same Bar**, or **Anywhere** |
| | Auto Flip | New pattern every 1, 2, 4 or 8 bars, or Off |
| | Grab Bars | 1, 2, 4 or 8 bars. If that's more than has been recorded, it grabs the most that fit. |

**PERFORM tab**

| Panel | Control | What it does |
|---|---|---|
| PERFORM | Stutter | Repeats the slice that's playing at 1/4, 1/8, 1/16 or 1/32 (Off = normal) |
| | DJ Filter | Left = low-pass (muffle), right = high-pass (thin out), centre = off |
| | Duck | Pumps the volume on every beat |
| | Slices | 8, 16 or 32 chops per loop |
| SPEAKER | Speaker | Off, Boombox, Pocket Radio, Cassette Deck, Phone, Car Trunk, Laptop |
| | Spk Drive | Pushes the little speaker amp. It changes the sound, not the volume (automatic level match). |
| | Blend | 100 % = only the flip, lower = mix the live input back in |
| | Output | Level (−24 to +12 dB) |

**The display:**
- The **Step** row shows where you are in the loop.
- The **Playing Slice** row shows which chop is actually playing, so you can watch the flips happen.
- The bottom line shows how many bars are in the box.

**Q-Links** (4 knobs, a row at a time):
- FLIP tab: Amount/Swap/Rolls/Reverse, Pitch/Filter/Short/Tape Stop, Keep/Swap From/Auto Flip/Grab Bars
- PERFORM tab: Stutter/DJ Filter/Duck/Slices, Speaker/Spk Drive/Blend/Output

**Presets:** Just Vibe, Subtle Flip, Chop Shop, Dusty Boombox, Radio Flip, Glitch Rolls, Pitch Games, Phone Loop.

## Tested

| Check | Result |
|---|---|
| Grab alignment | With Amount at 0, a 2-bar loop grabbed mid-bar plays back slice for slice, in time with the bar |
| Swap From = Same Beat | All 32 swaps kept their position in the beat |
| Swap From = Same Bar | All stayed in their bar |
| Keep | Anchor steps stay original |
| Pitch | −12, −5, +5, +7, +12 semitones |
| Rolls | Retrigger inside every step |
| Tape Stop | Slows from about 640 Hz down to about 120 Hz at the end of the bar |
| Clicks | Short fades at every cut; with heavy flipping the largest sample-to-sample jump is about the same as the source audio |
| Sample rates and settings | 22 to 192 kHz, block sizes 33 to 512, 3/4 time, stopped and playing, rapid grabs, slice changes mid-play: no errors (memory-checked with AddressSanitizer) |
| Speaker models | Level matched within about 1 dB on pink noise (Car Trunk about 2 dB quieter on purpose) |
| CPU | About 0.1 % of one desktop core |

## Limits

- **No pads/keys mode.** MPC effect plugins don't receive MIDI, so slices can't be played from the pads.
- **No resample-to-file button.** Plugins can't write files. To keep a flip, record the track's output with the MPC's own resample or record function.
- **The grabbed loop lives in memory.** It isn't saved with the project, so grab again after reloading (or resample what you like).
- **Tempo changes after a grab** varispeed the loop (the pitch follows the tempo), like a record. There is no time-stretching.
- **Memory:** about 28 MB at 48 kHz (a ~43 s recording ring plus a 31 s loop buffer), double that at 96 kHz.

## Install

1. Copy the folder `Meltdown Empire - VST - Melt Box` into a folder named **VST2 Plugins** on your MPC's drive.
2. Requires **MPC OS 3.10.1 or later**, with **Preferences → Enhancements (Beta) → Enable Enhancements** and **External Plugin Support** turned on.

## Rebuild

```
python3 tools/build.py "plugins/Melt Box"
python3 "plugins/Melt Box/skin/make_skin.py"     # regenerates skins/ (needs cairocffi, numpy, opencv)
```

The look, name and code are original Meltdown Empire work, and it is not affiliated with any other sampler or plugin.
