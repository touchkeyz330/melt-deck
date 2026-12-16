// bt_receiver.h - Melt Box's Bluetooth audio receiver (A2DP sink through BlueZ), for Melt Box.
//
// SPDX-License-Identifier: MIT
//
// EXPERIMENTAL. Runs on its own thread, never on the audio thread. It talks to the MPC's own Bluetooth
// service (BlueZ) over the system D-Bus, the same way any Linux Bluetooth speaker app does:
//   * registers an A2DP sink endpoint (SBC) so phones see the MPC as a speaker,
//   * while PAIR is active (3 minutes): makes the MPC discoverable and auto-accepts pairing
//     ("just works"), then puts discoverability back the way it was,
//   * when the phone starts playing: acquires the audio socket, decodes SBC, and pushes stereo float
//     into a lock-free ring the audio thread reads,
//   * reads the track title/artist and the phone volume, and sends play/pause/next/previous.
// It writes no files and changes no settings permanently (pairings are stored by BlueZ itself, exactly
// like pairing a device in the MPC's own Bluetooth menu). Everything it registers is removed when
// the plugin is unloaded.

#ifndef MELT_BOX_BT_RECEIVER_H
#define MELT_BOX_BT_RECEIVER_H

#include "dbus_mini.h"
#include "sbc_decoder.h"

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

namespace meltbox
{
class BtReceiver
{
public:
    enum Status { kStarting = 0, kNoBus, kNoBlueZ, kNoAdapter, kBtOff, kNoAudio, kReady, kPairing, kConnected, kPlaying, kNumStatus };

    static constexpr size_t kRing = 1u << 17;   // frames (~3 s at 44.1 kHz)

    BtReceiver() : ring_(kRing * 2, 0.0f) {}
    ~BtReceiver() { stop(); }

    void start()
    {
        if (thread_.joinable()) return;
        quit_ = false;
        thread_ = std::thread([this] { run(); });
    }

    void stop()
    {
        if (!thread_.joinable()) return;
        { std::lock_guard<std::mutex> l(wakeMx_); quit_ = true; }
        wake_.notify_all();
        thread_.join();
    }

    // ---- audio thread side (lock-free) ----
    size_t available() const { return wr_.load(std::memory_order_acquire) - rd_.load(std::memory_order_relaxed); }
    int sourceRate() const { return srcRate_.load(std::memory_order_relaxed); }
    uint32_t streamGeneration() const { return gen_.load(std::memory_order_acquire); }
    // copy n frames (interleaved stereo) and consume them
    void read(float* dst, size_t n)
    {
        size_t r = rd_.load(std::memory_order_relaxed);
        for (size_t k = 0; k < n; ++k, ++r) { const size_t i = (r & (kRing - 1)) * 2; dst[2 * k] = ring_[i]; dst[2 * k + 1] = ring_[i + 1]; }
        rd_.store(r, std::memory_order_release);
    }
    // peek frame k ahead of the read position without consuming
    void peek(size_t k, float& l, float& r) const
    {
        const size_t i = ((rd_.load(std::memory_order_relaxed) + k) & (kRing - 1)) * 2;
        l = ring_[i]; r = ring_[i + 1];
    }
    void consume(size_t n) { rd_.store(rd_.load(std::memory_order_relaxed) + n, std::memory_order_release); }

    // ---- commands (any thread, including the audio thread: just a flag, picked up within ~20 ms) ----
    void pair() { cmdPair_.store(true); }
    void playPause() { cmdPlay_.store(true); }
    void next() { cmdNext_.store(true); }
    void previous() { cmdPrev_.store(true); }

