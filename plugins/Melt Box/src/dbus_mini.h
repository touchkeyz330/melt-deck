// dbus_mini.h - a small D-Bus client (wire protocol, SASL EXTERNAL auth, unix fd passing), for Melt Box.
//
// SPDX-License-Identifier: MIT
//
// Written for this project from the D-Bus specification so the plugin only needs libc. Used only on
// Melt Box's Bluetooth thread (never the audio thread): it allocates and blocks freely.
// Supports the types BlueZ uses: y b n q i u x t d s o g h a ( ) { } v.

#ifndef MELT_BOX_DBUS_MINI_H
#define MELT_BOX_DBUS_MINI_H

#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <string>
#include <utility>
#include <vector>

#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

namespace meltbox
{
namespace dbus
{
// ------------------------------------------------------------------------------------------------
// Values
// ------------------------------------------------------------------------------------------------
struct Value
{
    char type = 0;               // D-Bus type code; 'a' array, '(' struct, '{' dict entry, 'v' variant
    uint64_t u = 0;              // y b q u t h (h = index into the message's fds)
    int64_t i = 0;               // n i x
    double d = 0.0;
    std::string s;               // s o g
    std::string sig;             // 'a': element signature, 'v': inner signature
    std::vector<Value> items;    // a ( { v

    static Value byte(uint8_t v) { Value x; x.type = 'y'; x.u = v; return x; }
    static Value boolean(bool v) { Value x; x.type = 'b'; x.u = v ? 1 : 0; return x; }
    static Value u16(uint16_t v) { Value x; x.type = 'q'; x.u = v; return x; }
    static Value u32(uint32_t v) { Value x; x.type = 'u'; x.u = v; return x; }
    static Value i32(int32_t v) { Value x; x.type = 'i'; x.i = v; return x; }
    static Value str(const std::string& v) { Value x; x.type = 's'; x.s = v; return x; }
    static Value obj(const std::string& v) { Value x; x.type = 'o'; x.s = v; return x; }
    static Value variant(const Value& inner) { Value x; x.type = 'v'; x.sig = signatureOf(inner); x.items.push_back(inner); return x; }
    static Value bytes(const uint8_t* p, size_t n)
    {
        Value x; x.type = 'a'; x.sig = "y";
        for (size_t k = 0; k < n; ++k) x.items.push_back(byte(p[k]));
        return x;
    }
    // a{sv}
    static Value dictSV(const std::vector<std::pair<std::string, Value>>& kv)
    {
        Value x; x.type = 'a'; x.sig = "{sv}";
        for (const auto& p : kv)
        {
            Value e; e.type = '{';
            e.items.push_back(str(p.first));
            e.items.push_back(variant(p.second));
            x.items.push_back(e);
        }
        return x;
    }

    static std::string signatureOf(const Value& v)
    {
        switch (v.type)
        {
            case 'a': return "a" + v.sig;
            case '(':
            {
                std::string s = "(";
                for (const Value& it : v.items) s += signatureOf(it);
                return s + ")";
            }
            case '{': return "{" + signatureOf(v.items[0]) + signatureOf(v.items[1]) + "}";
            default: return std::string(1, v.type);
        }
    }

