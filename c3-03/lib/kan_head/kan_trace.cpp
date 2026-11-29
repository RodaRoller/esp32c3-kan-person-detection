#include "kan_trace.h"

#include <array>
#include <cstdarg>
#include <cstdio>

namespace kan {
namespace trace {

namespace {

// Appends formatted text to a fixed buffer and remembers if anything did not fit.
class LineWriter {
public:
    LineWriter(char* buf, std::size_t cap) : buf_(buf), cap_(cap), len_(0), overflow_(cap == 0) {
        if (cap_ > 0) {
            buf_[0] = '\0';
        }
    }

    void append(const char* fmt, ...) {
        if (overflow_) {
            return;
        }
        va_list args;
        va_start(args, fmt);
        const int n = std::vsnprintf(buf_ + len_, cap_ - len_, fmt, args);
        va_end(args);
        if (n < 0 || static_cast<std::size_t>(n) >= cap_ - len_) {
            overflow_ = true;
            return;
        }
        len_ += static_cast<std::size_t>(n);
    }

    // At least 9 significant digits: enough to reproduce any float32 exactly.
    void number(float v) { append("%.9g", static_cast<double>(v)); }

    template <std::size_t N>
    void array(const char* key, const std::array<float, N>& values) {
        append(",\"%s\":[", key);
        for (std::size_t n = 0; n < N; ++n) {
            if (n > 0) {
                append(",");
            }
            number(values[n]);
        }
        append("]");
    }

    std::size_t length() const { return overflow_ ? 0 : len_; }

private:
    char* buf_;
    std::size_t cap_;
    std::size_t len_;
    bool overflow_;
};

}  // namespace

std::size_t format_ok(char* buf, std::size_t cap, const char* id, const head::Trace& t) {
    LineWriter w(buf, cap);
    w.append("{\"id\":\"%s\",\"status\":\"ok\"", id);
    w.array("h1", t.h1);
    w.array("h2", t.h2);
    w.array("h3", t.h3);
    w.array("logits", t.logits);
    w.append(",\"d\":");
    w.number(t.d);
    w.append(",\"decision\":\"%s\"}", t.decision == head::Decision::person ? "person" : "no_person");
    return w.length();
}

std::size_t format_reject(char* buf, std::size_t cap, const char* id) {
    LineWriter w(buf, cap);
    w.append("{\"id\":\"%s\",\"status\":\"reject\"}", id);
    return w.length();
}

}  // namespace trace
}  // namespace kan