    // ---- status (any thread) ----
    int status() const { return status_.load(); }
    int phoneVolume() const { return volume_.load(); }          // 0..127, -1 unknown
    uint32_t metaVersion() const { return metaVer_.load(); }
    std::string title() const { std::lock_guard<std::mutex> l(textMx_); return title_; }
    std::string artist() const { std::lock_guard<std::mutex> l(textMx_); return artist_; }
    std::string statusText() const
    {
        std::lock_guard<std::mutex> l(textMx_);
        switch (status_.load())
        {
            case kStarting: return "Starting Bluetooth...";
            case kNoBus: return "No Bluetooth service found (" + detail_ + ")";
            case kNoBlueZ: return "Bluetooth service not running";
            case kNoAdapter: return "No Bluetooth adapter found";
            case kBtOff: return "Bluetooth is off - turn it on in the MPC's settings";
            case kNoAudio: return "Bluetooth audio not allowed: " + detail_;
            case kReady: return adapterName_.empty() ? "Ready - press PAIR" : "Ready - press PAIR (" + adapterName_ + ")";
            case kPairing: return "Pairing - on your phone pick \"" + adapterName_ + "\"";
            case kConnected: return "Connected: " + deviceName_ + " - press play on your phone";
            case kPlaying: return "Playing from " + deviceName_;
            default: return "";
        }
    }

private:
    void setStatus(int s, const std::string& detail = std::string())
    {
        if (!detail.empty()) { std::lock_guard<std::mutex> l(textMx_); detail_ = detail; }
        status_.store(s);
    }

    void sleepMs(int ms)
    {
        std::unique_lock<std::mutex> l(wakeMx_);
        wake_.wait_for(l, std::chrono::milliseconds(ms), [this] { return quit_.load(); });
    }

    static std::string busAddress()
    {
        const char* e = std::getenv("DBUS_SYSTEM_BUS_ADDRESS");
        if (e && *e) return e;
        if (access("/run/dbus/system_bus_socket", F_OK) == 0) return "/run/dbus/system_bus_socket";
        return "/var/run/dbus/system_bus_socket";
    }

    static long long nowMs()
    {
        return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
    }

    // ------------------------------------------------------------------------------------------------
    void run()
    {
        while (!quit_)
        {
            if (!conn_.connected())
            {
                std::string err;
                if (!conn_.open(busAddress(), err)) { setStatus(kNoBus, err); sleepMs(3000); continue; }
                epRegistered_ = false;
            }
            if (!session()) { teardown(); sleepMs(3000); }
        }
        teardown();
        conn_.close();
    }

    // one connected session; returns false when it should reconnect
    bool session()
    {
        dbus::Message r;
        if (!conn_.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner",
                        {dbus::Value::str("org.bluez")}, r, 3000) || r.type != dbus::kReturn)
            return false;
        if (r.body.empty() || !r.body[0].u) { setStatus(kNoBlueZ); sleepMs(3000); return conn_.connected(); }
        long long nextPoll = 0;
        while (!quit_ && conn_.connected())
        {
            // incoming calls (endpoint, agent)
            dbus::Message m;
            while (conn_.next(m, 0)) handle(m);
            if (!conn_.connected()) return false;
            if (consumeCommands() && !conn_.connected()) return false;
            const long long t = nowMs();
            if (t >= nextPoll)
            {
                if (!poll()) return conn_.connected();
                nextPoll = t + (transport_.empty() ? 700 : 250);
            }
            if (pairing_ && t > pairDeadline_) endPairing();
            // wait for audio or bus traffic
            pollfd p[2]; int n = 0;
            p[n++] = pollfd{conn_.fd(), POLLIN, 0};
            if (audioFd_ >= 0) p[n++] = pollfd{audioFd_, POLLIN, 0};
            ::poll(p, (nfds_t)n, 20);
            if (audioFd_ >= 0 && n > 1 && (p[1].revents & (POLLIN | POLLHUP | POLLERR))) readAudio(p[1].revents);
        }
        return conn_.connected();
    }

