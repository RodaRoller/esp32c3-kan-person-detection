# C3-04 · Rapporto: tempi e memoria della testa KAN/LUT F0 su ESP32-C3

Revisione finale · 16/12/2026 · Autore: Alfredo Febbrari · Relatore: Oleksandr Kuznetsov

**Stato.** Misure fisiche eseguite dal relatore sulla ESP32-C3 SuperMini il 13/12/2026; analisi riprodotta in modo indipendente con gli strumenti del repository. Le tabelle comprese fra i marcatori `<!-- tab:… -->` sono generate da `tools/report_tables.py` a partire dai file di sessione e non si modificano a mano; le figure sono generate da `tools/make_figures.py` (§12).

## 1. Sintesi

Sulla ESP32-C3 SuperMini, a 160 MHz, la testa KAN/LUT F0 (64→24→16→8→2) supera la verifica numerica con entrambi i firmware: 14/14 vettori entro la tolleranza di 2·10⁻⁶, con errore normalizzato massimo 2,09·10⁻⁷, e uscite identiche alla traccia in tutte le 1.400 misure. Una chiamata a `head::forward()` richiede da 15,0 a 31,0 ms secondo l'ingresso (mediana complessiva 29,97 ms, caso peggiore 30,99 ms). Lo stesso ingresso, ripetuto 100 volte con gli interrupt attivi, varia al massimo di 10 µs: la variabilità è fra ingressi, non fra ripetizioni.

Il tempo segue il numero di valutazioni LUT, cioè quanti ingressi cadono nel dominio delle spline: t ≈ 11,0 ms + 9,40 µs per valutazione (R² 0,976). `V05_out_of_domain`, con tutti gli ingressi fuori dominio nel primo strato, ne esegue 448 invece di 2.064 e impiega circa la metà del tempo (§7.4). La pendenza dipende soprattutto da V05: senza di esso vale 8,49 µs (R² 0,846). La retta è quindi una descrizione, e le LUT valgono fra il 58% e il 64% del tempo a pieno carico.

Il motore usa 464 B di buffer statici e 276 B di stack, senza allocazioni dinamiche; le tabelle occupano 479.040 B di flash. Wokwi riproduce i calcoli bit per bit, ma non i tempi (6,8–7,5 volte quelli fisici).

Questi risultati validano la correttezza numerica e le prestazioni della sola testa F0. Non dicono nulla sulla qualità del riconoscimento delle persone (§2.1).

## 2. Oggetto e perimetro

- **Misurato:** la sola testa KAN/LUT 64→24→16→8→2, con il motore approvato in C3-03 (`c3-03/lib/kan_head`) e le tabelle F0, sui 14 vettori di riferimento. Finestra di misura: la chiamata `kan::head::forward()` (protocollo §3.1).
- **Non misurato:** la pipeline completa (camera → CNN → testa), che non è stata portata. Nessun tempo e nessuna memoria della pipeline compaiono in questo rapporto.
- **F0 non è M-hist.** Il tempo dipende dai dati (§7.4): i tempi F0 non valgono per il modello addestrato.
- **Simulazione e hardware.** Wokwi serve a provare procedura e strumenti. I suoi tempi compaiono accanto a quelli fisici solo per caratterizzare il simulatore (§7.2).

### 2.1 Validazione della testa F0 e qualità del riconoscimento

| Queste prove validano | Queste prove non valutano |
|---|---|
| L'equivalenza numerica del motore C++ sul chip rispetto al riferimento Python, sui 14 vettori di prova (§6) | L'accuratezza nel rilevamento delle persone: F0 ha pesi non addestrati e i vettori sono casi di prova costruiti, non immagini |
| Il determinismo: stessa uscita, bit per bit, in 1.400 esecuzioni (§6) | Le prestazioni sul dataset VWW o su immagini reali |
| Il tempo di esecuzione della testa e la sua dipendenza dagli ingressi (§7) | La latenza della pipeline completa e il consumo di energia |
| L'occupazione di memoria del motore e del firmware (§8) | Il comportamento del modello addestrato M-hist sul chip |

Le decisioni `person` e `no_person` dei vettori (2 e 12) servono solo a verificare che il chip prenda la stessa decisione del riferimento Python a parità di ingresso: non sono classificazioni di immagini. La qualità del riconoscimento si misura con il modello addestrato su dati reali, fuori dal perimetro di C3-04.

## 3. Metodo

Protocollo: `C3-04_protocollo.md`. Le misure sono state acquisite con la versione 1.1, le cui scelte di misura (interrupt abilitati e inclusi, run 1 come riferimento, 10 giri di warm-up e 100 misurati) sono state approvate dal relatore. Le versioni 1.2 e 1.3 modificano solo i controlli e gli strumenti di analisi, non la misura.

- **Timer:** `esp_timer` in µs per la finestra esterna; contatore di cicli della CPU per la finestra interna, usato perché concorda con `esp_timer` entro ±1% di 160 cicli/µs (misurati 159,987).
- **Ripetizioni:** 10 giri di warm-up e 100 misurati; un giro = i 14 vettori in ordine fisso. Pausa di un tick prima di ogni misura, fuori dalla finestra.
- **Determinismo:** a ogni ripetizione l'uscita completa è confrontata bit per bit con quella della fase TRACE dello stesso run.
- **Statistiche:** mediana come valore di sintesi; percentili con interpolazione lineare; nessun campione scartato.
- **Validità:** i criteri del protocollo §9 sono controllati da `log_to_csv.py` e da `summarize_timing.py` prima di produrre i file.

