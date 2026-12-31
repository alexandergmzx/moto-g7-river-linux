# River: autofocus of the main camera

Status on 2026-12-31: the lens moves under Linux with a trial module. No automatic focus yet, nothing installed.

## Measured on River, 2026-12-31

Lens chip onsemi LC898217XH, address `0x72` on the camera bus, supply PM8953 L17 at 2.85 V, which nothing else uses. The module switched the supply on, moved the lens and switched it off again.

| Commanded (`0x84`) | 50 | 200 | 350 | 500 | 650 | 800 | 950 | 500 | 50 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Read back (`0x0A`), with the start sequence | 15 | 143 | 294 | 462 | 640 | 816 | 985 | 463 | 15 |
| Without it | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

- At rest the chip reads 471. Register `0xF0` reads `72`.
- The start sequence, taken from the stock library: write `0xE0` = 1, then wait until `0xB3` reads 0. Without it the chip answers, but its read-back stays at 0.
- The read-back comes from the chip. That the picture gets sharper is not seen yet: the phone lay on its camera.
- There are two regulators called `l17` in the kernel: an unused one of the SPMI driver without limits, and the real one behind the RPM. A driver must take the real one from the device tree.

## From the stock system

Without valid data from the camera module's memory chip, stock uses 50 for far and 950 for near, in a range of 0 to 1023.

## What a real autofocus needs

1. The [pending driver](https://patchew.org/linux/20260411-media-i2c-lc898217xc-initial-driver-v5-0-c71ddcf40bad@mainlining.org/20260411-media-i2c-lc898217xc-initial-driver-v5-2-c71ddcf40bad@mainlining.org) for the sister chip, with the start sequence added and a second name for this chip.
2. A device tree node with the supply, and the link `lens-focus` from the camera. Driver and node must come together: the camera waits for its lens.
3. libcamera: version 0.8.0 finds a lens, but the part that River uses has no focus code and no measure of sharpness. Until then a small program could move the lens by hand or search for the sharpest picture.
4. In daylight: sharpness against the position, near and far.
