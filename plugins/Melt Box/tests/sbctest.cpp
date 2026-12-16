#include "/home/claude/mpcb/plugins/Melt Box/src/sbc_decoder.h"
#include <cstdio>
#include <vector>
int main(int argc, char** argv) {
    FILE* f = fopen(argv[1], "rb"); std::vector<uint8_t> d; int c; while ((c = fgetc(f)) != EOF) d.push_back((uint8_t)c); fclose(f);
    meltbox::SbcDecoder dec; std::vector<float> out; float buf[256 * 2]; size_t pos = 0; int frames, bad = 0;
    while (pos < d.size()) {
        int n = dec.decode(d.data() + pos, (int)(d.size() - pos), buf, &frames);
        if (n <= 0) { ++pos; ++bad; continue; }
        out.insert(out.end(), buf, buf + frames * 2); pos += n;
    }
    f = fopen(argv[2], "wb"); fwrite(out.data(), 4, out.size(), f); fclose(f);
    fprintf(stderr, "rate %d ch %d skipped %d\n", dec.sampleRate(), dec.channels(), bad);
}
