// C3-03 firmware: runs the KAN/LUT head on the generated vectors and prints one JSON line per vector.
// Same engine and same trace format as the PC harness (pc/main_pc.cpp).
// Serial: USB Serial/JTAG at 115200 (ARDUINO_USB_MODE=1, ARDUINO_USB_CDC_ON_BOOT=1).
// Send any character on the serial monitor to run the vectors again.
// Every run starts with the CRC check of the tables: on a mismatch the run is aborted, at boot and on request.
#include <Arduino.h>
#include <esp_arduino_version.h>

#include <array>

#include "kan_head.h"
#include "kan_tables.h"
#include "kan_trace.h"
#include "kan_vectors.h"

namespace {

static_assert(kan_data::VECTOR_DIM == kan::head::W0, "vectors: wrong number of features");

// Static buffers (.bss), kept out of the stack so that the stack figure belongs to the code:
//   input  x            64 floats                          256 B
//   trace  h1..logits   50 floats + d + decision           208 B
//   json   output line  test firmware only               1,024 B
std::array<float, kan::head::W0> g_x;
kan::head::Trace g_trace;
char g_line[kan::trace::LINE_CAP];

#ifdef CONFIG_ARDUINO_LOOP_STACK_SIZE
constexpr unsigned long LOOP_STACK_BYTES = CONFIG_ARDUINO_LOOP_STACK_SIZE;  // stack of the Arduino loop task
#else
constexpr unsigned long LOOP_STACK_BYTES = 0;  // unknown in this core
#endif

unsigned long g_run = 0;

void print_boot_info() {
    Serial.printf("C3-03 BOOT | %s | %lu MHz | flash=%lu B | Arduino=%d.%d.%d | IDF=%s | GCC=%s\n",
                  ESP.getChipModel(), static_cast<unsigned long>(ESP.getCpuFreqMHz()),
                  static_cast<unsigned long>(ESP.getFlashChipSize()), ESP_ARDUINO_VERSION_MAJOR,
                  ESP_ARDUINO_VERSION_MINOR, ESP_ARDUINO_VERSION_PATCH, ESP.getSdkVersion(), __VERSION__);
    Serial.printf("C3-03 RAM static buffers | input=%lu B | trace=%lu B | json=%lu B | total=%lu B\n",
                  static_cast<unsigned long>(sizeof g_x), static_cast<unsigned long>(sizeof g_trace),
                  static_cast<unsigned long>(sizeof g_line),
                  static_cast<unsigned long>(sizeof g_x + sizeof g_trace + sizeof g_line));
}

// Recomputes the CRC-32 of every table in flash. Returns false on any mismatch.
bool tables_ok() {
    const char* bad = nullptr;
    const std::size_t n_bad = kan::head::check_tables(bad);
    if (n_bad != 0) {
        Serial.printf("C3-03 MODEL %s | tables %lu B | CRC MISMATCH in %lu of %lu arrays, first=%s\n",
                      kan::head::model_id(), static_cast<unsigned long>(kan::head::table_bytes()),
                      static_cast<unsigned long>(n_bad), static_cast<unsigned long>(kan_data::N_TABLES), bad);
        return false;
    }
    Serial.printf("C3-03 MODEL %s | tables %lu B in flash | %lu arrays | CRC ok\n", kan::head::model_id(),
                  static_cast<unsigned long>(kan::head::table_bytes()),
                  static_cast<unsigned long>(kan_data::N_TABLES));
    return true;
}

void print_memory() {
    const unsigned long stack_free_min = static_cast<unsigned long>(uxTaskGetStackHighWaterMark(nullptr));
    if (LOOP_STACK_BYTES > 0) {
        Serial.printf("C3-03 MEM stack size=%lu B | stack used max=%lu B | stack free min=%lu B\n",
                      LOOP_STACK_BYTES, LOOP_STACK_BYTES - stack_free_min, stack_free_min);
    } else {
        Serial.printf("C3-03 MEM stack free min=%lu B\n", stack_free_min);  // ESP-IDF reports bytes
    }
    Serial.printf("C3-03 MEM heap size=%lu B | heap free=%lu B | heap free min=%lu B\n",
                  static_cast<unsigned long>(ESP.getHeapSize()), static_cast<unsigned long>(ESP.getFreeHeap()),
                  static_cast<unsigned long>(ESP.getMinFreeHeap()));
}

void run_vectors() {
    ++g_run;
    if (!tables_ok()) {
        Serial.printf("C3-03 ABORT run=%lu | tables do not match the export, no vector computed\n", g_run);
        return;
    }
    Serial.printf("C3-03 TRACE BEGIN run=%lu\n", g_run);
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
    Serial.printf("C3-03 TRACE END run=%lu\n", g_run);
    print_memory();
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