    // helpers for reading
    bool isDict() const { return type == 'a' && !sig.empty() && sig[0] == '{'; }
    const Value* get(const std::string& key) const     // dict lookup (string/object keys); unwraps variants
    {
        if (type != 'a') return nullptr;
        for (const Value& e : items)
            if (e.type == '{' && e.items.size() == 2 && e.items[0].s == key)
            {
                const Value* v = &e.items[1];
                while (v->type == 'v' && !v->items.empty()) v = &v->items[0];
                return v;
            }
        return nullptr;
    }
    std::string text() const { const Value* v = this; while (v->type == 'v' && !v->items.empty()) v = &v->items[0]; return v->s; }
    uint64_t num() const { const Value* v = this; while (v->type == 'v' && !v->items.empty()) v = &v->items[0]; return v->type == 'n' || v->type == 'i' || v->type == 'x' ? (uint64_t)v->i : v->u; }
};

// ------------------------------------------------------------------------------------------------
// Marshalling
// ------------------------------------------------------------------------------------------------
inline int alignOf(char t)
{
    switch (t)
    {
        case 'y': case 'g': case 'v': return 1;
        case 'n': case 'q': return 2;
        case 'b': case 'i': case 'u': case 's': case 'o': case 'a': case 'h': return 4;
        case 'x': case 't': case 'd': case '(': case '{': return 8;
        default: return 1;
    }
}

// length of the first complete type in a signature
inline size_t typeLen(const char* sig)
{
    if (*sig == 'a') return 1 + typeLen(sig + 1);
    if (*sig == '(' || *sig == '{')
    {
        const char open = *sig, close = open == '(' ? ')' : '}';
        int depth = 0; size_t n = 0;
        do { if (sig[n] == open) ++depth; else if (sig[n] == close) --depth; ++n; } while (depth > 0 && sig[n]);
        return n;
    }
    return *sig ? 1 : 0;
}

class Writer
{
public:
    std::vector<uint8_t> b;
    void pad(int a) { while (b.size() % (size_t)a) b.push_back(0); }
    void raw(const void* p, size_t n) { const uint8_t* c = (const uint8_t*)p; b.insert(b.end(), c, c + n); }
    void u8(uint8_t v) { b.push_back(v); }
    void u16(uint16_t v) { pad(2); raw(&v, 2); }
    void u32(uint32_t v) { pad(4); raw(&v, 4); }
    void u64(uint64_t v) { pad(8); raw(&v, 8); }
    void str(const std::string& s) { u32((uint32_t)s.size()); raw(s.data(), s.size()); u8(0); }
    void sig(const std::string& s) { u8((uint8_t)s.size()); raw(s.data(), s.size()); u8(0); }

    void write(const Value& v)
    {
        switch (v.type)
        {
            case 'y': u8((uint8_t)v.u); break;
            case 'b': u32(v.u ? 1u : 0u); break;
            case 'n': { int16_t x = (int16_t)v.i; pad(2); raw(&x, 2); break; }
            case 'q': u16((uint16_t)v.u); break;
            case 'i': { int32_t x = (int32_t)v.i; pad(4); raw(&x, 4); break; }
            case 'u': case 'h': u32((uint32_t)v.u); break;
            case 'x': { int64_t x = v.i; pad(8); raw(&x, 8); break; }
            case 't': u64(v.u); break;
            case 'd': { pad(8); raw(&v.d, 8); break; }
            case 's': case 'o': str(v.s); break;
            case 'g': sig(v.s); break;
            case 'v': sig(v.sig); if (!v.items.empty()) write(v.items[0]); break;
            case '(': case '{': pad(8); for (const Value& it : v.items) write(it); break;
            case 'a':
            {
                u32(0);
                const size_t lenPos = b.size() - 4;
                pad(alignOf(v.sig.empty() ? 'y' : v.sig[0]));
                const size_t start = b.size();
                for (const Value& it : v.items) write(it);
                const uint32_t n = (uint32_t)(b.size() - start);
                std::memcpy(&b[lenPos], &n, 4);
                break;
            }
            default: break;
        }
    }
};

class Reader
{
public:
    Reader(const uint8_t* p, size_t n, size_t base = 0) : d_(p), n_(n), pos_(base) {}
    bool ok() const { return ok_; }
    size_t pos() const { return pos_; }
    void align(int a) { while (pos_ % (size_t)a) ++pos_; if (pos_ > n_) ok_ = false; }
    bool need(size_t k) { if (pos_ + k > n_) { ok_ = false; return false; } return true; }
    uint8_t u8() { if (!need(1)) return 0; return d_[pos_++]; }
    uint16_t u16() { align(2); uint16_t v = 0; if (need(2)) { std::memcpy(&v, d_ + pos_, 2); pos_ += 2; } return v; }
    uint32_t u32() { align(4); uint32_t v = 0; if (need(4)) { std::memcpy(&v, d_ + pos_, 4); pos_ += 4; } return v; }
    uint64_t u64() { align(8); uint64_t v = 0; if (need(8)) { std::memcpy(&v, d_ + pos_, 8); pos_ += 8; } return v; }
    std::string str() { const uint32_t n = u32(); std::string s; if (need((size_t)n + 1)) { s.assign((const char*)d_ + pos_, n); pos_ += n + 1; } return s; }
    std::string sig() { const uint8_t n = u8(); std::string s; if (need((size_t)n + 1)) { s.assign((const char*)d_ + pos_, n); pos_ += n + 1; } return s; }

