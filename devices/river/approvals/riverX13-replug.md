# River: the cable pulled and plugged back in during an automatic charge

Approval: approved 2026-12-24 by Alexander, as part of the plan he approved that day: unplug and replug during an automatic charge, with him in the room
Rehearsal: passed 2026-12-24, 49 samples, charge enable 00 in all, reached by Wi-Fi alone, one vibration reported by the phone, back on riverX12 with the same settings. The cable stayed in
Outcome: **passed 2026-12-24**: charge enable off 1 s or less after the pull, off for the 41 s without the cable, new charge 133 s after the replug from 4.015 V at rest, 291 mA for 71 s. Back on riverX12, charging off, settings as before, 4.021 V at rest

Prepared on the PC on 2026-12-24. The kit goes by `Approval: approved` and by the
sums at the end; the other two lines are for the reader. Words as in [the record of the first automatic charge](riverX13-controller-charge.md).

## What it shows

The controller charges from a PC port. Somebody pulls the USB cable. Passed when all of this is in the samples:

1. Charge enable reads 00 within 10 s after the cable was last seen in, and the controller gives a reason that fits: the cable, or
   "the driver paused the charge" without a cause (the driver was faster than the controller's own look at the cable).
2. It stays 00 while the cable is out, at least 30 s without a break.
3. After the replug the controller measures first, 50 s or more, and then starts a new charge by itself: 60 s or more, at least 200 mA in 8 of 10 samples.
4. The battery at rest, measured in the last minute before the new charge, is below 4.08 V (`RESUME_UV`). At 4.08 V or above the result is "no result".
5. The kit ends the session, charging off is verified, and riverX12 is back with the same settings.

## Steps

`build/river-charge-replug/replug.sh COMMAND`

| Command | What happens | Hands | Charging |
| --- | --- | --- | --- |
| `rehearse` | the rehearsal of the first automatic charge, but reached by Wi-Fi alone during the session, and one vibration. Whoever is there may pull the cable for up to 1 min, which shows the registers without a cable | none | none |
| `sitting` | see the table below; `--chime` adds chimes from the PC | about 2 min | about 1 min, then 70 s or a little more |
| `safe` | as `own.sh safe`; `safe home` then also goes back to riverX12 | none | ends it |

`sitting` runs only with this record approved, `rehearse` passed with the same files, and `own.sh charge` passed with its present files.
Rest voltage at the start 3.85 to 4.04 V, battery 17 to 32 °C.

| Phase of the sitting | Minutes (estimate) | Hands |
| --- | --- | --- |
| Start clicked, riverX13 from RAM, driver loaded | 4 | none |
| The controller measures and charges | 2 | none |
| 1 vibration: pull the cable. About 40 s later 1 vibration: plug it back in | 1 to 2 | yes |
| It measures and charges again | 4 | none |
| 2 vibrations: finished. Back to riverX12 | 3 | none |

## Limits

All limits, the way out and the way home are those of the first automatic charge. Different:

| | Value | Who |
| --- | --- | --- |
| The cable may be out only after the request to pull it, and never longer than | 10 min | watcher |
| Effective input limit (`0x1107`) | not judged while the cable is out; the configured one (`0x1370`) always | watcher |
| Charge enable on with the cable out | 10 s, then the way out | watcher |
| Cable not pulled; no new charge after the replug | 2 min; 5 min | watcher |
| The whole session | 27 min | watcher |
| No word from the PC, by USB or Wi-Fi | 120 s, as before | watcher |

The phone is restarted into riverX12 only with the cable in, because that restart can stop in Motorola's fastboot. If the cable stays out for 10 min more,
the phone stays on riverX13 without a charger driver; `replug.sh safe home` finishes it later.
Silent on the PC without `--chime`. If charging is proven after the whole way out has failed, window and vibration say "pull the cable" and `own.sh safe`
takes over at once: one more whole way out, then its own alarm. The window also ends with "pull the cable" when charging off could not be verified or when
the phone is in Motorola's fastboot, which charges by itself: then the cable stays out until somebody has looked at the phone.

## Files

<!-- sums -->
```
7b5520f0ae7edf1d2ca8654c8df92f2ca0c954237d6371a914980d967ce1a329  build/river-charge-replug/replug.sh
ac28a3da69c93470bdacfaf30b30236e9468900bb4c30f4b250a8e55cb89262f  build/river-charge-replug/window.py
6988e7aed29a278b5011399ebfb8f2dd0a9b157d2a0cfc972d660b4519b035bd  tests/river-charge-controller/replug/own-phone.sh
623df467c57d428cd40cac091e9abec31940fc41c0e530a42673f3a318157441  tests/river-charge-controller/replug/own_verdict.py
301efc469126882d3cd8a271fc564bb2ea331f1141f2a50e26b96baaad96ff52  build/handson/phone/buzz.py
f4761bbdd11ea7f6e0f7bc0cb9f50180ef8802a6dab482dac042beb1faf770ae  build/river-charge-own/own.sh
3cb607ec6ffa0835b521edd25e31dfab3dd8650b33148729426e9f0bd817e699  build/river-charge-own/reading.sh
497f4374a8121e8f8c62983373072ff64db7a21bc1db10447a6bf1bdd5f6d772  build/river-charge-own/alarm.sh
eefcc9126f6b58d4c648fdb8f0cc5b39fd308cd9fffca9a2c7253b787b03d71d  tests/river-charge-controller/own-charge/own-phone.sh
1d95807ccd62733c539f52477679ed9e0a27bd1e8ae15f1d47acbe5ce5ef502d  tests/river-charge-controller/own-charge/own_verdict.py
8f7c80c1645b750dc24e2e0cd9ca489d9cbc3bfea36603c465d309881a5ac627  devices/river/fixes/charge/river-charge.py
b5e3aea51d8a95a8eae4b2d6786e79a449eecdbdb64b36a7c4371d8fa588ed5a  devices/river/fixes/charge/river-charge-off.sh
df59bf1511931f916facc4edaa6968a927ed05bb7b08b5d86b07e931e7d0c086  devices/river/fixes/charge/river-charge.service
c2d1ef06a7ac40696795e7502e988b1a5a0ee3dd649964057d09a8e8229a84f3  build/riverX13-ceiling/ceiling-log.py
6456f4b9ac544d86c648b735dad9ce734c8a1e1bfe3636e1194d94492f3b6b06  build/river-charger/supervised-trial/check-preflight.py
da20b47dfca1856e4926ee7d9017193d3f065734dd9cd7fcd865a646a30030ec  build/river-charger/bite-sudo.py
f17fa34eee90b33f12c82685de7bcc38ed93929d959e5d48957c8cfb422f8eb1  scripts/river-battery-check.sh
e81803a6c036fcbb14f7542b815162f74f12176b7bad4954802b776dc3f02b73  tests/river-charger/charge-reset/river-charge-reset-phone.sh
c9cda3b4796145aedcd72d814c3f9ad72b027246de8c779bc3c87dc42228687b  tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh
8aaac07888dae229e01489a18eafce0f57667dbc0584767f0450be7ff58a8951  build/river-charge-controller/module/qcom_smbx.ko
f59cec539bef89057977dad4ec5dcb4b1c3e58d42c99f7688eb7e64f2e6bd588  build/river-charge-own/hold/qcom_smbx.ko
8b5b129877135d99f28941eaa28bef9592b6eaa04285f49062ad2651dbc80dca  build/river-charge-own/off-x12/river_pmi632_off.ko
16bb934233abb463fcc826297f4bf491e7a7ecaf512516c9933580d809c7b2aa  build/river-charge-own/off-x13/river_pmi632_off.ko
e4d237baaed33cf3c75164830ff0521906273559a9e1f89519589dcccc933f6f  build/river-charger/watchdog-module-charge-reset-300ma/river_pmi632_charge_reset.ko
edcefb8e736d90a0213658b5c21c124288707bad603c91481dd31261a6ce4252  build/riverX13/out3/accept/ramboot-7.1.3-riverX13-g5d3b9cbe9efd.img
059680a6205ab73ace926abffa7b59ab928a9b4e3c8e374407a3b6bfcd3426df  build/river-charger/supervised-trial/ramboot-panic/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img
0053d955c906ac9c5b6211fd24882ce7568265c6a2924804611697b3ec5779fc  artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img
```
<!-- end -->
