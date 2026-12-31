#include "frame.h"
#include <cassert>
#include <fcntl.h>
#include <vector>

using namespace panther::nv12queue;

int main()
{
    std::vector<uint8_t> source(Bytes);
    for (size_t i = 0; i < Bytes; ++i) source[i] = uint8_t(i * 3 + i / Width);
    const Layout tight {{0, Width}, {Width * Height, Width}};
    std::vector<uint8_t> output(Bytes);
    assert(tight.Transfer(output.data(), Bytes, source.data(), Bytes, false));
    assert(output == source);
    assert(!tight.Valid(Bytes - 1));
    const Layout padded {{16, 704}, {16 + 704 * Height + 64, 768}};
    output.assign(padded.uv.offset + 768 * Height / 2 + 8, 0xee);
    assert(padded.Transfer(output.data(), output.size(), source.data(), Bytes, false));
    assert(padded.Transfer(output.data(), output.size(), source.data(), Bytes, true));
    assert(output.front() == 0xee && output.back() == 0xee);
    for (int i = 0; i < Height + Height / 2; ++i) {
        auto p = i < Height ? padded.y : padded.uv;
        auto start = p.offset + p.pitch * (i % Height);
        assert(std::memcmp(output.data() + start, source.data() + i * Width, Width) == 0);
        assert(output[start + Width] == 0xee && output[start - 1] == 0xee);
    }
    output[padded.uv.offset]++;
    assert(!padded.Transfer(output.data(), output.size(), source.data(), Bytes, true));
    assert(padded.Transfer(output.data(), output.size(), source.data(), Bytes, false, true));
    for (size_t i = 0; i < Height; ++i)
        assert(!memcmp(output.data() + padded.y.offset + i * padded.y.pitch, source.data() + i * Width, Width));
    for (size_t i = 0; i < Height / 2; ++i) {
        auto row = output.data() + padded.uv.offset + i * padded.uv.pitch;
        for (size_t x = 0; x < Width; ++x)
            assert(row[x] == source[(Height + i) * Width + (x ^ 1)]);
        assert(row[-1] == 0xee && row[Width] == 0xee);
    }
    assert(!padded.Transfer(output.data(), output.size(), source.data(), Bytes, true));
    const auto saved = output;
    for (Plane uv : {Plane{0, Width}, Plane{Width * Height, Width - 1},
        Plane{UINT64_MAX - 1, Width}, Plane{Width * Height, UINT32_MAX}}) {
        Layout bad {tight.y, uv};
        assert(!bad.Transfer(output.data(), output.size(), source.data(), Bytes, false));
    }
    assert(!tight.Transfer(output.data(), output.size(), source.data(), Bytes - 1, false));
    assert(!tight.Transfer(output.data(), output.size(), nullptr, Bytes, false));
    assert(saved == output);
    assert(WaitAndClose(-1) && !WaitAndClose(-2));
    for (int i = 0; i < 3; ++i) {
        int pipes[2];
        assert(pipe(pipes) == 0);
        if (i == 1) assert(write(pipes[1], "x", 1) == 1);
        if (i == 2) close(pipes[1]);
        assert(WaitAndClose(pipes[0], 5) == (i == 1));
        assert(fcntl(pipes[0], F_GETFD) == -1 && errno == EBADF);
        if (i != 2) close(pipes[1]);
    }
}
