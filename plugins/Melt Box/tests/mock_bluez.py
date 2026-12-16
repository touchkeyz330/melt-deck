#!/usr/bin/env python3
"""Mock BlueZ for testing Melt Box's Bluetooth receiver without hardware.

Behaves like bluetoothd on the system bus: ObjectManager tree, Adapter1 (+Properties.Set),
AgentManager1, Media1.RegisterEndpoint, a 'phone' Device1 that connects after pairing, a MediaTransport1
handing out a SOCK_SEQPACKET fd carrying RTP/SBC packets in real time, and a MediaPlayer1 with track info.
Writes a log of everything the client did to /tmp/bt/mock.log.
"""
import asyncio, os, socket, struct, sys, time, json
from dbus_next.aio import MessageBus
from dbus_next.service import ServiceInterface, method, dbus_property, PropertyAccess
from dbus_next import Variant, Message, MessageType, BusType

ADDR = os.environ.get("BUS", "unix:path=/tmp/bt/system_bus_socket")
SBC_FILE = os.environ.get("SBC", "/tmp/bt/song.sbc")
AUTO_CONNECT = os.environ.get("AUTOCONNECT", "pair")   # 'pair' = connect after Discoverable is set, 'now' = right away
LOG = open("/tmp/bt/mock.log", "w", buffering=1)
def log(*a): LOG.write(" ".join(str(x) for x in a) + "\n")

ADAPTER = "/org/bluez/hci0"
DEV = ADAPTER + "/dev_AA_BB_CC_DD_EE_FF"
TP = DEV + "/sep1/fd0"
PLAYER = DEV + "/player0"
TRACKS = [("Summer Breeze", "The Testers"), ("Night Drive", "Mock Phone Band"), ("Third Song", "Someone Else")]

state = {"discoverable": False, "pairable": False, "powered": True, "connected": False, "endpoint": None, "owner": None,
         "tp_state": None, "volume": 90, "track": 0, "status": "paused", "agent": None, "trusted": False, "sock": None}

def frames_iter():
    data = open(SBC_FILE, "rb").read()
    i = 0
    while True:
        if i + 3 > len(data): i = 0
        if data[i] != 0x9C: i += 1; continue
        b1, bp = data[i + 1], data[i + 2]
        blocks = 4 * (((b1 >> 4) & 3) + 1); mode = (b1 >> 2) & 3; M = 8 if (b1 & 1) else 4
        nch = 1 if mode == 0 else 2
        bits = 32 + 4 * M * nch + (M if mode == 3 else 0) + (blocks * nch * bp if mode < 2 else blocks * bp)
        n = (bits + 7) // 8
        yield data[i:i + n], blocks * M, [16000, 32000, 44100, 48000][b1 >> 6]
        i += n

class Adapter(ServiceInterface):
    def __init__(self): super().__init__("org.bluez.Adapter1")
    @dbus_property(access=PropertyAccess.READ)
    def Address(self) -> "s": return "00:11:22:33:44:55"
    @dbus_property(access=PropertyAccess.READ)
    def Alias(self) -> "s": return "MPC Live III"
    @dbus_property(access=PropertyAccess.READ)
    def Name(self) -> "s": return "MPC Live III"
    @dbus_property()
    def Powered(self) -> "b": return state["powered"]
    @Powered.setter
    def Powered(self, v: "b"): state["powered"] = v; log("SET Powered", v)
    @dbus_property()
    def Discoverable(self) -> "b": return state["discoverable"]
    @Discoverable.setter
    def Discoverable(self, v: "b"):
        state["discoverable"] = v; log("SET Discoverable", v)
        if v and AUTO_CONNECT == "pair": asyncio.get_event_loop().create_task(phone_pairs())
    @dbus_property()
    def Pairable(self) -> "b": return state["pairable"]
    @Pairable.setter
    def Pairable(self, v: "b"): state["pairable"] = v; log("SET Pairable", v)
    @dbus_property()
    def DiscoverableTimeout(self) -> "u": return 180
    @DiscoverableTimeout.setter
    def DiscoverableTimeout(self, v: "u"): log("SET DiscoverableTimeout", v)

