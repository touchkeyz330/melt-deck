#include "/home/claude/mpcb/plugins/Melt Box/src/MeltBox.cpp"
#include <cstdio>
#include <thread>
#include <chrono>
// real-time host: 48 kHz, 256-frame blocks. Pair at 1 s, GRAB at 13 s, then play pads.
int main() {
    const double SR = 48000; const int BL = 256;
    MeltBox p; p.prepare(SR, BL); p.reset();
    std::vector<float> L(BL), R(BL), all; std::string last;
    auto t0 = std::chrono::steady_clock::now(); long blocks = 0;
    std::vector<mpc::MidiEvent> ev;
    for (double t = 0; t < 19.0; t += BL / SR, ++blocks) {
        ev.clear();
        if (std::abs(t - 1.0) < 0.003) { p.set(MeltBox::kPair, 1); printf("[%5.2f] PAIR\n", t); }
        if (std::abs(t - 13.0) < 0.003) { p.set(MeltBox::kGrab, 1); printf("[%5.2f] GRAB\n", t); }
        if (std::abs(t - 14.5) < 0.003) { p.set(MeltBox::kListen, 0); printf("[%5.2f] LISTEN off, pads from here\n", t); }
        for (int k = 0; k < 8; ++k) {
            const double on = 15.0 + k * 0.45;
            if (std::abs(t - on) < BL / SR / 2) ev.push_back(mpc::MidiEvent::noteOn(0, 36 + k, 110, 0));
        }
        std::fill(L.begin(), L.end(), 0.f); std::fill(R.begin(), R.end(), 0.f);
        float* outs[2] = {L.data(), R.data()};
        mpc::ProcessContext c; c.outputs = outs; c.numOutputs = 2; c.numFrames = BL; c.sampleRate = SR; c.midi = ev.data(); c.numMidiEvents = (int)ev.size();
        p.process(c);
        for (int i = 0; i < BL; ++i) { all.push_back(L[i]); all.push_back(R[i]); }
        std::string s; p.formatValue(MeltBox::kStatus, 0, s);
        std::string ti, ar, bpm, sl; p.formatValue(MeltBox::kTitle, 0, ti); p.formatValue(MeltBox::kArtist, 0, ar);
        p.formatValue(MeltBox::kBpm, p.get(MeltBox::kBpm), bpm); p.formatValue(MeltBox::kSlices, p.get(MeltBox::kSlices), sl);
        std::string line = s + " | " + ti + " / " + ar + " | BPM " + bpm + " | slices " + sl;
        if (line != last) { printf("[%5.2f] %s\n", t, line.c_str()); last = line; }
        auto due = t0 + std::chrono::microseconds((long)((blocks + 1) * BL / SR * 1e6));
        std::this_thread::sleep_until(due);
    }
    FILE* f = fopen("full_out.raw", "wb"); fwrite(all.data(), 4, all.size(), f); fclose(f);
}
