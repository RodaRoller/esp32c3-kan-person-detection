// KAN/LUT engine, contract v2 (lut-kan 0041397, C3-02 r2).
// Generic in the layer sizes; no Arduino dependency, so the same code runs on the PC and on the ESP32-C3.
// Every arithmetic step is float32 and follows lut_backend_reference.py / lut_math.py in the same order.
#ifndef KAN_ENGINE_H
#define KAN_ENGINE_H

#include <algorithm>  // std::upper_bound, std::min, std::max
#include <array>
#include <cmath>      // std::exp
#include <cstddef>    // std::size_t, std::ptrdiff_t
#include <cstdint>
#include <cstring>    // std::memcpy
#include <iterator>   // std::begin, std::end

namespace kan {

constexpr std::size_t K = 11;  // segments per edge (12 knots: grid 5, k 3)
constexpr std::size_t L = 16;  // samples per segment, both ends included (pos = u * (L - 1))

// IEEE 754 half -> float. Exact for every half value, subnormals included
// (72 % of the F0 `scale` values are FP16 subnormals: flushing them to zero would erase the spline).
inline float half_to_float(std::uint16_t h) {
    const std::uint32_t sign = static_cast<std::uint32_t>(h & 0x8000u) << 16;
    const std::uint32_t exp = (h >> 10) & 0x1Fu;
    std::uint32_t mant = h & 0x3FFu;
    std::uint32_t bits;
    if (exp == 0x1Fu) {                     // Inf or NaN
        bits = sign | 0x7F800000u | (mant << 13);
    } else if (exp != 0) {                  // normal: rebias the exponent from 15 to 127
        bits = sign | ((exp + 112u) << 23) | (mant << 13);
    } else if (mant == 0) {                 // +0 or -0
        bits = sign;
    } else {                                // subnormal half -> normal float
        std::uint32_t e = 113;              // exponent of 2^-14, the smallest normal half, biased by 127
        while ((mant & 0x400u) == 0) {      // shift until the implicit leading 1 appears
            mant <<= 1;
            --e;
        }
        bits = sign | (e << 23) | ((mant & 0x3FFu) << 13);
    }
    float f;
    std::memcpy(&f, &bits, sizeof f);       // reinterpret the bits without undefined behaviour
    return f;
}

// SiLU(x) = x / (1 + e^-x), as lut_math.base_fn. Computed once per input, shared by its OUT edges.
inline float silu(float x) {
    return x / (1.0f + std::exp(-x));
}

// Where x falls in the LUT grid of a layer. It depends only on x and on the layer knots,
// so it is computed once per input and reused by every edge leaving that input.
struct GridPos {
    bool in_domain;  // closed domain [t_0, t_K]
    std::size_t k;   // segment, 0..K-1
    std::size_t r0;  // first sample, 0..L-1
    std::size_t r1;  // second sample, min(r0 + 1, L - 1)
    float w;         // interpolation weight of r1, in [0, 1]
};

inline GridPos locate(const float (&knots)[K + 1], float x) {
    const float x_min = knots[0];
    const float x_max = knots[K];
    GridPos p;
    p.in_domain = (x >= x_min) && (x <= x_max);

    // Clip for indexing only; the SiLU branch uses the unclipped x.
    const float xc = std::min(std::max(x, x_min), x_max);

    // k = searchsorted(knots, xc, side="right") - 1, limited to 0..K-1:
    // a knot belongs to the segment on its right, x_max closes the last segment.
    const std::ptrdiff_t first_greater =
        std::upper_bound(std::begin(knots), std::end(knots), xc) - std::begin(knots);
    const std::ptrdiff_t k_max = static_cast<std::ptrdiff_t>(K) - 1;
    p.k = static_cast<std::size_t>(std::min(std::max(first_greater - 1, std::ptrdiff_t(0)), k_max));

    const float x0 = knots[p.k];
    const float x1 = knots[p.k + 1];
    const float denom = std::max(x1 - x0, 1e-12f);
    const float u = std::min(std::max((xc - x0) / denom, 0.0f), 1.0f);

    const float pos = u * static_cast<float>(L - 1);
    p.r0 = std::min(static_cast<std::size_t>(pos), L - 1);  // pos >= 0: truncation is floor
    p.r1 = std::min(p.r0 + 1, L - 1);
    p.w = pos - static_cast<float>(p.r0);
    return p;
}

// One layer as references to the generated arrays. The sizes are part of the types:
// binding an array of the wrong length does not compile.
template <std::size_t IN, std::size_t OUT>
struct Layer {
    const float (&knots)[K + 1];
    const std::uint8_t (&q)[IN * OUT * K * L];         // [i][j][k][r]
    const std::uint16_t (&scale_f16)[IN * OUT * K];    // [i][j][k]
    const std::uint16_t (&ymin_f16)[IN * OUT * K];     // [i][j][k]
    const float (&coef_base)[IN * OUT];                // [i][j] w_b
    const float (&coef_spline)[IN * OUT];              // [i][j] w_s
    const float (&coef_out)[IN * OUT];                 // [i][j] m
};

// y_j = sum_i m_ij * (w_b,ij * SiLU(x_i) + w_s,ij * s_ij(x_i)), accumulated in float32
// with i outer and j inner: each y_j is summed over i in ascending order, as in the reference.
template <std::size_t IN, std::size_t OUT>
void layer_forward(const Layer<IN, OUT>& layer, const std::array<float, IN>& x, std::array<float, OUT>& y) {
    y.fill(0.0f);
    for (std::size_t i = 0; i < IN; ++i) {
        const float xi = x[i];
        const float base = silu(xi);
        const GridPos p = locate(layer.knots, xi);
        for (std::size_t j = 0; j < OUT; ++j) {
            const std::size_t e = i * OUT + j;  // edge index in the [i][j] layout
            float s = 0.0f;                     // out of domain: spline term is zero, SiLU stays
            if (p.in_domain) {
                const std::size_t m = e * K + p.k;  // metadata of segment k of edge e
                const float y_min = half_to_float(layer.ymin_f16[m]);
                const float scale = half_to_float(layer.scale_f16[m]);
                const float y0 = y_min + scale * static_cast<float>(layer.q[m * L + p.r0]);
                const float y1 = y_min + scale * static_cast<float>(layer.q[m * L + p.r1]);
                s = (1.0f - p.w) * y0 + p.w * y1;
            }
            y[j] += layer.coef_out[e] * (layer.coef_base[e] * base + layer.coef_spline[e] * s);
        }
    }
}

// CRC-32 with the zlib polynomial, bit by bit (no 1 KB table in flash). Used to check the tables.
inline std::uint32_t crc32(const void* data, std::size_t bytes) {
    const std::uint8_t* p = static_cast<const std::uint8_t*>(data);
    std::uint32_t crc = 0xFFFFFFFFu;
    for (std::size_t n = 0; n < bytes; ++n) {
        crc ^= p[n];
        for (int b = 0; b < 8; ++b) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return ~crc;
}

}  // namespace kan

#endif  // KAN_ENGINE_H
