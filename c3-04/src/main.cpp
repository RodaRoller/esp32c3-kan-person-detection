// C3-04 firmware: timing and memory of the KAN/LUT head on the ESP32-C3 (protocol: C3-04_protocollo.md).
// Same engine and data as C3-03 (../c3-03/lib). Nothing is measured at boot: the firmware prints READY every 2 s
// and starts a run for every character received, so run 1 starts with the serial monitor already attached
// and its memory figures are not affected by earlier runs. Each run prints:
//   META, PROTOCOL  device, clock, framework, identity of this binary (ELF SHA-256), protocol parameters
//   MODEL           CRC-32 of the tables in flash; a mismatch stops the run (ABORT)
//   TRACE           one JSON line per vector, for verify_trace.py: equivalence of this very binary
//   TIMER           overhead of esp_timer and validity of the cycle counter
//   TIMING          warm-up and timed rounds of head::forward(); samples printed after all measurements
//   RAM, MEM        static buffers, stack of the loop task, heap (minimum since boot)
//   STACK           stack used by head::forward() alone, measured in a dedicated task
// Every line ends with CRLF. Serial: USB Serial/JTAG at 115200 (ARDUINO_USB_MODE=1, ARDUINO_USB_CDC_ON_BOOT=1).
#include <Arduino.h>
#include <esp_arduino_version.h>
#include <esp_mac.h>       // esp_read_mac
#include <esp_ota_ops.h>   // esp_ota_get_app_elf_sha256
#include <esp_timer.h>     // esp_timer_get_time
#include <hal/cpu_hal.h>   // cpu_hal_get_cycle_count
#include <hal/cpu_ll.h>    // cpu_ll_enable_cycle_count

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "kan_head.h"
#include "kan_tables.h"
#include "kan_trace.h"
#include "kan_vectors.h"

