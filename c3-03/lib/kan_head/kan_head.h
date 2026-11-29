// KAN/LUT head of C3-03: topology 64 -> 24 -> 16 -> 8 -> 2 on precomputed features.
// Declared topology of the port (C3-02 r2, §8); the generated tables must match it at compile time.
#ifndef KAN_HEAD_H
#define KAN_HEAD_H

#include <array>
#include <cstddef>

namespace kan {
namespace head {

constexpr std::size_t W0 = 64;  // input features
constexpr std::size_t W1 = 24;  // h1
constexpr std::size_t W2 = 16;  // h2
constexpr std::size_t W3 = 8;   // h3
constexpr std::size_t W4 = 2;   // logits [no_person, person]

enum class Status { ok, reject };
enum class Decision { no_person, person };

// Output of every layer, kept for the layer-by-layer comparison with Python.
struct Trace {
    std::array<float, W1> h1;
    std::array<float, W2> h2;
    std::array<float, W3> h3;
    std::array<float, W4> logits;
    float d;            // margin z1 - z0
    Decision decision;  // person only if d > 0; a tie gives no_person
};

// Rejects any non-finite input (NaN, +Inf, -Inf) before inference; t is then left unchanged.
Status forward(const std::array<float, W0>& x, Trace& t);

// Recomputes the CRC-32 of every generated table. Returns the number of tables that differ;
// first_bad receives the name of the first one (or nullptr).
std::size_t check_tables(const char*& first_bad);

const char* model_id();
std::size_t table_bytes();

}  // namespace head
}  // namespace kan

#endif  // KAN_HEAD_H
