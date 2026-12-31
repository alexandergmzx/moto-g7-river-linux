# River power and wired audio development kit

Desktop build for the installed 7.1.3-riverX18 kernel. The separate X19 RAM boot experiment has a different kernel ABI. Nothing here installs, flashes or approves a phone experiment.

Run `bash devices/river/fixes/x19/prepare.sh` from the checkout. The local X18 source snapshots and compiled kernel tree are required. The script checks the input hashes, applies the patch in `build/river-power-audio`, and builds the modules with the kernel tree mounted read-only. A fresh clone alone lacks the local inputs. Run `bash tests/river-x19/check.sh` to include the offline tests. The compiler here is Clang 18.1.8 and the original kernel used 18.1.3. Check real module loading before any installation.

## Live checks on 2026-12-30

Only [river-battery](../../approvals/river-apps.md#river-battery-on-riverx18-2026-12-30) is installed. Run `river-battery status` on River without sudo, or `river-battery record > trace.csv` for five-second readings until Ctrl+C. From the desktop, `devices/river/fixes/x19/status.sh` runs the candidate status command in memory with the existing local lab helper. It reads the three charger settings that the installed kernel leaves unavailable to the unprivileged command.

- The PC reported SDP, USB default, 500 mA effective input limit. Register readback showed 500 mA programmed input, 300 mA programmed charge current and 4330 mV float. The controller reached hold at 4.204 V with a 92% selection. The gauge showed 85% and zero battery current. Charge resumes below 4.13 V after hold. The 225-second trace ended at an orderly system reboot during separate activity. X18 returned with no latched charger fault.
- UPower showed both power supplies online. Its 83.3% health reading follows the configured 2500 mAh divided by 3000 mAh design. This is not measured degradation. The historical 92% trace contains 295.9 mAh entering the battery during the measured segment. Taper voltage was 25.98 mV above the setting at the median and 27.92 mV above it at the peak. This does not establish an error bound at a higher voltage.
- The existing X18 jack control changed to on. PulseAudio kept the top microphone and speaker selected. The existing diagnostic module (SHA-256 `a6009d5e00e8ec938cb6ee053e6df958a96cd1941aba3a1d245d50fadab9d9e1`) read `0x402` with the plug present and clamp released. After four seconds it unloaded with zero registers differing. No audio was recorded or played. The new profile is based on the installed calls profile, verified by checksum.
- The later Dell identification test passed. No wall charging, higher current or higher voltage was attempted.

## Charging

The daily 92% choice stays on disk. Preserve the existing limit file during any trial. The old 75% fallback still applies if it is missing or unreadable. The 100% request leaves the limit unchanged. The kernel gauge is rebuilt unchanged. Neither today's 92% endpoint nor the chip's FULL bit establishes a full cell.

The controller separates device enumeration, cable interrupt count, source detection and Type-C offer. A wall candidate needs DCP or OCP, 3 A advertised, no enumerated host, completed detection, no overvoltage and Quick Charge disabled. This covers the signature seen from the MC-681N. The Dell also advertised 3 A in both orientations during the [identification test](../../approvals/riverX18-dell-look.md). A source signature is shared by many chargers and cannot authenticate a particular adapter.

The daily wall qualification table is empty. The independent guard remains at 300 mA and the driver starts with stepping disabled. Do not infer permission to raise these from the nameplate. For future reviewed builds the three limits must agree across the controller, guard and module load. Test the initial 300 mA wall session and higher steps with the separate supervised kits. Before enabling daily use, verify connector and board protection, input limiting, unplug, source replacement, boot handover, crash recovery and sustained thermal behavior. Leave TurboPower negotiation out of these tests.

The charger reports input_current_limit, constant_charge_current and constant_charge_voltage in Linux power supply units. They describe programmed settings. The CLI reports battery power, temperature, phase and the source offer. Input ADC reads interrupted USB power in earlier captures. The watt display is a separate observation and includes system load and conversion losses. Check UPower and Phosh on the device.

## Next hardware session

1. Connect River to the desktop over USB. Verify the running kernel, battery voltage, temperature, existing driver, charge state and faults. Keep the known daily software for the [Dell identification test](../../approvals/riverX18-dell-look.md). The record requires at least 4.20 V and charging off. Follow the operator prompts for the two cable orientations.
2. Review the capture. The [Motorola session](../../approvals/riverX18-wall300.md) has its own charger and conditions. The [current steps](../../approvals/riverX18-steps.md) have no approved step yet. Do not substitute the Dell in an existing Motorola record.
3. Separately characterize the battery. Run `python3 battery.py record` on River with stdout captured to a file. Analyze a continuous segment with `python3 battery.py FILE.csv`. This integrates observed net charge. It cannot determine battery health from one partial charge. The historical trace can be replayed from the repository root with `python3 devices/river/fixes/x19/battery.py tests/river-x18-92/charge-to-92.csv --float-mv 4330`. The setting argument only labels the comparison. Verify cell identity, voltage accuracy, temperature protection, sustained taper and relaxation before revisiting the [higher-voltage trial](../../approvals/riverX18-100.md).
4. For the headset, first compare the existing plug and three-pole cable using the [earlier observations](../../approvals/river-apps.md#the-headsets-microphone-again-2026-12-30). The latter is a ground control only. Check seating without the case. If the input remains open, compare a known-good CTIA plug or four-pole extension before considering socket replacement.

## Audio trial

The Madera card option headset=1 enables the experiment. Keep the current amplifier firmware option and existing volume caps. Never use the standalone river_headset module concurrently. Use the paired HiFi.conf only when the Headset Mic Jack control is present. Keep a copy of the installed UCM profile and module for rollback. Verify the active audio server selects the headset source, then falls back to the internal mic. Record isolated taps on each microphone and inspect the active stream. Check 20 insertions, 30 KEY_MEDIA press/release pairs with evtest, unplug while held, three-pole headphones, suspend and FM. No application mapping is included. The desktop tests also exercise setup failures and plug changes. A physical open contact prevents both voice and button signals.

### Headset contact findings, 2026-12-30

River on the PC with the headset fully seated. No audio playback, recording, key injection or charger changes. The temporary diagnostic ran with closed PCM streams, then unloaded. The production sound driver and installed calls profile remain unchanged.

The first diagnostic used the downstream enum value 4 as the ADC mode. Discard those ADC fields. [CS47L35 DS1085F3, Table 4-77](https://statics.cirrus.com/pubs/proDatasheet/CS47L35_F3.pdf#page=155) specifies mode 7 for the microphone ADC and mode 4 for headphone detection. The corrected diagnostic checked MICD_VALID and disabled MICD before reading ADCVAL. Two corrected runs agreed, including one using DAPM for the switch shared with the top microphone.

| Observation | Result |
| --- | --- |
| Supply registers read directly from the chip | Pump 0005, MICBIAS1 816d, MICBIAS1B switch enabled in 0032, GPSW 0001 |
| MICDET1, the input used on River | Discrete 0402 before and after. ADC code 65 on all three samples, difference 0 |
| MICDET2, the other input | Discrete 0007, ADC code 0, difference 0 |
| Jack | 0029 throughout, plug present, clamp released |
| Cleanup | Result 0, restore 0, no module left loaded |

The first input reads open and the second near ground. These are electronic readings at the codec. They cannot establish continuity at the socket, actual voltage on the plug, or which part needs repair. The saved Android idle register set agrees with the four threshold registers in sense.h. The [downstream driver](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/extcon/extcon-madera.c) maps bias 2 to MICBIAS1B. Switching the sense pin alone cannot reconnect a missing contact.

The candidate UCM profile binds Headphones to Headphone Jack and conditionally adds Headset only when Headset Mic Jack exists. All 11 capture mixer settings were checked against X18 via amixer contents. The driver releases both supplies after about two seconds of open or short readings. Reinsert after changing the plug. A new jack edge resets the key detector even if it missed the unplugged level. Run bash tests/river-x19/sense.sh on the desktop to exercise that worker and fault injection. The key tests are simulated.

Next physical comparison, when available, is the same silent check with another known-good CTIA headset or a straight-through TRRS extension. Use the original X18 driver, USB power, no active streams and the usual lab preflight. Run devices/river/fixes/x19/check-jack.sh only during the audio session. A working mic impedance on another plug points to fit. If both read open, inspect the socket contact and ground path before replacing parts. Keep hardware sessions separate from gauge tests.