class Media(ServiceInterface):
    def __init__(self): super().__init__("org.bluez.Media1")
    @method()
    def RegisterEndpoint(self, endpoint: "o", props: "a{sv}"):
        caps = bytes(props["Capabilities"].value)
        log("RegisterEndpoint", endpoint, props["UUID"].value, "codec", props["Codec"].value, "caps", caps.hex())
        state["endpoint"] = endpoint
        if AUTO_CONNECT == "now": asyncio.get_event_loop().create_task(phone_connects())
    @method()
    def UnregisterEndpoint(self, endpoint: "o"): log("UnregisterEndpoint", endpoint); state["endpoint"] = None

class AgentManager(ServiceInterface):
    def __init__(self): super().__init__("org.bluez.AgentManager1")
    @method()
    def RegisterAgent(self, agent: "o", cap: "s"): log("RegisterAgent", agent, cap); state["agent"] = agent
    @method()
    def RequestDefaultAgent(self, agent: "o"): log("RequestDefaultAgent", agent)
    @method()
    def UnregisterAgent(self, agent: "o"): log("UnregisterAgent", agent); state["agent"] = None

class Device(ServiceInterface):
    def __init__(self): super().__init__("org.bluez.Device1")
    @dbus_property(access=PropertyAccess.READ)
    def Alias(self) -> "s": return "Tony's iPhone"
    @dbus_property(access=PropertyAccess.READ)
    def Connected(self) -> "b": return state["connected"]
    @dbus_property()
    def Trusted(self) -> "b": return state["trusted"]
    @Trusted.setter
    def Trusted(self, v: "b"): state["trusted"] = v; log("SET Trusted", v)

class Transport(ServiceInterface):
    def __init__(self): super().__init__("org.bluez.MediaTransport1")
    @dbus_property(access=PropertyAccess.READ)
    def State(self) -> "s": return state["tp_state"] or "idle"
    @dbus_property(access=PropertyAccess.READ)
    def Device(self) -> "o": return DEV
    @dbus_property()
    def Volume(self) -> "q": return state["volume"]
    @Volume.setter
    def Volume(self, v: "q"): state["volume"] = v; log("SET Volume", v)
    def _acq(self, name):
        log(name)
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        state["sock"] = a; state["tp_state"] = "active"
        asyncio.get_event_loop().create_task(stream(a))
        return [b.detach(), 895, 895]
    @method()
    def TryAcquire(self) -> "hqq": return self._acq("TryAcquire")
    @method()
    def Acquire(self) -> "hqq": return self._acq("Acquire")

class Player(ServiceInterface):
    def __init__(self): super().__init__("org.bluez.MediaPlayer1")
    @dbus_property(access=PropertyAccess.READ)
    def Status(self) -> "s": return state["status"]
    @dbus_property(access=PropertyAccess.READ)
    def Track(self) -> "a{sv}":
        t, a = TRACKS[state["track"] % len(TRACKS)]
        return {"Title": Variant("s", t), "Artist": Variant("s", a), "Duration": Variant("u", 200000)}
    @method()
    def Play(self): log("Play"); state["status"] = "playing"
    @method()
    def Pause(self): log("Pause"); state["status"] = "paused"
    @method()
    def Next(self): log("Next"); state["track"] += 1
    @method()
    def Previous(self): log("Previous"); state["track"] -= 1

ifaces = {}
def managed():
    t, a = TRACKS[state["track"] % len(TRACKS)]
    out = {"/org/bluez": {"org.bluez.AgentManager1": {}}}
    out[ADAPTER] = {"org.bluez.Adapter1": {"Address": Variant("s", "00:11:22:33:44:55"), "Alias": Variant("s", "MPC Live III"),
                                           "Powered": Variant("b", state["powered"]), "Discoverable": Variant("b", state["discoverable"]),
                                           "Pairable": Variant("b", state["pairable"])},
                    "org.bluez.Media1": {}}
    if state["connected"]:
        out[DEV] = {"org.bluez.Device1": {"Alias": Variant("s", "Tony's iPhone"), "Connected": Variant("b", True), "Trusted": Variant("b", state["trusted"])}}
        out[PLAYER] = {"org.bluez.MediaPlayer1": {"Status": Variant("s", state["status"]),
                       "Track": Variant("a{sv}", {"Title": Variant("s", t), "Artist": Variant("s", a), "Duration": Variant("u", 200000)})}}
        if state["tp_state"]:
            out[TP] = {"org.bluez.MediaTransport1": {"State": Variant("s", state["tp_state"]), "Device": Variant("o", DEV),
                                                    "Volume": Variant("q", state["volume"]), "Codec": Variant("y", 0)}}
    return out

