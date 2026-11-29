// C3-03 firmware: runs the KAN/LUT head on the generated vectors and prints one JSON line per vector.
// Same engine and same trace format as the PC harness (pc/main_pc.cpp).
// Serial: USB Serial/JTAG at 115200 (ARDUINO_USB_MODE=1, ARDUINO_USB_CDC_ON_BOOT=1).
// Send any character on the serial monitor to run the vectors again.
#include <Arduino.h>
#include <esp_arduino_version.h>

#include <array>

#include "kan_head.h"
#include "kan_tables.h"
#include "kan_trace.h"
#include "kan_vectors.h"

namespace {

static_assert(kan_data::VECTOR_DIM == kan::head::W0, "vectors: wrong number of features");

// Buffers outside the stack (.bss), so the stack measure below is the engine's own.
// Activations: x (256 B) + Trace (h1..logits, d, decision: 208 B). Trace line: 1 KB, test firmware only.
std::array<float, kan::head::W0> g_x;
kan::head::Trace g_trace;
char g_line[kan::trace::LINE_CAP];

void print_boot_info() {
    Serial.printf("C3-03 BOOT | %s | %lu MHz | flash=%lu B | Arduino=%d.%d.%d | IDF=%s | GCC=%s\n",
                  ESP.getChipModel(), static_cast<unsigned long>(ESP.getCpuFreqMHz()),
                  static_cast<unsigned long>(ESP.getFlashChipSize()), ESP_ARDUINO_VERSION_MAJOR,
                  ESP_ARDUINO_VERSION_MINOR, ESP_ARDUINO_VERSION_PATCH, ESP.getSdkVersion(), __VERSION__);

    const char* bad = nullptr;
    const std::size_t n_bad = kan::head::check_tables(bad);
    Serial.printf("C3-03 MODEL %s | tables %lu B in flash | %lu arrays | CRC %s%s%s\n", kan::head::model_id(),
                  static_cast<unsigned long>(kan::head::table_bytes()),
                  static_cast<unsigned long>(kan_data::N_TABLES), n_bad == 0 ? "ok" : "MISMATCH",
                  n_bad == 0 ? "" : " first=", n_bad == 0 ? "" : bad);
}

void run_vectors() {
    Serial.println("C3-03 TRACE BEGIN");
    for (std::size_t n = 0; n < kan_data::N_VECTORS; ++n) {
        for (std::size_t i = 0; i < kan::head::W0; ++i) {
            g_x[i] = kan_data::VECTOR_X[n * kan_data::VECTOR_DIM + i];
        }
        const char* id = kan_data::VECTOR_IDS[n];
        std::size_t len;
        if (kan::head::forward(g_x, g_trace) == kan::head::Status::ok) {
            len = kan::trace::format_ok(g_line, sizeof g_line, id, g_trace);
        } else {
            len = kan::trace::format_reject(g_line, sizeof g_line, id);
        }
        if (len == 0) {
            Serial.printf("C3-03 ERROR line too long for %s\n", id);
            continue;
        }
        Serial.write(reinterpret_cast<const uint8_t*>(g_line), len);
        Serial.write('\n');
    }
    Serial.println("C3-03 TRACE END");

    // ESP-IDF reports the stack high-water mark in bytes (StackType_t is 8 bits).
    Serial.printf("C3-03 MEM stack_free_min=%lu B | heap_free=%lu B | heap_free_min=%lu B | heap_size=%lu B\n",
                  static_cast<unsigned long>(uxTaskGetStackHighWaterMark(nullptr)),
                  static_cast<unsigned long>(ESP.getFreeHeap()), static_cast<unsigned long>(ESP.getMinFreeHeap()),
                  static_cast<unsigned long>(ESP.getHeapSize()));
}

}  // namespace

void setup() {
    Serial.begin(115200);
    delay(1500);  // leave time to the serial monitor to attach
    print_boot_info();
    run_vectors();
}

void loop() {
    if (Serial.available() > 0) {
        while (Serial.available() > 0) {
            Serial.read();
        }
        run_vectors();
    }
    delay(50);
}
