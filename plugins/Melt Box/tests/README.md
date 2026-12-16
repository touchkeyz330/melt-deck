# Melt Box test kit (no MPC or phone needed)

- `bus.conf` + `dbus-daemon --config-file=bus.conf --fork`: a private "system bus" at /tmp/bt/system_bus_socket
- `mock_bluez.py` (needs `pip install dbus-next`): stands in for BlueZ - adapter, agent manager, media endpoint
  registration, a phone that pairs/connects, a transport handing out a socket with real-time RTP/SBC, a media player.
  Make the song with ffmpeg: `ffmpeg -f f32le -ar 44100 -ac 2 -i song.raw -c:a sbc -b:a 328k -f sbc song.sbc`
- `sbctest.cpp`: decode an .sbc file with our decoder (compare with `ffmpeg -f sbc -i x.sbc -f f32le ref.raw`)
- `sbcframe.py`: writes SBC frames in any mode (used for the decoder sweep and to measure the filter tables)
- `rxt.cpp`: the Bluetooth receiver alone; `full.cpp`: the whole plugin in real time (pair, play, grab, pads)
- `bpmt2.cpp`: the beat finder over sliding windows of a raw float file
Run with `DBUS_SYSTEM_BUS_ADDRESS=unix:path=/tmp/bt/system_bus_socket`. Paths inside assume /tmp/bt.
