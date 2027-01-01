# Real-time Hand Gesture Recognition – TMG39931 + STM32F411

An infrared gesture sensor (TMG39931), read over I2C by an STM32F411 Nucleo board, recognizes four contactless hand gestures (up, down, left, right).
The result is sent to a PC, by cable (UART2) or wirelessly (Zigbee/XBee on UART1), where a Python interface displays it and records it.

Project carried out at ENIB (2025-2026), in a pair: Anouar El Bouzaidi and Ali Yassine. Supervisor: Mikael Guégan.

## My contribution

I was responsible for the embedded part: STM32 development in its IDE, the hand-gesture recognition algorithm with noise and false-gesture handling, checking the I2C frames between the sensor and the STM32 with a logic analyser, and checking the data sent from the STM32 to the PC over UART or Zigbee. My partner built the Python interface and the SQLite recording.

```
Gesture (hand) -> TMG39931 --I2C--> STM32F411 --UART2 (cable, 115200)--> PC (Python interface)
                                       \--UART1 (XBee Zigbee, 9600)--> PC (Python interface)
```

## Hardware

- STM32F411 Nucleo board
- TMG39931 sensor (gestures and proximity, I2C address 0x39)
- XBee/Zigbee modules and USB-Zigbee adapter (FTDI chip)
- Windows PC with Python 3

## How it works

**The sensor.** Four photodiodes (up, down, left, right) measure the infrared light reflected by the hand. Successive samples are stored in an internal 32-level FIFO.

**Initialization.** The firmware switches the sensor off (`ENABLE = 0x00`), sets the wait time, the pulses, the gain and the entry/exit thresholds of gesture mode, then activates everything (`ENABLE = 0x4D`, `GCONF4 = 0x02`). The list of registers used is in [`docs/tableau_registres_tmg39931_gesture.pdf`](docs/tableau_registres_tmg39931_gesture.pdf).

**Detection.** When the FIFO contains data, the firmware reads all available packets. It keeps the first and the last valid packets, then computes the variation of (up − down) and (left − right) between the two. The axis that varies the most and exceeds the threshold gives the direction.

**Serial output.** One line per valid gesture, for example:

```
GSTATUS=0x01 GFLVL=0x0F PDATA=0x13 -> FIFO
FIRST U=7E D=3C L=74 R=66 | LAST U=5F D=80 L=50 R=8B | DIR=DOWN
```

## Difficulties encountered

| Problem | Solution |
|---|---|
| Noisy measurements: empty, saturated (0xFF) or too weak packets distorted the detection | `is_valid_packet()` function that ignores unreliable packets before any calculation |
| False positives: small movements gave a wrong direction | Threshold raised from 15 to 30, and at least 2 valid packets required |
| USB-Zigbee adapter (FTDI) with "Code 10" error, COM port unusable | Manual installation of the FTDI VCP driver, device reset, COM port change |

## PC interface (Python / Tkinter)

- Real-time serial reading (port and speed selection)
- Detected direction and raw sensor values (GSTATUS, GFLVL, PDATA, U, D, L, R)
- Recording of each gesture in an SQLite database, with CSV export
- Charts: gesture timeline and distribution by direction
- Light and dark theme

| Dashboard | Gesture timeline |
|---|---|
| ![Dashboard](docs/images/ihm_dashboard_clair.jpg) | ![Timeline](docs/images/ihm_chronologie.jpg) |

An example of recorded data (1,448 gestures, from 31 May to 15 June 2026) is in [`data/historique_gestes.csv`](data/historique_gestes.csv).

## Usage

**Firmware.** The code is in `firmware/main.c`. It was compiled with `arm-none-eabi-gcc` in the template project provided at ENIB for the Nucleo F411 (HAL drivers, startup files, Makefile). This template is not included here. To test it, replace the template's `main.c` with this one. Setting `ZIGBEE_TEST` to 1 tests only the Zigbee link.

**Interface.**

```bash
cd ihm
pip install -r requirements.txt
python ihm.py
```

Choose the COM port and the speed (115200 for UART2, 9600 for Zigbee) and click "Connecter".

## Future improvements

- Diagonal or combined gestures
- Automatic offset calibration (GOFFSET) depending on the environment
- Commands from the PC to the board
- Web or mobile interface

## Sensor documentation

TMG39931 datasheet: available on the manufacturer's website (ams-OSRAM).