**Acquisizione sulla SuperMini (relatore).** Binari delle release `c3-03-f0` e `c3-04-timing-f0-r1`, con gli SHA-256 verificati prima della scrittura (`results/supermini-release.json`). Lettura via USB Serial/JTAG a 115200 baud con pySerial (DTR = 1, RTS = 0), senza il filtro del monitor di PlatformIO previsto dal protocollo §7: la finestra di misura e i campioni non ne dipendono. Un solo run per firmware: C3-03 ha eseguito la prova all'avvio; per C3-04 il programma ha inviato un LF dopo `READY` e ha acquisito il log fino a `DONE run=1`. Nella copia del log C3-04 il solo valore del MAC è sostituito con `REDACTED`; gli originali integrali sono conservati dal relatore.

**Riproduzione indipendente.** Dai due log, con gli strumenti di questo repository, si ottengono gli stessi 1.400 campioni (identificativo, ripetizione, µs e cicli), le stesse figure di memoria, le stesse statistiche e le stesse tracce dei file del relatore. Cambiano solo le colonne aggiunte nelle versioni 1.2 e 1.3 e il numero di decimali.

## 4. Oggetti congelati

- **Tag:** `c3-04-timing-f0` (firmware e protocollo v1), `-r1`, `-r2`, `-r3` (protocollo v1.1, v1.2, v1.3). Il firmware è lo stesso in tutti.
- **Binari:** release `c3-04-timing-f0-r1`, valida per tutte le revisioni. Per la prova F0: release `c3-03-f0`.

<!-- tab:oggetti -->
| Oggetto | Identità |
|---|---|
| Commit del congelamento | `0fba61622e56d94e05c892d49dd71ad9187e0af6` |
| `firmware.elf` | SHA-256 `27be693ecba79bad4458909dd89028b9e7ac5da1f199554d4318cc207291c04a` |
| `firmware.bin` | SHA-256 `38b0153def725e508cc478e3f98ac3183d605bd1da9bb5b9f9dc6c6cb7fbf979` |
| `bootloader.bin` | SHA-256 `30d47ab1f344cfa69f6b2f718ffa72fc7baea6db047eaabefea162db29e6821c` |
| `partitions.bin` | SHA-256 `148b959cbff1c38aa8e1d5c0ba9d612c54997b945e56a63f41223eef650653a1` |
| `boot_app0.bin` | SHA-256 `f94c5d786a7a8fab06ac5d10e33bf37711a6697636dc037559ea19cc410a17f0` |
| `c3-02/results/reference_vectors.json` | SHA-256 `45de23c5e712379909bf4d979abca2403e27ebd3a998033da3f40a96179a4729` |
| `c3-03/lib/kan_data_f0/kan_vectors.h` | SHA-256 `83a0375e5738290107083f6151b9a4945757c18928d33ef0b21e994a8acbb94d` |
| `c3-03/lib/kan_data_f0/kan_vectors.cpp` | SHA-256 `869ad072888194081d4ebb3ef2fc76e2ffd1f2a36006d1addebb102574ec2ab6` |
| Protocollo al congelamento | SHA-256 `1d0fc397b40a0ba70489b2e9a0722f0aadb236e76e590f7768fdb822dbed243d` |

_Fonte: `results/freeze_c3_timing_f0.json`._
<!-- /tab:oggetti -->

## 5. Sessioni

### 5.1 Tutte le sessioni, dichiarate

| Sessione | Piattaforma | Esito | Uso nel rapporto |
|---|---|---|---|
| `wokwi-timing-f0_attempt1_incomplete.log`, run 1 | Wokwi | Non valida: log copiato durante la fase di misura, prima di `DONE` | No |
| `wokwi-timing-f0.log`, run 1 | Wokwi | Valida | Sì, come simulazione |
| `supermini-f0.log`, run 1, release `c3-03-f0` | SuperMini | Valida (criteri 1–3) | Sì, prova F0 (§9) |
| `supermini-timing-f0.log`, run 1, release `c3-04-timing-f0-r1` | SuperMini | Valida (criteri 1–6) | Sì, misura fisica |

### 5.2 Ambiente di esecuzione

Il MAC della scheda non è pubblicato.

<!-- tab:ambiente -->
|  | Wokwi (simulato) | SuperMini (fisico) |
|---|---|---|
| Tipo di misura | simulated | physical |
| Firmware | c3-04-timing | c3-04-timing |
| Log | `wokwi-timing-f0.log` | `supermini-timing-f0.log` |
| SHA-256 del log (inizio) | `4c60cddfa595fc63` | `0a71d51444f37117` |
| Run (ruolo) | 1 (reference) | 1 (reference) |
| Chip, revisione | ESP32-C3, rev 3 | ESP32-C3, rev 4 |
| CPU (MHz) | 160 | 160 |
| Flash (modo, MHz) | qio, 80 | qio, 80 |
| Arduino, IDF, GCC | 2.0.17, v4.4.7-dirty, 8.4.0 | 2.0.17, v4.4.7-dirty, 8.4.0 |
| ELF (prefisso SHA-256) | `27be693ecba79bad` | `27be693ecba79bad` |
| Contatore di cicli valido | no: solo µs | sì |

_Fonte: `results/wokwi-timing-f0_memory.csv`, `results/supermini-timing-f0_memory.csv`._
<!-- /tab:ambiente -->

### 5.3 Validità

