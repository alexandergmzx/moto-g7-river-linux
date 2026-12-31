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

**Works on River since 2026-12-31**, through a USB-C hub, on riverX18. It starts by itself when the board is plugged in.

| Test on River | Result |
| --- | --- |
| River's program killed, frozen, the board's USB task hung, its processor halted; output on | 14 of 14: output off 299 ms after the last sign of life |
| Ten busy programs and constant writing to River's storage, 40 s | no false stop; longest gap between two signs of life 108 ms, of 300 allowed |
| River asleep for a minute | output off after 299 ms; the board went on alone and reported it by radio to the computer. After waking up River's program went on; the output stayed off until asked for |
| Damaged messages, port opened 20 times | all 55 refused; no restart |
| Flight record read by River | 1260 entries in 0.7 s, none missing |
| River's low-battery switch-off while it powers the hub | sees correctly that no charger is there |
| Battery | 160 to 220 mA for River, hub and board, screen dark |

Before that, on a computer's USB port in River's place:

| Test on the real board | Result |
| --- | --- |
| River's program killed, output on | 20 of 20: output off 299 ms after the last sign of life |
| River's program frozen | 20 of 20, 299 ms |
| The board's own USB task hung, signs of life going on | 20 of 20, 299 ms; the board restarts itself 3 s later |
| The board's whole processor halted | 20 of 20, 299 ms; the board restarts itself within about a second |
| Messages with one flipped bit | 55 of 55 refused |
| Port opened and closed 100 times | No restart |
| Flight record | 530 entries read back in 0.3 s, none missing |
| Radio | Packets heard by the second board, a few centimetres away. 1172 of 1172 in 3.25 hours, none lost |
| GPS | The receiver answers. No position yet, indoors |

The guardian's 0.3 s do not depend on the board's program. A timer in the chip's motor-control unit counts them and pulls the pin low; a sign of life only sets that timer back.

**Limits**

- River cannot charge while it powers the board.
- The board times its own output. An independent witness, a lamp or a motor on the pin, is the next step.
- While the board starts, nothing drives the pin. Whatever hangs on it needs a resistor of about 10 kOhm to ground.
- Without a battery cell the board gets its power from River, so it cannot outlive a River that is empty or switches the USB port off. A cable in the hub's own power socket changes that: the hub then stays on without River. Charging a cell is switched off in the program.
- The temperature is measured on the board, which warms itself.
- The radio packets are not encrypted and contain the position.

## Next: a robot that balances

The same board is to become the brain of a small balancing robot, an Elegoo Tumbller, with a second one on the ground beside River. River wishes a speed over [ESP-NOW](https://docs.espressif.com/projects/esp-idf/en/v5.4.1/esp32s3/api-reference/network/esp_now.html), the board on the robot keeps the balance.
Two more versions of the program are there for it, `robot` and `remote`. **No motor has been connected yet.** On the desk, on 2026-12-31:

| Test, two boards side by side | Result |
| --- | --- |
| Wishes and answers, 20 a second for 13 minutes, LoRa sending beside it | 17,309, none lost; there and back 6.7 ms on average, 54 at worst |
| The balancing loop, 200 steps a second, over the same time | 162,716 steps, none missed, the latest 0.18 ms late |
| The ground's board or River falls silent | 20 of 20: the robot's board stops following wishes after 0.23 to 0.35 s |
| The robot's processor halted | 10 of 10: the motor output falls 29 ms after the last step |

The balancing maths gives the same numbers as the firmware that balances the robot today with its own controller. Before anything moves, these two versions need ESP-IDF 5.4.2 or later: ESP-NOW in 5.4.1 has a hole that strangers can use (CVE-2025-52471).

Learned on the way: the motion sensor hangs for good if it is spoken to within 30 ms after a reset, and only losing its power helps; the memory card on the same wires must be put into SPI mode first; and a board without a battery cell once switched itself off with Wi-Fi on and 500 mA allowed, so these two versions allow 900.

## Folders

- [`tbeam/`](tbeam/): the board's program for ESP-IDF 5.4.1. `build.sh river` builds River's board, `build.sh ground` the listening one, `robot` and `remote` the pair for the robot. Radio, power chip and display come unchanged from the [SWARM firmware](https://github.com/alexandergmzx/swarm-node-firmware), which must lie beside this repository at the commit named in `tbeam/CMakeLists.txt`.
- [`river/`](river/): `nerve.py`, the phone's side. `install.sh` puts it on the phone; then it runs while the board is plugged in.
- [`../tests/companion/`](../tests/companion/): `test_companion.py` for the computer, `board_test.py` for a real board, `pair_test.py` for the robot's pair.

On the phone:

```
nerve status
nerve on
nerve off
nerve record        the newest 1000 entries, as CSV
```

**Save the board's own program before you write this one to it**: `esptool --chip esp32s3 read_flash 0 ALL factory.bin`. It holds the board's keys and settings, so keep the file private.
