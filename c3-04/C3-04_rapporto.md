# C3-04 · Rapporto: tempi e memoria della testa KAN/LUT F0 su ESP32-C3

Bozza di struttura · 13/12/2026 · Autore: Alfredo Febbrari · Relatore: Oleksandr Kuznetsov

**Stato.** Struttura e tabelle pronte. Le colonne fisiche si riempiono dai log originali della SuperMini forniti dal relatore. Le tabelle comprese fra i marcatori `<!-- tab:… -->` sono generate da `tools/report_tables.py` a partire dai file di sessione: non si modificano a mano (§12). Le parti marcate **Da scrivere** si completano dopo i log fisici.

## 1. Sintesi

> **Da scrivere** per ultima, in 4–6 frasi: equivalenza sul chip; tempo mediano e caso peggiore della testa F0 sulla SuperMini; RAM e flash del motore rispetto al firmware; che cosa non si dichiara.

## 2. Oggetto e perimetro

- **Misurato:** la sola testa KAN/LUT 64→24→16→8→2, con il motore approvato in C3-03 (`c3-03/lib/kan_head`) e le tabelle F0, sui 14 vettori di riferimento. Finestra di misura: la chiamata `kan::head::forward()` (protocollo §3.1).
- **Non misurato:** la pipeline completa (camera → CNN → testa), che non è stata portata. Nessun tempo e nessuna memoria della pipeline compaiono in questo rapporto.
- **Non dichiarato:** qualità della classificazione (F0 è una fixture non addestrata, i vettori sono casi di prova); generalizzazione sul test VWW; energia o consumo.
- **F0 non è M-hist.** Il tempo dipende dai dati (spline saltata fuori dominio, latenza variabile delle operazioni float in software): i tempi F0 non valgono per M-hist.
- **Simulazione e hardware.** Wokwi serve a provare procedura e strumenti. I suoi tempi compaiono accanto a quelli fisici solo per caratterizzare il simulatore (§7.2).

## 3. Metodo

Protocollo: `C3-04_protocollo.md`, versione 1.2. Le scelte di misura sono state approvate dal relatore: interrupt abilitati e inclusi nella misura, run 1 come riferimento, 10 giri di warm-up e 100 giri misurati.

- **Timer:** `esp_timer` in µs per la finestra esterna. Il contatore di cicli della CPU è usato solo se concorda con `esp_timer` entro ±1% di 160 cicli/µs.
- **Ripetizioni:** 10 giri di warm-up e 100 misurati; un giro = i 14 vettori in ordine fisso (round robin). Pausa di un tick prima di ogni misura, fuori dalla finestra.
- **Determinismo:** a ogni ripetizione l'uscita completa è confrontata bit per bit con quella della fase TRACE dello stesso run.
- **Statistiche:** mediana come valore di sintesi; percentili con interpolazione lineare; nessun campione scartato.
- **Validità:** i criteri del protocollo §9 sono controllati da `log_to_csv.py` e da `summarize_timing.py` prima di produrre i file. Una sessione incompleta è dichiarata non valida e non produce CSV.

## 4. Oggetti congelati

- **Tag:** `c3-04-timing-f0` (firmware e protocollo v1), `c3-04-timing-f0-r1` (protocollo v1.1), `c3-04-timing-f0-r2` (protocollo v1.2). Il firmware è lo stesso in tutti e tre.
- **Binari:** release `c3-04-timing-f0-r1`, valida anche per r2. Per la prova F0: release `c3-03-f0`.

