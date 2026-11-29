// Unit checks of the engine pieces, run on the PC before the full trace.
//  1. half_to_float against an independent implementation, on all 65,536 bit patterns.
//  2. locate() at the grid boundaries fixed by contract v2 (C3-02 r2, §6.2-6.3).
//  3. CRC-32 of the generated tables.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "kan_engine.h"
#include "kan_head.h"
#include "kan_tables.h"

namespace {

int g_failures = 0;

void check(bool ok, const char* what) {
    std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) {
        ++g_failures;
    }
}

std::uint32_t bits_of(float f) {
    std::uint32_t b;
    std::memcpy(&b, &f, sizeof b);
    return b;
}

// Independent reference: value = (-1)^s * m * 2^(e-25) with the implicit bit, or m * 2^-24 if subnormal.
float half_reference(std::uint16_t h) {
    const int exp = (h >> 10) & 0x1F;
    const int mant = h & 0x3FF;
    const float sign = (h & 0x8000) ? -1.0f : 1.0f;
    if (exp == 0x1F) {
        return mant == 0 ? sign * INFINITY : NAN;
    }
    if (exp == 0) {
        return sign * std::ldexp(static_cast<float>(mant), -24);
    }
    return sign * std::ldexp(static_cast<float>(mant + 1024), exp - 25);
}

void test_half() {
    int mismatches = 0;
    for (std::uint32_t h = 0; h <= 0xFFFFu; ++h) {
        const float a = kan::half_to_float(static_cast<std::uint16_t>(h));
        const float b = half_reference(static_cast<std::uint16_t>(h));
        const bool same = std::isnan(b) ? std::isnan(a) : bits_of(a) == bits_of(b);
        if (!same) {
            ++mismatches;
        }
    }
    check(mismatches == 0, "half_to_float: 65536 bit patterns, subnormals included");
    check(kan::half_to_float(0x3C00) == 1.0f && kan::half_to_float(0x0001) == std::ldexp(1.0f, -24) &&
              kan::half_to_float(0x7BFF) == 65504.0f,
          "half_to_float: 1.0, smallest subnormal, largest finite");
}

void test_locate() {
    const float (&t)[kan::K + 1] = kan_data::L0_KNOTS;
    const float x_max = t[kan::K];

    kan::GridPos p = kan::locate(t, t[0]);
    check(p.in_domain && p.k == 0 && p.r0 == 0 && p.w == 0.0f, "x = t_0 (-2.2): segment 0, first sample");

    p = kan::locate(t, t[5]);
    check(p.in_domain && p.k == 5 && p.r0 == 0 && p.w == 0.0f, "x = t_5: a knot belongs to the segment on its right");

    p = kan::locate(t, x_max);
    check(p.in_domain && p.k == kan::K - 1 && p.r0 == kan::L - 1 && p.r1 == kan::L - 1 && p.w == 0.0f,
          "x = t_K (2.2): last segment, u = 1, last sample (closed domain)");

    p = kan::locate(t, std::nextafter(x_max, INFINITY));
    check(!p.in_domain, "x just above 2.2: out of domain");

    p = kan::locate(t, std::nextafter(t[0], -INFINITY));
    check(!p.in_domain, "x just below -2.2: out of domain");

    const float mid = 0.5f * (t[3] + t[4]);
    p = kan::locate(t, mid);
    check(p.in_domain && p.k == 3 && p.r0 == 7 && p.r1 == 8, "midpoint of segment 3: samples 7 and 8");
}

void test_tables() {
    const char* bad = nullptr;
    const std::size_t n_bad = kan::head::check_tables(bad);
    check(n_bad == 0, "CRC-32 of the 28 generated tables");
    std::size_t total = 0;
    for (std::size_t n = 0; n < kan_data::N_TABLES; ++n) {
        total += kan_data::TABLES[n].bytes;
    }
    check(total == kan_data::TABLE_BYTES && total == 479040u, "table bytes = 479,040 (C3-02 r2, §7)");
}

}  // namespace

int main() {
    test_half();
    test_locate();
    test_tables();
    std::printf("%s (%d failures)\n", g_failures == 0 ? "ALL PASS" : "FAILURES", g_failures);
    return g_failures == 0 ? 0 : 1;
}