    Value read(const char*& sg, int depth = 0)
    {
        Value v; v.type = *sg;
        if (!ok_ || depth > 32) { ok_ = false; return v; }
        switch (*sg)
        {
            case 'y': v.u = u8(); ++sg; break;
            case 'b': v.u = u32() ? 1 : 0; ++sg; break;
            case 'n': v.i = (int16_t)u16(); ++sg; break;
            case 'q': v.u = u16(); ++sg; break;
            case 'i': v.i = (int32_t)u32(); ++sg; break;
            case 'u': case 'h': v.u = u32(); ++sg; break;
            case 'x': v.i = (int64_t)u64(); ++sg; break;
            case 't': v.u = u64(); ++sg; break;
            case 'd': { const uint64_t r = u64(); std::memcpy(&v.d, &r, 8); ++sg; break; }
            case 's': case 'o': v.s = str(); ++sg; break;
            case 'g': v.s = sig(); ++sg; break;
            case 'v':
            {
                v.sig = sig(); ++sg;
                const char* inner = v.sig.c_str();
                v.items.push_back(read(inner, depth + 1));
                break;
            }
            case '(': case '{':
            {
                const char close = *sg == '(' ? ')' : '}';
                align(8); ++sg;
                while (ok_ && *sg && *sg != close) v.items.push_back(read(sg, depth + 1));
                if (*sg == close) ++sg;
                break;
            }
            case 'a':
            {
                ++sg;
                const size_t el = typeLen(sg);
                v.sig.assign(sg, el);
                const uint32_t n = u32();
                align(alignOf(*sg));
                const size_t end = pos_ + n;
                if (end > n_) { ok_ = false; break; }
                while (ok_ && pos_ < end)
                {
                    const char* e = sg;
                    v.items.push_back(read(e, depth + 1));
                }
                sg += el;
                break;
            }
            default: ok_ = false; break;
        }
        return v;
    }

private:
    const uint8_t* d_; size_t n_; size_t pos_; bool ok_ = true;
};

// ------------------------------------------------------------------------------------------------
// Messages
// ------------------------------------------------------------------------------------------------
enum MsgType : uint8_t { kCall = 1, kReturn = 2, kError = 3, kSignal = 4 };

struct Message
{
    uint8_t type = kCall, flags = 0;
    uint32_t serial = 0, replySerial = 0, numFds = 0;
    std::string path, iface, member, errorName, dest, sender, signature;
    std::vector<Value> body;
    std::vector<int> fds;             // received fds (the receiver owns them)

    std::string errorText() const { return errorName + (body.empty() ? "" : (": " + body[0].s)); }
};

class Connection
{
public:
    ~Connection() { close(); }

    bool connected() const { return fd_ >= 0; }

    // address: "unix:path=/run/dbus/system_bus_socket" style or a plain path
    bool open(const std::string& address, std::string& err)
    {
        close();
        std::string path = address;
        const size_t p = address.find("path=");
        if (p != std::string::npos) { path = address.substr(p + 5); const size_t c = path.find(','); if (c != std::string::npos) path.resize(c); }
        fd_ = ::socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
        if (fd_ < 0) { err = "socket failed"; return false; }
        sockaddr_un sa; std::memset(&sa, 0, sizeof(sa)); sa.sun_family = AF_UNIX;
        std::strncpy(sa.sun_path, path.c_str(), sizeof(sa.sun_path) - 1);
        if (::connect(fd_, (sockaddr*)&sa, sizeof(sa)) != 0) { err = "no system bus at " + path; close(); return false; }
        // SASL: NUL byte, AUTH EXTERNAL <hex uid>, NEGOTIATE_UNIX_FD, BEGIN
        char uid[32]; std::snprintf(uid, sizeof(uid), "%u", (unsigned)getuid());
        std::string hex; for (const char* c = uid; *c; ++c) { char h[3]; std::snprintf(h, sizeof(h), "%02x", (unsigned char)*c); hex += h; }
        const std::string auth = std::string(1, '\0') + "AUTH EXTERNAL " + hex + "\r\n";
        if (!sendAll(auth.data(), auth.size())) { err = "auth send failed"; close(); return false; }
        std::string line;
        if (!readLine(line, 2000) || line.compare(0, 3, "OK ") != 0) { err = "bus refused login (" + line + ")"; close(); return false; }
        const std::string neg = "NEGOTIATE_UNIX_FD\r\n";
        sendAll(neg.data(), neg.size());
        if (!readLine(line, 2000)) { err = "auth timeout"; close(); return false; }
        unixFds_ = line.compare(0, 13, "AGREE_UNIX_FD") == 0;
        const std::string begin = "BEGIN\r\n";
        sendAll(begin.data(), begin.size());
        Message r;
        if (!call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "Hello", {}, r, 3000) || r.type != kReturn)
        { err = "Hello failed"; close(); return false; }
        if (!r.body.empty()) uniqueName_ = r.body[0].s;
        return true;
    }

