# River29 USB OTG host mode, first test

Alexander approved on 2026-12-17 the plan that includes this check, marked there as new
behaviour: the phone's PMIC supplies 5 V from the battery for the first time under Linux.
Stock Android did this on this phone (harvest trace, two OTG switch writes).

## What runs

Installed river29 (`7.1.3-river29-g8437cb0261ec`), no new kernel. Its device tree has the
PMI632 VBUS regulator (`usb-vbus-regulator@1100`, `qcom,pmi632-vbus-reg`, built-in driver,
limit 0.5 to 1.0 A in the river dts), the Type-C port with `vdd-vbus-supply` pointing at it
and a dual-role connector, and a role-switching USB controller. When a device is attached
the Type-C port manager enables the regulator, which writes the OTG command `0x1140` bit 0;
removal clears it. No charger driver is involved.

## Limits

- Flash drive only (a keyboard optionally), through the plain adapter: no hub, no
  bus-powered disk, nothing that feeds 5 V back.
- Start V_est at least 3.85 V with the battery guard running; at most 5 minutes with the
  adapter in; torch and flash off.
- Control over Wi-Fi SSH; every cue and logger runs in a phone-side unit.

## Blind spot

The guard and `scripts/river-battery-check.sh` treat a USB ADC reading of at least 4.5 V as
"USB present". With the adapter in, the phone's own 5 V is expected on that node, so the
guard's power-off rule cannot fire then. The check therefore applies the 3.65 V rule itself
while the regulator is enabled, and treats "regulator disabled and ADC near 5 V" as the
only proof that the PC cable is back.

## Pass and stop

- Pass per plug: power role source, data role host, regulator enabled, ADC 4.75 to 5.25 V,
  the drive enumerates and a 16 MiB raw read succeeds; in both plug orientations. After
  removal: regulator disabled, roles back to sink and device, USB networking returns.
- Stop: `vbus vsafe5v fail`, over-current, repeated enumeration resets, V_est below
  3.75 V. Then three buzzes repeat with a PC chime until the regulator reads disabled;
  Alexander pulls the adapter and plugs the PC cable back.

## Scope change before the run

The only adapter at hand is a USB-C hub with Ethernet, a USB 3.0 port and a power-delivery
input. Asked whether to run with the hub, its power-delivery and Ethernet ports empty and
only the flash drive in the USB port, Alexander answered on 2026-12-18: "I will do the test,
but I expect to use the pd and the ethernet capabilities of the adapter."

This run therefore uses the hub as a bus-powered hub (hub chip and Ethernet chip powered by
the phone, plus the drive), with nothing in the power-delivery or Ethernet ports; all other
limits stand. Ethernet through the hub and power delivery into the hub while the phone is
host are later steps, each with its own record: power delivery means the phone takes power
while it is the USB host, which needs a power-role negotiation not yet tried on River.

## Rehearsal

Hands-free on river29 with the PC cable in (2026-12-18): probe found the Type-C port
(dual role), the role switch, the `usb_vbus` regulator (disabled, 1 A limit) and the USB
ADC; cues and logger ran; the regulator stayed disabled.

## Outcome

Run on 2026-12-18 with the hub (power-delivery and Ethernet ports empty), guard running,
start V_est 3.99 V. The drive went into the hub during the first plug, about 36 s after the
cue (the steps did not say clearly enough to have it in before). Both plugs: power role
source, data role host, regulator enabled, ADC median 5.02 V, the drive enumerated and the
16 MiB raw read returned 16 full records; battery current -355 and -260 mA. No vsafe5v fail,
over-current or enumeration error. The PC 5 V came back with the regulator disabled 13.7 s
after the last cue; roles sink and device; inhibitor and udev rule removed. Both plugs read
orientation "reverse", so the other orientation is still untested (analyser verdict "not
passed" for that reason only).

Second run the same day, plug marked and turned over between the plugs: plug 1 read
orientation "normal", plug 2 "reverse"; both enumerated the drive and passed the 16 MiB read
(battery -377 and -283 mA). One `device descriptor read/64, error -71` while a plug went in,
then enumeration succeeded; no over-current or vsafe5v fail. The Type-C roles kept reading
source/host after the hub came out until the PC cable went back; 11 s after the last cue they
read sink/device with the regulator disabled and USB networking answered (the analyser's
"no clean return" sampled the stale roles). **Both plug sides work.**
[Log](../logs/2026-12-18-unplugged-and-handson.txt).
