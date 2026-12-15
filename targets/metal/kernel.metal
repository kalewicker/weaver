// Each z plane is an independent batch case. Padded x/y lanes never access memory.
kernel void advance(device const uchar* old [[buffer(0)]],
                    device uchar* next [[buffer(1)]],
                    uint3 pos [[thread_position_in_grid]]) {
    if (pos.x >= W || pos.y >= H) return;
    const int x = int(pos.x), y = int(pos.y), base = int(pos.z) * W * H;
    int count = 0;
    for (int dy = -1; dy <= 1; ++dy) {
        int b = row(y + dy);
        if (b < 0) continue;
        for (int dx = -1; dx <= 1; ++dx) {
            int a = col(x + dx);
            if (a >= 0 && (dx || dy)) count += old[base + b * W + a];
        }
    }
    int i = base + y * W + x;
    next[i] = rules[9 * old[i] + count];
}