    void close()
    {
        if (fd_ >= 0) ::close(fd_);
        fd_ = -1; in_.clear(); for (int f : fdQueue_) ::close(f); fdQueue_.clear();
        for (Message& m : pending_) for (int f : m.fds) ::close(f);
        pending_.clear();
    }

    bool unixFdsAgreed() const { return unixFds_; }
    const std::string& uniqueName() const { return uniqueName_; }
    int fd() const { return fd_; }

    uint32_t send(Message& m)
    {
        if (fd_ < 0) return 0;
        m.serial = ++serial_;
        Writer body;
        for (const Value& v : m.body) body.write(v);
        std::string sig;
        for (const Value& v : m.body) sig += Value::signatureOf(v);
        Writer h;
        h.u8('l'); h.u8(m.type); h.u8(m.flags); h.u8(1);
        h.u32((uint32_t)body.b.size()); h.u32(m.serial);
        Value fields; fields.type = 'a'; fields.sig = "(yv)";
        auto field = [&](uint8_t code, const Value& val)
        {
            Value st; st.type = '('; st.items.push_back(Value::byte(code)); st.items.push_back(Value::variant(val));
            fields.items.push_back(st);
        };
        if (!m.path.empty()) field(1, Value::obj(m.path));
        if (!m.iface.empty()) field(2, Value::str(m.iface));
        if (!m.member.empty()) field(3, Value::str(m.member));
        if (!m.errorName.empty()) field(4, Value::str(m.errorName));
        if (m.replySerial) field(5, Value::u32(m.replySerial));
        if (!m.dest.empty()) field(6, Value::str(m.dest));
        if (!sig.empty()) { Value g; g.type = 'g'; g.s = sig; field(8, g); }
        h.write(fields);
        h.pad(8);
        h.raw(body.b.data(), body.b.size());
        if (!sendAll(h.b.data(), h.b.size())) return 0;
        return m.serial;
    }

    // method call and wait for the reply; other messages that arrive meanwhile are queued
    bool call(const std::string& dest, const std::string& path, const std::string& iface, const std::string& member,
              std::vector<Value> args, Message& reply, int timeoutMs = 5000)
    {
        Message m; m.type = kCall; m.dest = dest; m.path = path; m.iface = iface; m.member = member; m.body = std::move(args);
        const uint32_t serial = send(m);
        if (!serial) return false;
        int waited = 0;
        while (waited <= timeoutMs)
        {
            Message in;
            if (!readMessage(in, 50)) { waited += 50; if (fd_ < 0) return false; continue; }
            if ((in.type == kReturn || in.type == kError) && in.replySerial == serial) { reply = std::move(in); return true; }
            pending_.push_back(std::move(in));
        }
        return false;
    }

    // next incoming message (queued ones first); false on timeout
    bool next(Message& out, int timeoutMs)
    {
        if (!pending_.empty()) { out = std::move(pending_.front()); pending_.pop_front(); return true; }
        return readMessage(out, timeoutMs);
    }

    void reply(const Message& callMsg, std::vector<Value> values)
    {
        Message r; r.type = kReturn; r.flags = 1; r.replySerial = callMsg.serial; r.dest = callMsg.sender; r.body = std::move(values);
        send(r);
    }
    void error(const Message& callMsg, const std::string& name, const std::string& text)
    {
        Message r; r.type = kError; r.flags = 1; r.replySerial = callMsg.serial; r.dest = callMsg.sender; r.errorName = name;
        r.body.push_back(Value::str(text));
        send(r);
    }

private:
    bool sendAll(const void* p, size_t n)
    {
        const uint8_t* c = (const uint8_t*)p;
        while (n)
        {
            const ssize_t k = ::send(fd_, c, n, MSG_NOSIGNAL);
            if (k < 0) { if (errno == EINTR) continue; close(); return false; }
            c += k; n -= (size_t)k;
        }
        return true;
    }