    // look at the whole BlueZ object tree: adapter, our transport, the player, the device
    bool poll()
    {
        dbus::Message r;
        if (!conn_.call("org.bluez", "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects", {}, r, 3000) || r.type != dbus::kReturn || r.body.empty())
        {
            if (r.type == dbus::kError) setStatus(kNoBlueZ);
            return false;
        }
        const dbus::Value& objs = r.body[0];
        std::string adapter, playerPath, devName, devPath;
        bool powered = false, found = false, tpFound = false;
        std::string tpState; int vol = -1;
        for (const dbus::Value& e : objs.items)
        {
            if (e.items.size() != 2) continue;
            const std::string& path = e.items[0].s;
            const dbus::Value& ifs = e.items[1];
            if (adapter.empty())
                if (const dbus::Value* a = ifs.get("org.bluez.Adapter1"))
                    if (ifs.get("org.bluez.Media1"))
                    {
                        adapter = path; found = true;
                        if (const dbus::Value* p = a->get("Powered")) powered = p->num() != 0;
                        std::string nm;
                        if (const dbus::Value* al = a->get("Alias")) nm = al->text();
                        if (nm.empty()) if (const dbus::Value* n = a->get("Name")) nm = n->text();
                        if (const dbus::Value* d = a->get("Discoverable")) adapterDiscoverable_ = d->num() != 0;
                        std::lock_guard<std::mutex> l(textMx_); adapterName_ = nm;
                    }
            if (!transport_.empty() && path == transport_)
                if (const dbus::Value* tp = ifs.get("org.bluez.MediaTransport1"))
                {
                    tpFound = true;
                    if (const dbus::Value* s = tp->get("State")) tpState = s->text();
                    if (const dbus::Value* v = tp->get("Volume")) vol = (int)v->num();
                    if (const dbus::Value* d = tp->get("Device")) devPath = d->text();
                }
        }
        if (!found)
        {
            bool anyAdapter = false;
            for (const dbus::Value& e : objs.items) if (e.items.size() == 2 && e.items[1].get("org.bluez.Adapter1")) anyAdapter = true;
            setStatus(anyAdapter ? kNoAudio : kNoAdapter, anyAdapter ? "this Bluetooth stack has no audio (Media1) support" : "");
            sleepMs(1500);
            return true;
        }
        adapter_ = adapter;
        adapterPowered_ = powered;
        if (!powered) { if (pairing_) endPairing(); setStatus(kBtOff); closeAudio(); return true; }
        if (!epRegistered_ && !registerEndpoint()) return conn_.connected();
        if (!devPath.empty())
            for (const dbus::Value& e : objs.items)
            {
                if (e.items.size() != 2) continue;
                const std::string& path = e.items[0].s;
                if (path == devPath)
                    if (const dbus::Value* d = e.items[1].get("org.bluez.Device1"))
                    {
                        if (const dbus::Value* a = d->get("Alias")) devName = a->text();
                        if (devName.empty()) if (const dbus::Value* n = d->get("Name")) devName = n->text();
                        if (const dbus::Value* tr = d->get("Trusted")) if (!tr->num() && !trustedSet_) trustDevice(devPath);
                    }
                if (path.compare(0, devPath.size() + 1, devPath + "/") == 0)
                    if (const dbus::Value* pl = e.items[1].get("org.bluez.MediaPlayer1"))
                    {
                        playerPath = path;
                        std::string ti, ar;
                        if (const dbus::Value* tr = pl->get("Track"))
                        {
                            if (const dbus::Value* x = tr->get("Title")) ti = x->text();
                            if (const dbus::Value* x = tr->get("Artist")) ar = x->text();
                        }
                        if (const dbus::Value* st = pl->get("Status")) playerStatus_ = st->text();
                        std::lock_guard<std::mutex> l(textMx_);
                        if (ti != title_ || ar != artist_) { title_ = ti; artist_ = ar; metaVer_.fetch_add(1); }
                    }
            }
        player_ = playerPath;
        { std::lock_guard<std::mutex> l(textMx_); deviceName_ = devName.empty() ? std::string("phone") : devName; }
        volume_.store(vol);
        if (!transport_.empty() && !tpFound) { transport_.clear(); closeAudio(); }
        if (!transport_.empty())
        {
            if (pairing_) endPairing();
            if ((tpState == "pending" || tpState == "active") && audioFd_ < 0) acquire(tpState == "pending");
            if (tpState == "idle" && audioFd_ >= 0) closeAudio();
            setStatus(audioFd_ >= 0 ? kPlaying : kConnected);
        }
        else setStatus(pairing_ ? kPairing : kReady);
        return true;
    }