<!-- tab:validita -->
| Criterio (protocollo §9) | Wokwi (simulato) | SuperMini (fisico) |
|---|---|---|
| Log originale accanto ai CSV, stesso SHA-256 | sì | sì |
| 1. CRC delle tabelle, nessun ABORT | ok (log_to_csv) | ok (log_to_csv) |
| 2. Completezza | 14/14 vettori × 100 campioni | 14/14 vettori × 100 campioni |
| 3. Equivalenza (`verify_trace.py`) | PASS 14/14 | PASS 14/14 |
| 4. `same_output` | 100/100 su 14/14 vettori | 100/100 su 14/14 vettori |
| 5. Parametri approvati | W=10, R=100, round_robin, head::forward | W=10, R=100, round_robin, head::forward |
| 6. ELF e binari = manifesto | ELF: sì | ELF: sì; 4 binari della release: sì |

_Fonte: file di sessione e manifesto; una sessione non valida non produce CSV._
<!-- /tab:validita -->

## 6. Equivalenza numerica

<!-- tab:equivalenza -->
|  | Wokwi (simulato) | SuperMini (fisico) |
|---|---|---|
| Esito | PASS 14/14 | PASS 14/14 |
| Errore normalizzato massimo, h1 | 2,09·10⁻⁷ | 2,09·10⁻⁷ |
| Errore normalizzato massimo, h2 | 1,20·10⁻⁷ | 1,20·10⁻⁷ |
| Errore normalizzato massimo, h3 | 3,00·10⁻⁸ | 3,00·10⁻⁸ |
| Errore normalizzato massimo, logits | 1,49·10⁻⁸ | 1,49·10⁻⁸ |
| Decisioni person / no_person | 2 / 12 | 2 / 12 |
| Traccia identica, carattere per carattere, a Wokwi | — | sì |

_Fonte: tracce `_trace.jsonl`; errore = |y − ref| / max(1, |ref|), tolleranza 2,00·10⁻⁶._
<!-- /tab:equivalenza -->

Sul chip tutti i 14 vettori rientrano nella tolleranza di 2·10⁻⁶, con un margine di circa un ordine di grandezza (errore massimo 2,09·10⁻⁷, su h1). La traccia fisica coincide carattere per carattere con quella di Wokwi, e con quella del firmware C3-03 sullo stesso chip (§9). È atteso: lo stesso binario esegue la stessa sequenza di operazioni float in software, quindi produce gli stessi bit su qualunque esecutore fedele al set di istruzioni. Il simulatore riproduce dunque i calcoli; non riproduce i tempi (§7.2).

## 7. Tempi della testa

### 7.1 Misure fisiche

<!-- tab:tempi_fisici -->
| Vettore | n | min | mediana | p95 | max | max − min | IQR | CV % | cicli (mediana) | cicli/µs |
|---|---|---|---|---|---|---|---|---|---|---|
| `V00_zeros` | 100 | 28.971 | 28.971,0 | 28.971,0 | 28.971 | 0 | 0,0 | 0,000 | 4.635.106 | 159,991 |
| `V01_knots` | 100 | 29.493 | 29.493,5 | 29.494,0 | 29.494 | 1 | 1,0 | 0,002 | 4.718.705 | 159,991 |
| `V02_knots_shifted` | 100 | 29.506 | 29.506,0 | 29.506,0 | 29.514 | 8 | 0,0 | 0,004 | 4.720.785 | 159,994 |
| `V03_lut_samples` | 100 | 30.417 | 30.417,0 | 30.417,0 | 30.423 | 6 | 0,0 | 0,002 | 4.866.412 | 159,990 |
| `V04_sample_midpoints` | 100 | 30.921 | 30.921,0 | 30.921,0 | 30.921 | 0 | 0,0 | 0,000 | 4.947.119 | 159,992 |
| `V05_out_of_domain` | 100 | 15.009 | 15.009,0 | 15.009,0 | 15.009 | 0 | 0,0 | 0,000 | 2.401.152 | 159,981 |
| `V06_relu_like_small` | 100 | 30.775 | 30.775,5 | 30.776,0 | 30.776 | 1 | 1,0 | 0,002 | 4.923.816 | 159,991 |
| `V07_relu_like_wide` | 100 | 28.837 | 28.838,0 | 28.838,0 | 28.844 | 7 | 1,0 | 0,003 | 4.613.889 | 159,993 |
| `V08_uniform_domain` | 100 | 30.980 | 30.982,0 | 30.982,0 | 30.987 | 7 | 2,0 | 0,004 | 4.956.845 | 159,991 |
| `V09_normal` | 100 | 30.618 | 30.618,0 | 30.618,0 | 30.618 | 0 | 0,0 | 0,000 | 4.898.608 | 159,991 |
| `V10_uniform_positive` | 100 | 30.910 | 30.911,0 | 30.912,0 | 30.912 | 2 | 2,0 | 0,003 | 4.945.561 | 159,994 |
| `V11_constant_half` | 100 | 30.767 | 30.768,0 | 30.769,0 | 30.777 | 10 | 2,0 | 0,004 | 4.922.622 | 159,992 |
| `V12_person_branch_1` | 100 | 26.891 | 26.893,0 | 26.893,0 | 26.898 | 7 | 2,0 | 0,004 | 4.302.695 | 159,993 |
| `V13_person_branch_2` | 100 | 25.762 | 25.762,0 | 25.762,0 | 25.769 | 7 | 0,0 | 0,003 | 4.121.715 | 159,992 |
| `ALL_OK` | 1400 | 15.009 | 29.965,5 | 30.980,0 | 30.987 | 15.978 | 1.938,0 | 14,217 | 4.794.169 | 159,990 |

