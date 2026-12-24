# DecibelPocket

A native, 100% AppArmor-confined sound level & decibel meter (`decibelpocket.plm`) for Ubuntu Touch 24.04.

## Features

- **IEC 61672 Frequency Weighting**: Pure-Python bilinear IIR **dBA**, **dBC**, and flat **dBZ** filters at 48 kHz (`src/dsp.py`).
- **Time Weighting & Statistics**: **FAST** (125 ms) and **SLOW** (1000 ms) exponential integration with live **Min**, **Max**, energy-averaged **Leq**, and **Peak** tracking (`src/meter.py`).
- **Responsive Native Lomiri UI**:
  - Live Canvas arc gauge with color-coded sound zones (*Quiet*, *Moderate*, *Loud*, *Harmful*) and real-world reference examples.
  - 60-second scrolling live level chart with Leq reference overlay.
  - Portrait and landscape layouts, edge-to-edge Fullscreen mode (`F11` / `Esc` / header toggle), Keep Screen On, and **Light**, **Dark**, and **True AMOLED (`#000000`)** themes.
- **Session Recording & CSV Export**:
  - Record timestamped sessions into SQLite (`src/storage.py`) with per-second `leq` and `lmax` samples.
  - Inspect recorded session charts, export CSV files, and share via Lomiri ContentHub.
- **Calibration Offset**: `-20.0` to `+20.0` dB offset with `0.5` dB fine steppers.
  - *Note*: Uncalibrated smartphone MEMS microphones use a nominal 120 dB SPL full-scale baseline; calibrate against a reference Class 1/2 SPL meter for precision work.

## Build, Test & Install

Run the unit test suite (DSP filters, time weighting, Leq, calibration, SQLite/CSV, engine, icon, packaging):

```bash
python3 -m unittest discover -s tests -v
```

Build and validate the `.click` package:

```bash
./scripts/build_click.sh
```

Install on Ubuntu Touch:

```bash
gdbus call --system --dest com.lomiri.click --object-path /com/lomiri/click \
  --method com.lomiri.click.Install "$PWD/release/decibelpocket.plm_1.0.0_all.click"
```

## License

MIT License — Copyright (c) 2026 plomakin. See [LICENSE](LICENSE).
