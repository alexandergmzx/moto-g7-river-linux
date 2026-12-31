# The T-Beam as River's nerve

River, the Moto G7 under Linux, is meant to be the brain of a small machine: first a model satellite on the bench, then a balloon, then a drone.
A phone can hang, sleep or restart. So a small board beside it does what must not depend on the phone: a LilyGO T-Beam S3 Supreme (ESP32-S3, 915 MHz version) on a USB cable.

NASA did the same in its first [PhoneSat](https://www.eoportal.org/satellite-missions/phonesat): a small Arduino board watched the phone and restarted it, and a radio of its own kept sending the state.

| Job | What it does |
| --- | --- |
| Guardian | River sends a sign of life ten times a second. When it stops, the output on pin IO21 falls after 0.3 s, and stays off until River asks again. Later a motor hangs on it |
| Senses | Temperature, humidity, air pressure, GPS with height, voltages, once a second |
| Record | An entry every 5 s, and at every event, in the board's own flash memory: about six days, also while River is silent |
| Radio | Every 10 s a short packet on 916.7 MHz with low power, for a second board on the computer |

The display says whether the board hears River.

## State

**Tested on 2026-12-31 on a computer's USB port, in River's place. Not yet on River.**

| Test on the real board | Result |
| --- | --- |
| River's program killed, output on | 20 of 20: output off 299 ms after the last sign of life |
| River's program frozen | 20 of 20, 299 ms |
| The board's own USB task hung, signs of life going on | 20 of 20, 299 ms; the board restarts itself 3 s later |
| The board's whole processor halted | 20 of 20, 299 ms; the board restarts itself within about a second |
| Messages with one flipped bit | 55 of 55 refused |
| Port opened and closed 100 times | No restart |
| Flight record | 530 entries read back in 0.3 s, none missing |
| Radio | Packets heard by the second board, a few centimetres away. The loss over hours is being counted |
| GPS | The receiver answers. No position yet, indoors |

The guardian's 0.3 s do not depend on the board's program. A timer in the chip's motor-control unit counts them and pulls the pin low; a sign of life only sets that timer back.

**Limits**

- The board times its own output. An independent witness, a lamp or a motor on the pin, is the next step.
- While the board starts, nothing drives the pin. Whatever hangs on it needs a resistor of about 10 kOhm to ground.
- Without a battery cell the board gets its power from River, so it cannot outlive a River that is empty or switches the USB port off. Charging a cell is switched off in the program.
- The temperature is measured on the board, which warms itself.
- The radio packets are not encrypted and contain the position.

## Folders

- [`tbeam/`](tbeam/): the board's program for ESP-IDF 5.4.1. `build.sh river` builds River's board, `build.sh ground` the listening one. Radio, power chip and display come unchanged from the [SWARM firmware](https://github.com/alexandergmzx/swarm-node-firmware), which must lie beside this repository at the commit named in `tbeam/CMakeLists.txt`.
- [`river/`](river/): `nerve.py`, the phone's side. `install.sh` puts it on the phone; then it runs while the board is plugged in.
- [`../tests/companion/`](../tests/companion/): `test_companion.py` for the computer, `board_test.py` for a real board.

On the phone:

```
nerve status
nerve on
nerve off
nerve record        the newest 1000 entries, as CSV
```

**Save the board's own program before you write this one to it**: `esptool --chip esp32s3 read_flash 0 ALL factory.bin`. It holds the board's keys and settings, so keep the file private.