_Fonte: `results/supermini-timing-f0_summary.csv`; tempi in µs (`esp_timer`), cicli da `mpccr`; tutti i vettori nello stato `ok`._

Caso peggiore per mediana: `V08_uniform_domain`, 30.982,0 µs. Massimo assoluto: 30.987 µs (`V08_uniform_domain`).
<!-- /tab:tempi_fisici -->

![Figura 1](figures/fig1_latenza_vettori.png)

- **Tempo tipico e caso peggiore.** Tredici vettori su 14 stanno fra 25,8 e 31,0 ms; il caso peggiore è `V08_uniform_domain`, 30,98 ms di mediana e 30,99 ms di massimo. Per dimensionare un sistema embedded conta il caso peggiore, non la media.
- **Ripetibilità.** Per ogni vettore la differenza fra massimo e minimo su 100 ripetizioni non supera 10 µs (0,03%), con gli interrupt attivi; per 4 vettori è zero. La pausa di un tick allinea l'inizio di ogni misura al tick di FreeRTOS, quindi ogni finestra contiene circa lo stesso numero di interrupt: la variazione residua è compatibile con un interrupt in più o in meno, non con fluttuazioni del calcolo.
- **Due timer concordi.** Per ogni campione, il tempo in µs e i cicli divisi per 160 differiscono al massimo di 2,03 µs.
- **Dipendenza dall'input.** La variabilità sta tutta fra ingressi diversi: da 15,0 ms (`V05`) a 31,0 ms. §7.4 ne spiega l'origine.

### 7.2 Confronto con la simulazione

I tempi di Wokwi non stimano quelli del chip: il simulatore non riproduce cache, flash e latenza delle istruzioni del chip (protocollo §5). La tabella li mette accanto ai tempi fisici solo per caratterizzare il simulatore: di quanto si scosta, e se conserva l'ordinamento dei vettori per costo.

<!-- tab:tempi_confronto -->
| Vettore | SuperMini, mediana (µs, fisico) | Wokwi, mediana (µs, simulato) | Wokwi / SuperMini | Rango SuperMini | Rango Wokwi |
|---|---|---|---|---|---|
| `V00_zeros` | 28.971,0 | 199.763,0 | 6,90 | 5 | 4 |
| `V01_knots` | 29.493,5 | 200.071,0 | 6,78 | 6 | 5 |
| `V02_knots_shifted` | 29.506,0 | 200.230,0 | 6,79 | 7 | 6 |
| `V03_lut_samples` | 30.417,0 | 209.991,0 | 6,90 | 8 | 8 |
| `V04_sample_midpoints` | 30.921,0 | 213.343,0 | 6,90 | 13 | 11 |
| `V05_out_of_domain` | 15.009,0 | 112.646,0 | 7,51 | 1 | 1 |
| `V06_relu_like_small` | 30.775,5 | 213.051,0 | 6,92 | 11 | 10 |
| `V07_relu_like_wide` | 28.838,0 | 201.027,0 | 6,97 | 4 | 7 |
| `V08_uniform_domain` | 30.982,0 | 214.579,0 | 6,93 | 14 | 14 |
| `V09_normal` | 30.618,0 | 211.996,0 | 6,92 | 9 | 9 |
| `V10_uniform_positive` | 30.911,0 | 214.528,0 | 6,94 | 12 | 13 |
| `V11_constant_half` | 30.768,0 | 214.229,0 | 6,96 | 10 | 12 |
| `V12_person_branch_1` | 26.893,0 | 188.846,0 | 7,02 | 3 | 3 |
| `V13_person_branch_2` | 25.762,0 | 181.589,0 | 7,05 | 2 | 2 |

_Fonte: `results/supermini-timing-f0_summary.csv`, `results/wokwi-timing-f0_summary.csv`; rango 1 = più veloce._

Rapporto Wokwi / SuperMini da 6,78 a 7,51; correlazione di rango di Spearman tra i due ordinamenti ρ = 0,952 su 14 vettori. Caratterizzano il simulatore, non le prestazioni del chip.
<!-- /tab:tempi_confronto -->

![Figura 3](figures/fig3_simulato_fisico.png)

Wokwi è da 6,8 a 7,5 volte più lento del chip, e conserva in larga parte l'ordinamento dei vettori (ρ = 0,952). Su 91 coppie di vettori, 6 sono ordinate diversamente:
- in tre coppie i tempi fisici differiscono di non più dello 0,5%;
- le altre tre coinvolgono `V07`, che salta 216 valutazioni LUT.

Il rapporto non è costante: è massimo per `V05` (7,51), che salta quasi tutto il lavoro sulle LUT. Entrambi i fatti sono coerenti con un costo delle LUT relativamente più alto sul chip che nel simulatore (§7.4).

### 7.3 Timer e durata della fase di misura

<!-- tab:timer -->
|  | Wokwi (simulato) | SuperMini (fisico) |
|---|---|---|
| Overhead di `esp_timer`, minimo / mediana (µs) | 2 / 3 | 0 / 1 |
| Overhead del contatore di cicli, minimo / mediana (cicli) | 0 / 0 | 1 / 1 |
| Cicli per µs su 20 ms (valido se 160 ± 1%) | 9,998 | 159,987 |
| Contatore di cicli valido | no | sì |
| Durata della fase di misura, `elapsed_ms` (ms) | 306.349 | 44.651 |

_Fonte: righe TIMER e TIMING END dei log originali; l'overhead non è sottratto dai campioni._
<!-- /tab:timer -->

### 7.4 V05, il dominio delle spline e il costo delle LUT

