# Device comparison

> Imported from the earlier planning document "Linux mobile - IMU & Community Roadmap", tab "Device comparison", on 2026-12-10. This file is now the source; the doc is no longer updated.
>
> Updated 2026-12-10 with the results of the first install; see [devices/river/device.md](../devices/river/device.md) for the log.

The POCO F5 is the only device with both a 3.5 mm jack and an IR blaster that also runs Nura today; the F5 Pro is the fastest phone and the best Android and ROS 2 machine; the Moto G7 is the cheap mainline test bench; the Arduino boards are robot controllers, not phones.

The POCO F5 is no longer in the lab (decided 2026-12-09); its column stays for reference.

# Device comparison


## Benchmarks

Per-chip averages from CPU Monkey; the G7's AnTuTu score uses an older version and is only a rough guide.

| Benchmark | Moto G7 (Snapdragon 632) | POCO F5 (Snapdragon 7+ Gen 2) | POCO F5 Pro (Snapdragon 8+ Gen 1) |
| --- | --- | --- | --- |
| Geekbench 6 single-core | 286 | 1,496 | 1,657 |
| Geekbench 6 multi-core | 1,053 | 4,189 | 4,231 |
| Geekbench 5 single-core | 265 | 1,220 | 1,228 |
| Geekbench 5 multi-core | 1,127 | 4,029 | 3,924 |
| AnTuTu | 123,650 (v8) | 1,010,270 (v9) | 1,032,680 (v9) |
| GPU | Adreno 506 | Adreno 725 | Adreno 730 |

## Specs

| Spec | Moto G7 (XT1962-4) | POCO F5 (23049PCD8G) | POCO F5 Pro (23013PC75G) |
| --- | --- | --- | --- |
| Chip | 14 nm, 8× Cortex-A53 at 1.8 GHz | 4 nm, 1× X2 at 2.91 GHz + 3× A710 + 4× A510 | 4 nm, 1× X2 at 3.2 GHz + 3× A710 + 4× A510 |
| RAM | 4 GB | 12 GB LPDDR5 (HyperOS adds 4 GB virtual) | 12 GB LPDDR5 |
| Storage | 64 GB eMMC + microSD up to 512 GB | 256 GB UFS 3.1 | 256 GB UFS 3.1 |
| Screen | 6.24" IPS LCD, 2270×1080 | 6.67" AMOLED, 2400×1080, 120 Hz | 6.67" AMOLED, 3200×1440, 120 Hz |
| Battery | 3,000 mAh, 15 W | 5,000 mAh, 67 W | 5,160 mAh, 67 W |
| Wireless charging | No | No | Yes, up to 30 W; listed as supported by LineageOS |
| Rear cameras | 12 MP + 5 MP depth | 64 MP + 8 MP ultrawide + 2 MP macro | 64 MP + 8 MP ultrawide + 2 MP macro |
| Front camera | 8 MP | 16 MP | 16 MP |
| 3.5 mm jack | Yes | Yes | No |
| IR blaster | No | Yes | Yes |
| NFC | No (Latin America variant) | Yes | Yes |
| FM radio | Yes (wired headphones as antenna) | Not listed | Not listed |
| Wi-Fi / Bluetooth | Wi-Fi 5 / BT 4.2 | Wi-Fi 6 / BT 5.3 | Wi-Fi 6 / BT 5.3 |
| Weight | 172 g | 181 g | 204 g |

## Network bands

Telcel uses LTE bands 4, 7 and 66; all three phones support them.

| Network | Moto G7 (XT1962-4) | POCO F5 (global) | POCO F5 Pro (global) |
| --- | --- | --- | --- |
| 2G GSM | 850 / 900 / 1800 / 1900 | 850 / 900 / 1800 / 1900 | 850 / 900 / 1800 / 1900 |
| 3G WCDMA | B1 / 2 / 4 / 5 / 8 | B1 / 2 / 4 / 5 / 8 | B1 / 2 / 4 / 5 / 6 / 8 / 19 |
| 4G LTE FDD | B1 / 2 / 3 / **4** / 5 / **7** / 12 / 17 / 28 / **66** | B1 / 2 / 3 / **4** / 5 / **7** / 8 / 20 / 28 / **66** | B1 / 2 / 3 / **4** / 5 / **7** / 8 / 18 / 19 / 20 / 28 / **66** |
| 4G LTE TDD | None | B38 / 40 / 41 | B38 / 40 / 41 |
| 5G NR | None | n1 / 3 / 5 / 7 / 8 / 20 / 28 / 38 / 40 / 41 / 77 / 78 | n1 / 3 / 5 / 7 / 8 / 20 / 28 / 38 / 40 / 41 / 77 / 78 |

## Software status

