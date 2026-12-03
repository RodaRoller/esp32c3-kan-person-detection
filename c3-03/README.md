# C3-03 · Porting della testa KAN su ESP32-C3 SuperMini

Estrai il contenuto di questa cartella in `c3-03/` nel tuo repository, accanto a `c3-02/`. Per i risultati di riferimento usa il tag `c3-02-r2` (commit `17db9a9c`). Il pacchetto dà la configurazione e il programma di confronto. In C3-03 svilupperai il generatore degli header e il motore C++.

## 1. Avvio sulla stessa piattaforma del laboratorio

La scheda fisica è la **ESP32-C3 SuperMini**, RISC-V RV32IMC, 160 MHz, 4 MB di flash, senza FPU. In PlatformIO il profilo corrispondente è `esp32-c3-devkitm-1`. Usiamo Arduino-ESP32 **2.0.17** (pacchetto `3.20017.241212`, ESP-IDF 4.4.7), Espressif32 **6.12.0**, GCC RISC-V **8.4.0+2021r2-patch5** ed esptool **4.9.0**. Le versioni dei pacchetti sono fissate in `platformio.ini`. Per questa procedura abbiamo scelto PlatformIO Core 6.1.19. [Scheda e foto](https://github.com/KuznetsovKarazin/lut-kan/blob/004139787a0fa623386ec071383b3b4ae350334f/README.md#L10-L14) · [Configurazione fisica del laboratorio](https://github.com/KuznetsovKarazin/kan-ids-v2/blob/81d99d9020d60b39d3b5a65fc6f06296f89537db/experiments/hardware_energy_20260915/firmware/c3/project/platformio.ini) · [Log di compilazione](https://github.com/KuznetsovKarazin/lut-kan-native/blob/49695234f54b986459b7932ce951fe4cafec6e37/experiments/sensor_recovery/results/matched_mcu_20261108/builds/esp32c3_matched_-1.log) · [Misure sulla SuperMini](https://github.com/KuznetsovKarazin/lut-kan-ids/blob/b0660d023f36c965d59511c759c34b143a3fb382/results/LUT_KAN_NODIV_K4_L8_hw.json)

Esegui questi comandi dalla cartella `c3-03/` in un ambiente Python attivo.

```sh
python -m pip install "platformio==6.1.19"
pio run -e c3_supermini
pio pkg list -e c3_supermini
```

Il programma iniziale scrive `C3-03 SERIAL READY`, modello del chip, clock, flash e versioni ogni due secondi. Nel progetto apri **Wokwi: Start Simulator** in VS Code, oppure apri un progetto ESP32-C3 su Wokwi.com, usa il `diagram.json` fornito e dal menu F1 scegli **Upload Firmware and Start Simulation** per il file pubblico F0. Per la prima prova puoi caricare il binario diagnostico. In VS Code `wokwi.toml` punta al binario prodotto da PlatformIO. Lo stesso binario può essere caricato sulla SuperMini. [Configurazione dei file Wokwi](https://docs.wokwi.com/vscode/project-config) · [Caricamento sul web e USB Serial/JTAG](https://docs.wokwi.com/guides/esp32)

La seriale è **USB Serial/JTAG a 115200**. Nel firmware sono attivi `ARDUINO_USB_MODE=1` e `ARDUINO_USB_CDC_ON_BOOT=1`. Nel diagramma il componente `board-esp32-c3-devkitm-1` ha `serialInterface = USB_SERIAL_JTAG` e nessun collegamento ai pin del monitor seriale. La vecchia configurazione C3-01 usa TX/RX (UART0) e il compilatore web. Per il confronto C3-03 usa il nuovo diagramma e il firmware compilato localmente. Per i vettori bastano alimentazione USB e seriale.

In laboratorio individua il dispositivo con `pio device list`. Con una sola scheda connessa puoi usare `pio run -e c3_supermini -t upload` e `pio device monitor -b 115200`. Se sono collegate più schede, indica la porta della SuperMini con `--upload-port` e `--port` rispettivamente.

## 2. Motore da implementare

La testa accetta 64 feature float32 precalcolate e produce `h1[24]`, `h2[16]`, `h3[8]`, `logits[2]` nell’ordine `no_person, person`. Per il primo confronto usa le quattro tabelle F0 in `../c3-02/results/lut/` e i vettori in `../c3-02/results/reference_vectors.json`. Il contratto r2 e il riferimento Python fissano il comportamento dell’export. [Contratto §§3–7](https://github.com/RodaRoller/esp32c3-kan-person-detection/blob/17db9a9c9e3744125ea1ff8e84cf32ea942f891b/c3-02/C3-02_model_contract.md) · [Riferimento numerico](https://github.com/KuznetsovKarazin/lut-kan/blob/004139787a0fa623386ec071383b3b4ae350334f/src/kernels/lut_backend_reference.py) · [Struttura del precedente firmware C++](https://github.com/KuznetsovKarazin/lut-kan-ids/blob/b0660d023f36c965d59511c759c34b143a3fb382/hardware/ids_esp32_lut_kan/main.cpp)

- Genera array `const` in flash per ogni layer. Le quattro tabelle e i metadati occupano **479.040 B**. I **512 B** coprono soltanto i due buffer di attivazione. Con `default.csv`, ciascuna partizione applicativa è di **1.310.720 B**. Il log del linker e `firmware.bin` danno l’occupazione effettiva.
- Per ogni arco usa i nodi del layer, gli 11 segmenti, i 16 campioni inclusivi per segmento, la tabella `uint8` e i metadati `y_min, scale` per arco e segmento. Conserva questi ultimi in FP16 e convertili a float32 nel calcolo. Interpola linearmente. Agli estremi del dominio chiuso usa i valori tabulati. Fuori dominio azzera la sola spline e conserva il ramo SiLU.
- Applica i tre coefficienti dell’arco e accumula in float32 in ordine crescente degli ingressi. Gli output di un layer passano direttamente al successivo. Il porting riguarda solo la testa. In questa fase usa le feature salvate da Python come ingresso.
- Definisci `d = logits[1] - logits[0]`. La classe è `person` solo se `d > 0`. A parità di logit restituisci `no_person`. Rifiuta gli input contenenti NaN o infinito prima dell’inferenza. Per la demo basta stampare i due logit, il margine e la classe. L’eventuale confronto storico usa `p(person) ≥ t`. Nella validation FP32 archiviata un positivo ha `p = t`. La soglia storica resta separata dalla conformità del port.

## 3. Primo risultato da consegnare

Esegui lo stesso motore C++ prima su PC e poi nel firmware Wokwi sulla fixture pubblica F0. Per ogni vettore valido scrivi una riga JSON con `id`, `status="ok"`, gli array `h1, h2, h3, logits`, il numero `d` e la stringa `decision`. Usa almeno 9 cifre significative per i float (per esempio `%.9g`). Per un input respinto scrivi solo `id` e `status="reject"`. Il verificatore ignora il testo ordinario del boot. Eseguilo su entrambi i log con Python 3, senza librerie aggiuntive.

```sh
python verify_trace.py ../c3-02/results/reference_vectors.json pc-f0.jsonl
python verify_trace.py ../c3-02/results/reference_vectors.json wokwi-f0.jsonl
```

Ogni elemento di ogni layer deve soddisfare `abs(C++ - ref) ≤ 2e-6 × max(1, abs(ref))`. Per la classe è richiesta concordanza esatta. Il primo riscontro comprende commit o PR, log di build con le versioni, 14/14 casi F0 su PC e Wokwi, errore massimo per layer e occupazione Flash/RAM indicata da PlatformIO. Registra lo spazio dei buffer separatamente da stack e heap. Pubblica su C3-03 il link al commit e ai risultati.

Poi usa in locale il checkpoint M-hist già ricevuto e i 19 vettori privati di r2 (16 validi, 3 da rifiutare). Il verificatore accetta lo stesso formato di traccia con `../private/c3-02/reference_vectors_mhist.json` come primo argomento. Verifica l’hash del file rispetto all’indice r2. Tieni in locale i pesi e i loro derivati, inclusi header, binari, tracce complete e progetti Wokwi che li incorporano. Per il relatore bastano commit, hash, riepilogo dei test e scarti. [Istruzioni per rigenerare i vettori](https://github.com/RodaRoller/esp32c3-kan-person-detection/blob/17db9a9c9e3744125ea1ff8e84cf32ea942f891b/c3-02/README.md) · [Consegna in Trello](https://trello.com/c/BnojMuIO)

Il verificatore è stato provato su una traccia Python rigenerata dalle quattro LUT pubbliche F0 (14/14), su un pareggio e su input non finiti. I log C++ su PC e Wokwi e le misure del firmware VWW costituiscono la tua consegna.

## 4. Riproduzione della prova C3-03 (comandi usati)

Comandi eseguiti dalla cartella `c3-03/` su Windows 10/11 nativo, in PowerShell. Su Linux e macOS sono gli stessi, con `/` nei percorsi e `source .venv/bin/activate` per il venv. Le versioni dell'ambiente sono in `SETUP_AMBIENTE.md`. Per il PC: MSYS2 UCRT64 con g++ 16.2.0, CMake 4.5.1 e Ninja 1.13.2; va bene qualunque g++ o clang con C++11.

### 4.1 Ambiente Python

```sh
python -m venv .venv
.\.venv\Scripts\Activate.ps1     # sh: source .venv/bin/activate
python -m pip install "platformio==6.1.19" numpy
```

`numpy` serve solo al generatore degli header.

### 4.2 Header F0

```sh
python tools/gen_headers.py --lut-dir ../c3-02/results/lut --vectors ../c3-02/results/reference_vectors.json --out lib/kan_data_f0 --model-id F0 --lut-index ../c3-02/results/lut_manifest.json
git status --short lib/kan_data_f0
```

Il generatore controlla i metadati del contratto v2 e riordina gli archi da `e = j·IN + i` a `[i][j]`. Conserva `scale` e `y_min` come bit FP16 e scrive il CRC-32 di ogni tabella. Con `--lut-index` confronta inoltre l'hash del contenuto di ogni layer con quello registrato in C3-02 r2. Uscita attesa: `LUT content hashes: 4/4 layers match lut_manifest.json`, `tables: 28 arrays, 479040 B` e `vectors: 14`. L'uscita non dipende dalla data, quindi `git status` non deve segnalare modifiche rispetto al commit.

### 4.3 Motore su PC

```sh
cmake -S pc -B pc/build -G Ninja
cmake --build pc/build
./pc/build/test_engine
./pc/build/kan_pc results/pc-f0.jsonl
python verify_trace.py ../c3-02/results/reference_vectors.json results/pc-f0.jsonl
```

La build usa C++11, `-ffp-contract=off -fno-fast-math` e avvisi severi.

`test_engine` verifica:
- la conversione FP16 su tutti i 65.536 valori;
- la posizione sulla griglia ai bordi del dominio;
- il CRC delle tabelle.

`kan_pc` scrive direttamente il file, perché in PowerShell 5.1 il reindirizzamento con `>` produce UTF-16.

Per vedere i margini dietro le decisioni, vettore per vettore:

```sh
python tools/decision_table.py ../c3-02/results/reference_vectors.json results/pc-f0.jsonl
```

### 4.4 Firmware: build e log

```sh
pio run -e c3_supermini -t clean
pio run -e c3_supermini -v 2>&1 | Out-File -Encoding utf8 results/build_c3_supermini_f0.log
```

Con sh: `pio run -e c3_supermini -v > results/build_c3_supermini_f0.log 2>&1`. `platformio.ini` è quello del pacchetto, senza modifiche.

Occupazione e dimensione del binario:

```sh
Select-String -Path results/build_c3_supermini_f0.log -Pattern "^RAM:|^Flash:"
(Get-Item .pio/build/c3_supermini/firmware.bin).Length
```

Con sh: `grep -E "^(RAM|Flash):" results/build_c3_supermini_f0.log` e `stat -c %s .pio/build/c3_supermini/firmware.bin`. Con `-v` il log termina con la tabella delle sezioni dell'ELF: il suo `Total` comprende le informazioni di debug, che non vanno in flash, quindi non indica l'occupazione.

### 4.5 Messaggi del firmware

| Riga | Contenuto |
|---|---|
| `C3-03 BOOT` | Chip, clock, flash, versioni di Arduino, ESP-IDF e GCC |
| `C3-03 RAM static buffers` | Buffer statici: `input` 256 B, `trace` 208 B, `json` 1.024 B, quest'ultimo solo nel firmware di prova |
| `C3-03 MODEL` | Modello, byte delle tabelle in flash, esito del CRC-32 delle 28 tabelle |
| `C3-03 TRACE BEGIN run=N` … `C3-03 TRACE END run=N` | Una riga JSON per vettore |
| `C3-03 MEM` | Stack del task `loop`: dimensione, massimo usato, minimo libero. Heap: dimensione, libero, minimo libero |
| `C3-03 ABORT run=N` | CRC non valido: la prova si interrompe senza calcolare i vettori, anche quando viene rilanciata da seriale |

Il firmware esegue i vettori all'avvio. Ogni carattere ricevuto sulla seriale avvia una nuova esecuzione, con il numero `run` successivo. Il CRC delle tabelle viene ricontrollato a ogni esecuzione.

### 4.6 Wokwi

1. In VS Code apri la cartella `c3-03/` e scegli **Wokwi: Start Simulator**. `wokwi.toml` punta al firmware compilato in §4.4.
2. Attendi le righe `C3-03 TRACE END` e `C3-03 MEM`.
3. Copia l'intero contenuto del terminale in `results/wokwi-f0.log`, salvato in UTF-8.
4. Estrai una sola esecuzione completa e verificala:

```sh
python tools/extract_run.py results/wokwi-f0.log results/wokwi-f0.jsonl
python verify_trace.py ../c3-02/results/reference_vectors.json results/wokwi-f0.jsonl
```

`extract_run.py` conserva l'ultima esecuzione completa, oppure quella indicata con `--run N`. Così una seconda esecuzione, o la coda di una esecuzione partita prima dell'apertura del monitor, non produce id duplicati.

Il log copiato da Wokwi comincia con le righe del bootloader in ROM. Molte righe hanno spazi iniziali: il firmware le chiude con LF senza CR, e il terminale di Wokwi va a capo senza tornare a inizio riga. `extract_run.py` e `verify_trace.py` ignorano gli spazi.

### 4.7 SuperMini

**Binario usato in Wokwi.** Il firmware F0 eseguito in Wokwi (`results/wokwi-f0.log`) è pubblicato nella release [`c3-03-f0`](https://github.com/RodaRoller/esp32c3-kan-person-detection/releases/tag/c3-03-f0), insieme agli altri tre file da scrivere in flash. Gli SHA-256 sono in `SHA256SUMS.txt` nella stessa release. Per scrivere esattamente quel binario, con l'esptool 4.9.0 installato da PlatformIO:

```sh
python $HOME/.platformio/packages/tool-esptoolpy/esptool.py --chip esp32c3 --port <PORTA> --baud 460800 --before usb_reset --after hard_reset write_flash -z --flash_mode dio --flash_freq 80m --flash_size 4MB 0x0 bootloader.bin 0x8000 partitions.bin 0xe000 boot_app0.bin 0x10000 firmware.bin
```

Gli indirizzi sono quelli che PlatformIO usa per Arduino-ESP32 2.0.17 sull'ESP32-C3. Una ricompilazione dal tag non garantisce un binario identico byte per byte; per ricompilare e caricare:

```sh
pio device list
pio run -e c3_supermini -t upload --upload-port <PORTA>
pio device monitor -e c3_supermini --port <PORTA> --filter log2file
```

Con `monitor_dtr = 1` e `monitor_rts = 0` l'apertura del monitor non riavvia la scheda, quindi l'esecuzione di avvio può essere già passata. Premi Invio nel monitor per avviarne una nuova e attendi `C3-03 MEM`. Esci con Ctrl+C. Il filtro `log2file` salva il log in `platformio-device-monitor-<data>.log` nella cartella corrente. Poi:

```sh
python tools/extract_run.py <log del monitor> results/supermini-f0.jsonl
python verify_trace.py ../c3-02/results/reference_vectors.json results/supermini-f0.jsonl
```

Sulla scheda le righe `C3-03 MEM` danno stack e heap reali. In Wokwi gli stessi valori dipendono dalla simulazione del runtime.

### 4.8 Esiti ottenuti (riferimento per il confronto)

| Prova | Esito |
|---|---|
| PC (Windows g++ 16.2 e Linux g++ 13), `results/pc-f0.jsonl` | PASS 14/14. Scarti massimi normalizzati: h1 2,08562439e-07, h2 1,2e-07, h3 3e-08, logit 1,49e-08. Le due tracce sono identiche byte per byte |
| Wokwi, `results/wokwi-f0.jsonl` | PASS 14/14 con gli stessi scarti massimi. Rispetto al PC 120 valori su 700 differiscono, al massimo di 6,0e-8, per l'`expf` di newlib. Decisioni identiche |
| Vettore di zeri (V00) | h1 identico bit per bit al riferimento, su PC e Wokwi: exp(0) è esatto |
| Build F0 | Flash 734.736 B (56,1%), RAM statica 15.380 B (4,7%), `firmware.bin` 747.056 B. Firmware diagnostico: 245.118 B e 13.884 B |
| Buffer statici | Ingresso 256 B, traccia 208 B, JSON 1.024 B (solo nel firmware di prova): 1.488 B |
| Stack e heap in Wokwi | Stack del task `loop`: al massimo 1.848 B usati su 8.192. Heap: 330.276 B, liberi 309.452 B, minimo libero 304.736 B |
| M-hist su PC (dati privati) | PASS 19/19: 16 vettori validi nella tolleranza, N01–N03 rifiutati. Scarti massimi normalizzati: h1 2,25414827e-07, h2 2,14819054e-07, h3 2,27917034e-07, logit 1,36660173e-07. Decisioni 16/16 |

### 4.9 M-hist (privato)

Pesi, LUT, header, binari e tracce di M-hist restano in `private/`, nella radice del repo, esclusa da git. Gli ingressi sono quelli prodotti in C3-02: `private/c3-02/lut/layer0..3.npz` e `private/c3-02/reference_vectors_mhist.json`. Da `c3-03/`:

```sh
.\.venv\Scripts\Activate.ps1
python tools/gen_headers.py --lut-dir ../private/c3-02/lut --vectors ../private/c3-02/reference_vectors_mhist.json --out ../private/c3-03/kan_data_mhist --model-id M-hist --lut-index ../c3-02/results/checkpoint/checkpoint_summary.json --vectors-index ../c3-02/results/checkpoint/reference_vectors_mhist_index.json
cmake -S pc -B ../private/c3-03/build-pc-mhist -G Ninja "-DKAN_DATA_DIR=../private/c3-03/kan_data_mhist"
cmake --build ../private/c3-03/build-pc-mhist
../private/c3-03/build-pc-mhist/test_engine
mkdir ../private/c3-03/results
../private/c3-03/build-pc-mhist/kan_pc ../private/c3-03/results/pc-mhist.jsonl
python verify_trace.py ../private/c3-02/reference_vectors_mhist.json ../private/c3-03/results/pc-mhist.jsonl
python tools/decision_table.py ../private/c3-02/reference_vectors_mhist.json ../private/c3-03/results/pc-mhist.jsonl
```

Il generatore si ferma se l'hash del contenuto di una LUT non coincide con `checkpoint_summary.json`, o se lo SHA-256 e gli id del file dei vettori non coincidono con `reference_vectors_mhist_index.json` (r2, SHA-256 `e077b61e62d1fcd0a5b973020a90cc0d372caa5b06f614f6eedf893ae0c03c7a`).

Esito atteso: `19 vectors: 16 ok, 3 rejected`, poi `PASS 19/19 (3 rejected inputs)`: i vettori N01–N03 hanno un ingresso non finito e vengono rifiutati.

#### Verifica del file privato originale contro l'indice del tag `c3-02-r2`

`tools/verify_private_index.py` legge l'indice direttamente dal tag (`git show c3-02-r2:…`), non dalla copia nella cartella di lavoro. Poi confronta lo SHA-256 del file privato, il `model_id` e i 19 id, nello stesso ordine:

```sh
python tools/verify_private_index.py --file ../private/c3-02/reference_vectors_mhist.json
```

Estratto dell'uscita sul file privato originale, quello usato in C3-03:

```text
tag      c3-02-r2 -> commit 17db9a9c9e3744125ea1ff8e84cf32ea942f891b
SHA-256  file  e077b61e62d1fcd0a5b973020a90cc0d372caa5b06f614f6eedf893ae0c03c7a
SHA-256  index e077b61e62d1fcd0a5b973020a90cc0d372caa5b06f614f6eedf893ae0c03c7a  match
model_id file 'M-hist', index 'M-hist'  match
ids      19/19 match in the same order
         R01_confident_person, R02_confident_no_person, R03_near_argmax_above, R04_near_argmax_below
         R05_near_historical_above, R06_near_historical_below, R07_most_inputs_out_of_domain_l0, R08_most_negative_h1
         R09_most_out_of_domain_l3, R10_false_negative, S00_zeros, S01_knots
         S02_knots_shifted, S03_lut_samples, S04_sample_midpoints, S05_out_of_domain
         N01_nan, N02_pos_inf, N03_neg_inf
RESULT   PASS
```

Un JSON rigenerato dal checkpoint storico può non coincidere byte per byte con l'originale: nella prova del relatore, su Linux, lo SHA-256 comincia con `338656c7`. I valori float calcolati con torch e numpy possono cambiare nelle ultime cifre tra macchine e versioni delle librerie. Per questo l'hash r2 va verificato sul file originale. Con un file rigenerato lo script segnala `FAIL: SHA-256`, ma la verifica numerica con `verify_trace.py` resta valida: il relatore ha ottenuto 16 decisioni concordi e i 3 rifiuti.

## 5. Codice riutilizzato e contributo personale

| Parte | Origine |
|---|---|
| `platformio.ini`, `wokwi.toml`, `diagram.json`, `verify_trace.py`, firmware diagnostico | Pacchetto C3-03 del relatore, invariato (commit `5c6aad4`) |
| Regole numeriche del motore: segmento, posizione, dequantizzazione, interpolazione, SiLU, fuori dominio | Contratto v2 e export LUT di [lut-kan](https://github.com/KuznetsovKarazin/lut-kan) `0041397`, fissati in C3-02. Riprese le formule, non il codice |
| Struttura generale: tabelle come array C in flash, harness seriale | Motore C++ di [lut-kan-ids](https://github.com/KuznetsovKarazin/lut-kan-ids) `b0660d0`, studiato come base; nessun codice copiato |
| Generatore, motore (`lib/kan_head`), programmi del PC e test, firmware C3-03, `extract_run.py`, `decision_table.py`, `verify_private_index.py`, README §4–5 | Sviluppati in questo repository con l'assistenza di un modello di IA (Claude), eseguiti, verificati e documentati dall'autore |