    bool registerEndpoint()
    {
        // SBC sink: all rates/modes/blocks/subbands/allocations, bitpool 2..53 (high quality)
        const uint8_t caps[4] = {0xFF, 0xFF, 2, 53};
        dbus::Message r;
        const bool ok = conn_.call("org.bluez", adapter_, "org.bluez.Media1", "RegisterEndpoint",
                                   {dbus::Value::obj(kEndpoint),
                                    dbus::Value::dictSV({{"UUID", dbus::Value::str("0000110b-0000-1000-8000-00805f9b34fb")},
                                                         {"Codec", dbus::Value::byte(0)},
                                                         {"Capabilities", dbus::Value::bytes(caps, 4)}})},
                                   r, 5000);
        if (!ok) return false;
        if (r.type == dbus::kError) { setStatus(kNoAudio, r.errorText()); sleepMs(3000); return true; }
        epRegistered_ = true;
        return true;
    }

    void acquire(bool tryOnly)
    {
        dbus::Message r;
        if (!conn_.call("org.bluez", transport_, "org.bluez.MediaTransport1", tryOnly ? "TryAcquire" : "Acquire", {}, r, 5000)) return;
        if (r.type != dbus::kReturn || r.fds.empty()) { for (int f : r.fds) ::close(f); return; }
        audioFd_ = r.fds[0];
        for (size_t k = 1; k < r.fds.size(); ++k) ::close(r.fds[k]);
        readMtu_ = r.body.size() > 1 ? (int)r.body[1].u : 1024;
        if (readMtu_ < 64 || readMtu_ > 65535) readMtu_ = 4096;
        pkt_.assign((size_t)readMtu_ + 64, 0);
        sbc_.reset();
        gen_.fetch_add(1, std::memory_order_release);
    }

    void closeAudio()
    {
        if (audioFd_ >= 0) { ::close(audioFd_); audioFd_ = -1; }
    }