    bool fill(int timeoutMs)
    {
        pollfd p{fd_, POLLIN, 0};
        const int r = ::poll(&p, 1, timeoutMs);
        if (r <= 0) return false;
        uint8_t buf[16384];
        char ctrl[CMSG_SPACE(sizeof(int) * 16)];
        iovec iov{buf, sizeof(buf)};
        msghdr mh; std::memset(&mh, 0, sizeof(mh));
        mh.msg_iov = &iov; mh.msg_iovlen = 1; mh.msg_control = ctrl; mh.msg_controllen = sizeof(ctrl);
        const ssize_t k = ::recvmsg(fd_, &mh, MSG_CMSG_CLOEXEC);
        if (k <= 0) { if (k < 0 && errno == EINTR) return false; close(); return false; }
        for (cmsghdr* c = CMSG_FIRSTHDR(&mh); c; c = CMSG_NXTHDR(&mh, c))
            if (c->cmsg_level == SOL_SOCKET && c->cmsg_type == SCM_RIGHTS)
            {
                const int n = (int)((c->cmsg_len - CMSG_LEN(0)) / sizeof(int));
                const int* f = (const int*)CMSG_DATA(c);
                for (int i = 0; i < n; ++i) fdQueue_.push_back(f[i]);
            }
        in_.insert(in_.end(), buf, buf + k);
        return true;
    }

    bool readLine(std::string& line, int timeoutMs)
    {
        line.clear();
        int waited = 0;
        while (waited < timeoutMs)
        {
            for (size_t i = 0; i + 1 < in_.size(); ++i)
                if (in_[i] == '\r' && in_[i + 1] == '\n')
                {
                    line.assign((const char*)in_.data(), i);
                    in_.erase(in_.begin(), in_.begin() + (long)i + 2);
                    return true;
                }
            if (!fill(100)) { waited += 100; if (fd_ < 0) return false; }
        }
        return false;
    }

    bool readMessage(Message& m, int timeoutMs)
    {
        for (int pass = 0; pass < 2; ++pass)
        {
            if (parse(m)) return true;
            if (fd_ < 0 || !fill(pass == 0 ? timeoutMs : 0)) return parse(m);
        }
        while (fd_ >= 0 && fill(0)) if (parse(m)) return true;
        return false;
    }

    bool parse(Message& m)
    {
        if (in_.size() < 16) return false;
        if (in_[0] != 'l') { close(); return false; }    // we only speak little-endian; buses send what we used
        uint32_t bodyLen, fieldsLen;
        std::memcpy(&bodyLen, &in_[4], 4); std::memcpy(&fieldsLen, &in_[12], 4);
        size_t hdrEnd = 16 + fieldsLen; while (hdrEnd % 8) ++hdrEnd;
        const size_t total = hdrEnd + bodyLen;
        if (total > (64u << 20)) { close(); return false; }
        if (in_.size() < total) return false;
        m = Message();
        m.type = in_[1]; m.flags = in_[2];
        std::memcpy(&m.serial, &in_[8], 4);
        Reader hr(in_.data(), 16 + fieldsLen, 12);
        const char* fsig = "a(yv)";
        Value fields = hr.read(fsig);
        for (const Value& f : fields.items)
        {
            if (f.items.size() != 2 || f.items[1].items.empty()) continue;
            const Value& v = f.items[1].items[0];
            switch (f.items[0].u)
            {
                case 1: m.path = v.s; break;
                case 2: m.iface = v.s; break;
                case 3: m.member = v.s; break;
                case 4: m.errorName = v.s; break;
                case 5: m.replySerial = (uint32_t)v.u; break;
                case 6: m.dest = v.s; break;
                case 7: m.sender = v.s; break;
                case 8: m.signature = v.s; break;
                case 9: m.numFds = (uint32_t)v.u; break;
                default: break;
            }
        }
        Reader br(in_.data(), total, hdrEnd);
        // body offsets are relative to the start of the body; alignment is relative to the message start,
        // and the body starts on an 8-byte boundary so both agree
        const char* s = m.signature.c_str();
        while (*s && br.ok()) m.body.push_back(br.read(s));
        for (uint32_t k = 0; k < m.numFds && !fdQueue_.empty(); ++k) { m.fds.push_back(fdQueue_.front()); fdQueue_.pop_front(); }
        in_.erase(in_.begin(), in_.begin() + (long)total);
        return true;
    }

    int fd_ = -1;
    bool unixFds_ = false;
    uint32_t serial_ = 0;
    std::string uniqueName_;
    std::vector<uint8_t> in_;
    std::deque<int> fdQueue_;
    std::deque<Message> pending_;
};
}  // namespace dbus
}  // namespace meltbox

#endif