| Feature | Moto G7 | POCO F5 | POCO F5 Pro |
| --- | --- | --- | --- |
| Nura | Boots: mainline, generic MSM8953 port; touch on this unit's BOE replacement panel works with a patched driver (Himax HX83112A) | Boots: one developer's fork, kernel 7.2.8, no commits since October 20 | Does not boot |
| Best other OS | — | — | Official LineageOS (Android 17) |
| Wi-Fi, data, SMS, GPS on Nura | Wi-Fi, LTE data and SMS work after local fixes; GPS untested | Work (GPS needs patched packages) | — |
| Audio and 3.5 mm jack on Nura | Audio broken | Audio works; the jack is untested | No jack |
| IR blaster | No hardware | Not working on Nura yet | Works on Android |
| IMU | Broken; no sensor hub: the sensors sit on the Qualcomm SSC (ADSP) buses and have no device-tree nodes yet | Works through the SLPI | Works on Android |
| Bootloader unlock | Motorola code by email; no queue | Xiaomi approval, then about 72 hours | Xiaomi approval, then about 72 hours |

## Phones against the Arduino boards

|  | Moto G7 | POCO F5 | POCO F5 Pro | Arduino UNO Q 4 GB | Arduino VENTUNO Q |
| --- | --- | --- | --- | --- | --- |
| Main chip | Snapdragon 632 | Snapdragon 7+ Gen 2 | Snapdragon 8+ Gen 1 | Dragonwing QRB2210, 4× A53 at 2.0 GHz (about a Raspberry Pi 3) | Dragonwing IQ8 (QCS8275), 8× Kryo up to 2.35 GHz, 40 TOPS NPU |
| RAM / storage | 4 / 64 GB | 12 / 256 GB | 12 / 256 GB | 4 / 32 GB | 16 / 64 GB + NVMe slot |
| Cameras | 2 built in | 3 built in | 3 built in | 2 MIPI-CSI inputs, none included | 3 MIPI-CSI connectors, none included |
| Real-time microcontroller | No | No | No | STM32U585 | STM32H5F5 |
| IMU, 4G, battery, screen | Yes | Yes | Yes | No | No |
| Extras | FM radio, microSD | IR blaster, jack | IR blaster, wireless charging | UNO headers, Qwiic | 2.5 Gb Ethernet, 5× CAN-FD, Raspberry Pi header |
| Linux | Nura (mainline) | Nura (fork) | LineageOS + Ubuntu chroot | Debian, official | Ubuntu, official |
| Best for | Learning kernel drivers | Linux phone with CV, IMU and 4G | ROS 2 and CV on Android | Real-time control beside Linux | Robot brain with cameras, AI and CAN |

A phone plus the spare UNO Q gives a robot a camera, IMU and 4G node plus a real-time controller at no new cost.

## Sources

- [CPU Monkey: Snapdragon 632](https://www.cpu-monkey.com/en/cpu-qualcomm_snapdragon_632), [7+ Gen 2](https://www.cpu-monkey.com/en/cpu-qualcomm_snapdragon_7_plus_gen_2), [8+ Gen 1](https://www.cpu-monkey.com/en/cpu-qualcomm_snapdragon_8_plus_gen_1)
- [Xiaomi: POCO F5 specs](https://www.mi.com/global/product/poco-f5/specs/) and [POCO F5 Pro specs](https://www.mi.com/global/poco-f5-pro/specs/)
- [Galaxus Q&A: POCO F5 Pro has no 3.5 mm jack](https://www.galaxus.at/en/s1/questionandanswer/as-far-as-i-know-the-pro-model-does-not-have-a-35mm-jack-as-it-says-in-the-description-this-is-only--588798)
- [LineageOS wiki mirror: mondrian (Qi wireless charging)](https://lineage-wiki.mainlining.org/devices/mondrian/variant1)
- [DeviceBeast: Moto G7 XT1962-4](https://devicebeast.com/devices/motorola-moto-g7-lte-a-latam-64gb-xt1962-4) and [Wikipedia: Moto G7](https://en.wikipedia.org/wiki/Moto_G7)
- [Arduino docs: UNO Q](https://docs.arduino.cc/hardware/uno-q/) and [VENTUNO Q](https://docs.arduino.cc/hardware/ventuno-q)
- [Arduino store: UNO Q 4 GB](https://store-usa.arduino.cc/products/uno-q-4gb), [esp32.co.uk: VENTUNO Q at 399 USD](https://esp32.co.uk/arduino-ventuno-q-price-rises-399/), [Tom's Hardware: UNO Q review](https://www.tomshardware.com/raspberry-pi/arduino-uno-q-review), [CNX Software: VENTUNO Q](https://www.cnx-software.com/?p=167243)
