from hashlib import sha256
from pathlib import Path

EXPECTED = "c0c2eac6c289a928a6818105dba0fbfb0b0408def1317cd5f196ae3bf89f6ba7"


def neighbors(cell, width, height, mode, orthogonal=False):
    x, y = cell
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == dy == 0 or (orthogonal and dx and dy):
                continue
            a, b = x + dx, y + dy
            if mode & 1:
                a %= width
            if mode & 2:
                b %= height
            if 0 <= a < width and 0 <= b < height:
                yield a, b


def advance(live, w, h, mode):
    result = set()
    for y in range(h):
        for x in range(w):
            cell = (x, y)
            n = sum(p in live for p in neighbors(cell, w, h, mode))
            if n == 3 or (n == 2 and cell in live):
                result.add(cell)
    return result


def components(live, w, h, mode):
    left = set(live)
    count = 0
    while left:
        todo = [left.pop()]
        count += 1
        while todo:
            for p in neighbors(todo.pop(), w, h, mode, orthogonal=True):
                if p in left:
                    left.remove(p)
                    todo.append(p)
    return count


def mask(live, w):
    return sum(1 << (x + w * y) for x, y in live)


data = bytearray()
for mode in range(4):
    for input_mask in range(512):
        cells = {(i % 3, i // 3) for i in range(9) if input_mask & (1 << i)}
        successor = advance(cells, 3, 3, mode)
        data.extend(mask(successor, 3).to_bytes(2, "little"))
        data.append(components(cells, 3, 3, mode))

digest = sha256(data).hexdigest()
if len(data) != 6144 or digest != EXPECTED:
    raise RuntimeError((len(data), digest))

start = {(4, 2), (0, 2), (1, 2)}
frames = [start]
for _ in range(2):
    frames.append(advance(frames[-1], 5, 5, 3))
if [mask(f, 5) for f in frames] != [19456, 33824, 19456]:
    raise RuntimeError("Unexpected trajectory")
for mode, expected in [(3, [1, 1, 1]), (2, [2, 1, 2])]:
    if [components(f, 5, 5, mode) for f in frames] != expected:
        raise RuntimeError("Unexpected component counts")
if advance(start, 5, 5, 2):
    raise RuntimeError("The motion edit should kill the oscillator")

Path("grid-3x3.bin").write_bytes(data)
print(len(data), digest)