    void readAudio(short revents)
    {
        for (int loops = 0; loops < 32; ++loops)
        {
            const ssize_t n = ::recv(audioFd_, pkt_.data(), pkt_.size(), MSG_DONTWAIT);
            if (n < 0) { if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) return; closeAudio(); return; }
            if (n == 0) { if (revents & POLLHUP) closeAudio(); return; }
            // RTP header: 12 bytes + 4 * CSRC count (+ extension)
            const uint8_t* p = pkt_.data();
            if (n < 13 || (p[0] >> 6) != 2) continue;
            size_t off = 12 + 4u * (p[0] & 0x0F);
            if (p[0] & 0x10) { if ((size_t)n < off + 4) continue; off += 4 + 4u * (size_t)((p[off + 2] << 8) | p[off + 3]); }
            if ((size_t)n <= off) continue;
            const uint8_t mh = p[off++];               // SBC media payload header: F S L - frames(4)
            if (mh & 0x80) continue;                    // fragmented SBC frames are not used by phones in practice
            int frames = mh & 0x0F;
            while (frames-- > 0 && off < (size_t)n)
            {
                int got = 0;
                const int used = sbc_.decode(p + off, (int)((size_t)n - off), dec_, &got);
                if (used <= 0) break;
                off += (size_t)used;
                push(dec_, got);
            }
            srcRate_.store(sbc_.sampleRate(), std::memory_order_relaxed);
        }
    }

    void push(const float* x, int frames)
    {
        size_t w = wr_.load(std::memory_order_relaxed);
        const size_t r = rd_.load(std::memory_order_acquire);
        if (w - r + (size_t)frames > kRing - 16) return;   // reader stalled: drop (never block)
        for (int k = 0; k < frames; ++k, ++w) { const size_t i = (w & (kRing - 1)) * 2; ring_[i] = x[2 * k]; ring_[i + 1] = x[2 * k + 1]; }
        wr_.store(w, std::memory_order_release);
    }

    // ---- method calls BlueZ makes on us ----
    void handle(dbus::Message& m)
    {
        for (int f : m.fds) ::close(f);
        if (m.type != dbus::kCall) return;
        if (m.iface == "org.freedesktop.DBus.Introspectable" && m.member == "Introspect")
        { conn_.reply(m, {dbus::Value::str("<node></node>")}); return; }
        if (m.path == kEndpoint)
        {
            if (m.member == "SetConfiguration" && !m.body.empty())
            {
                transport_ = m.body[0].s; trustedSet_ = false;
                conn_.reply(m, {});
                return;
            }
            if (m.member == "SelectConfiguration" && !m.body.empty())
            {
                // pick: 44.1 (else 48) kHz, joint stereo, 16 blocks, 8 subbands, loudness, bitpool up to 53
                uint8_t c[4] = {0, 0, 0, 0};
                const dbus::Value& cap = m.body[0];
                const uint8_t a = cap.items.size() > 0 ? (uint8_t)cap.items[0].u : 0xFF, b = cap.items.size() > 1 ? (uint8_t)cap.items[1].u : 0xFF;
                const uint8_t mn = cap.items.size() > 2 ? (uint8_t)cap.items[2].u : 2, mx = cap.items.size() > 3 ? (uint8_t)cap.items[3].u : 53;
                c[0] = (a & 0x20) ? 0x20 : (a & 0x10) ? 0x10 : (a & 0x40) ? 0x40 : 0x80;
                c[0] |= (a & 0x01) ? 0x01 : (a & 0x02) ? 0x02 : (a & 0x04) ? 0x04 : 0x08;
                c[1] = (b & 0x10) ? 0x10 : (b & 0x20) ? 0x20 : (b & 0x40) ? 0x40 : 0x80;
                c[1] |= (b & 0x04) ? 0x04 : 0x08;
                c[1] |= (b & 0x01) ? 0x01 : 0x02;
                c[2] = mn < 2 ? 2 : mn; c[3] = mx > 53 ? 53 : mx;
                conn_.reply(m, {dbus::Value::bytes(c, 4)});
                return;
            }
            if (m.member == "ClearConfiguration") { transport_.clear(); closeAudio(); conn_.reply(m, {}); return; }
            if (m.member == "Release") { epRegistered_ = false; transport_.clear(); closeAudio(); conn_.reply(m, {}); return; }
        }
        if (m.path == kAgent)
        {
            if (m.member == "RequestPinCode") { conn_.reply(m, {dbus::Value::str("0000")}); return; }
            if (m.member == "RequestPasskey") { conn_.reply(m, {dbus::Value::u32(0)}); return; }
            if (m.member == "Release") { agentRegistered_ = false; conn_.reply(m, {}); return; }
            // DisplayPinCode, DisplayPasskey, RequestConfirmation, RequestAuthorization, AuthorizeService, Cancel
            conn_.reply(m, {});
            return;
        }
        conn_.error(m, "org.freedesktop.DBus.Error.UnknownMethod", "Melt Box: unknown method");
    }

    // ---- commands ----
    bool consumeCommands()
    {
        bool did = false;
        if (cmdPair_.exchange(false)) { startPairing(); did = true; }
        const char* cmd = nullptr;
        if (cmdPlay_.exchange(false)) cmd = (playerStatus_ == "playing") ? "Pause" : "Play";
        if (cmdNext_.exchange(false)) cmd = "Next";
        if (cmdPrev_.exchange(false)) cmd = "Previous";
        if (cmd && !player_.empty())
        {
            dbus::Message r;
            conn_.call("org.bluez", player_, "org.bluez.MediaPlayer1", cmd, {}, r, 3000);
            did = true;
        }
        return did;
    }

    void setAdapterProp(const char* name, const dbus::Value& v)
    {
        dbus::Message r;
        conn_.call("org.bluez", adapter_, "org.freedesktop.DBus.Properties", "Set",
                   {dbus::Value::str("org.bluez.Adapter1"), dbus::Value::str(name), dbus::Value::variant(v)}, r, 3000);
    }

    void startPairing()
    {
        if (adapter_.empty() || !adapterPowered_) return;     // never switch Bluetooth on behind the user's back
        if (!pairing_) restoreDiscoverable_ = adapterDiscoverable_;
        dbus::Message r;
        if (!agentRegistered_)
        {
            conn_.call("org.bluez", "/org/bluez", "org.bluez.AgentManager1", "RegisterAgent",
                       {dbus::Value::obj(kAgent), dbus::Value::str("NoInputNoOutput")}, r, 3000);
            agentRegistered_ = r.type == dbus::kReturn;
            if (agentRegistered_) conn_.call("org.bluez", "/org/bluez", "org.bluez.AgentManager1", "RequestDefaultAgent", {dbus::Value::obj(kAgent)}, r, 3000);
        }
        setAdapterProp("Pairable", dbus::Value::boolean(true));
        setAdapterProp("DiscoverableTimeout", dbus::Value::u32(180));
        setAdapterProp("Discoverable", dbus::Value::boolean(true));
        pairing_ = true;
        pairDeadline_ = nowMs() + 180000;
        setStatus(kPairing);
    }

    void endPairing()
    {
        if (!pairing_) return;
        pairing_ = false;
        if (!adapter_.empty() && !restoreDiscoverable_) setAdapterProp("Discoverable", dbus::Value::boolean(false));
        if (agentRegistered_)
        {
            dbus::Message r;
            conn_.call("org.bluez", "/org/bluez", "org.bluez.AgentManager1", "UnregisterAgent", {dbus::Value::obj(kAgent)}, r, 3000);
            agentRegistered_ = false;
        }
    }

    void trustDevice(const std::string& dev)
    {
        dbus::Message r;
        conn_.call("org.bluez", dev, "org.freedesktop.DBus.Properties", "Set",
                   {dbus::Value::str("org.bluez.Device1"), dbus::Value::str("Trusted"), dbus::Value::variant(dbus::Value::boolean(true))}, r, 3000);
        trustedSet_ = true;
    }

    void teardown()
    {
        closeAudio();
        if (!conn_.connected()) { epRegistered_ = false; agentRegistered_ = false; pairing_ = false; transport_.clear(); return; }
        endPairing();
        if (epRegistered_ && !adapter_.empty())
        {
            dbus::Message r;
            conn_.call("org.bluez", adapter_, "org.bluez.Media1", "UnregisterEndpoint", {dbus::Value::obj(kEndpoint)}, r, 2000);
        }
        epRegistered_ = false;
        transport_.clear();
    }

    static constexpr const char* kEndpoint = "/meltbox/a2dp_sink";
    static constexpr const char* kAgent = "/meltbox/agent";

    std::thread thread_;
    std::atomic<bool> quit_{false};
    std::mutex wakeMx_;
    std::condition_variable wake_;
    dbus::Connection conn_;
    SbcDecoder sbc_;
    std::vector<uint8_t> pkt_;
    float dec_[128 * 2 * 2];

    std::vector<float> ring_;
    std::atomic<size_t> wr_{0}, rd_{0};
    std::atomic<int> srcRate_{44100}, status_{kStarting}, volume_{-1};
    std::atomic<uint32_t> gen_{0}, metaVer_{0};
    std::atomic<bool> cmdPair_{false}, cmdPlay_{false}, cmdNext_{false}, cmdPrev_{false};

    mutable std::mutex textMx_;
    std::string title_, artist_, deviceName_, adapterName_, detail_;

    std::string adapter_, transport_, player_, playerStatus_;
    bool epRegistered_ = false, agentRegistered_ = false, pairing_ = false, trustedSet_ = false;
    bool adapterDiscoverable_ = false, restoreDiscoverable_ = false, adapterPowered_ = false;
    long long pairDeadline_ = 0;
    int audioFd_ = -1, readMtu_ = 1024;
};
}  // namespace meltbox

#endif