<!-- tab:oggetti -->
| Oggetto | Identità |
|---|---|
| Commit del congelamento | `7554c122f43d4ca35b8d4330725c2c7f92dab762` |
| `firmware.elf` | SHA-256 `27be693ecba79bad4458909dd89028b9e7ac5da1f199554d4318cc207291c04a` |
| `firmware.bin` | SHA-256 `38b0153def725e508cc478e3f98ac3183d605bd1da9bb5b9f9dc6c6cb7fbf979` |
| `bootloader.bin` | SHA-256 `30d47ab1f344cfa69f6b2f718ffa72fc7baea6db047eaabefea162db29e6821c` |
| `partitions.bin` | SHA-256 `148b959cbff1c38aa8e1d5c0ba9d612c54997b945e56a63f41223eef650653a1` |
| `boot_app0.bin` | SHA-256 `f94c5d786a7a8fab06ac5d10e33bf37711a6697636dc037559ea19cc410a17f0` |
| `c3-02/results/reference_vectors.json` | SHA-256 `45de23c5e712379909bf4d979abca2403e27ebd3a998033da3f40a96179a4729` |
| `c3-03/lib/kan_data_f0/kan_vectors.h` | SHA-256 `83a0375e5738290107083f6151b9a4945757c18928d33ef0b21e994a8acbb94d` |
| `c3-03/lib/kan_data_f0/kan_vectors.cpp` | SHA-256 `869ad072888194081d4ebb3ef2fc76e2ffd1f2a36006d1addebb102574ec2ab6` |
| Protocollo al congelamento | SHA-256 `c27a5b1b21769d387479aeae1fa5f9493f09b5f5adb289c04ede180cb6643a11` |

_Fonte: `results/freeze_c3_timing_f0.json`._
<!-- /tab:oggetti -->

## 5. Sessioni

### 5.1 Tutte le sessioni, dichiarate

Ogni sessione si dichiara, anche quelle non valide o non usate (protocollo §9).

| Sessione | Piattaforma | Esito | Uso nel rapporto |
|---|---|---|---|
| `wokwi-timing-f0_attempt1_incomplete.log`, run 1 | Wokwi | Non valida: log copiato durante la fase di misura, prima di `DONE` | No |
| `wokwi-timing-f0.log`, run 1 | Wokwi | Valida | Sì, come simulazione |
| Prova F0, release `c3-03-f0` | SuperMini | **Da compilare** | **Da compilare** |
| Misura dei tempi, release `c3-04-timing-f0-r1` | SuperMini | **Da compilare** | **Da compilare** |

### 5.2 Ambiente di esecuzione

<!-- tab:ambiente -->
|  | Wokwi (simulato) | SuperMini (fisico) |
|---|---|---|
| Tipo di misura | simulated | — |
| Firmware | c3-04-timing | — |
| Log | `wokwi-timing-f0.log` | — |
| SHA-256 del log (inizio) | `4c60cddfa595fc63` | — |
| Run (ruolo) | 1 (reference) | — |
| Chip, revisione | ESP32-C3, rev 3 | — |
| MAC | 24:0a:c4:00:01:10 | — |
| CPU (MHz) | 160 | — |
| Flash (modo, MHz) | qio, 80 | — |
| Arduino, IDF, GCC | 2.0.17, v4.4.7-dirty, 8.4.0 | — |
| ELF (prefisso SHA-256) | `27be693ecba79bad` | — |
| Contatore di cicli valido | no: solo µs | — |

_Fonte: `results/wokwi-timing-f0_memory.csv`, `results/supermini-timing-f0_memory.csv`._
<!-- /tab:ambiente -->

### 5.3 Validità

<!-- tab:validita -->
| Criterio (protocollo §9) | Wokwi (simulato) | SuperMini (fisico) |
|---|---|---|
| Log originale accanto ai CSV, stesso SHA-256 | sì | — |
| 1. CRC delle tabelle, nessun ABORT | ok (log_to_csv) | — |
| 2. Completezza | 14/14 vettori × 100 campioni | — |
| 3. Equivalenza (`verify_trace.py`) | PASS 14/14 | — |
| 4. `same_output` | 100/100 su 14/14 vettori | — |
| 5. Parametri approvati | W=10, R=100, round_robin, head::forward | — |
| 6. Prefisso ELF = manifesto | sì | — |

_Fonte: file di sessione e manifesto; una sessione non valida non produce CSV._
<!-- /tab:validita -->

## 6. Equivalenza numerica

<!-- tab:equivalenza -->
|  | Wokwi (simulato) | SuperMini (fisico) |
|---|---|---|
| Esito | PASS 14/14 | — |
| Errore normalizzato massimo, h1 | 2,09·10⁻⁷ | — |
| Errore normalizzato massimo, h2 | 1,20·10⁻⁷ | — |
| Errore normalizzato massimo, h3 | 3,00·10⁻⁸ | — |
| Errore normalizzato massimo, logits | 1,49·10⁻⁸ | — |
| Decisioni person / no_person | 2 / 12 | — |
| Traccia identica, carattere per carattere, a Wokwi | — | — |

