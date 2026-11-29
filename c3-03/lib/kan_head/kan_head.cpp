// Binds the generated tables (kan_tables.h) to the generic engine (kan_engine.h).
// This is the only translation unit that includes kan_tables.h next to the engine.
#include "kan_head.h"

#include <cmath>

#include "kan_engine.h"
#include "kan_tables.h"

namespace kan {
namespace head {

namespace kd = kan_data;  

namespace {

// The generated data must match the contract of the engine and the declared topology.
static_assert(kd::K == K && kd::L == L, "tables: K or L differ from contract v2");
static_assert(kd::N_LAYERS == 4, "tables: the head has 4 layers");
static_assert(kd::L0_IN == W0 && kd::L0_OUT == W1, "tables: layer 0 is not 64 -> 24");
static_assert(kd::L1_IN == W1 && kd::L1_OUT == W2, "tables: layer 1 is not 24 -> 16");
static_assert(kd::L2_IN == W2 && kd::L2_OUT == W3, "tables: layer 2 is not 16 -> 8");
static_assert(kd::L3_IN == W3 && kd::L3_OUT == W4, "tables: layer 3 is not 8 -> 2");

// Each Layer holds references to the arrays in flash; a size mismatch is a compile error.
const Layer<W0, W1> LAYER0 = {kd::L0_KNOTS, kd::L0_Q, kd::L0_SCALE_F16, kd::L0_YMIN_F16,
                              kd::L0_COEF_BASE, kd::L0_COEF_SPLINE, kd::L0_COEF_OUT};
const Layer<W1, W2> LAYER1 = {kd::L1_KNOTS, kd::L1_Q, kd::L1_SCALE_F16, kd::L1_YMIN_F16,
                              kd::L1_COEF_BASE, kd::L1_COEF_SPLINE, kd::L1_COEF_OUT};
const Layer<W2, W3> LAYER2 = {kd::L2_KNOTS, kd::L2_Q, kd::L2_SCALE_F16, kd::L2_YMIN_F16,
                              kd::L2_COEF_BASE, kd::L2_COEF_SPLINE, kd::L2_COEF_OUT};
const Layer<W3, W4> LAYER3 = {kd::L3_KNOTS, kd::L3_Q, kd::L3_SCALE_F16, kd::L3_YMIN_F16,
                              kd::L3_COEF_BASE, kd::L3_COEF_SPLINE, kd::L3_COEF_OUT};

}  // namespace

Status forward(const std::array<float, W0>& x, Trace& t) {
    for (std::size_t i = 0; i < W0; ++i) {
        if (!std::isfinite(x[i])) {
            return Status::reject;  // declared deviation from the reference (C3-02 r2, §6.4)
        }
    }
    layer_forward(LAYER0, x, t.h1);  // the output of a layer goes straight into the next one
    layer_forward(LAYER1, t.h1, t.h2);
    layer_forward(LAYER2, t.h2, t.h3);
    layer_forward(LAYER3, t.h3, t.logits);
    t.d = t.logits[1] - t.logits[0];
    t.decision = (t.d > 0.0f) ? Decision::person : Decision::no_person;
    return Status::ok;
}

std::size_t check_tables(const char*& first_bad) {
    std::size_t bad = 0;
    first_bad = nullptr;
    for (std::size_t n = 0; n < kd::N_TABLES; ++n) {
        const kd::TableInfo& table = kd::TABLES[n];
        if (crc32(table.data, table.bytes) != table.crc32) {
            if (bad == 0) {
                first_bad = table.name;
            }
            ++bad;
        }
    }
    return bad;
}

const char* model_id() { return kd::MODEL_ID; }
std::size_t table_bytes() { return kd::TABLE_BYTES; }

}  // namespace head
}  // namespace kan
