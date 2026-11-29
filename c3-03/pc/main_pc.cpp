// PC harness: runs the head on every generated vector and writes one JSON line per vector.
// Usage: kan_pc <trace.jsonl>   (without an argument the trace goes to stdout)
// The program writes the file itself: on Windows, redirecting with ">" in PowerShell 5.1 produces UTF-16.
#include <array>
#include <cstdio>

#include "kan_head.h"
#include "kan_trace.h"
#include "kan_vectors.h"

namespace {

// Same buffers as the firmware, outside the stack.
std::array<float, kan::head::W0> g_x;
kan::head::Trace g_trace;
char g_line[kan::trace::LINE_CAP];

}  // namespace

int main(int argc, char** argv) {
    using namespace kan;
    static_assert(kan_data::VECTOR_DIM == head::W0, "vectors: wrong number of features");

    const char* bad_table = nullptr;
    const std::size_t n_bad = head::check_tables(bad_table);
    std::fprintf(stderr, "model %s, tables %lu B, CRC %s\n", head::model_id(),
                 static_cast<unsigned long>(head::table_bytes()), n_bad == 0 ? "ok" : "MISMATCH");
    if (n_bad != 0) {
        std::fprintf(stderr, "first corrupted table: %s\n", bad_table);
        return 1;
    }

    std::FILE* out = (argc > 1) ? std::fopen(argv[1], "wb") : stdout;
    if (out == nullptr) {
        std::fprintf(stderr, "cannot open %s\n", argv[1]);
        return 1;
    }

    std::size_t n_ok = 0;
    std::size_t n_reject = 0;
    for (std::size_t n = 0; n < kan_data::N_VECTORS; ++n) {
        for (std::size_t i = 0; i < head::W0; ++i) {
            g_x[i] = kan_data::VECTOR_X[n * kan_data::VECTOR_DIM + i];
        }
        const char* id = kan_data::VECTOR_IDS[n];
        std::size_t len;
        if (head::forward(g_x, g_trace) == head::Status::ok) {
            len = trace::format_ok(g_line, sizeof g_line, id, g_trace);
            ++n_ok;
        } else {
            len = trace::format_reject(g_line, sizeof g_line, id);
            ++n_reject;
        }
        if (len == 0) {
            std::fprintf(stderr, "%s: line longer than %lu B\n", id, static_cast<unsigned long>(sizeof g_line));
            return 1;
        }
        std::fwrite(g_line, 1, len, out);
        std::fputc('\n', out);
    }
    if (out != stdout) {
        std::fclose(out);
    }
    std::fprintf(stderr, "%lu vectors: %lu ok, %lu rejected\n", static_cast<unsigned long>(kan_data::N_VECTORS),
                 static_cast<unsigned long>(n_ok), static_cast<unsigned long>(n_reject));
    return 0;
}
