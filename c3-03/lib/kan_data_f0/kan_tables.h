// GENERATED FILE - do not edit. Produced by c3-03/tools/gen_headers.py.
// Model: F0. Export: lut-kan v2 (contract C3-02 r2).
// Sources (SHA-256):
//   layer0.npz  41717b5aa8ddedaeac532a496597b172dcfed67a41f74c3d38e2e63456051252
//   layer1.npz  45cde91382d7af4ed1a282dd090e09be5a112788bf57234b970a6cf7b2e0b2ea
//   layer2.npz  e5796676cbb189b2ff8ca29f3be5823b42d5148502ea85ad4c1afd4333bf767d
//   layer3.npz  c2dee45065780da88227072d2e673e659eab16a44242381d0ee97c409cc86e4a
//   reference_vectors.json  45de23c5e712379909bf4d979abca2403e27ebd3a998033da3f40a96179a4729
// Edges reordered from export order e = j*IN + i to [i][j] (input-major).

#ifndef KAN_TABLES_H
#define KAN_TABLES_H

#include <cstddef>
#include <cstdint>

namespace kan_data {

constexpr const char* MODEL_ID = "F0";
constexpr std::size_t N_LAYERS = 4;
constexpr std::size_t K = 11;  // segments per edge
constexpr std::size_t L = 16;  // samples per segment, both ends included
constexpr std::size_t TABLE_BYTES = 479040;  // all arrays below

// Layer 0: 64 -> 24
constexpr std::size_t L0_IN = 64;
constexpr std::size_t L0_OUT = 24;
extern const float L0_KNOTS[K + 1];  // [t], shared by every edge of the layer
extern const std::uint8_t L0_Q[L0_IN * L0_OUT * K * L];  // [i][j][k][r], index ((i*OUT + j)*K + k)*L + r
extern const std::uint16_t L0_SCALE_F16[L0_IN * L0_OUT * K];  // [i][j][k], FP16 bit patterns
extern const std::uint16_t L0_YMIN_F16[L0_IN * L0_OUT * K];  // [i][j][k], FP16 bit patterns
extern const float L0_COEF_BASE[L0_IN * L0_OUT];  // [i][j], pykan scale_base (w_b)
extern const float L0_COEF_SPLINE[L0_IN * L0_OUT];  // [i][j], pykan scale_sp (w_s)
extern const float L0_COEF_OUT[L0_IN * L0_OUT];  // [i][j], pykan mask (m)

// Layer 1: 24 -> 16
constexpr std::size_t L1_IN = 24;
constexpr std::size_t L1_OUT = 16;
extern const float L1_KNOTS[K + 1];  // [t], shared by every edge of the layer
extern const std::uint8_t L1_Q[L1_IN * L1_OUT * K * L];  // [i][j][k][r], index ((i*OUT + j)*K + k)*L + r
extern const std::uint16_t L1_SCALE_F16[L1_IN * L1_OUT * K];  // [i][j][k], FP16 bit patterns
extern const std::uint16_t L1_YMIN_F16[L1_IN * L1_OUT * K];  // [i][j][k], FP16 bit patterns
extern const float L1_COEF_BASE[L1_IN * L1_OUT];  // [i][j], pykan scale_base (w_b)
extern const float L1_COEF_SPLINE[L1_IN * L1_OUT];  // [i][j], pykan scale_sp (w_s)
extern const float L1_COEF_OUT[L1_IN * L1_OUT];  // [i][j], pykan mask (m)

// Layer 2: 16 -> 8
constexpr std::size_t L2_IN = 16;
constexpr std::size_t L2_OUT = 8;
extern const float L2_KNOTS[K + 1];  // [t], shared by every edge of the layer
extern const std::uint8_t L2_Q[L2_IN * L2_OUT * K * L];  // [i][j][k][r], index ((i*OUT + j)*K + k)*L + r
extern const std::uint16_t L2_SCALE_F16[L2_IN * L2_OUT * K];  // [i][j][k], FP16 bit patterns
extern const std::uint16_t L2_YMIN_F16[L2_IN * L2_OUT * K];  // [i][j][k], FP16 bit patterns
extern const float L2_COEF_BASE[L2_IN * L2_OUT];  // [i][j], pykan scale_base (w_b)
extern const float L2_COEF_SPLINE[L2_IN * L2_OUT];  // [i][j], pykan scale_sp (w_s)
extern const float L2_COEF_OUT[L2_IN * L2_OUT];  // [i][j], pykan mask (m)

// Layer 3: 8 -> 2
constexpr std::size_t L3_IN = 8;
constexpr std::size_t L3_OUT = 2;
extern const float L3_KNOTS[K + 1];  // [t], shared by every edge of the layer
extern const std::uint8_t L3_Q[L3_IN * L3_OUT * K * L];  // [i][j][k][r], index ((i*OUT + j)*K + k)*L + r
extern const std::uint16_t L3_SCALE_F16[L3_IN * L3_OUT * K];  // [i][j][k], FP16 bit patterns
extern const std::uint16_t L3_YMIN_F16[L3_IN * L3_OUT * K];  // [i][j][k], FP16 bit patterns
extern const float L3_COEF_BASE[L3_IN * L3_OUT];  // [i][j], pykan scale_base (w_b)
extern const float L3_COEF_SPLINE[L3_IN * L3_OUT];  // [i][j], pykan scale_sp (w_s)
extern const float L3_COEF_OUT[L3_IN * L3_OUT];  // [i][j], pykan mask (m)

// Integrity data: the firmware recomputes each CRC-32 (zlib polynomial) from flash.
struct TableInfo {
    const char* name;
    const void* data;
    std::size_t bytes;
    std::uint32_t crc32;
};
constexpr std::size_t N_TABLES = 28;
extern const TableInfo TABLES[N_TABLES];

}  // namespace kan_data

#endif  // KAN_TABLES_H
