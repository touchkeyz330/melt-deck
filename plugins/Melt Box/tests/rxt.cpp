// standalone receiver test: run BtReceiver, press PAIR, collect audio, try transport controls
#include "/home/claude/mpcb/plugins/Melt Box/src/bt_receiver.h"
#include <cstdio>
#include <thread>
int main(int argc, char** argv) {
    setvbuf(stdout, nullptr, _IONBF, 0); int dur = argc > 1 ? atoi(argv[1]) : 9000;
    meltbox::BtReceiver rx; rx.start();
    std::vector<float> got; float buf[4096];
    int lastStatus = -1; std::string lastText;
    for (int ms = 0; ms < dur; ms += 10) {
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
        if (ms == 1500) { printf("[%5d] -> PAIR\n", ms); rx.pair(); }
        if (ms == 6500) { printf("[%5d] -> NEXT\n", ms); rx.next(); }
        if (ms == 7500) { printf("[%5d] -> PLAY/PAUSE\n", ms); rx.playPause(); }
        std::string t = rx.statusText();
        if (t != lastText) { printf("[%5d] status: %s | title '%s' artist '%s' vol %d\n", ms, t.c_str(), rx.title().c_str(), rx.artist().c_str(), rx.phoneVolume()); lastText = t; }
        size_t n = rx.available(); while (n) { size_t k = std::min<size_t>(n, 2048); rx.read(buf, k); got.insert(got.end(), buf, buf + 2 * k); n -= k; }
    }
    printf("final title '%s' artist '%s', received %.2f s of audio at %d Hz\n", rx.title().c_str(), rx.artist().c_str(), got.size() / 2.0 / rx.sourceRate(), rx.sourceRate());
    rx.stop();
    FILE* f = fopen("rx.raw", "wb"); fwrite(got.data(), 4, got.size(), f); fclose(f);
}