class ObjMgr(ServiceInterface):
    def __init__(self): super().__init__("org.freedesktop.DBus.ObjectManager")
    @method()
    def GetManagedObjects(self) -> "a{oa{sa{sv}}}": return managed()

async def call_client(path, iface, member, sig, body):
    reply = await bus.call(Message(destination=state["owner"], path=path, interface=iface, member=member, signature=sig, body=body))
    log("CALLED", member, "->", reply.message_type.name, reply.body if reply.message_type != MessageType.ERROR else reply.error_name)
    return reply

async def phone_pairs():
    await asyncio.sleep(1.0)
    if state["agent"]:
        await call_client(state["agent"], "org.bluez.Agent1", "RequestConfirmation", "ou", [DEV, 123456])
        await call_client(state["agent"], "org.bluez.Agent1", "AuthorizeService", "os", [DEV, "0000110d-0000-1000-8000-00805f9b34fb"])
    await phone_connects()

async def phone_connects():
    await asyncio.sleep(0.5)
    if not state["endpoint"]: log("no endpoint registered!"); return
    state["connected"] = True
    cfg = bytes([0x21, 0x15, 2, 53])     # 44.1k joint, 16 blocks, 8 subbands, loudness, bitpool 2..53
    await call_client(state["endpoint"], "org.bluez.MediaEndpoint1", "SelectConfiguration", "ay", [bytes([0xFF, 0xFF, 2, 53])])
    await call_client(state["endpoint"], "org.bluez.MediaEndpoint1", "SetConfiguration", "oa{sv}",
                      [TP, {"UUID": Variant("s", "0000110a-0000-1000-8000-00805f9b34fb"), "Codec": Variant("y", 0), "Configuration": Variant("ay", cfg)}])
    state["tp_state"] = "idle"
    await asyncio.sleep(1.0)
    state["status"] = "playing"; state["tp_state"] = "pending"; log("phone starts playing (transport pending)")

async def stream(sock):
    seq, ts, sent, t0 = 0, 0, 0, time.monotonic()
    it = frames_iter()
    sock.setblocking(False)
    try:
        while True:
            fr, payload, samples, rate = [], b"", 0, 44100
            for _ in range(5):
                f, n, rate = next(it); payload += f; samples += n
            pkt = struct.pack(">BBHII", 0x80, 0x60, seq & 0xFFFF, ts & 0xFFFFFFFF, 0x1234) + bytes([5]) + payload
            seq += 1; ts += samples
            try: sock.send(pkt)
            except (BlockingIOError, BrokenPipeError, ConnectionResetError, OSError) as e:
                if isinstance(e, BlockingIOError): pass
                else: log("stream ended:", type(e).__name__); return
            sent += samples
            ahead = sent / rate - (time.monotonic() - t0)
            if ahead > 0: await asyncio.sleep(ahead)
    except asyncio.CancelledError: return

async def main():
    global bus
    bus = await MessageBus(bus_address=ADDR, bus_type=BusType.SYSTEM, negotiate_unix_fd=True).connect()
    ifaces.update(adapter=Adapter(), media=Media(), agentmgr=AgentManager(), device=Device(), tp=Transport(), player=Player())
    bus.export("/", ObjMgr())
    bus.export("/org/bluez", ifaces["agentmgr"])
    bus.export(ADAPTER, ifaces["adapter"]); bus.export(ADAPTER, ifaces["media"])
    bus.export(DEV, ifaces["device"]); bus.export(TP, ifaces["tp"]); bus.export(PLAYER, ifaces["player"])
    # remember who registered the endpoint (the sender)
    def track_sender(msg):
        if msg.member == "RegisterEndpoint": state["owner"] = msg.sender
        return None
    bus.add_message_handler(track_sender)
    await bus.request_name("org.bluez")
    log("mock bluez up")
    await asyncio.Future()

asyncio.run(main())
