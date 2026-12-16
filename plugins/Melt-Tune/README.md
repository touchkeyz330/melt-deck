# Melt-Tune: by Meltdown Empire

Melt-Tune is real-time vocal pitch correction for Akai MPC standalone hardware (MPC OS 3.10.1 or
later). It covers everything from subtle polish to the hard, robotic effect. Version 1.1 adds
Humanize, Flex Tune, a Modern/Classic style, Detune, Edit Notes and a new glass-panel screen with a
big note display.

The design and code are original. "Auto-Tune" is a trademark of its owner and is mentioned only for
comparison.

## The screen

| Area | What it does |
|---|---|
| **Key / Scale** | The notes the voice is pulled to. Double-tap a box (or press Enter) for the list. Scales: Chromatic, Major, Minor, Harm Minor, Pent Major, Pent Minor, Blues, Dorian. |
| **Voice** | LOW (deep male, 60–500 Hz), MID (most voices), HIGH (high female or child, 150–1500 Hz). Pick the one that fits the singer for the steadiest tracking. |
| **Style** | **MODERN** glides smoothly into each note. **CLASSIC** moves in a straight line at a fixed speed with no look-ahead, for the older, steppier sound. |
| **Big note + meter** | The note the voice is being tuned to. The bar shows how far off the singer is, from −100 to +100 cents; the amber marks are ±20 cents. "Singing" shows the exact pitch, such as `F#3 +12c`. |
| **Edit Notes** | Tap a note to switch it off, and Melt-Tune never tunes to it. This works on top of Key and Scale. With every note off, there is no correction. |
| **Retune Speed** (0–400 ms) | How fast a note is pulled in. **0 = hard tune**. 20–40 ms is modern pop polish. 80 ms and up sounds natural. |
| **Humanize** | The longer a note is held, the more gently it is pulled (up to +300 ms), so held notes keep their vibrato while short notes still snap. |
| **Flex Tune** | Only notes that are already close to the target are corrected. Bends, scoops and deliberate off-notes are left as sung. Higher = more natural. |
| **Amount** | How much correction is applied. |
| **Transpose / Mix / Output / Detune** | Shifts by ±12 semitones; dry/wet mix; output level; and the reference pitch for A (415–466 Hz, 440 by default; use 432 for songs tuned to 432). |

**Q-Links.** Touch a control and the MPC's 4 knobs take over its row of four:
- Retune Speed, Humanize, Flex Tune, Amount
- Key, Scale, Voice, Style
- Transpose, Mix, Output, Detune

In Program Q-Link mode the first four knobs are Retune Speed, Humanize, Flex Tune and Amount.

**Presets:** Pop Polish, Natural, Hard Tune, Hard Tune Minor, Octave Down, Octave Up, Humanized Pop, Flex Natural, Classic Robot.

Put Melt-Tune first on the vocal track, before reverb and delay, and set the song's Key and Scale.

## Measured (synthetic vowels, desktop, 44.1 kHz)

| Test | Result |
|---|---|
| Accuracy | Lands within about 1 cent of the target note from E2 to C5 |
| Humanize 0 → 80, Retune 20 ms, held note with ±30-cent vibrato | Output vibrato goes from 76 cents peak-to-peak (corrected into the hard-tune warble) to 56 (the singer's own 54) |
| Flex Tune, note sung 30 cents sharp | Flex 0 and 50: tuned to the note (56.99). Flex 100: left as sung (57.30) |
| Edit Notes, A switched off, singing A3 +10 cents | Goes to A#3 instead of A3 |
| Detune 432, singing 432 Hz | Stays at 432.0 Hz (with 440 it is pulled to 440.0 Hz) |
| Classic, Retune 80 ms | Reaches the new note in about 30 ms in a straight line. Modern glides in over about 200 ms |

- **Latency:** about two sung periods + 1 ms (≈ 6–25 ms). It isn't reported to the MPC, so for tight timing record dry and tune afterwards.
- **CPU:** about 1.5 % of a desktop core in host_sim.

## Building

1. `python plugins/Melt-Tune/skin/make_skin.py` redraws the screen artwork into `skins/`. It needs `pip install cairocffi`.
2. `python tools/build.py "plugins/Melt-Tune"` builds the plugin and copies `skins/` into `Plugin Skins/`.

## License

MIT, © Meltdown Empire. Built with the inMusic MPC Plugin SDK (MIT).
