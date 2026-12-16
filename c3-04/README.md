# C3-04 · Tempi e memoria della testa KAN/LUT su ESP32-C3

Misura del tempo di inferenza della sola testa 64→24→16→8→2 e della memoria, sul firmware F0, in Wokwi e sulla ESP32-C3 SuperMini. Il protocollo è in [`C3-04_protocollo.md`](C3-04_protocollo.md): perimetro, timer, warm-up, ripetizioni, statistiche, memoria e criteri di validità.

**Stato (16/12/2026):** revisione finale, tag `c3-04` (protocollo v1.4). Prove sulla SuperMini eseguite dal relatore il 13/12/2026 e analisi riprodotta: entrambi i firmware 14/14 sul chip, 1.400/1.400 uscite identiche, mediana 29,97 ms (§3). Rapporto con tabelle, figure e analisi del costo delle LUT, compresa la sua sensibilità a V05: [`C3-04_rapporto.md`](C3-04_rapporto.md).

## 1. Contenuto

| File | Origine | Contenuto |
|---|---|---|
| `C3-04_protocollo.md` | Nuovo | Protocollo di misura, versione 1.2 |
| `C3-04_rapporto.md` | Nuovo | Rapporto finale: struttura, commenti da scrivere e tabelle generate da `report_tables.py` |
| `platformio.ini` | Da `c3-03/platformio.ini` (pacchetto del relatore) | Stessa piattaforma, stessi pacchetti e stessi flag. Cambiano il nome dell'ambiente (`c3_timing`) e `lib_extra_dirs = ../c3-03/lib`, che compila motore e dati F0 di C3-03 senza copiarli |
| `wokwi.toml`, `diagram.json` | Da `c3-03/` | Stesso circuito; `wokwi.toml` punta alla build `c3_timing` |
| `src/main.cpp` | Nuovo | Firmware di misura: META, CRC, TRACE, TIMER, TIMING, RAM/MEM, STACK |
| `tools/csv_schema.py` | Nuovo | Colonne dei CSV; rigenera i modelli in `templates/` |
| `tools/log_to_csv.py` | Nuovo | Log seriale → traccia JSONL, CSV dei campioni, CSV della memoria. Legge anche i log del firmware C3-03. Usa il run 1; controlla la completezza della sessione (protocollo §9) e, se non è valida, non scrive nulla |
| `tools/summarize_timing.py` | Nuovo | CSV dei campioni → riepilogo per vettore e aggregato, per sessione; ricontrolla la completezza |
| `tools/report_tables.py` | Nuovo | File di sessione → tabelle del rapporto, simulato e fisico in colonne separate; `--check` verifica che siano aggiornate |
| `tools/lut_cost_model.py` | Nuovo | Valutazioni LUT per vettore e strato (ingressi nel dominio delle spline, in float32) e retta tempo–valutazioni, per la sessione fisica e per quella simulata |
| `tools/make_figures.py` | Nuovo | Figure del rapporto e della tesi in `figures/` (PDF e PNG); richiede `matplotlib` |
| `tests/test_tools.py` | Nuovo | Test degli strumenti sulla sessione Wokwi e su sue copie alterate (vettore mancante, campioni mancanti, run 1 incompleto, …) |
| `tools/freeze_manifest.py` | Nuovo | SHA-256 di configurazione, sorgenti, ingressi, uscite attese, procedura e binari, con il commit |
| `templates/*.csv` | Generati da `csv_schema.py` | Modelli con la sola intestazione |
| `results/` | Prodotti delle esecuzioni | Log di build, manifesto, log seriali, CSV, riepiloghi |

Il motore (`c3-03/lib/kan_head`) e i dati F0 (`c3-03/lib/kan_data_f0`) sono quelli approvati in C3-03 e non vengono modificati.

## 2. Comandi

Tutti i comandi si lanciano dalla cartella `c3-04/`. Si usa il venv di C3-03, che contiene PlatformIO 6.1.19. Gli script Python usano solo la libreria standard.

```sh
..\c3-03\.venv\Scripts\Activate.ps1        # sh: source ../c3-03/.venv/bin/activate
```

### 2.1 Build e congelamento

Prima si committano i sorgenti; poi si compila e si congela. Il manifesto registra il commit da cui viene il binario.

```sh
pio run -e c3_timing -t clean
pio run -e c3_timing -v 2>&1 | Out-File -Encoding utf8 results/build_c3_timing_f0.log
Select-String -Path results/build_c3_timing_f0.log -Pattern "^RAM:|^Flash:"
python tools/freeze_manifest.py --env c3_timing --out results/freeze_c3_timing_f0.json
```

