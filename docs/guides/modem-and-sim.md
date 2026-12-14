# Modem, SIM and mobile data on river

On Nura v26.12 the river modem needs two local fixes before a SIM is even asked for, then the
SIM PIN, then a NetworkManager connection. This guide follows the order the symptoms showed
up on 2026-12-09, with the checks that tell each stage apart. The fixes themselves, with undo
steps, are in [fixes/README.md](../../devices/river/fixes/README.md) (fixes 2 and 3); this
guide does not repeat their reasoning. Telcel (Mexico) was the carrier.

## Prerequisites

- SSH to the phone ([shell-without-touch.md](shell-without-touch.md)). Commands below run on
  the phone; `sudo` asks for the PIN (`<PIN>`; the value is in `devices/river/private.md`,
  git-ignored).
- A SIM; for data, a line with a data plan and credit.

## Stage 1: modem crash loop (rmtfs cannot find `fsg`)

Check:

    for r in /sys/class/remoteproc/*; do echo "$(cat $r/name) $(cat $r/state)"; done
    journalctl -u rmtfs -b --no-pager | tail
    journalctl -k -b --no-pager | grep -iE 'remoteproc|efs_rmts' | tail

Symptom: `rmtfs` logs `failed to open '/dev/disk/by-partlabel/fsg'`; the kernel log shows
the modem crashing with `fs_device_efs_rmts.c:175:Invalid shared ram address from Apps`.
River has `fsg_a`/`fsg_b`, no `fsg`.

Fix 2: a systemd drop-in that runs `rmtfs -r -P -s -S a` (file
`devices/river/fixes/rmtfs-slot.conf`), then `daemon-reload` and `restart rmtfs`. `-r` keeps
rmtfs read-only, so `modemst1`/`modemst2` are not written.

Result: `4080000.remoteproc running`, and `mmcli -L` lists a modem.

## Stage 2: modem up but will not enable (tqftpserv files)

Check:

    sudo mmcli -m any -e
    sudo qmicli -p -d qrtr://0 --dms-get-operating-mode
    journalctl -u tqftpserv -b --no-pager | grep 'unable to open' | sort | uniq -c

Symptom: `couldn't enable the modem: '...Retry: Invalid transition'`; operating mode
`'shutting-down'`; tqftpserv logs `unable to open /readwrite/mot_rfs/imei_sv`,
`/readwrite/datablock/id_00`, `/readwrite/ticf.bin`. Motorola's modem reads per-phone files
from `persist` through tqftpserv, and nothing put them where tqftpserv 1.3 looks.

Fix 3: fill `/var/lib/tqftpserv` from `persist`, read-only (see fixes/README.md for the
preferred route, the shipped `tqftpserv-populate-readwrite.service`). Then reboot.

Result: operating mode `'online'`. A few `unable to open` lines remained after the fix
(`mbn_hw.dig`, `mbn_sw.dig`, `datablock/id_01`) and the modem still worked.

## Stage 3: SIM PIN

Check:

    sudo mmcli -m any | grep -E 'lock:|unlock retries|state:'

Symptom: `lock: sim-pin`, `state: locked`, `power state: off`.

1. Read the counter first. This SIM reported
   `unlock retries: sim-pin (5), sim-puk (3), sim-pin2 (5), sim-puk2 (3)`; many SIMs allow
   only 3 PIN tries. When the PIN counter reaches 0 the SIM needs its PUK, and PUK tries
   are limited too. Never retry a PIN in a loop or from a script.
2. Send the PIN once:

       sudo mmcli -i any --pin=<PIN>

   Expect `successfully sent PIN code to the SIM`. Do not write the PIN into the repo.
3. Wait about 25 s, then enable:

       sudo mmcli -m any -e

   Expect `successfully enabled the modem`.

After unlocking, `mmcli` still shows `lock: sim-pin2`; that is the fixed-dialing lock and
did not block anything.

**After swapping SIMs, reboot the phone.** Without a reboot the modem stayed `searching`.

## Stage 4: registration and data

Check:

    sudo mmcli -m any | grep -E 'state:|access tech|signal quality|operator|registration|packet service'

Working state: `state: registered`, `access tech: lte`, `operator name: TELCEL`,
`operator id: 334020`, `registration: home`, `packet service state: attached`.

Create the data connection once (Telcel APN):

    sudo nmcli c add type gsm ifname '*' con-name telcel apn internet.itelcel.com
    sudo nmcli c up telcel

Verify, without touching the USB route to the PC:

    ip -br addr | grep qmapmux          # qmapmux0.0@rmnet_ipa0 with an IPv4 and IPv6 address
    ping -c 10 -I qmapmux0.0 1.1.1.1

With a data plan: 20/20 pings, HTTPS works, 5 MB at 1.65 MB/s over LTE.

## SMS and calls

Send an SMS with ModemManager (number in international form; not in the repo):

    P=$(sudo mmcli -m any --messaging-create-sms="text='test',number='<number>'" | grep -oE '/SMS/[0-9]+' | cut -d/ -f3)
    sudo mmcli -s "$P" --send
    sudo mmcli -m any --messaging-list-sms

Incoming SMS show up in `--messaging-list-sms` and in Chatty. A voice call to `*264`
connected; there is no call audio on mainline.

## What a line without data plan or credit looks like

| What you see | Meaning |
| --- | --- |
| Registers on LTE; `nmcli c up telcel` succeeds; `qmapmux0.0` gets IPv4, IPv6 and DNS; then no traffic at all | The operator blocks the line. Not a driver bug |
| `tcpdump` on `rmnet_ipa0` shows a 4-byte `00 00 00 00` frame once a second | Same case |
| `journalctl -u ModemManager`: `couldn't send SMS; RP cause (21): sms-transfer-rejected; TP cause (0): (null)` | The SMS reached the SMS centre and was rejected: no credit |

The first SIM tested on 2026-12-09 behaved like this; a second Telcel SIM with a data plan
worked straight away.

## Bands and network modes

Bands the modem reports (`mmcli -m any`, section Bands), none restricted by Nura:

| Generation | Bands |
| --- | --- |
| 2G GSM | 850, 900, 1800, 1900 |
| 3G WCDMA | 1, 2, 4, 5, 8 |
| 4G LTE | 1, 2, 3, 4, 5, 7, 12, 17, 28, 66 |

Telcel's LTE bands are 4, 7 and 66.

Pin one mode, measure, then restore:

    sudo nmcli c down telcel
    sudo mmcli -m any --set-allowed-modes=3g          # or 4g, 2g
    sudo qmicli -p -d qrtr://0 --nas-get-rf-band-info
    sudo qmicli -p -d qrtr://0 --nas-get-signal-info
    sudo nmcli c up telcel
    # restore:
    sudo mmcli -m any --set-allowed-modes='2g|3g|4g' --set-preferred-mode=4g

Wait until `access tech` matches the pinned mode before measuring: in the first `2g` run the
modem stayed on WCDMA; the second run waited until it showed GSM.

Results on 2026-12-09, indoors, in a weak-reception spot (floor values, not the phone's
limits):

| Mode | Registered on | Signal | Ping 1.1.1.1 | Download |
| --- | --- | --- | --- | --- |
| 4G | LTE band 7 (2600 MHz), EARFCN 2825 | RSRP -98 dBm, RSRQ -8 dB, SNR 23 dB | 10/10, 49 ms avg | 0.9 to 1.65 MB/s |
| 3G | WCDMA 1900 (band 2), UARFCN 9715 | RSSI -61 dBm, Ec/Io -3.5 dB | 10/10, 115 ms avg | 0.49 MB/s |
| 2G | GSM 1900, ARFCN 729 | 81 % | none: packet data detached | none |

2G registers for calls and SMS, but Telcel gave it no packet data there.

## Do not

- Write `modemst1`, `modemst2`, `fsg_*` or `persist`, or drop `-r` from rmtfs.
- Restart the modem's remoteproc by hand.
- Run `qmicli --wda-set-data-format`, `--dpm-*` or `--wds-*` while a bearer is up: it drops
  the bearer and can confuse ModemManager.