namespace {

using kan::head::Status;
using kan::head::Trace;

// Protocol parameters (C3-04_protocollo.md, section 3). Changing them changes the protocol.
constexpr std::size_t WARMUP_ROUNDS = 10;      // rounds over all vectors, not recorded
constexpr std::size_t TIMED_ROUNDS = 100;      // recorded rounds
constexpr std::size_t N = kan_data::N_VECTORS;
constexpr std::size_t OVERHEAD_REPS = 101;     // pairs of timer reads for the overhead estimate
constexpr int64_t CYCLES_CHECK_US = 20000;     // busy wait that checks the cycle counter against esp_timer
constexpr uint32_t PROBE_STACK_BYTES = 4096;   // stack of the tasks that measure the stack of forward()
constexpr const char* FIRMWARE = "c3-04-timing";

static_assert(kan_data::VECTOR_DIM == kan::head::W0, "vectors: wrong number of features");

// Static buffers (.bss). The engine needs only g_x and g_trace; the others exist for the measurement.
std::array<float, kan::head::W0> g_x;   // engine: input of the vector being computed
Trace g_trace;                           // engine: outputs of the last forward()
char g_line[kan::trace::LINE_CAP];       // test: one output line
Trace g_expected[N];                     // test: outputs of the trace phase, reference of the determinism check
Status g_expected_status[N];
uint32_t g_same[N];                      // test: timed rounds whose output equals the trace phase, bit for bit
uint32_t g_t_us[N][TIMED_ROUNDS];        // test: samples in microseconds (esp_timer)
uint32_t g_cycles[N][TIMED_ROUNDS];      // test: samples in CPU cycles (mpccr)
unsigned long g_run = 0;
unsigned long g_last_ready_ms = 0;

// State shared with the stack probe task.
TaskHandle_t g_probe_caller = nullptr;
bool g_probe_forward = false;
volatile UBaseType_t g_probe_free = 0;

#ifdef CONFIG_ARDUINO_LOOP_STACK_SIZE
constexpr unsigned long LOOP_STACK_BYTES = CONFIG_ARDUINO_LOOP_STACK_SIZE;
#else
constexpr unsigned long LOOP_STACK_BYTES = 0;  // unknown in this core
#endif

struct TimerCheck {
    unsigned long us_overhead_min;
    unsigned long us_overhead_median;
    unsigned long cycles_overhead_min;
    unsigned long cycles_overhead_median;
    float cycles_per_us;
    bool cycles_valid;
};

// One output line, CRLF-terminated.
void out(const char* fmt, ...) __attribute__((format(printf, 1, 2)));
void out(const char* fmt, ...) {
    va_list args;
    va_start(args, fmt);
    const int n = std::vsnprintf(g_line, sizeof g_line, fmt, args);
    va_end(args);
    if (n < 0) {
        return;
    }
    const std::size_t len = std::min(static_cast<std::size_t>(n), sizeof g_line - 1);
    Serial.write(reinterpret_cast<const uint8_t*>(g_line), len);
    Serial.write(reinterpret_cast<const uint8_t*>("\r\n"), 2);
}

inline int64_t now_us() { return esp_timer_get_time(); }
inline uint32_t now_cycles() { return cpu_hal_get_cycle_count(); }

const char* flash_mode_name(FlashMode_t mode) {
    switch (mode) {
        case FM_QIO: return "qio";
        case FM_QOUT: return "qout";
        case FM_DIO: return "dio";
        case FM_DOUT: return "dout";
        case FM_FAST_READ: return "fast_read";
        case FM_SLOW_READ: return "slow_read";
        default: return "unknown";
    }
}

const char* status_name(Status s) { return s == Status::ok ? "ok" : "reject"; }

void load_input(std::size_t n) {
    for (std::size_t i = 0; i < kan::head::W0; ++i) {
        g_x[i] = kan_data::VECTOR_X[n * kan_data::VECTOR_DIM + i];
    }
}

void print_meta() {
    uint8_t mac[6] = {0, 0, 0, 0, 0, 0};
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    char elf_sha256[65] = {0};
    esp_ota_get_app_elf_sha256(elf_sha256, sizeof elf_sha256);  // SHA-256 of firmware.elf, written by esptool
    out("C3-04 META run=%lu firmware=%s chip=%s chip_rev=%u cores=%u cpu_mhz=%lu flash_size=%lu flash_mode=%s "
        "flash_mhz=%lu mac=%02x:%02x:%02x:%02x:%02x:%02x arduino=%d.%d.%d idf=%s gcc=%s elf_sha256=%s",
        g_run, FIRMWARE, ESP.getChipModel(), static_cast<unsigned>(ESP.getChipRevision()),
        static_cast<unsigned>(ESP.getChipCores()), static_cast<unsigned long>(ESP.getCpuFreqMHz()),
        static_cast<unsigned long>(ESP.getFlashChipSize()), flash_mode_name(ESP.getFlashChipMode()),
        static_cast<unsigned long>(ESP.getFlashChipSpeed() / 1000000UL), mac[0], mac[1], mac[2], mac[3], mac[4],
        mac[5], ESP_ARDUINO_VERSION_MAJOR, ESP_ARDUINO_VERSION_MINOR, ESP_ARDUINO_VERSION_PATCH,
        ESP.getSdkVersion(), __VERSION__, elf_sha256);
    out("C3-04 PROTOCOL run=%lu model=%s vectors=%lu dim=%lu warmup_rounds=%lu timed_rounds=%lu order=round_robin "
        "pause_ticks=1 window=head::forward timer_us=esp_timer timer_cycles=mpccr",
        g_run, kan::head::model_id(), static_cast<unsigned long>(N),
        static_cast<unsigned long>(kan_data::VECTOR_DIM), static_cast<unsigned long>(WARMUP_ROUNDS),
        static_cast<unsigned long>(TIMED_ROUNDS));
}

// Recomputes the CRC-32 of every table in flash. Returns false on any mismatch.
bool tables_ok() {
    const char* bad = nullptr;
    const std::size_t n_bad = kan::head::check_tables(bad);
    out("C3-04 MODEL run=%lu model=%s tables_B=%lu arrays=%lu crc=%s bad_arrays=%lu first_bad=%s", g_run,
        kan::head::model_id(), static_cast<unsigned long>(kan::head::table_bytes()),
        static_cast<unsigned long>(kan_data::N_TABLES), n_bad == 0 ? "ok" : "MISMATCH",
        static_cast<unsigned long>(n_bad), bad != nullptr ? bad : "-");
    return n_bad == 0;
}

// Equivalence on this binary: one JSON line per vector, as in C3-03. Keeps the outputs for the determinism check.
void run_trace() {
    out("C3-04 TRACE BEGIN run=%lu", g_run);
    for (std::size_t n = 0; n < N; ++n) {
        load_input(n);
        const Status status = kan::head::forward(g_x, g_trace);
        g_expected_status[n] = status;
        const char* id = kan_data::VECTOR_IDS[n];
        std::size_t len;
        if (status == Status::ok) {
            g_expected[n] = g_trace;
            len = kan::trace::format_ok(g_line, sizeof g_line, id, g_trace);
        } else {
            len = kan::trace::format_reject(g_line, sizeof g_line, id);
        }
        if (len == 0) {
            out("C3-04 ERROR run=%lu line_too_long=%s", g_run, id);
            continue;
        }
        Serial.write(reinterpret_cast<const uint8_t*>(g_line), len);
        Serial.write(reinterpret_cast<const uint8_t*>("\r\n"), 2);
    }
    out("C3-04 TRACE END run=%lu", g_run);
}

// Resolution and overhead of the two timers, and the cycle counter checked against esp_timer.
TimerCheck check_timers() {
    TimerCheck tc;
    cpu_ll_enable_cycle_count();  // count CPU cycles in mpccr; validity is checked below, not assumed

    std::array<uint32_t, OVERHEAD_REPS> d;
    for (std::size_t k = 0; k < OVERHEAD_REPS; ++k) {
        const int64_t a = now_us();
        const int64_t b = now_us();
        d[k] = static_cast<uint32_t>(b - a);
    }
    std::sort(d.begin(), d.end());
    tc.us_overhead_min = d[0];
    tc.us_overhead_median = d[OVERHEAD_REPS / 2];

    for (std::size_t k = 0; k < OVERHEAD_REPS; ++k) {
        const uint32_t a = now_cycles();
        const uint32_t b = now_cycles();
        d[k] = b - a;  // unsigned subtraction: correct across a wrap-around
    }
    std::sort(d.begin(), d.end());
    tc.cycles_overhead_min = d[0];
    tc.cycles_overhead_median = d[OVERHEAD_REPS / 2];

    const int64_t t0 = now_us();
    const uint32_t c0 = now_cycles();
    while (now_us() - t0 < CYCLES_CHECK_US) {
    }
    const uint32_t c1 = now_cycles();
    const int64_t t1 = now_us();
    tc.cycles_per_us = static_cast<float>(c1 - c0) / static_cast<float>(t1 - t0);
    const float mhz = static_cast<float>(ESP.getCpuFreqMHz());
    tc.cycles_valid = std::fabs(tc.cycles_per_us - mhz) <= 0.01f * mhz;
    return tc;
}

void print_timer(const TimerCheck& tc) {
    out("C3-04 TIMER run=%lu us_overhead_min=%lu us_overhead_median=%lu cycles_overhead_min=%lu "
        "cycles_overhead_median=%lu cycles_per_us=%.3f cycles_valid=%d",
        g_run, tc.us_overhead_min, tc.us_overhead_median, tc.cycles_overhead_min, tc.cycles_overhead_median,
        static_cast<double>(tc.cycles_per_us), tc.cycles_valid ? 1 : 0);
}

// Bitwise comparison with the output of the trace phase.
bool same_output(Status status, std::size_t n) {
    if (status != g_expected_status[n]) {
        return false;
    }
    if (status != Status::ok) {
        return true;
    }
    const Trace& e = g_expected[n];
    return std::memcmp(g_trace.h1.data(), e.h1.data(), sizeof e.h1) == 0 &&
           std::memcmp(g_trace.h2.data(), e.h2.data(), sizeof e.h2) == 0 &&
           std::memcmp(g_trace.h3.data(), e.h3.data(), sizeof e.h3) == 0 &&
           std::memcmp(g_trace.logits.data(), e.logits.data(), sizeof e.logits) == 0 &&
           std::memcmp(&g_trace.d, &e.d, sizeof e.d) == 0 && g_trace.decision == e.decision;
}

void print_list(const uint32_t* values, std::size_t count) {
    char item[16];
    for (std::size_t k = 0; k < count; ++k) {
        const int len = std::snprintf(item, sizeof item, k == 0 ? "%lu" : ",%lu",
                                      static_cast<unsigned long>(values[k]));
        Serial.write(reinterpret_cast<const uint8_t*>(item), static_cast<std::size_t>(len));
    }
}

// Timed window: head::forward() only. Input copy, pause, comparison and printing stay outside.
void run_timing(const TimerCheck& tc) {
    out("C3-04 TIMING BEGIN run=%lu", g_run);
    std::fill(std::begin(g_same), std::end(g_same), 0u);
    const int64_t start = now_us();
    for (std::size_t round = 0; round < WARMUP_ROUNDS + TIMED_ROUNDS; ++round) {
        for (std::size_t n = 0; n < N; ++n) {
            load_input(n);
            vTaskDelay(1);  // one tick: the idle task and the USB stack run here, not inside the window
            const int64_t t0 = now_us();
            const uint32_t c0 = now_cycles();
            const Status status = kan::head::forward(g_x, g_trace);
            const uint32_t c1 = now_cycles();
            const int64_t t1 = now_us();
            if (round < WARMUP_ROUNDS) {
                continue;
            }
            const std::size_t r = round - WARMUP_ROUNDS;
            g_t_us[n][r] = static_cast<uint32_t>(t1 - t0);
            g_cycles[n][r] = c1 - c0;
            if (same_output(status, n)) {
                ++g_same[n];
            }
        }
    }
    const int64_t elapsed_us = now_us() - start;

    char head[160];
    for (std::size_t n = 0; n < N; ++n) {
        const char* id = kan_data::VECTOR_IDS[n];
        int len = std::snprintf(head, sizeof head, "C3-04 SAMPLES run=%lu vector=%s status=%s same_output=%lu/%lu t_us=",
                                g_run, id, status_name(g_expected_status[n]), static_cast<unsigned long>(g_same[n]),
                                static_cast<unsigned long>(TIMED_ROUNDS));
        Serial.write(reinterpret_cast<const uint8_t*>(head), static_cast<std::size_t>(len));
        print_list(g_t_us[n], TIMED_ROUNDS);
        Serial.write(reinterpret_cast<const uint8_t*>("\r\n"), 2);

        len = std::snprintf(head, sizeof head, "C3-04 CYCLES run=%lu vector=%s cycles_valid=%d cycles=", g_run, id,
                            tc.cycles_valid ? 1 : 0);
        Serial.write(reinterpret_cast<const uint8_t*>(head), static_cast<std::size_t>(len));
        if (tc.cycles_valid) {
            print_list(g_cycles[n], TIMED_ROUNDS);
        } else {
            Serial.write(reinterpret_cast<const uint8_t*>("NA"), 2);
        }
        Serial.write(reinterpret_cast<const uint8_t*>("\r\n"), 2);
    }
    out("C3-04 TIMING END run=%lu elapsed_ms=%lu", g_run, static_cast<unsigned long>(elapsed_us / 1000));
}

void print_memory() {
    const unsigned long input_b = sizeof g_x;
    const unsigned long trace_b = sizeof g_trace;
    const unsigned long json_b = sizeof g_line;
    const unsigned long expected_b = sizeof g_expected + sizeof g_expected_status + sizeof g_same;
    const unsigned long samples_b = sizeof g_t_us + sizeof g_cycles;
    out("C3-04 RAM run=%lu engine_input_B=%lu engine_trace_B=%lu test_json_B=%lu test_expected_B=%lu "
        "test_samples_B=%lu total_B=%lu",
        g_run, input_b, trace_b, json_b, expected_b, samples_b, input_b + trace_b + json_b + expected_b + samples_b);

    const unsigned long stack_free_min = static_cast<unsigned long>(uxTaskGetStackHighWaterMark(nullptr));  // bytes
    const unsigned long heap_size = static_cast<unsigned long>(ESP.getHeapSize());
    const unsigned long heap_free_min = static_cast<unsigned long>(ESP.getMinFreeHeap());
    out("C3-04 MEM run=%lu loop_stack_B=%lu loop_stack_used_max_B=%lu loop_stack_free_min_B=%lu heap_size_B=%lu "
        "heap_free_B=%lu heap_free_min_B=%lu heap_used_peak_B=%lu",
        g_run, LOOP_STACK_BYTES, LOOP_STACK_BYTES > 0 ? LOOP_STACK_BYTES - stack_free_min : 0UL, stack_free_min,
        heap_size, static_cast<unsigned long>(ESP.getFreeHeap()), heap_free_min, heap_size - heap_free_min);
}

// A task that runs head::forward() on every vector (or does nothing, for the baseline) and reports
// the minimum free stack it ever had. The loop task waits, so the globals are not shared concurrently.
void probe_task(void*) {
    if (g_probe_forward) {
        for (std::size_t n = 0; n < N; ++n) {
            load_input(n);
            kan::head::forward(g_x, g_trace);
        }
    }
    g_probe_free = uxTaskGetStackHighWaterMark(nullptr);
    xTaskNotifyGive(g_probe_caller);
    vTaskDelete(nullptr);
}

long probe_stack_used(bool with_forward) {
    g_probe_caller = xTaskGetCurrentTaskHandle();
    g_probe_forward = with_forward;
    g_probe_free = 0;
    if (xTaskCreate(probe_task, "kan_probe", PROBE_STACK_BYTES, nullptr, uxTaskPriorityGet(nullptr), nullptr) !=
        pdPASS) {
        return -1;
    }
    ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
    return static_cast<long>(PROBE_STACK_BYTES) - static_cast<long>(g_probe_free);
}

// Runs after print_memory(): the two probe tasks allocate their stacks from the heap.
void print_stack_probe() {
    const long baseline = probe_stack_used(false);
    const long with_forward = probe_stack_used(true);
    out("C3-04 STACK run=%lu probe_task_B=%lu baseline_used_B=%ld forward_used_B=%ld forward_net_B=%ld", g_run,
        static_cast<unsigned long>(PROBE_STACK_BYTES), baseline, with_forward,
        (baseline >= 0 && with_forward >= 0) ? with_forward - baseline : -1L);
}

void run_all() {
    ++g_run;
    print_meta();
    if (!tables_ok()) {
        out("C3-04 ABORT run=%lu reason=crc_mismatch", g_run);
        return;
    }
    run_trace();
    const TimerCheck tc = check_timers();
    print_timer(tc);
    run_timing(tc);
    print_memory();
    print_stack_probe();
    out("C3-04 DONE run=%lu", g_run);
}

}  // namespace

void setup() {
    Serial.begin(115200);
}

void loop() {
    if (Serial.available() > 0) {
        while (Serial.available() > 0) {
            Serial.read();
        }
        run_all();
        return;
    }
    if (g_run == 0 && millis() - g_last_ready_ms >= 2000) {
        g_last_ready_ms = millis();
        out("C3-04 READY firmware=%s model=%s send any character to start run=1", FIRMWARE, kan::head::model_id());
    }
    delay(50);
}
