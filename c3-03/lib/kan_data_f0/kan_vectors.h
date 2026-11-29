// GENERATED FILE - do not edit. Produced by c3-03/tools/gen_headers.py.
// Model: F0. Export: lut-kan v2 (contract C3-02 r2).
// Sources (SHA-256):
//   layer0.npz  41717b5aa8ddedaeac532a496597b172dcfed67a41f74c3d38e2e63456051252
//   layer1.npz  45cde91382d7af4ed1a282dd090e09be5a112788bf57234b970a6cf7b2e0b2ea
//   layer2.npz  e5796676cbb189b2ff8ca29f3be5823b42d5148502ea85ad4c1afd4333bf767d
//   layer3.npz  c2dee45065780da88227072d2e673e659eab16a44242381d0ee97c409cc86e4a
//   reference_vectors.json  45de23c5e712379909bf4d979abca2403e27ebd3a998033da3f40a96179a4729
// Edges reordered from export order e = j*IN + i to [i][j] (input-major).

#ifndef KAN_VECTORS_H
#define KAN_VECTORS_H

#include <cstddef>

namespace kan_data {

constexpr std::size_t N_VECTORS = 14;
constexpr std::size_t VECTOR_DIM = 64;
extern const char* const VECTOR_IDS[N_VECTORS];
extern const float VECTOR_X[N_VECTORS * VECTOR_DIM];  // [n][i]

}  // namespace kan_data

#endif  // KAN_VECTORS_H