**Il meccanismo, dal codice** (`kan_engine.h`, `layer_forward`). Per ogni ingresso x_i di uno strato il motore calcola una volta SiLU(x_i) e la posizione nella griglia dei nodi. Se x_i cade nel dominio chiuso [t₀, t_K] = [−2,2; 2,2] (in float32 ±2,20000005), per ognuno degli OUT archi uscenti esegue una **valutazione LUT**: legge da flash `ymin` e `scale` del segmento (FP16, anche subnormali), li converte in float, legge due campioni a 8 bit, li dequantizza e interpola. Se x_i è fuori dominio questo blocco è saltato: la spline vale 0 e l'arco si riduce al ramo SiLU. L'aggiornamento y_j += m·(w_b·SiLU + w_s·s) si esegue in entrambi i casi.

Il numero di valutazioni LUT per inferenza è quindi N = Σ (ingressi nel dominio × OUT) sui quattro strati. Con tutti gli ingressi nel dominio N = 1.536 + 384 + 128 + 16 = 2.064, e il primo strato ne vale il 74%.

**V05.** I 64 ingressi di `V05_out_of_domain` sono costruiti appena fuori dai bordi del dominio (±2,20000029) o lontani (±2,5, ±3, ±10): nel primo strato nessun ingresso è nel dominio e le 1.536 valutazioni sono saltate. Anche 5 delle 24 attivazioni h1 escono dal dominio, quindi il secondo strato ne esegue 304 invece di 384. In totale N = 448, il 22% del caso pieno. I conteggi per strato sono calcolati con lo stesso test in float32 del motore, sugli ingressi di riferimento (strato 1) e sulle attivazioni della traccia (strati 2–4):

<!-- tab:costo_lut -->
| Vettore | Ingressi nel dominio, L1 / L2 / L3 / L4 | Valutazioni LUT, L1 + L2 + L3 + L4 | SuperMini, mediana (ms) | SuperMini, retta (ms) | Residuo (µs) | Wokwi, mediana (ms, simulato) | Residuo Wokwi (µs) |
|---|---|---|---|---|---|---|---|
| `V00_zeros` | 64 / 24 / 16 / 8 | 1536 + 384 + 128 + 16 = 2.064 | 28,971 | 30,437 | −1.466 | 199,8 | −10.268 |
| `V01_knots` | 64 / 24 / 16 / 8 | 1536 + 384 + 128 + 16 = 2.064 | 29,494 | 30,437 | −944 | 200,1 | −9.960 |
| `V02_knots_shifted` | 64 / 24 / 16 / 8 | 1536 + 384 + 128 + 16 = 2.064 | 29,506 | 30,437 | −931 | 200,2 | −9.801 |
| `V03_lut_samples` | 64 / 24 / 16 / 8 | 1536 + 384 + 128 + 16 = 2.064 | 30,417 | 30,437 | −20 | 210,0 | −40 |
| `V04_sample_midpoints` | 64 / 24 / 16 / 8 | 1536 + 384 + 128 + 16 = 2.064 | 30,921 | 30,437 | 484 | 213,3 | 3.312 |
| `V05_out_of_domain` | 0 / 19 / 16 / 8 | 0 + 304 + 128 + 16 = 448 | 15,009 | 15,241 | −232 | 112,6 | −2.145 |
| `V06_relu_like_small` | 64 / 24 / 16 / 8 | 1536 + 384 + 128 + 16 = 2.064 | 30,776 | 30,437 | 338 | 213,1 | 3.020 |
| `V07_relu_like_wide` | 55 / 24 / 16 / 8 | 1320 + 384 + 128 + 16 = 1.848 | 28,838 | 28,406 | 432 | 201,0 | 3.726 |
| `V08_uniform_domain` | 64 / 24 / 16 / 8 | 1536 + 384 + 128 + 16 = 2.064 | 30,982 | 30,437 | 545 | 214,6 | 4.548 |
| `V09_normal` | 63 / 24 / 16 / 8 | 1512 + 384 + 128 + 16 = 2.040 | 30,618 | 30,211 | 407 | 212,0 | 3.379 |
| `V10_uniform_positive` | 64 / 24 / 16 / 8 | 1536 + 384 + 128 + 16 = 2.064 | 30,911 | 30,437 | 474 | 214,5 | 4.497 |
| `V11_constant_half` | 64 / 24 / 16 / 8 | 1536 + 384 + 128 + 16 = 2.064 | 30,768 | 30,437 | 331 | 214,2 | 4.198 |
| `V12_person_branch_1` | 47 / 24 / 16 / 8 | 1128 + 384 + 128 + 16 = 1.656 | 26,893 | 26,601 | 292 | 188,8 | 2.861 |
| `V13_person_branch_2` | 42 / 24 / 16 / 8 | 1008 + 384 + 128 + 16 = 1.536 | 25,762 | 25,472 | 290 | 181,6 | 2.676 |

_Fonte: `results/lut_cost_model.csv` (`tools/lut_cost_model.py`); ingressi di L1 dal file di riferimento, di L2–L4 dalla traccia (h1, h2, h3); dominio di ogni strato [−2,2; 2,2] in float32._
<!-- /tab:costo_lut -->

**Il modello.** Una retta sulle mediane dei 14 vettori descrive il tempo fisico con R² = 0,976:

