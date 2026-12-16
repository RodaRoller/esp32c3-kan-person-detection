# C3-04 · Protocollo di misura: tempi e memoria della testa KAN/LUT

Versione 1.4 · 16/12/2026 · Autore: Alfredo Febbrari · Revisore: Oleksandr Kuznetsov · **Scelte di misura approvate dal relatore:** interrupt abilitati e inclusi nella misura, run 1 come riferimento, 10 giri di warm-up e 100 misurati.

Il protocollo viene fissato prima di raccogliere i dati. Grandezze, parametri, statistiche e criteri di validità non si modificano dopo aver visto gli esiti. Un'eventuale modifica produce una nuova versione, con data e motivo.

## 1. Perimetro

- **Oggetto:** la testa KAN/LUT 64→24→16→8→2 su feature precalcolate, con il motore approvato in C3-03 (`c3-03/lib/kan_head`), usato senza modifiche.
- **Modello delle misure in questa fase:** F0, la fixture pubblica, con i suoi 14 vettori. Il tempo di calcolo dipende dai dati in due modi: per gli ingressi fuori dal dominio [−2,2; 2,2] la spline non viene valutata, e le operazioni float in software (l'ESP32-C3 non ha FPU) hanno una latenza che varia con gli operandi. I tempi F0 **non** sono quindi i tempi di M-hist. Misurare M-hist richiede una build privata, che non fa parte di questa fase.
- **Pipeline completa (camera → CNN → testa):** non portata e non misurata. C3-04 non riporta tempi né memoria della pipeline.
- **Non si dichiarano:**
  - qualità della classificazione: i vettori F0 sono casi di prova, non un campione, e F0 non è addestrato;
  - generalizzazione sul test storico VWW sovrapposto;
  - energia o consumo: servirebbero misure strumentali specifiche, e non si deducono da tempi o dimensioni.
- **Artefatti esterni:** nessun nuovo artefatto di Giovanni viene usato; le schede VWW-01 e VWW-02 non sono coinvolte.

## 2. Quattro grandezze distinte

| Grandezza | In C3-04 | Come | Riferimento già acquisito |
|---|---|---|---|
| Equivalenza Python/C++ | Sì, per il binario di misura | Fase TRACE del firmware → `verify_trace.py`: tolleranza 2·10⁻⁶·max(1, \|ref\|) su h1, h2, h3 e logit, decisioni identiche | C3-03: F0 14/14 su PC e in Wokwi; M-hist su PC 16 decisioni concordi e 3 rifiuti |
| Qualità della classificazione | No | Solo su dati e checkpoint con provenienza idonea, in una fase separata | — |
| Tempi | Sì, della sola testa | §3 | — |
| Memoria | Sì | §4: persistente in flash, RAM statica, buffer, stack, heap, picco | C3-03: Flash 734.736 B, RAM statica 15.380 B (firmware F0 di C3-03) |

## 3. Misura del tempo

### 3.1 Finestra di misura

**Dentro la finestra:** la sola chiamata `kan::head::forward(x, trace)`, cioè il controllo `isfinite` sui 64 ingressi, i 4 layer, il margine d = z1 − z0 e la decisione.

**Fuori dalla finestra:** la copia dell'ingresso dalla flash al buffer, la pausa che precede la misura, il confronto con l'uscita attesa, la memorizzazione dei campioni, il controllo CRC delle tabelle, la formattazione JSON e la seriale.

### 3.2 Timer e unità

| Timer | Funzione | Risoluzione e unità | Uso |
|---|---|---|---|
| Primario | `esp_timer_get_time()`, basato sul systimer (oscillatore a 40 MHz, indipendente dal clock della CPU) | 1 µs, intero a 64 bit | Finestra esterna |
| Secondario | Contatore di cicli della CPU `mpccr` (CSR 0x7E2), abilitato dal firmware con `cpu_ll_enable_cycle_count()` e letto con `cpu_hal_get_cycle_count()` | 1 ciclo, intero a 32 bit | Finestra interna, dentro quella in µs |

- **Validità del contatore di cicli.** Nelle librerie di ESP-IDF 4.4 non risulta codice che lo abiliti, quindi lo abilita il firmware. A ogni run il firmware misura un'attesa attiva di 20 ms con entrambi i timer: il contatore è valido se i cicli per µs rientrano entro ±1% della frequenza della CPU. Se non è valido, i cicli vengono riportati come `NA` e restano validi i soli µs.
- **Overhead dei timer.** Si misurano 101 coppie di letture consecutive per ciascun timer e si riportano minimo e mediana. L'overhead non viene sottratto dai campioni: è dichiarato a parte.

### 3.3 Condizioni

- **CPU a 160 MHz fissi:** `board_build.f_cpu = 160000000L`; la gestione energetica (DFS) non è abilitata nella configurazione del framework.
- **Flash QIO a 80 MHz.** L'intestazione dell'immagine dichiara DIO, che il ROM di avvio legge su qualunque flash; il bootloader scelto da PlatformIO per la scheda `esp32-c3-devkitm-1` (`bootloader_qio_80m`) abilita poi il QIO. Il modo effettivo è quello letto dal firmware nel controller della flash e riportato nella riga META (`flash_mode`). Le tabelle (479.040 B) restano in flash e vengono lette attraverso la cache da 16 KB, come nell'uso reale: i miss di cache fanno parte del tempo misurato.
- **Interruzioni abilitate** (tick di FreeRTOS a 1 kHz, USB): il loro costo rientra nel tempo misurato. Prima di ogni misura c'è una pausa di 1 tick (`vTaskDelay(1)`), fuori dalla finestra: la misura comincia subito dopo un tick, mentre il task idle e lo stack USB lavorano fuori dalla finestra.
- **Seriale ferma durante le misure:** i campioni restano in RAM e si stampano dopo l'ultima misura.
- Wi-Fi e Bluetooth non vengono inizializzati.

### 3.4 Warm-up, ripetizioni e ordine

- **Ingressi:** i 14 vettori F0 di C3-03, in ordine fisso. Un giro esegue i 14 vettori uno dopo l'altro (ordine round robin).
- **Warm-up:** 10 giri, cioè 140 inferenze, non registrati. Escludono gli effetti del primo accesso a codice e dati.
- **Misure:** 100 giri, cioè 100 campioni per vettore, 1.400 in tutto.
- **Perché round robin:** eventuali derive lente (temperatura, attività di fondo) si distribuiscono su tutti i vettori invece di concentrarsi su uno.
- **Determinismo:** in ogni ripetizione l'uscita completa (h1, h2, h3, logit, d, decisione) viene confrontata bit per bit con quella della fase TRACE dello stesso run. Atteso: `same_output = 100/100` per ogni vettore.

### 3.5 Statistiche

- **Per vettore e aggregate** (`ALL_OK` sui vettori validi, `ALL_REJECT` sui rifiutati, se presenti): n, minimo, p05, p25, mediana, media, p75, p95, massimo, IQR, deviazione standard, CV%.
- **Percentili:** interpolazione lineare tra le statistiche d'ordine (`statistics.quantiles` con `method="inclusive"`, equivalente al default di numpy).
- **Valore di sintesi:** la mediana, per vettore e aggregata. Il massimo si riporta, ma non come tempo tipico, perché può contenere interruzioni.
- **Nessun campione viene scartato:** nessun filtro sugli outlier.

### 3.6 Run di riferimento

Il firmware non misura all'avvio: stampa `READY` ogni 2 s e avvia un run per ogni carattere ricevuto sulla seriale. Il run 1 parte quindi con il monitor già collegato e l'USB a riposo. **Il run 1 è il riferimento.**

- **Nessuna sostituzione automatica.** Se il run 1 manca o è incompleto, la conversione si ferma: gli script non passano da soli a un altro run.
- **Un run successivo si usa solo se dichiarato:** indicato esplicitamente (`--run N`) e motivato (`--reason`). Il motivo finisce nei CSV (`run_role = additional`, `run_reason`) e nel rapporto.
- I run successivi servono anche a valutare la ripetibilità; le loro figure di heap includono i task di misura dello stack dei run precedenti (§4).

### 3.7 Rispetto al protocollo di lut-kan-ids

Il firmware IDS su SuperMini (`lut-kan-ids` `b0660d0`) misurava con `micros()` attorno all'inferenza, stampava a ogni misura e riportava media e deviazione standard su 100 campioni. Qui si aggiungono:
- warm-up e pausa fuori dalla finestra;
- nessuna stampa durante le misure;
- contatore di cicli con verifica di validità;
- mediana e percentili;
- controllo del determinismo;
- identità del binario nel log.

## 4. Memoria

| Metrica | Definizione | Fonte |
|---|---|---|
| `flash_app_used`, `flash_app_partition` | Immagine dell'applicazione e partizione `app0` di `default.csv` (1.310.720 B) | Log di build |
| `tables` | Tabelle LUT, metadati FP16, coefficienti e knot: 479.040 B, `const` in flash (`.rodata`) | Firmware |
| `ram_static_used` | `.data` + `.bss` in DRAM | Log di build |
| `buffer_engine_input`, `buffer_engine_trace` | Buffer del motore: ingresso 256 B, uscite 208 B. Sono gli unici che servirebbero a un firmware applicativo | `sizeof` nel firmware |
| `buffer_test_*` | Buffer del solo firmware di misura: riga JSON 1.024 B, uscite attese, campioni (2 × 14 × 100 × 4 B) | `sizeof` nel firmware |
| `loop_stack_used_max` | Massimo stack usato dal task `loop` (8.192 B), stampa compresa: limite superiore | High-water mark di FreeRTOS |
| `forward_stack_net` | Stack della sola `forward()`: un task dedicato da 4.096 B esegue `forward()` su tutti i vettori; si sottrae lo stack di un task identico che non la esegue | High-water mark di FreeRTOS |
| `heap_size`, `heap_free_min`, `heap_used_peak` | Dimensione dell'heap, minimo libero dall'avvio, picco usato = size − free_min. Il picco comprende gli stack dei task, che FreeRTOS alloca dall'heap | Runtime |
| `ram_data_peak_estimate` | `ram_static_used` + `heap_used_peak`. Stima: esclude il codice in IRAM e i dati riservati alla ROM | Derivata |

Le figure di heap e stack si leggono nel run 1, prima dei task di misura dello stack.

## 5. Simulazione e hardware

- **Lo stesso binario** gira in Wokwi e sulla SuperMini. Il binario di misura è pubblicato in una release, con gli SHA-256 (§6).
- **Wokwi** (`measurement_kind = simulated`): i tempi sono tempi simulati, e il modello di temporizzazione (cache, flash, latenza delle istruzioni) non è quello del chip. In Wokwi la misura serve a provare procedura e strumenti: non se ne traggono conclusioni sulle prestazioni.
- **SuperMini** (`measurement_kind = physical`): solo il log reale raccolto dal relatore. La scheda è identificata nel log da revisione del chip e MAC. Il MAC non si pubblica: il log nel repository è una copia in cui il solo valore del MAC è sostituito con `REDACTED`, e il rapporto non lo riporta; gli originali integrali restano al relatore.
- **Mai insieme:** i dati simulati e quelli fisici non compaiono mai nella stessa riga di riepilogo. Il riepilogo raggruppa per sessione: piattaforma, tipo di misura, firmware, SHA-256 dell'ELF, modello, log e run.
- **Confronto nel rapporto:** i tempi simulati compaiono accanto a quelli fisici, in colonne separate, solo per caratterizzare il simulatore (rapporto fra i tempi e ordinamento dei vettori per costo). Non si usano per stimare né per correggere i tempi del chip.
- **Il test hardware si considera eseguito solo quando esiste il log reale.**

## 6. Oggetti congelati e tracciabilità

| Oggetto | Dove | Identità |
|---|---|---|
| Configurazione | `c3-04/platformio.ini` (piattaforma, pacchetti e flag di C3-03, più `lib_extra_dirs`), `wokwi.toml`, `diagram.json` | SHA-256 nel manifesto |
| Firmware | `c3-04/src/main.cpp`, motore `c3-03/lib/kan_head` | SHA-256 nel manifesto; primi 16 caratteri esadecimali dello SHA-256 di `firmware.elf` stampati nel log (riga META) |
| Tabelle | `c3-03/lib/kan_data_f0/kan_tables.*`, generate da `c3-02/results/lut/layer0..3.npz` | SHA-256 nel manifesto; CRC-32 verificato dal firmware a ogni run |
| Ingressi | 14 vettori F0 in `c3-03/lib/kan_data_f0/kan_vectors.*` | SHA-256 nel manifesto |
| Uscite attese | `c3-02/results/reference_vectors.json` (SHA-256 `45de23c5e712379909bf4d979abca2403e27ebd3a998033da3f40a96179a4729`) | — |
| Procedura | Questo documento, `c3-04/tools/*.py`, `c3-04/tests/test_tools.py`, `c3-03/verify_trace.py` | SHA-256 nel manifesto |
| Binari | `firmware.elf`, `firmware.bin`, `bootloader.bin`, `partitions.bin`, `boot_app0.bin` | Manifesto e release (`SHA256SUMS.txt`) |

**Catena di tracciabilità.** Il log riporta in `elf_sha256` i primi 16 caratteri esadecimali (64 bit) dello SHA-256 di `firmware.elf`. È quanto restituisce `esp_ota_get_app_elf_sha256()` in Arduino-ESP32 2.0.17 (IDF 4.4, `CONFIG_APP_RETRIEVE_LEN_ELF_SHA = 16`), la stessa lunghezza che IDF stampa all'avvio; 64 bit bastano a distinguere i binari di questo lavoro. Lo SHA-256 completo è nel manifesto (`tools/freeze_manifest.py`), che lo lega al commit e agli SHA-256 di sorgenti, ingressi e procedura. `log_to_csv.py --freeze` interrompe la conversione se il prefisso del log non è l'inizio dello SHA-256 nel manifesto, o se è più corto di 16 caratteri.

## 7. Procedura

1. **Build e congelamento**, da `c3-04/`:
   - commit dei sorgenti;
   - `pio run -e c3_timing -v`, con il log di build salvato;
   - `python tools/freeze_manifest.py`;
   - commit del manifesto e del log di build;
   - release dei binari.
2. **Wokwi:** avvio della simulazione, attesa di `READY`, un carattere nel terminale, attesa di `C3-04 DONE run=1`, poi copia del terminale in un file. Fra `TIMING BEGIN` e `TIMING END` il firmware non stampa nulla per tutta la fase di misura: non è un blocco.
3. **SuperMini** (relatore):
   - scrittura in flash dei binari della release con esptool;
   - `pio device monitor --filter log2file`;
   - attesa di `READY`, poi Invio una volta;
   - attesa di `C3-04 DONE run=1`, poi uscita dal monitor.
4. **Analisi**, sui log originali, che restano in `results/` accanto ai CSV:
   - `python -m unittest discover -s tests`: prova degli strumenti, anche su log alterati;
   - `tools/log_to_csv.py`, con la piattaforma dichiarata, il log di build e il manifesto (obbligatorio per i log C3-04), sul run 1;
   - `verify_trace.py` sulla traccia estratta;
   - `tools/summarize_timing.py` sui CSV grezzi;
   - `tools/lut_cost_model.py`, che conta le valutazioni LUT per vettore e strato e adatta la retta tempo–valutazioni (analisi, non criterio di validità);
   - `tools/make_figures.py`, che disegna le figure del rapporto e della tesi (richiede `matplotlib`);
   - `tools/report_tables.py`, che scrive le tabelle del rapporto (`C3-04_rapporto.md`) dai file di sessione.

I comandi completi sono in `c3-04/README.md`.

## 8. Formato dei dati

- **Log seriale.** Una riga per voce, terminata da CRLF, nella forma `C3-04 <TIPO> chiave=valore …`:
  - META, PROTOCOL, MODEL, TRACE BEGIN/END con le righe JSON, TIMER, TIMING BEGIN/END;
  - SAMPLES e CYCLES: una riga per vettore, con i 100 valori separati da virgola;
  - RAM, MEM, STACK, DONE; ABORT in caso di errore.
  - I campioni stanno su 28 righe invece che su 1.400 perché il terminale di VS Code conserva 1.000 righe di storico.
- **CSV.** I modelli, con la sola intestazione, sono in `c3-04/templates/`; le colonne sono definite in `tools/csv_schema.py`.
  - `timing_raw.csv`: un campione per riga, con il contesto completo (piattaforma, tipo di misura, log, run con ruolo e motivo, firmware, ELF, chip, clock, framework, parametri del protocollo);
  - `memory.csv`: una figura per riga, con unità, fonte e nota. Le grandezze del binario (log di build, `sizeof`, costanti del firmware) hanno `measurement_kind = static`: valgono su ogni piattaforma. Quelle misurate a runtime hanno il tipo della sessione (`simulated` o `physical`);
  - `timing_summary.csv`: una riga per vettore e le righe aggregate, per sessione. Tempi con un decimale; deviazione standard con due; CV e cicli/µs con tre. La colonna `checks` riporta i problemi di validità: in un riepilogo scritto vale sempre `ok`. La colonna `notes` riporta i limiti dichiarati: `cycles_invalid` (solo µs), `additional_run` (run diverso dal riferimento).
- **Rapporto.** Le tabelle di `C3-04_rapporto.md` stanno fra marcatori `<!-- tab:… -->` e sono generate da `tools/report_tables.py`; `--check` verifica che corrispondano ai file di sessione.

## 9. Criteri di validità di una sessione

Fissati prima delle misure. Una sessione è il run 1 di un log (o il run dichiarato secondo il §3.6). È valida se:

1. il CRC delle tabelle è corretto (`crc=ok`) e non compare nessun `ABORT`;
2. è completa:
   - il run termina con `DONE`;
   - TRACE, SAMPLES e CYCLES contengono tutti i 14 vettori del file di riferimento, una sola volta e nello stato atteso;
   - ogni vettore ha 100 campioni interi;
   - sono presenti le righe TIMER, TIMING BEGIN ed END, RAM, MEM e STACK;
3. `verify_trace.py` sulla traccia del run dà PASS 14/14;
4. `same_output` vale 100/100 per ogni vettore;
5. i parametri sono quelli approvati: 10 giri di warm-up e 100 misurati, ordine round robin, pausa di 1 tick, finestra `head::forward`;
6. il prefisso dello SHA-256 dell'ELF nel log è l'inizio di quello nel manifesto, il file di riferimento è quello congelato, e gli SHA-256 dei binari della release coincidono con il manifesto.

**Controllo automatico.** `log_to_csv.py` verifica i criteri 1, 2, 4, 5 e 6 (per la parte che dipende dal log) prima di scrivere qualunque file. Una sessione che non li soddisfa è dichiarata non valida, con l'elenco dei problemi, e non produce CSV. `summarize_timing.py` ripete sui CSV i controlli di completezza e di determinismo e, se fallisce, non scrive il riepilogo. Il criterio 3 si verifica con `verify_trace.py`, che `report_tables.py` riusa per le tabelle.

Per il log del firmware C3-03 (prova F0) valgono i criteri 1, 2 e 3, con la traccia completa e le righe RAM e MEM del suo formato.

Per usare i cicli serve inoltre `cycles_valid = 1`; altrimenti si riportano i soli µs, dichiarandolo.

Una sessione non valida si riporta come tale, con il motivo. Non si ripete in modo selettivo finché "va bene": ogni ripetizione si dichiara. I risultati si riportano anche se tempi o memoria non raggiungono le attese.

## 10. Limiti noti

- Le interruzioni sono incluse nel tempo. La pausa di 1 tick ne riduce la variabilità, ma non le esclude.
- La risoluzione di `esp_timer` è di 1 µs; il contatore di cicli è più fine, ma è abilitato dal firmware e la sua validità si verifica a ogni run.
- Wokwi non riproduce la temporizzazione del chip.
- I tempi F0 non valgono per M-hist (§1).
- Una sola scheda; temperatura e alimentazione non sono controllate.
- `forward_stack_net` viene misurato in un task dedicato: lo stesso codice con la stessa profondità di chiamata, ma non nello stesso task del firmware applicativo.
- `ram_data_peak_estimate` esclude il codice in IRAM e i dati della ROM.
- Nessuna misura di energia.
- Il log identifica il binario con 64 bit dello SHA-256 dell'ELF, non con l'hash completo (§6).

## 11. Revisioni

| Versione | Data | Modifiche | Motivo |
|---|---|---|---|
| 1 | 8/12/2026 | Prima stesura | — |
| 1.1 | 9/12/2026 | §3.3: flash QIO, non DIO. §6 e §9: confronto sul prefisso di 16 caratteri dello SHA-256 dell'ELF; `log_to_csv.py` adeguato, e ora indica dove si interrompe un log incompleto. §7: nessuna stampa durante la fase di misura. | Prova a secco in Wokwi: il firmware stampa 16 caratteri dello SHA-256 e `flash_mode=qio`; la v1 riportava DIO, il modo scritto nell'intestazione dell'immagine. Firmware, parametri e statistiche invariati; il criterio 5 cambia solo nel modo di confrontare lo SHA-256. Nessun tempo era stato raccolto: il log del primo run in Wokwi si interrompe dopo `TIMING BEGIN` ed è conservato come tentativo incompleto. |
| 1.2 | 13/12/2026 | §3.6: nessuna sostituzione automatica del run 1; un run successivo solo con `--run N` e `--reason`, registrati nei CSV. §9: criteri di completezza espliciti, controllati da `log_to_csv.py` e `summarize_timing.py`; una sessione incompleta è dichiarata non valida e non produce file; `--freeze` obbligatorio per i log C3-04, con il controllo del file di riferimento congelato. §8: `run_role` e `run_reason`; `measurement_kind = static` per le grandezze del binario; `checks` separato da `notes`; riepilogo per sessione (log compreso). §5: confronto con la simulazione solo come caratterizzazione del simulatore. §7: test degli strumenti e generatore delle tabelle del rapporto. | Richieste del relatore sulla verifica degli script: (1) con il run 1 incompleto `log_to_csv.py` sceglieva da solo il primo run completo; (2) togliendo una riga SAMPLES produceva un CSV con 13 vettori e 1.300 campioni. Inoltre: il messaggio "rows with checks to review" mescolava validità e limiti dichiarati, e le grandezze del binario risultavano `simulated`. Firmware, parametri e statistiche invariati; scelte di misura approvate dal relatore. I CSV della sessione Wokwi sono rigenerati dallo stesso log. |
| 1.3 | 14/12/2026 | §8: decimali del riepilogo (CV e cicli/µs con tre, deviazione standard con due). §5: MAC non pubblicato. §7: analisi del costo delle LUT (`lut_cost_model.py`) e figure (`make_figures.py`); il rapporto verifica anche i binari della release rispetto al manifesto. | Analisi dei log fisici: il riepilogo arrotondava CV e cicli/µs a un decimale (160,0 invece di 159,987), come segnalato dal relatore; il relatore ha chiesto di non pubblicare il MAC della scheda e di approfondire il comportamento di V05. Misura, firmware, parametri, statistiche e criteri di validità invariati. |
| 1.4 | 16/12/2026 | §7: `lut_cost_model.py` verifica anche la sensibilità della retta ai singoli vettori (ricalcolo senza ciascuno; retta senza il più influente, V05, con la sua estrapolazione) e il segno dei residui; rapporto §7.4 e didascalia della figura 4 aggiornati. | Suggerimenti del relatore sulla verifica dei risultati. Misura, firmware, parametri, statistiche e criteri di validità invariati. |