_Fonte: tracce `_trace.jsonl`; errore = |y − ref| / max(1, |ref|), tolleranza 2,00·10⁻⁶._
<!-- /tab:equivalenza -->

> **Da scrivere:** esito sul chip rispetto alla tolleranza 2·10⁻⁶; se la traccia fisica coincide carattere per carattere con quella simulata, e che cosa implica (stesso binario e stessa aritmetica float in software: il simulatore riproduce i calcoli, non i tempi).

## 7. Tempi della testa

### 7.1 Misure fisiche

<!-- tab:tempi_fisici -->
| Vettore | Stato | n | min | p05 | mediana | p95 | max | IQR | CV % | cicli (mediana) | cicli/µs |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `V00_zeros` | ok | — | — | — | — | — | — | — | — | — | — |
| `V01_knots` | ok | — | — | — | — | — | — | — | — | — | — |
| `V02_knots_shifted` | ok | — | — | — | — | — | — | — | — | — | — |
| `V03_lut_samples` | ok | — | — | — | — | — | — | — | — | — | — |
| `V04_sample_midpoints` | ok | — | — | — | — | — | — | — | — | — | — |
| `V05_out_of_domain` | ok | — | — | — | — | — | — | — | — | — | — |
| `V06_relu_like_small` | ok | — | — | — | — | — | — | — | — | — | — |
| `V07_relu_like_wide` | ok | — | — | — | — | — | — | — | — | — | — |
| `V08_uniform_domain` | ok | — | — | — | — | — | — | — | — | — | — |
| `V09_normal` | ok | — | — | — | — | — | — | — | — | — | — |
| `V10_uniform_positive` | ok | — | — | — | — | — | — | — | — | — | — |
| `V11_constant_half` | ok | — | — | — | — | — | — | — | — | — | — |
| `V12_person_branch_1` | ok | — | — | — | — | — | — | — | — | — | — |
| `V13_person_branch_2` | ok | — | — | — | — | — | — | — | — | — | — |
| `ALL_OK` | ok | — | — | — | — | — | — | — | — | — | — |

_Fonte: `results/supermini-timing-f0_summary.csv`; tempi in µs (`esp_timer`), cicli da `mpccr`._
<!-- /tab:tempi_fisici -->

> **Da scrivere:**
> - tempo tipico (mediana) e caso peggiore. Per un sistema embedded il riferimento di progetto è il caso peggiore, non la media;
> - dispersione (IQR, CV%) e sue cause plausibili: interrupt del tick e dell'USB inclusi, stato della cache;
> - dipendenza dall'input: `V05_out_of_domain` salta la spline per gli ingressi fuori dominio;
> - cicli/µs rispetto a 160, come controllo di coerenza fra i due timer.

### 7.2 Confronto con la simulazione

I tempi di Wokwi non stimano quelli del chip: il simulatore non riproduce cache, flash e latenza delle istruzioni del chip (protocollo §5). La tabella li mette accanto ai tempi fisici solo per caratterizzare il simulatore: di quanto si scosta, e se conserva l'ordinamento dei vettori per costo.

<!-- tab:tempi_confronto -->
| Vettore | SuperMini, mediana (µs, fisico) | Wokwi, mediana (µs, simulato) | Wokwi / SuperMini | Rango SuperMini | Rango Wokwi |
|---|---|---|---|---|---|
| `V00_zeros` | — | 199.763,0 | — | — | 4 |
| `V01_knots` | — | 200.071,0 | — | — | 5 |
| `V02_knots_shifted` | — | 200.230,0 | — | — | 6 |
| `V03_lut_samples` | — | 209.991,0 | — | — | 8 |
| `V04_sample_midpoints` | — | 213.343,0 | — | — | 11 |
| `V05_out_of_domain` | — | 112.646,0 | — | — | 1 |
| `V06_relu_like_small` | — | 213.051,0 | — | — | 10 |
| `V07_relu_like_wide` | — | 201.027,0 | — | — | 7 |
| `V08_uniform_domain` | — | 214.579,0 | — | — | 14 |
| `V09_normal` | — | 211.996,0 | — | — | 9 |
| `V10_uniform_positive` | — | 214.528,0 | — | — | 13 |
| `V11_constant_half` | — | 214.229,0 | — | — | 12 |
| `V12_person_branch_1` | — | 188.846,0 | — | — | 3 |
| `V13_person_branch_2` | — | 181.589,0 | — | — | 2 |