<!-- tab:costo_lut_fit -->
| Retta t = a + b · N_LUT sulle mediane dei 14 vettori | SuperMini (fisico) | Wokwi (simulato) | Wokwi / SuperMini |
|---|---|---|---|
| Parte costante a (ms) | 11,029 | 88,387 | 8,01 |
| Costo per valutazione LUT b (µs) | 9,403 | 58,936 | 6,27 |
| Costo per valutazione LUT b (cicli) | 1.505 | — | — |
| R² | 0,9763 | 0,9542 | — |
| Residuo massimo (µs) | 1.466 | 10.268 | — |
| Errore leave-one-out, RMSE (µs) | 811 | 7.250 | — |
| Quota delle LUT a 2.064 valutazioni | 63,8 % | 57,9 % | — |
| Senza `V05` (13 vettori): costo b (µs) | 8,485 | 50,462 | 5,95 |
| Senza `V05`: R² | 0,8455 | 0,7150 | — |
| Senza `V05`: quota delle LUT a 2.064 valutazioni | 57,7 % | 49,7 % | — |
| Senza `V05`: `V05` estrapolato / misurato (ms) | 16,66 / 15,009 | 127,9 / 112,6 | — |
| Costo b togliendo uno qualsiasi degli altri vettori (µs) | 9,357–9,529 | 58,546–59,817 | — |

_Fonte: `results/lut_cost_fit.json` (`tools/lut_cost_model.py`)._

Residui delle due sessioni: correlazione di Pearson 0,982; stesso segno in 14 vettori su 14.
<!-- /tab:costo_lut_fit -->

![Figura 2](figures/fig2_costo_lut.png)

Sui 14 vettori ogni valutazione LUT costa circa 9,40 µs, circa 1.505 cicli; la parte che non dipende dal dominio vale circa 11,0 ms. Questa parte comprende i 2.064 aggiornamenti y_j (tre moltiplicazioni e due addizioni in float software, tre coefficienti letti da flash), più SiLU e posizione nella griglia per i 112 ingressi dei quattro strati. Con N = 2.064 le LUT pesano il 64% del tempo. `V05` ne esegue il 22%, quindi il tempo atteso è 0,36 + 0,64 × 0,22 ≈ 0,50 del caso pieno. La misura è 0,495 della media dei nove vettori con tutti gli ingressi nel dominio (15,01 ms contro 30,31 ms): **la metà del tempo è la conseguenza diretta del dominio delle spline**.

**Sensibilità della retta a V05.** V05 è l'unico vettore lontano da N = 2.064: gli altri 13 stanno fra 1.536 e 2.064 valutazioni, un intervallo in cui gli scarti dovuti agli operandi (fino a 1,5 ms) pesano quanto l'effetto delle LUT. Per questo è il punto che determina di più la pendenza:
- togliendo uno qualsiasi degli altri vettori, il costo per valutazione resta fra 9,36 e 9,53 µs;
- togliendo V05 scende a 8,49 µs, con R² = 0,846 sui 13 vettori restanti;
- la retta senza V05 estrapola per V05 16,66 ms, contro 15,01 misurati: V05 è l'11% più veloce di quanto preveda la retta dei soli altri vettori.

Ne seguono due precisazioni. La quota delle LUT a pieno carico è fra il 58% (senza V05) e il 64% (con V05): l'ordine di grandezza è solido, la cifra esatta no. Con il 58% il tempo atteso per V05 sarebbe il 55% del caso pieno, contro il 49,5% misurato. Inoltre la previsione di 15,24 ms della retta completa non è indipendente, perché V05 contribuisce a determinarla.

Che V05 sia più veloce dell'estrapolazione ha due spiegazioni possibili, che questi dati non separano:
- la relazione non è del tutto lineare: per esempio, meno letture delle tabelle lasciano la cache al resto del calcolo;
- le operazioni float costano diversamente con gli operandi di V05 (valori grandi, fuori dalla griglia).

Per distinguerle servirebbe una serie di vettori con un numero crescente di ingressi fuori dominio, che misuri la curva direttamente.

**Lo scarto dalla retta non è rumore.** Nove vettori hanno tutti gli ingressi nel dominio (N = 2.064), eppure i loro tempi vanno da 28,97 a 30,98 ms, mentre ripetendo lo stesso ingresso il tempo cambia al massimo di 10 µs. La differenza è quindi deterministica e dipende dai valori degli operandi.

L'ESP32-C3 non ha unità in virgola mobile: ogni operazione float è una routine software, con percorsi più brevi per operandi speciali come lo zero. I vettori più veloci a parità di N sono proprio quelli con molti zeri:
- `V00_zeros`, 1,47 ms sotto la retta: tutti gli ingressi valgono 0, quindi SiLU(0) = 0 annulla il termine base su 1.536 archi;
- `V01_knots` e `V02_knots_shifted`, circa 0,94 ms sotto: gli ingressi cadono sui nodi, quindi il peso di interpolazione è w = 0 su tutti i 1.536 archi del primo strato.

Wokwi esegue le stesse istruzioni con un modello temporale diverso. I suoi scarti hanno lo stesso segno di quelli fisici in tutti i 14 vettori e sono fortemente correlati (r = 0,982), anche se l'ordinamento non coincide del tutto: V04 ha il secondo scarto più grande sul chip e il sesto in Wokwi, V11 il settimo sul chip e il terzo in Wokwi. Gli estremi invece coincidono: V08 in alto, V00, V01 e V02 in basso. Lo scarto viene dunque in larga parte dal percorso di istruzioni eseguito, non dal rumore. Che la causa siano le scorciatoie delle routine float per lo zero è un'ipotesi coerente con questi casi, non verificata istruzione per istruzione.

![Figura 4](figures/fig4_residui.png)

