# ESP32-C3 KAN person detection

Bachelor's thesis project in Computer Engineering (Università eCampus), supervised by Prof. Oleksandr Kuznetsov.

The goal is person detection on an ESP32-C3 microcontroller with a Kolmogorov-Arnold Network (KAN). The KAN edge functions are stored as look-up tables (LUT) and evaluated by a C++ inference engine adapted from the group's LUT-KAN work. Development runs in the Wokwi simulator; the final test runs on real hardware.

Status: in progress.

## Checkpoints

Each checkpoint is a folder plus a git tag on the commit that was delivered. Open the tag to see exactly what was reviewed.

| Id | Folder | Tag | Content | Status |
|---|---|---|---|---|
| C3-01 | [`c3-01/`](c3-01/) | `c3-01` | Minimal ESP32-C3 project in Wokwi: deterministic serial output and smoke test | Approved |
| C3-02 | [`c3-02/`](c3-02/) | `c3-02-r1` (draft), `c3-02-r2` (final) | Model contract: sources and commits, models F0 and M-hist, LUT export format, reference vectors, acceptance criterion, Flash/RAM, proposed perimeter | Approved |
| C3-03 | [`c3-03/`](c3-03/) | `c3-03-f0` (F0 checkpoint), `c3-03` (final) | Port of the head 64→24→16→8→2 on precomputed features: header generator, C++ engine, PC harness, ESP32-C3 firmware. F0: 14/14 on PC and in Wokwi. M-hist (private data, PC): 19/19, with the 16 valid vectors within tolerance in every layer, 16/16 decisions and the 3 non-finite inputs rejected; the private file is checked against the `c3-02-r2` index. Commands and results: [`c3-03/README.md`](c3-03/README.md) | Approved (PC and Wokwi) |
| C3-04 | [`c3-04/`](c3-04/) | `c3-04-timing-f0` (protocol v1, frozen timing firmware), `c3-04-timing-f0-r1` (protocol v1.1, same firmware), `c3-04-timing-f0-r2` (protocol v1.2), `c3-04-timing-f0-r3` (protocol v1.3, results), `c3-04` (final), all with the same firmware | Timing and memory of the head on the F0 firmware: measurement protocol, timing firmware, CSV templates, session checks, summary scripts, tests, LUT cost model, figures and report tables. On the ESP32-C3 SuperMini (run by the supervisor): 14/14 vectors, 1,400/1,400 identical outputs, median 29.97 ms per call; the latency follows the number of LUT evaluations, so `V05_out_of_domain` takes half the time. Wokwi times are simulated and kept apart from the SuperMini measurements. Protocol: [`c3-04/C3-04_protocollo.md`](c3-04/C3-04_protocollo.md); report: [`c3-04/C3-04_rapporto.md`](c3-04/C3-04_rapporto.md) | Hardware runs done (supervisor); final report published |

- **C3-03, developed here** with AI assistance (Claude), then run, verified and documented by the author: header generator with the r2 hash checks, C++ engine (`lib/kan_head`), PC harness and tests, ESP32-C3 firmware, trace and verification tools.
- **C3-03, reused:** the supervisor's C3-03 package (PlatformIO and Wokwi configuration, `verify_trace.py`) and the numerical contract and LUT export of `lut-kan` `0041397` (formulas, not code); the `lut-kan-ids` engine was studied as a base, not copied. Details: [`c3-03/README.md`](c3-03/README.md), section 5.

The C++ engine is in [`c3-03/lib/kan_head/`](c3-03/lib/kan_head/). The F0 firmware run in Wokwi, with the other files to flash and their SHA-256, is in the release [`c3-03-f0`](https://github.com/RodaRoller/esp32c3-kan-person-detection/releases/tag/c3-03-f0).

The trained checkpoint used from C3-02 on is not published: see [`c3-02/README.md`](c3-02/README.md) for its name, SHA-256 and where to place it locally.

## Upstream sources

This work builds on the research group's repositories; each checkpoint lists the exact commits it uses.

- [kan-image-iot](https://github.com/KuznetsovKarazin/kan-image-iot): KAN image classifier (CNN + KAN head) for person detection
- [lut-kan](https://github.com/KuznetsovKarazin/lut-kan): LUT conversion of KAN layers (format v2)
- [lut-kan-ids](https://github.com/KuznetsovKarazin/lut-kan-ids): LUT-KAN inference engine on ESP32-C3 for intrusion detection

## Authorship

Author: [RodaRoller](https://github.com/RodaRoller). Parts of the code and documentation were prepared with AI assistance (Claude). Each checkpoint README states what is reused and what is own work.
