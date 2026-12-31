# Debugging an ESP32-S3 from a PC or from River

An ESP32-S3 has a debugger built into its USB port: one cable, no extra hardware. [`esp-debug`](../../apps/esp-debug/esp-debug) opens it with one
command, on a PC and on the phone. It stops the program, shows the source line, steps, sets breakpoints on both cores, and lets the program run on afterwards.
It writes nothing to the board.

**While the program stands still, the board controls nothing.** No motors under power.

## State

| Where | State |
| --- | --- |
| PC | Works, 2026-12-31: 14 checks on a T-Beam Supreme, four runs in a row (`tests/esp-debug/board_test.py`) |
| River | Installed on 2026-12-31, all 14 checks passed with a T-Beam S3 on the USB-C hub. Before that, GDB crashed as soon as it read a program with its source lines; [its start script](../../apps/esp-debug/esp-gdb) now makes it read all names at once. If `nerve` runs, only the serial monitor needs it stopped first: `systemctl --user stop nerve` |

Tried on a board with ESP-IDF programs only. Arduino programs built with PlatformIO carry the same fingerprint (two builds looked at) and run `loop()` on the second core, which is covered.

## Use

    esp-debug list                          # the boards that are plugged in
    esp-debug check                         # does the chip answer?
    esp-debug run build/program.elf         # GDB on the running program
    esp-debug run -r build/program.elf      # restart it and stop at app_main
    esp-debug monitor                       # what it prints; leave with Ctrl-A Ctrl-X

With two boards plugged in, name one by the end of its serial number: `esp-debug run -b AB:CD build/program.elf`.

In GDB:

| | |
| --- | --- |
| `break main.c:96`, `break loop` | stop there; **two at a time**, the chip has no more |
| `continue`, Ctrl-C | run on, stop |
| `next`, `step`, `finish` | next line, into the function, out of it |
| `bt`, `print x`, `info locals` | who called, a value, all values here |
| `info threads`, `thread 3` | the tasks by name, go to one |
| `quit` | leave; the program runs on |

## Which .elf

The one from the very build that is on the board: `build/NAME.elf` with ESP-IDF, `.pio/build/ENV/firmware.elf` with PlatformIO. With another one every line shown would be wrong.
The board keeps the fingerprint of its .elf, and `esp-debug` compares it and refuses. `-f` goes on all the same.

## When it does not work

| It says | Do |
| --- | --- |
| no board found | The cable may only charge. On River: the board goes into the hub, not the phone |
| the chip does not answer | Right after flashing it can wait for the next download. Press RST, or `esptool.py --chip esp32s3 --after watchdog_reset flash_id` (esptool 4.9 or later) |
| NOT this .elf | Flash that build, or take the file that belongs to the board |
| without Espressif's OpenOCD | The version of the distribution was found. Breakpoints work with it, but in our tests steps ended in another task |

## What it needs

- **[Espressif's OpenOCD](https://github.com/espressif/openocd-esp32/releases)** and its GDB. ESP-IDF brings both; `esp-debug` finds them in `~/.espressif` and in PlatformIO's folder.
- `picocom` for the monitor.
- The names in the chip's ROM ([esp-rom-elfs](https://github.com/espressif/esp-rom-elfs/releases), also part of ESP-IDF). Without them a step over a ROM function gets stuck.

**On River:** the packages `openocd` (for its device rule), `gcompat` and `picocom`; Espressif's GDB in `~/.local/share/esp-gdb` with [two small helpers](../../apps/esp-debug/noprof.c) for musl.
Put `openocd-esp32-linux-arm64-0.12.0-esp32-20260304.tar.gz` and `esp32s3_rev0_rom.elf` beside [install.sh](../../apps/esp-debug/install.sh), copy the folder to the phone and run it there, without root.
After installing packages check that the boot menu is still the own one: `openocd` once [reset it](../../devices/river/approvals/riverX20.md#outcome-of-the-start-on-2026-12-31).

## Tests

    tests/esp-debug/test_choice.py                       # without a board
    tests/esp-debug/board_test.py AB:CD PROGRAM.elf      # on a board with companion/tbeam ("river")