**Simulatore e chip pesano diversamente le LUT.** In Wokwi il costo di una valutazione LUT è 6,27 volte quello fisico, mentre la parte costante è 8,01 volte: sul chip le LUT pesano relativamente di più (64% contro 58% del tempo a N = 2.064). Il dato è compatibile con un costo di accesso alla memoria che Wokwi non riproduce: le tabelle occupano 479 KB in flash e la cache è di 16 KB. Spiega anche perché `V05`, che salta soprattutto lavoro sulle LUT, ha il rapporto Wokwi/SuperMini più alto. È un'indicazione, non una misura: separare calcolo e accessi alla memoria richiede una prova dedicata.

**Che cosa ne segue per il progetto embedded.**
- La latenza dipende dai dati. Il tempo di riferimento è il caso con tutti gli ingressi nel dominio: circa 31 ms per F0, con circa 2 ms di variazione dovuta agli operandi. Il caso opposto, nessun ingresso nel dominio in nessuno strato, varrebbe circa 11 ms secondo la retta: è un'estrapolazione, non una misura.
- Le valutazioni LUT sono il primo bersaglio di ottimizzazione (fra il 58% e il 64% del tempo). Candidati non ancora provati: `ymin` e `scale` già convertiti in float (meno lavoro, più flash), tabelle riordinate per località in memoria, aritmetica in virgola fissa.
- Per il modello addestrato il tempo dipenderà da quanti ingressi reali cadono nel dominio: i vettori F0 non lo dicono. Fuori dominio cambia anche la funzione calcolata (resta solo il ramo SiLU): la frazione di ingressi fuori dominio riguarda sia i tempi sia la qualità del modello, e va misurata su dati reali.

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
| Stack del task loop, massimo usato (stampa compresa) | runtime | — | 2.136 | 2.148 | 12 |
| Task sonda senza forward(): stack usato | runtime | — | 200 | 200 | 0 |
| Task sonda con forward(): stack usato | runtime | — | 480 | 476 | −4 |
| Stack netto di forward() | derivata | — | 280 | 276 | −4 |
| Heap: dimensione | runtime | — | 315.492 | 315.476 | −16 |
| Heap: minimo libero dall'avvio | runtime | — | 289.952 | 289.972 | 20 |
| Heap: picco usato (stack dei task compresi) | derivata | — | 25.540 | 25.504 | −36 |
| Stima del picco di RAM dati | derivata | — | 55.196 | 55.160 | −36 |

_Fonte: `results/wokwi-timing-f0_memory.csv`, `results/supermini-timing-f0_memory.csv`._
<!-- /tab:memoria -->

Ripartizione fra motore, banco di prova e resto del firmware:

<!-- tab:ripartizione -->
| Parte | Flash (B) | RAM statica (B) | Stack (B), Wokwi / SuperMini | Heap (B), Wokwi / SuperMini |
|---|---|---|---|---|
| Motore: tabelle e buffer | 479.040 | 464 | forward(): 280 / 276 | nessuna allocazione |
| Banco di prova (solo firmware di misura) | — | 15.248 | — | — |
| Resto del firmware: codice (motore compreso), framework, dati | 260.918 | 13.944 | loop: 2.136 / 2.148 | picco: 25.540 / 25.504 |
| Totale | 739.958 | 29.656 | — | — |

_Fonte: stesse fonti della tabella precedente; stack e heap a runtime, il resto dal binario._
<!-- /tab:ripartizione -->

![Figura 5](figures/fig5_memoria.png)

- **RAM.** Al motore servono 464 B di buffer statici (ingresso e attivazioni) e 276 B di stack per `forward()`, senza allocazioni dinamiche: in totale circa 0,7 KB. Il resto del picco stimato di RAM dati (55.160 B) è del banco di prova (15.248 B, solo nel firmware di misura) e del firmware: Arduino, FreeRTOS, USB, stack dei task.
- **Flash.** Le tabelle occupano 479.040 B, il 65% dell'immagine; l'immagine occupa il 56,5% della partizione `app0`.
- **Wokwi e chip.** Le figure a runtime coincidono entro 36 B. Lo stack netto di `forward()` vale 280 B in Wokwi e 276 B sul chip: piccole differenze del framework, per esempio nel driver USB, possono spostare di qualche byte i valori misurati.

## 9. Prova F0 con il firmware C3-03 sulla SuperMini

<!-- tab:f0 -->
|  | SuperMini (fisico), release `c3-03-f0` | Wokwi (simulato), C3-03 |
|---|---|---|
| Log, run (ruolo) | `supermini-f0.log`, run 1 (reference) | `c3-03/results/wokwi-f0.log`, run 1 |
| Equivalenza (`verify_trace.py`) | PASS 14/14 | PASS 14/14 |
| Errore normalizzato massimo (h1, h2, h3, logits) | 2,09·10⁻⁷, 1,20·10⁻⁷, 3,00·10⁻⁸, 1,49·10⁻⁸ | 2,09·10⁻⁷, 1,20·10⁻⁷, 3,00·10⁻⁸, 1,49·10⁻⁸ |
| Traccia identica a quella della sessione C3-04 sulla SuperMini | sì | — |
| Traccia identica a quella Wokwi di C3-03 | sì | — |
| Stack del task loop, massimo usato (B) | 1.860 | 1.848 |
| Heap: dimensione (B) | 330.260 | 330.276 |
| Heap: picco usato (B) | 25.504 | 25.540 |

_Fonte: `results/supermini-f0_memory.csv`, `results/supermini-f0_trace.jsonl`, `c3-03/results/wokwi-f0.log`._
<!-- /tab:f0 -->