Con sh: `pio run -e c3_timing -v > results/build_c3_timing_f0.log 2>&1` e `grep -E "^(RAM|Flash):" results/build_c3_timing_f0.log`.

Il manifesto avvisa se i sorgenti elencati non sono committati.

### 2.2 Wokwi

1. In VS Code apri la cartella `c3-04/` e scegli **Wokwi: Start Simulator**.
2. Attendi la riga `C3-04 READY`, poi fai clic nel terminale di Wokwi e premi Invio.
3. Attendi `C3-04 DONE run=1`: la simulazione delle 1.540 inferenze può richiedere diversi minuti. Fra `TIMING BEGIN` e `TIMING END` il terminale resta fermo: è previsto, i campioni restano in RAM fino alla fine. Che la simulazione avanzi si vede dal tempo simulato di Wokwi. La scheda del simulatore deve restare in primo piano: se è nascosta, la simulazione va in pausa.
4. Copia l'intero contenuto del terminale in `results/wokwi-timing-f0.log`, salvato in UTF-8.

Poi:

```sh
python tools/log_to_csv.py results/wokwi-timing-f0.log --platform wokwi --out-prefix results/wokwi-timing-f0 --build-log results/build_c3_timing_f0.log --freeze results/freeze_c3_timing_f0.json
python ../c3-03/verify_trace.py ../c3-02/results/reference_vectors.json results/wokwi-timing-f0_trace.jsonl
python tools/summarize_timing.py results/wokwi-timing-f0_timing_raw.csv --out results/wokwi-timing-f0_summary.csv
```

`log_to_csv.py` usa il run 1, il riferimento, e non passa mai da solo a un altro run: un run successivo si converte solo con `--run N --reason "…"`, e il motivo finisce nei CSV. Prima di scrivere controlla la sessione (protocollo §9): CRC, tutti i 14 vettori in TRACE, SAMPLES e CYCLES, 100 campioni per vettore, `same_output` 100/100, parametri approvati, righe di memoria, prefisso dello SHA-256 dell'ELF uguale al manifesto (`--freeze`, obbligatorio). Se qualcosa manca, elenca i problemi, dichiara la sessione non valida e non scrive nessun file. I tempi di Wokwi sono simulati (protocollo, §5).

### 2.3 SuperMini (relatore)