_Fonte: `results/supermini-timing-f0_summary.csv`, `results/wokwi-timing-f0_summary.csv`; rango 1 = più veloce._
<!-- /tab:tempi_confronto -->

> **Da scrivere:** se il rapporto Wokwi/SuperMini è uniforme o varia con il vettore, e che cosa dice la correlazione di rango. Nessuna conclusione sulle prestazioni ricavata dai tempi simulati.

### 7.3 Timer e durata della fase di misura

<!-- tab:timer -->
|  | Wokwi (simulato) | SuperMini (fisico) |
|---|---|---|
| Overhead di `esp_timer`, minimo / mediana (µs) | 2 / 3 | — |
| Overhead del contatore di cicli, minimo / mediana (cicli) | 0 / 0 | — |
| Cicli per µs su 20 ms (valido se 160 ± 1%) | 9,998 | — |
| Contatore di cicli valido | no | — |
| Durata della fase di misura, `elapsed_ms` (ms) | 306.349 | — |

_Fonte: righe TIMER e TIMING END dei log originali; l'overhead non è sottratto dai campioni._
<!-- /tab:timer -->

## 8. Memoria

<!-- tab:memoria -->
| Grandezza (B) | Fonte | Binario (statico) | Wokwi (simulato) | SuperMini (fisico) | Fisico − simulato |
|---|---|---|---|---|---|
| Immagine dell'applicazione in flash | build | 739.958 | — | — | — |
| Partizione app0 | build | 1.310.720 | — | — | — |
| Tabelle del modello (flash, const) | firmware | 479.040 | — | — | — |
| RAM statica (.data + .bss) | build | 29.656 | — | — | — |
| Buffer del motore: ingresso | sizeof | 256 | — | — | — |
| Buffer del motore: attivazioni e uscita | sizeof | 208 | — | — | — |
| Banco di prova: riga JSON | sizeof | 1.024 | — | — | — |
| Banco di prova: uscite attese | sizeof | 3.024 | — | — | — |
| Banco di prova: campioni | sizeof | 11.200 | — | — | — |
| Stack del task loop (dimensione) | firmware | 8.192 | — | — | — |
| Stack del task loop, massimo usato (stampa compresa) | runtime | — | 2.136 | — | — |
| Task sonda senza forward(): stack usato | runtime | — | 200 | — | — |
| Task sonda con forward(): stack usato | runtime | — | 480 | — | — |
| Stack netto di forward() | derivata | — | 280 | — | — |
| Heap: dimensione | runtime | — | 315.492 | — | — |
| Heap: minimo libero dall'avvio | runtime | — | 289.952 | — | — |
| Heap: picco usato (stack dei task compresi) | derivata | — | 25.540 | — | — |
| Stima del picco di RAM dati | derivata | — | 55.196 | — | — |

_Fonte: `results/wokwi-timing-f0_memory.csv`, `results/supermini-timing-f0_memory.csv`._
<!-- /tab:memoria -->

Ripartizione fra motore, banco di prova e resto del firmware:

<!-- tab:ripartizione -->
| Parte | Flash (B) | RAM statica (B) | Stack (B), Wokwi / SuperMini | Heap (B), Wokwi / SuperMini |
|---|---|---|---|---|
| Motore: tabelle e buffer | 479.040 | 464 | forward(): 280 / — | nessuna allocazione |
| Banco di prova (solo firmware di misura) | — | 15.248 | — | — |
| Resto del firmware: codice (motore compreso), framework, dati | 260.918 | 13.944 | loop: 2.136 / — | picco: 25.540 / — |
| Totale | 739.958 | 29.656 | — | — |

_Fonte: stesse fonti della tabella precedente; stack e heap a runtime, il resto dal binario._
<!-- /tab:ripartizione -->

> **Da scrivere:** quanta RAM serve al motore (buffer e stack di `forward()`) rispetto al firmware di misura; le tabelle in flash e il margine nella partizione `app0`; se le figure a runtime coincidono fra Wokwi e SuperMini, e perché possono differire (driver USB, heap del framework).