Il firmware approvato in C3-03 supera la prova F0 sul chip reale al primo tentativo. La sua traccia coincide carattere per carattere con quella del firmware di misura e con quella di Wokwi: stesso motore e stesse tabelle danno gli stessi bit anche con un firmware diverso. Il picco di heap (25.504 B) è uguale nei due firmware, perché dipende dal framework e non dalla prova.

## 10. Limiti

- Una sola scheda e un solo run per firmware; temperatura e alimentazione non controllate.
- Interrupt inclusi nel tempo misurato: la pausa di un tick ne riduce la variabilità, ma non li esclude.
- Risoluzione di `esp_timer` di 1 µs. Il contatore di cicli è abilitato dal firmware e la sua validità si verifica a ogni run; in Wokwi non è valido.
- Wokwi non riproduce la temporizzazione del chip.
- I tempi F0 non valgono per M-hist; la pipeline completa non è misurata.
- Il modello del §7.4 è descrittivo: 14 vettori costruiti, non un campione di ingressi reali. La pendenza dipende soprattutto da V05, l'unico vettore lontano da N = 2.064 (8,49 µs senza di esso, R² 0,846). Attribuire i residui alle routine float e il peso delle LUT agli accessi in flash sono ipotesi coerenti con i dati, non misure dirette.
- Lo stack di `forward()` è misurato in un task dedicato, non nel task del firmware applicativo.
- La stima del picco di RAM dati esclude il codice in IRAM e i dati della ROM.
- Il log identifica il binario con 64 bit dello SHA-256 dell'ELF. Il log C3-04 pubblicato è una copia con il MAC sostituito; gli originali integrali sono conservati dal relatore.
- Nessuna misura di energia.

## 11. Contributo personale e uso dell'IA

| Parte | Origine |
|---|---|
| Piattaforma, pacchetti, flag, `diagram.json`, `verify_trace.py` | Pacchetto C3-03 del relatore |
| Motore e dati F0 | C3-03, approvato, invariato |
| Impostazione della misura | Ripresa e ampliata dal firmware di `lut-kan-ids` `b0660d0` |
| Protocollo, firmware di misura, script, test, modello del costo delle LUT, figure e generatore delle tabelle | Sviluppati in questo repository con l'assistenza di un modello di IA (Claude), eseguiti, verificati e documentati dall'autore |
| Esecuzione sulla SuperMini e prima verifica dei risultati | Relatore |
| Riproduzione dell'analisi, confronto con la simulazione, analisi di V05 | Autore, con l'assistenza di un modello di IA (Claude) per la stesura |

Verifiche personali: prova a secco in Wokwi, revisione del codice, test degli strumenti e riproduzione dei file del relatore. Correzioni nate dalle verifiche: v1.1 (SHA-256 dell'ELF e modo della flash), v1.2 (run di riferimento e completezza delle sessioni, su richiesta del relatore), v1.3 (decimali dei riepiloghi, MAC non pubblicato, analisi del costo delle LUT), v1.4 (sensibilità della retta a V05 e didascalia della figura 4, su suggerimento del relatore).

## 12. Riproducibilità

Da `c3-04/`, con i log originali in `results/`. Le figure richiedono `matplotlib` (`pip install matplotlib`); gli altri strumenti usano solo la libreria standard.

```sh
python -m unittest discover -s tests -v
python tools/log_to_csv.py results/supermini-timing-f0.log --platform supermini --out-prefix results/supermini-timing-f0 --build-log results/build_c3_timing_f0.log --freeze results/freeze_c3_timing_f0.json
python ../c3-03/verify_trace.py ../c3-02/results/reference_vectors.json results/supermini-timing-f0_trace.jsonl
python tools/summarize_timing.py results/supermini-timing-f0_timing_raw.csv --out results/supermini-timing-f0_summary.csv
python tools/log_to_csv.py results/supermini-f0.log --platform supermini --out-prefix results/supermini-f0 --build-log ../c3-03/results/build_c3_supermini_f0.log
python ../c3-03/verify_trace.py ../c3-02/results/reference_vectors.json results/supermini-f0_trace.jsonl
python tools/lut_cost_model.py
python tools/make_figures.py
python tools/report_tables.py --report C3-04_rapporto.md
python tools/report_tables.py --report C3-04_rapporto.md --check
```

Se nel log manca il run 1, la conversione si ferma. Un run successivo si usa solo dichiarandolo: `--run N --reason "…"`.

### Figure per la tesi

File in `figures/`, in PDF (vettoriale) e PNG.

| File | Didascalia proposta |
|---|---|
| `fig1_latenza_vettori` | Tempo di una chiamata a `head::forward()` sulla ESP32-C3 SuperMini a 160 MHz, mediana di 100 misure per vettore. Per ogni vettore max − min ≤ 10 µs. |
| `fig2_costo_lut` | Mediana del tempo in funzione del numero di valutazioni LUT per inferenza, con la retta dei minimi quadrati sui 14 vettori. La pendenza dipende soprattutto da V05: senza di esso vale 8,49 µs invece di 9,40 (§7.4). |
| `fig3_simulato_fisico` | Mediane simulate (Wokwi) e fisiche (SuperMini) per vettore. Il rapporto caratterizza il simulatore, non il chip. |
| `fig4_residui` | Scarti dalla retta del costo LUT, SuperMini contro Wokwi: in tutti i 14 vettori hanno lo stesso segno e sono fortemente correlati (r = 0,982); l'ordinamento presenta alcune differenze. |
| `fig5_memoria` | Ripartizione di flash e RAM dati fra motore, banco di prova e resto del firmware. |
