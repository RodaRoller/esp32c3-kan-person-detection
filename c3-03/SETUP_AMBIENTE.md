# C3-03 · Ambiente di sviluppo e verifiche di setup

Registro dell'ambiente usato per C3-03: cosa è installato, con quali comandi, e gli output ottenuti.
Setup eseguito il 28–29/11/2026 su Windows, nativo (senza WSL).


## 1. Riepilogo

| Componente | Versione | Installato con | Verificato da |
|---|---|---|---|
| Sistema operativo | Windows 11 - 26H2 | — | `winver` |
| MSYS2, ambiente UCRT64 | rolling | installer da msys2.org, in `C:\msys64` | — |
| g++ (UCRT64) | 16.2.0 (Rev7, Built by MSYS2 project) | `pacman` | `g++ --version` |
| CMake | 4.5.1 | `pacman` | `cmake --version` |
| Ninja | 1.13.2 | `pacman` | `ninja --version` |
| Python del venv | 3.15.2 | venv in `c3-03\.venv` | `python --version` |
| PlatformIO Core | 6.1.19 | `pip`, versione fissata | `pio --version` |
| Piattaforma espressif32 | 6.12.0 | PlatformIO (`platformio.ini`) | `pio pkg list` (§3) |
| Arduino-ESP32 | 2.0.17 (pacchetto 3.20017.241212, ESP-IDF 4.4.7) | PlatformIO | `pio pkg list` (§3) |
| GCC RISC-V | 8.4.0+2021r2-patch5 | PlatformIO | `pio pkg list` (§3) |
| esptool | 4.9.0 (pacchetto 2.40900.250804) | PlatformIO | log di build (§4) |
| Wokwi for VS Code | - | estensione di VS Code | §5 |

Le versioni di PlatformIO, piattaforma, framework, toolchain ed esptool coincidono con quelle fissate nel pacchetto del relatore (`c3-03/README.md` e `platformio.ini`).

## 2. Toolchain per il PC

**Scelta.** GCC di MSYS2 (UCRT64), CMake e Ninja. Il compilatore è della stessa famiglia del firmware (GCC) e accetta gli stessi flag per i float, quindi riduce le differenze tra PC e chip da spiegare.

**Installazione** (shell *MSYS2 UCRT64*):

```bash
pacman -Syu        # aggiorna MSYS2; se la finestra si chiude, riaprirla e ripetere
pacman -S --needed mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-cmake mingw-w64-ucrt-x86_64-ninja
```

**PATH utente:** aggiunto `C:\msys64\ucrt64\bin`. Serve per usare g++, cmake e ninja da PowerShell e VS Code, e per le DLL di runtime degli eseguibili (`libstdc++-6.dll`, `libgcc_s_seh-1.dll`, `libwinpthread-1.dll`).

**Verifica:** `where.exe g++` e `where.exe cmake` indicano per primi i file in `C:\msys64\ucrt64\bin`.

**Impostazioni dei progetti CMake sul PC**, allineate al firmware:

| Impostazione | Motivo |
|---|---|
| `CMAKE_CXX_STANDARD 11` | Arduino-ESP32 2.0.17 compila il C++ in `gnu++11`: ciò che compila sul PC compila anche sul chip |
| `-ffp-contract=off` | Vieta la fusione di `a*b + c` in un'unica FMA; è lo stesso flag del `platformio.ini` |
| `-fno-fast-math` | Vieta riordini e scorciatoie che violano IEEE 754; è lo stesso flag del `platformio.ini` |
| `-Wall -Wextra -Wconversion -Wdouble-promotion` | Segnalano conversioni con perdita di valore e promozioni nascoste da `float` a `double` |

Il compilatore del PC (GCC 16.2) è molto più recente di quello del firmware (GCC 8.4). Lo standard è lo stesso, C++11, ma l'arbitro finale è la build PlatformIO: il codice comune va compilato su entrambi.

**Comandi di build** (dalla cartella di un progetto CMake):

```powershell
cmake -S . -B build -G Ninja     # configurazione, una volta (ripetere dopo aver cancellato build\)
cmake --build build              # compilazione incrementale
.\build\<programma>.exe          # esecuzione
```

## 3. Toolchain per il firmware (PlatformIO)

Cartella del progetto: `C:\[...]\esp32c3-kan-person-detection\c3-03`

