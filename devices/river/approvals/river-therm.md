# Approval sheet: river-therm (board thermistors as thermal zones), can run with nobody at the desk

Rule: [README.md](README.md) and the lab's safety rules. Prepared during the night of 2026-12-12.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river-therm-g19a5902b39fe` |
| Boot image | `artifacts/river/river-therm/ramboot-7.1.3-river-therm-g19a5902b39fe.img`, SHA-256 `6da262f28494cb755be232c03aecd26c60795d6d40078ee1977dd5547b570f44` |
| Module archive | `artifacts/river/river-therm/modules-7.1.3-river-therm-g19a5902b39fe.tar`, SHA-256 `e4cf118ade19ccaafcb275c170af80c824906d8dc701ff4d2fdf7f8f691d47c1` |
| Branch | `river-therm` = river26 + 2 commits ([patches](../../../src/patches/river-therm/)): qcom-spmi-vadc reads a board NTC on a raw mux input; five thermistors from the stock device tree (msm MPP4/CH8, chg MPP2/CH6, pa 0x36, xo 0x32 on the PM8953 VADC; quiet on PMI632 ADC5 0x53, gpio3 high-impedance) as thermal zones with no trips, no cooling, no polling |
| Command line | `modprobe.blacklist=qcom_stats,thermal_generic_adc`: the zones appear only after a load by name |

## 2. Review

Combined review "safe to try with plan", unattended OK: no charger/QG/partition access, never
0x4809; the only PMIC writes are the stock pin states for MPP2, MPP4 (analog input) and PMI632
gpio3 (high impedance), made when `thermal_generic_adc` loads. To check before the load (F2): the
MPP state takes input-enable but keeps the output direction read at probe; if the bootloader left
MPP2/MPP4 as outputs, the MPP would drive the thermistor. Read the two MPPs' mode registers
(single reads) before `modprobe` and stop if either is an output.

## 3. Allowed actions

1. Module folder to a new `/usr/lib/modules/7.1.3-river-therm-g19a5902b39fe/`; RAM boot by the
   hands-free route.
2. Reads: `/sys/bus/iio/devices/*` VADC channels before the load; the MPP2/MPP4 mode registers.
3. `modprobe thermal_generic_adc`; read every thermal zone 10 times, 10 s apart.
4. Pass (relative, not absolute): the board zones read between 15 and 50 °C, within a few degrees
   of the battery (qcom-qg) and the PM8953 die, steady. Out-of-range values are findings, not stops.
5. Reboot to river26.

## 4. Stop

An MPP found in output mode before the load; Oops/BUG/WARN; an unexpected reset; battery under 3.7 V.

## 5. Approval

Approved by Alexander on 2026-12-12 in chat: "yes, run the thermistors too".

## 6. Correction during the run

The first run stopped before the load: the script read MPP2 MODE_CTL 0x41 as "output", but in
pinctrl-spmi-mpp.c mode 4 is ANALOG_INPUT (0 digital in, 1 digital out, 2 digital bidir, 3 analog
bidir, 4 analog in, 5 analog out, 6 sink). The check now accepts only 0 and 4 (it had wrongly
accepted 3). Nothing was loaded; same actions.