Il binario di misura è nella release [`c3-04-timing-f0-r1`](https://github.com/RodaRoller/esp32c3-kan-person-detection/releases/tag/c3-04-timing-f0-r1) (firmware invariato in r2), con `bootloader.bin`, `partitions.bin`, `boot_app0.bin` e `SHA256SUMS.txt`. Dopo aver controllato gli SHA-256:

```sh
python $HOME/.platformio/packages/tool-esptoolpy/esptool.py --chip esp32c3 --port <PORTA> --baud 460800 --before usb_reset --after hard_reset write_flash -z --flash_mode dio --flash_freq 80m --flash_size 4MB 0x0 bootloader.bin 0x8000 partitions.bin 0xe000 boot_app0.bin 0x10000 firmware.bin
pio device monitor -e c3_timing --port <PORTA> --filter log2file
```

Nel monitor attendi `C3-04 READY`, premi Invio una volta e attendi `C3-04 DONE run=1`; poi esci con Ctrl+C. Il filtro `log2file` salva il log in `platformio-device-monitor-<data>.log`. Il log originale non si modifica: si copia in `results/supermini-timing-f0.log` e si converte con `--platform supermini`, con gli stessi comandi della §2.2.

La prova F0 con la release `c3-03-f0` va in `results/supermini-f0.log`:

```sh
python tools/log_to_csv.py results/supermini-f0.log --platform supermini --out-prefix results/supermini-f0
python ../c3-03/verify_trace.py ../c3-02/results/reference_vectors.json results/supermini-f0_trace.jsonl
```

Il firmware C3-03 esegue il run 1 all'avvio, 1,5 s dopo il reset. Se il monitor si collega più tardi, nel log manca il run 1 e la conversione si ferma: si usa il run richiesto con Invio, dichiarandolo (`--run 2 --reason "run 1 all'avvio non catturato dal monitor"`).

### 2.4 Test e rapporto

```sh
python -m unittest discover -s tests -v
python tools/lut_cost_model.py
python tools/make_figures.py                     # richiede matplotlib
python tools/report_tables.py --report C3-04_rapporto.md
python tools/report_tables.py --report C3-04_rapporto.md --check
```

I test alterano copie della sessione Wokwi in una cartella temporanea: non toccano `results/`. `report_tables.py` riscrive solo le tabelle fra i marcatori `<!-- tab:… -->`; le colonne delle sessioni non ancora disponibili restano `—`.

## 3. Esiti

Tempi e memoria di Wokwi (simulati) e della SuperMini (fisici) stanno in righe separate. Le grandezze del binario (build) non dipendono dalla piattaforma.

| Prova | Piattaforma | Esito |
|---|---|---|
| Equivalenza del binario di misura (TRACE) | Wokwi | PASS 14/14, errore normalizzato massimo 2,1·10⁻⁷ (h1); traccia identica a quella Wokwi di C3-03 |
| Determinismo (`same_output`) | Wokwi | 100/100 su ogni vettore |
| Tempi della testa F0 | Wokwi (simulato) | Mediane da 112.646 µs (`V05_out_of_domain`) a 214.579 µs (`V08_uniform_domain`); scarto max − min ≤ 16 µs per vettore; contatore di cicli non valido in Wokwi (`cycles_valid=0`): solo µs. Tempi simulati, non del chip (protocollo, §5) |
| Memoria del binario | build | RAM statica 29.656 B (9,1%); flash 739.958 B (56,5% di app0), di cui tabelle 479.040 B |
| Memoria a runtime | Wokwi (simulato) | Stack netto di `forward()` 280 B; picco di heap del firmware 25.540 B (framework e task inclusi) |
| Prova F0, release `c3-03-f0` | SuperMini (fisico) | PASS 14/14, errore normalizzato massimo 2,1·10⁻⁷; traccia identica a quella del firmware di misura e a quella di Wokwi |
| Equivalenza e determinismo del binario di misura | SuperMini (fisico) | PASS 14/14; `same_output` 100/100 su ogni vettore; traccia identica a quella di Wokwi |
| Tempi della testa F0 | SuperMini (fisico) | Mediane da 15,01 ms (`V05_out_of_domain`) a 30,98 ms (`V08_uniform_domain`); mediana complessiva 29,97 ms, massimo 30,99 ms; max − min ≤ 10 µs per vettore; 159,987 cicli/µs |
| Costo delle LUT | SuperMini (fisico) | t ≈ 11,03 ms + 9,40 µs per valutazione LUT (R² 0,976; senza V05 8,49 µs e R² 0,846); V05 ne esegue 448 su 2.064 (tutti gli ingressi del primo strato fuori dominio) e impiega metà del tempo |
| Memoria a runtime | SuperMini (fisico) | Stack netto di `forward()` 276 B; picco di heap del firmware 25.504 B; differenze da Wokwi ≤ 36 B |

Sessioni fisiche: `results/supermini-timing-f0.log` e `results/supermini-f0.log`, run 1, acquisite dal relatore con la release `c3-04-timing-f0-r1` e `c3-03-f0` (SHA-256 dei binari in `results/supermini-release.json`). Nel log C3-04 il MAC è sostituito con `REDACTED`. Sessione Wokwi: `results/wokwi-timing-f0.log`, run 1, raccolta con il protocollo v1.1. Tutti i CSV sono generati con gli strumenti v1.3 (tag `c3-04-timing-f0-r3`); la v1.4 (tag `c3-04`) aggiunge al modello di costo la verifica di sensibilità. File derivati: `_trace.jsonl`, `_timing_raw.csv`, `_memory.csv`, `_summary.csv`. Tentativo precedente, dichiarato e non usato: `results/wokwi-timing-f0_attempt1_incomplete.log`, copiato durante la fase di misura, prima di `DONE`.

## 4. Codice riutilizzato e contributo personale

| Parte | Origine |
|---|---|
| Piattaforma, pacchetti, flag, `diagram.json`, `verify_trace.py` | Pacchetto C3-03 del relatore |
| Motore e dati F0 | C3-03, approvato, invariato |
| Impostazione della misura | Ripresa e ampliata dal firmware di [lut-kan-ids](https://github.com/KuznetsovKarazin/lut-kan-ids) `b0660d0` (`micros()` attorno all'inferenza; protocollo, §3.7) |
| Protocollo, firmware di misura, script, test, modelli CSV, modello del costo delle LUT, figure e generatore delle tabelle | Sviluppati in questo repository con l'assistenza di un modello di IA (Claude), eseguiti, verificati e documentati dall'autore |
