# Melt Box 2.0 — your MPC as a Bluetooth speaker that samples what it plays

By **Meltdown Empire**. Original code, MIT licence. **The Bluetooth part is EXPERIMENTAL** (see below).

Pair your phone and play music: it comes out of the MPC. The screen shows the song title, artist, the phone's volume and the song's BPM, and you can play/pause and skip from the MPC. Hear something you like? Press **GRAB**: the last bars you heard are chopped on the beat and land on your pads.

## How to use it

1. Load **Melt Box** as a **plugin instrument** on a track.
2. **SPEAKER** tab: press **PAIR**. On your phone, open Settings → Bluetooth and pick the name shown at the top of the plugin screen. Pairing stays open for 3 minutes. After the first time, the phone reconnects by itself.
3. Play music on your phone. The screen shows **Playing from …**, the title and artist, and the BPM after a few seconds.
4. **GRAB** takes the last **Grab Bars** (1, 2, 4, 8 or 16), cut downbeat to downbeat, and chops them per **Chop** (Beats, 1/8 or 1/16, up to 128 slices).
5. Play the pads: slice 1 is pad **A01 = C1** (MIDI 36), then upwards. For slices beyond bank A, set the MPC's **Pad Perform** to **Chromatic** starting at **C1**.

## Controls

**Keys on both tabs**

| Control | What it does |
|---|---|
| PAIR | Opens pairing for 3 minutes |
| ⏮ ▶❚❚ ⏭ | Previous / play-pause / next on your phone |
| GRAB | Grabs the last bars onto the pads |

**SPEAKER tab**

| Control | What it does |
|---|---|
| Listen | Hear the phone through the MPC (off = it still records for GRAB) |
| Mono | Sum to mono |
| Bass / Treble | ±12 dB shelves |
| Output | Level |

**SAMPLER tab**

| Panel | Control | What it does |
|---|---|---|
| GRAB | Grab Bars | 1–16 bars |
| | Chop | Beats, 1/8 or 1/16 |
| | Start Beat | If pad A01 isn't "the one", rotate the pads by 1–3 beats (instant, no re-grab) |
| | BPM Fix | If the BPM reads double or half, set ×2 or /2, then GRAB again |
| PADS | Pad Mode | One Shot (plays the whole slice) or Gate (stops when you let go) |
| | Pitch | ±24 semitones |
| | Attack / Release | Envelope |
| KEYS | Keys | Plays the **Key Slice** across the keyboard (C3 = original pitch) |
| | Sampler | Level of the pads |

**The screen:** the status line (what Bluetooth is doing, or why it isn't working), title, artist, BPM, phone volume and the number of slices on the pads.

**Q-Links:**
- SPEAKER tab: Bass, Treble, Output
- SAMPLER tab: Grab Bars, Chop, Start Beat, BPM Fix / Pad Mode, Pitch, Attack, Release / Key Slice, Sampler

## How the Bluetooth works, and why it's experimental

The MPC plugin SDK has no Bluetooth feature. Melt Box talks directly to the MPC's own Linux Bluetooth service (BlueZ) over the system D-Bus, the way any Linux Bluetooth speaker app does:

- **It registers as a Bluetooth audio sink** (A2DP, SBC codec), so phones see the MPC as a speaker.
- **While PAIR is on (3 minutes)** it makes the MPC discoverable and auto-accepts the pairing ("just works", no PIN). Afterwards it puts discoverability back the way it was and removes itself as the pairing agent. It trusts the phone so it can reconnect.
- **When the phone plays**, it receives the audio, decodes it, and resamples it to the MPC's rate with drift correction.
- **It reads the title, artist and status** and sends play, pause, next and previous.

It writes no files and changes no settings permanently. Pairings are stored by the MPC's Bluetooth service itself, as with any Bluetooth pairing. Everything Melt Box registers is removed when you unload it. It never turns Bluetooth on by itself: if it's off, the screen tells you.

**What's been tested here (no MPC, no phone):**

| Test | Result |
|---|---|
| SBC decoder (own code) | Matches a reference decoder within 2–4 LSB (16-bit) in all 64 combinations of rate, blocks, subbands, channel mode and allocation |
| D-Bus client (own code) | Tested against a real D-Bus daemon, including passing file descriptors |
| Full flow | Run in real time against a stand-in BlueZ that behaves like the real one: pairing, auto-accept, configuration, stream, title/artist, next/pause, volume, cleanup. The received audio matched a reference decode within 3.8 LSB with no dropouts. 44.1 kHz phone audio played at 48 kHz was clean (30–50 dB SNR per window, drift under 1 ms over 6 s). |
| Error cases | No Bluetooth service, Bluetooth off (PAIR refuses), phone reconnecting on its own |
| Memory and threads | AddressSanitizer and ThreadSanitizer clean (three threads: audio, Bluetooth, analysis) |
| BPM / GRAB | Tempo exact to 0.1 % on synthetic grooves from 80 to 160 BPM (68–72 BPM can read double: use BPM Fix). Beats within 5–10 ms. "The one" is right about 80 % of the time (use Start Beat). GRAB starts on the downbeat. |

**Not tested, and it might not work on your MPC:**
- **Your MPC's Bluetooth service has to allow audio** (BlueZ with its Media interface) and let plugins use the system bus. If it doesn't, the status line tells you, for example *"Bluetooth audio not allowed: …"* or *"No Bluetooth service found (…)"*. Please send me that exact line.
- **The MPC may use the Bluetooth pairing agent for its own Bluetooth MIDI pairing.** Melt Box only takes it over during the 3-minute PAIR window.
- **Phone compatibility.** Phones that only send AAC still fall back to SBC, which every A2DP device must support.

## Limits (stage 1)

- **No time-stretch yet.** Slices play at the speed they were recorded.
- **Not yet built:** DIG (auto-capture every song), per-slice editing (start/end/filter/stutter/tape stop/reverse/drive), FLIP/BACK, FREEZE and RESAMPLE. These are stage 2.
- **The grabbed loop isn't saved with the project.** Grab again, or resample the pads.
- **Memory:** about 64 s of history plus 2 × 48 s of sample buffer (16-bit), about 30 MB at 48 kHz.
- **CPU:** about 0.1 % of one desktop core for audio; the Bluetooth thread is light.

## Install

1. Copy the folder `Meltdown Empire - VST - Melt Box` into a folder named **VST2 Plugins** on your MPC's drive. It replaces the earlier Melt Box effect.
2. Requires **MPC OS 3.10.1 or later**, with **Preferences → Enhancements (Beta) → Enable Enhancements** and **External Plugin Support** turned on, and Bluetooth turned on in the MPC's settings.

## Rebuild

```
python3 tools/build.py "plugins/Melt Box"
python3 "plugins/Melt Box/skin/make_skin.py"     # regenerates skins/ (needs cairocffi, numpy, opencv)
```

The look, name and code are original Meltdown Empire work, and it is not affiliated with any other plugin. The SBC decoder, D-Bus client and beat finder were written for this project.
