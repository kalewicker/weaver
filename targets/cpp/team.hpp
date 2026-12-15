#include <barrier>
#include <thread>
#include <vector>

// The calling thread owns partition zero. A second rendezvous makes all
// writes visible before the caller snapshots or exchanges buffer pointers.
class Team {
    const int count, cases;
    std::barrier<> gate;
    std::vector<std::thread> threads;
    const Byte* src = nullptr;
    Byte* dst = nullptr;

    void rows(int rank) {
        for (int i = 0; i < cases; ++i)
            step(src + cells*i, dst + cells*i, height*rank/count, height*(rank+1)/count);
    }
public:
    Team(int n, int batch): count(n), cases(batch), gate(n) {
        for (int i = 1; i < n; ++i) {
            threads.emplace_back([this, i] {
                for (;;) {
                    gate.arrive_and_wait();
                    if (!src) return;
                    rows(i);
                    gate.arrive_and_wait();
                }
            });
        }
    }
    void run(const Byte* old, Byte* next) {
        src = old;
        dst = next;
        gate.arrive_and_wait();
        rows(0);
        gate.arrive_and_wait();
    }
    ~Team() {
        src = nullptr;
        gate.arrive_and_wait();
        for (auto& thread : threads) thread.join();
    }
};