## 9. Prova F0 con il firmware C3-03 sulla SuperMini

<!-- tab:f0 -->
|  | SuperMini (fisico), release `c3-03-f0` | Wokwi (simulato), C3-03 |
|---|---|---|
| Log, run (ruolo) | — | `c3-03/results/wokwi-f0.log`, run 1 |
| Equivalenza (`verify_trace.py`) | — | PASS 14/14 |
| Errore normalizzato massimo (h1, h2, h3, logits) | — | 2,09·10⁻⁷, 1,20·10⁻⁷, 3,00·10⁻⁸, 1,49·10⁻⁸ |
| Traccia identica a quella della sessione C3-04 sulla SuperMini | — | — |
| Traccia identica a quella Wokwi di C3-03 | — | — |
| Stack del task loop, massimo usato (B) | — | 1.848 |
| Heap: dimensione (B) | — | 330.276 |
| Heap: picco usato (B) | — | 25.540 |

_Fonte: `results/supermini-f0_memory.csv`, `results/supermini-f0_trace.jsonl`, `c3-03/results/wokwi-f0.log`._
<!-- /tab:f0 -->

> **Da scrivere:** esito della prova F0 sul chip e coerenza con la sessione di misura (stesso motore e stesse tabelle, firmware diverso).

## 10. Limiti

- Una sola scheda; temperatura e alimentazione non controllate.
- Interrupt inclusi nel tempo misurato: la pausa di un tick ne riduce la variabilità, ma non li esclude.
- Risoluzione di `esp_timer` di 1 µs. Il contatore di cicli è abilitato dal firmware e la sua validità si verifica a ogni run; in Wokwi non è valido.
- Wokwi non riproduce la temporizzazione del chip.
- I tempi F0 non valgono per M-hist; la pipeline completa non è misurata.
- Lo stack di `forward()` è misurato in un task dedicato, non nel task del firmware applicativo.
- La stima del picco di RAM dati esclude il codice in IRAM e i dati della ROM.
- Il log identifica il binario con 64 bit dello SHA-256 dell'ELF.
- Nessuna misura di energia.

> **Da aggiungere** gli eventuali limiti emersi dai log fisici.

## 11. Contributo personale e uso dell'IA

| Parte | Origine |
|---|---|
| Piattaforma, pacchetti, flag, `diagram.json`, `verify_trace.py` | Pacchetto C3-03 del relatore |
| Motore e dati F0 | C3-03, approvato, invariato |
| Impostazione della misura | Ripresa e ampliata dal firmware di `lut-kan-ids` `b0660d0` |
| Protocollo, firmware di misura, script, test e generatore delle tabelle | Sviluppati in questo repository con l'assistenza di un modello di IA (Claude), eseguiti, verificati e documentati dall'autore |
| Esecuzione sulla SuperMini | Relatore |
| Analisi e commento dei risultati | Autore |

> **Da scrivere:** che cosa hai verificato personalmente (prova a secco in Wokwi, revisione del codice, test) e quali correzioni sono nate dalle verifiche (v1.1: SHA-256 dell'ELF e modo della flash; v1.2: run di riferimento e completezza delle sessioni).

## 12. Riproducibilità

Da `c3-04/`, con i log originali in `results/`:

```sh
python -m unittest discover -s tests -v
python tools/log_to_csv.py results/supermini-timing-f0.log --platform supermini --out-prefix results/supermini-timing-f0 --build-log results/build_c3_timing_f0.log --freeze results/freeze_c3_timing_f0.json
python ../c3-03/verify_trace.py ../c3-02/results/reference_vectors.json results/supermini-timing-f0_trace.jsonl
python tools/summarize_timing.py results/supermini-timing-f0_timing_raw.csv --out results/supermini-timing-f0_summary.csv
python tools/log_to_csv.py results/supermini-f0.log --platform supermini --out-prefix results/supermini-f0
python tools/report_tables.py --report C3-04_rapporto.md
```

Se nel log manca il run 1, la conversione si ferma. Un run successivo si usa solo dichiarandolo: `--run N --reason "…"`. Il motivo finisce nei CSV e nella tabella dell'ambiente. `python tools/report_tables.py --check` verifica che le tabelle del rapporto corrispondano ai file di sessione.