```powershell
python -m venv .venv                        # ambiente Python isolato (.venv è nel .gitignore)
.\.venv\Scripts\Activate.ps1                # da ripetere in ogni terminale nuovo
python -m pip install "platformio==6.1.19"
pio run -e c3_supermini                     # prima build: scarica i pacchetti in %USERPROFILE%\.platformio
pio pkg list -e c3_supermini
```

**Output di `pio pkg list -e c3_supermini`:**

```text
Resolving c3_supermini dependencies...
Platform espressif32 @ 6.12.0 (required: platformio/espressif32 @ 6.12.0)
├── framework-arduinoespressif32 @ 3.20017.241212+sha.dcc1105b (required: platformio/framework-arduinoespressif32 @ 3.20017.241212)
├── tool-esptoolpy @ 2.40900.250804 (required: platformio/tool-esptoolpy @ 2.40900.250804)
└── toolchain-riscv32-esp @ 8.4.0+2021r2-patch5 (required: espressif/toolchain-riscv32-esp @ 8.4.0+2021r2-patch5)
```

Ogni pacchetto installato coincide con la versione richiesta.

## 4. Build del firmware diagnostico (baseline)

Firmware: `c3-03/src/main.cpp` del pacchetto, senza modifiche (stampa `C3-03 SERIAL READY` e le versioni ogni 2 s).

**Output finale di `pio run -e c3_supermini`:**

```text
Checking size .pio\build\c3_supermini\firmware.elf
RAM:   [          ]   4.2% (used 13884 bytes from 327680 bytes)
Flash: [==        ]  18.7% (used 245118 bytes from 1310720 bytes)
Building .pio\build\c3_supermini\firmware.bin
esptool.py v4.9.0
Creating esp32c3 image...
Merged 2 ELF sections
Successfully created esp32c3 image.
[SUCCESS] Took 160.16 seconds
```

| Voce | Usato | Disponibile | Quota |
|---|---|---|---|
| RAM statica (dati globali: `.data` + `.bss`) | 13.884 B | 327.680 B | 4,2 % |
| Flash (partizione applicativa di `default.csv`) | 245.118 B | 1.310.720 B | 18,7 % |

**Come leggere questi numeri:**

- Sono il costo del **solo runtime Arduino-ESP32** con il firmware diagnostico: la baseline da sottrarre alle build successive.
- **RAM.** Il valore conta solo i dati statici, noti al momento del link. Non comprende heap e stack, che si misurano a runtime. I 327.680 B sono il massimo dichiarato dal profilo `esp32-c3-devkitm-1` di PlatformIO, non i 400 KB di SRAM del chip.
- **Flash.** I 1.310.720 B sono la partizione applicativa citata nel README del relatore e in C3-02 §7.

## 5. Wokwi in VS Code

- Estensione: *Wokwi Simulator*. Licenza: Open Source *29/11/2026*.
- Cartella aperta in VS Code: `c3-03`, così `wokwi.toml` è nella radice.
- `wokwi.toml` punta a `.pio/build/c3_supermini/firmware.bin` e `firmware.elf`.
- `diagram.json` contiene la sola scheda `board-esp32-c3-devkitm-1`, con `serialInterface = USB_SERIAL_JTAG` e senza collegamenti TX/RX.
- Prima riga ricevuta sulla seriale (firmware diagnostico, simulazione avviata con *Wokwi: Start Simulator*):

```text
C3-03 SERIAL READY | ESP32-C3 | 160 MHz | flash=4194304 B | Arduino=2.0.17 | IDF=v4.4.7-dirty | GCC=8.4.0
```

  La riga conferma chip, frequenza, flash da 4 MB e le versioni di Arduino-ESP32, ESP-IDF e GCC. Il suffisso `-dirty` fa parte della stringa di versione delle librerie ESP-IDF precompilate incluse in Arduino-ESP32: non dipende da questo setup.

## 6. Comandi di uso quotidiano

```powershell
# firmware (da c3-03, con il venv attivo)
.\.venv\Scripts\Activate.ps1
pio run -e c3_supermini                                  # build + occupazione RAM/Flash
(Get-Item .pio\build\c3_supermini\firmware.bin).Length   # dimensione del binario

# PC (dalla cartella del progetto CMake)
cmake --build build
```
