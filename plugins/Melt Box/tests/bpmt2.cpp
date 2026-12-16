#include "/home/claude/mpcb/plugins/Melt Box/src/beat.h"
#include <cstdio>
#include <vector>
#include <cstdlib>
int main(int argc, char** argv) {
    FILE* f = fopen(argv[1], "rb"); std::vector<float> x; float v; while (fread(&v, 4, 1, f) == 1) x.push_back(v); fclose(f);
    double sr = atof(argv[2]); double win = atof(argv[3]); meltbox::BeatFinder bf;
    for (double t = win; t <= x.size() / sr + 1e-9; t += 1.37) {
        size_t n = (size_t)(win * sr), e = (size_t)(t * sr);
        auto bi = bf.analyse(x.data() + e - n, n, sr);
        // absolute positions: last beat and downbeat (seconds)
        double lb = (e - n + bi.lastBeat) / sr, db = lb - bi.barPhase * bi.beatLen / sr;
        printf("%.3f %.5f %.5f %.2f\n", bi.bpm, lb, db, bi.confidence);
    }
}
