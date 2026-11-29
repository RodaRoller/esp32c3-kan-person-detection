// One JSON line per vector, in the format read by verify_trace.py.
#ifndef KAN_TRACE_H
#define KAN_TRACE_H

#include <cstddef>

#include "kan_head.h"

namespace kan {
namespace trace {

// Longest line: 51 floats of at most 15 characters with "%.9g", keys and id. 1 KB leaves margin.
constexpr std::size_t LINE_CAP = 1024;

// Each function writes a line without the final newline and returns its length,
// or 0 if the line does not fit in cap.
std::size_t format_ok(char* buf, std::size_t cap, const char* id, const head::Trace& t);
std::size_t format_reject(char* buf, std::size_t cap, const char* id);

}  // namespace trace
}  // namespace kan

#endif  // KAN_TRACE_H
