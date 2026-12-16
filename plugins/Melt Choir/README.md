# Melt Choir: by Meltdown Empire

Melt Choir turns one voice into a choir of 2 to 32 voices for Akai MPC standalone hardware (MPC OS
3.10.1 or later). Each voice sings a little early or late, a little sharp or flat, with its own
vibrato and its own place in the stereo field. Use it on vocals, hooks, ad-libs, pads and leads.
The design and code are original.

## The screen

| Control | What it does |
|---|---|
| **Choir Size** | 2, 4, 8, 16 or 32 voices. The picture above the knobs shows the choir. Switching sizes fades voices in and out, so it never clicks. |
| **Vibrato** | Each voice gets its own 4.6–6.4 Hz vibrato, up to ±30 cents at 100. |
| **Pitch** | Each voice drifts slowly sharp and flat, up to ±25 cents at 100. This is what makes it sound like many people rather than one. |
| **Timing** | How loosely the voices come in, from 0 (all together) to about 80 ms (a big, loose crowd). |
| **Stereo Spread** | 0 = all voices in the centre; 100 = spread wide left and right. The L/R picture shows the width. |
| **Mix** | 0 = dry voice only. 50 = your voice plus the choir at full level. 100 = choir only. |
| **Low Cut** | High-pass filter on the choir (20–800 Hz), to keep a big choir from getting muddy. |
| **Output** | −24 to +12 dB. |

**Q-Links.** Touch a control and the MPC's 4 knobs take over its row of four:
- Vibrato, Pitch, Timing, Stereo Spread
- Choir Size, Mix, Low Cut, Output

**Presets:** Gospel Choir, Natural Double, Tight Stack, Stadium Crowd, Wide Pad, Ghost Choir.

## Measured (desktop, 44.1 kHz)

- **Pitch spread, 32 voices:** 80 % of the choir's energy falls within ±2 cents of the sung note at Pitch 0, −9 to +11 cents at 50, and −24 to +20 cents at 100.
- **Timing:** voices arrive over 0 ms at 0, 37 ms at 50 and 75 ms at 100.
- **Stereo:** the left/right correlation is 1.00 at Spread 0, 0.86 at 50 and 0.50 at 100.
- **Level:** the choir level stays the same (within 1.6 dB) from 2 to 32 voices.
- **CPU:** under 1 % of a desktop core at 32 voices. The MPC is slower, so if you stack many instances, use 8 or 16 voices.

## Building

1. `python "plugins/Melt Choir/skin/make_skin.py"` redraws the screen. It needs `pip install cairocffi` and uses `tools/glasskit.py`.
2. `python tools/build.py "plugins/Melt Choir"` builds the plugin.

## License

MIT, © Meltdown Empire. Built with the inMusic MPC Plugin SDK (MIT).
