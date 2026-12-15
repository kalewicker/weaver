// The emitter prepends constants, a rule table and axis lookups.
#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <utility>
#ifdef __APPLE__
#include <CommonCrypto/CommonDigest.h>
#else
#include <openssl/sha.h>
#endif

using Byte = unsigned char;
static constexpr int cells = width * height;

#ifndef GPU_WORKER
static void step(const Byte* old, Byte* next, int start = 0, int end = height) {
    for (int y = start; y < end; ++y) {
        for (int x = 0; x < width; ++x) {
            int count = 0;
            for (int dy = -1; dy <= 1; ++dy) {
                int b = row(y + dy);
                if (b < 0) continue;
                for (int dx = -1; dx <= 1; ++dx) {
                    int a = col(x + dx);
                    if (a >= 0 && (dx || dy)) count += old[b * width + a];
                }
            }
            int i = y * width + x;
            next[i] = rule[9 * old[i] + count];
        }
    }
}

#endif
// INSERT BACKEND

using Clock = std::chrono::steady_clock;
static long long ns(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
}

static void digest(const Byte* p, int n, char* hex) {
    Byte bytes[32];
#ifdef __APPLE__
    CC_SHA256(p, n, bytes);
#else
    SHA256(p, n, bytes);
#endif
    for (int i = 0; i < 32; ++i) std::snprintf(hex + i * 2, 3, "%02x", unsigned(bytes[i]));
}

// Accept only the host's canonical JSON wire format, with no paths or extras.
struct Cursor {
    const char *p, *end;
    void match(const char* s) {
        auto n = std::strlen(s);
        if (size_t(end - p) < n || std::memcmp(p, s, n)) throw 2;
        p += n;
    }
    int number() {
        if (p == end || *p < '0' || *p > '9') throw 2;
        int v;
        auto r = std::from_chars(p, end, v);
        if (r.ec != std::errc{} || (*p == '0' && r.ptr != p + 1)) throw 2;
        p = r.ptr;
        return v;
    }
};

static int execute() {
    auto entered = Clock::now();
    char buf[2048];
    size_t len = std::fread(buf, 1, sizeof buf, stdin);
    if (!std::feof(stdin) || std::ferror(stdin)) return 2;
    Cursor j{buf, buf + len};
    j.match("{\"budget\":128,\"build\":\""); j.match(build);
    j.match("\",\"cases\":"); int cases = j.number();
    j.match(",\"contract\":1,\"dynamics\":\""); j.match(dynamics);
    j.match("\",\"height\":"); if (j.number() != height) return 2;
    j.match(",\"initial\":"); int initial = j.number();
    j.match(",\"input\":\"");
    if (j.end - j.p < 64) return 2;
    const char* input = j.p;
    j.p += 64;
    j.match("\",\"recipe\":\""); j.match(recipe);
    j.match("\",\"steps\":"); int steps = j.number();
    if (steps > 128 || initial > 128 - steps) return 4;
    if (cases != 1 && !(cells == 9 && cases == 512 && steps == 1)) return 2;
    j.match(",\"target\":\""); j.match(target);
    j.match("\",\"ticks\":[");
    bool save[129]{};
    int last = -1;
    for (;;) {
        int t = j.number();
        if (t < initial || t > initial + steps || t <= last) return 2;
        save[t - initial] = true;
        last = t;
        if (j.p == j.end || *j.p != ',') break;
        j.match(",");
    }
    if (!save[0] || !save[steps]) return 2;
    j.match("],\"width\":");
    if (j.number() != width) return 2;
#ifdef THREADED
    j.match(",\"workers\":");
    int workers = j.number();
    if (workers < 1 || workers > 64) return 2;
#else
    constexpr int workers = 0;
#endif
    j.match("}");
    if (j.p != j.end) return 2;

    int n = cells * cases;
#ifdef GPU_WORKER
    GPU gpu(n);
    Byte *old = gpu.first(), *next = gpu.second();
#else
    static Byte a[cells == 9 ? cells * 512 : cells], b[sizeof a];
    Byte *old = a, *next = b;
#ifdef THREADED
    Team team(workers, cases);
#endif
#endif
    auto setup = ns(entered);
    auto loading = Clock::now();
    auto f = std::fopen("input.bin", "rb");
    if (!f || std::fread(old, 1, n, f) != size_t(n) || std::fgetc(f) != EOF ||
        std::ferror(f) || std::fclose(f)) return 2;
    char hash[65];
    digest(old, n, hash);
    if (std::memcmp(input, hash, 64) || *std::max_element(old, old + n) > 1) return 2;

    auto load = ns(loading);
    auto start = Clock::now();
    long long compute = 0;
    std::printf("{\"build\":\"%s\",\"dynamics\":\"%s\",\"frames\":[", build, dynamics);
    for (int t = 0; t <= steps; ++t) {
        if (save[t]) {
            char name[32];
            std::snprintf(name, sizeof name, "%d.bin", initial + t);
            f = std::fopen(name, "wb");
            if (!f || std::fwrite(old, 1, n, f) != size_t(n) || std::fclose(f)) return 5;
            digest(old, n, hash);
            std::printf("%s{\"bytes\":%d,\"sha256\":\"%s\",\"tick\":%d}", t ? "," : "", n, hash, initial + t);
        }
        if (t == steps) break;
        auto tick = Clock::now();
#ifdef GPU_WORKER
        gpu.run(old, next, cases);
#elif defined(THREADED)
        team.run(old, next);
#else
        for (int i = 0; i < cases; ++i) step(old + cells * i, next + cells * i);
#endif
        std::swap(old, next);
        compute += ns(tick);
    }
    auto total = ns(start);
    std::printf("],\"micros\":%lld,\"status\":\"complete\",\"target\":\"%s\",\"workers\":%d,"
                "\"ns\":{\"setup\":%lld,\"input\":%lld,\"compute\":%lld,\"snapshot\":%lld}}",
                total/1000, target, workers, setup, load, compute, total-compute);
    return std::fflush(stdout) == 0 ? 0 : 5;
}

int main() {
    try {
#ifdef GPU_WORKER
        @autoreleasepool { return execute(); }
#else
        return execute();
#endif
    }
    catch (int status) { return status; }
    catch (...) { return 5; }
}
