#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Every outside command of the kit, made up. Called by its link name; state is in $FAKE (small files).
The test's PATH holds only these and a few harmless system tools, so nothing real can be reached."""
import os
from pathlib import Path
import signal
import sys
import time

F, name, args = Path(os.environ["FAKE"]), Path(sys.argv[0]).name, sys.argv[1:]
line = " ".join(args)
with open(F / "calls", "a") as f:
    f.write(f"{name} {line}\n")


def get(key, default=""):
    try:
        return (F / key).read_text().strip()
    except OSError:
        return default


def put(key, value):
    (F / key).write_text(str(value))


def emit(text):
    with open(F / "bus", "a") as f:
        f.write(text + "\n")


def call_state(n, old, new, why):
    put(f"call{n}", new)
    if (Path(os.environ["SATURDAY_ROOT"]) / "dev/kmsg").exists() and (new == 4 or str(old) == "4"):
        voice(new == 4)
    if new == 2 and get("app-chooses"):         # the phone app takes another output when the call appears
        profile("HiFi (Mic, Speaker)")
    if new == 4 and get("app-takes-speaker"):   # as the call becomes active, and it does not let go
        profile("HiFi (Mic, Speaker)")
        put("refuses", "1")
    if new == 4 and get("volume-returns"):      # PulseAudio writes its own volume back when its output wakes up
        for control in ("Speaker Digital Volume", "HPOUT1 Digital Volume"):
            ctl(control, "120" if control.startswith("Speaker") else "120,120")
    emit(f"/org/freedesktop/ModemManager1/Call/{n}: org.freedesktop.ModemManager1.Call.StateChanged "
         f"({old}, {new}, uint32 {why})")


NUMBER = "55" + "0" * 4 + "1234"          # plainly made up, and put together here so that no whole number stands in this file
CARD = {"Speaker Digital Volume": "64", "HPOUT1 Digital Volume": "96,96", "SPK Digital PCM Volume": "577", "SPK Analog PCM Volume": "0",
        "Speaker Digital Switch": "off", "HPOUT1 Digital Switch": "on,on", "AIF1TX1 Input 1": "0",
        "SLIMBUS_0_RX Voice Mixer VoiceMMode1": "on", "VoiceMMode1 Capture Mixer SLIMBUS_0_TX": "on"}


def ctl(control, value=None):
    key = "ctl-" + control.replace(" ", "_")
    if value is not None:
        put(key, value)
    return get(key, CARD.get(control, "off"))


def pcm(n, text):
    d = Path(os.environ["SATURDAY_ROOT"]) / f"proc/asound/card0/pcm{n}c/sub0"
    d.mkdir(parents=True, exist_ok=True)
    (d / "status").write_text(text + "\n")


def profile(name):
    """What the sound profile does when an output is chosen; the quiet one starts the loudspeaker at 577/0."""
    put("profile", name)
    volumes = {"Speaker Digital Volume": "64", "HPOUT1 Digital Volume": "64,64", "SPK Digital PCM Volume": "577", "SPK Analog PCM Volume": "0",
               "Speaker Digital Switch": "off", "HPOUT1 Digital Switch": "off,off", "AIF1TX1 Input 1": "0"}
    if "Earpiece" in name:
        volumes.update({"Speaker Digital Switch": "on", "Speaker Digital Volume": get("volume-Earpiece", "70")})
    if "Headphones" in name:
        volumes.update({"HPOUT1 Digital Switch": "on,on", "HPOUT1 Digital Volume": ",".join([get("volume-Headphones", "96")] * 2)})
    if "Speaker" in name:
        volumes.update({"AIF1TX1 Input 1": "24", **({"SPK Digital PCM Volume": "817", "SPK Analog PCM Volume": "8"} if get("loud") else {})})
    if get("leaky"):            # the loudspeaker stays on with every output
        volumes["AIF1TX1 Input 1"] = "24"
    for k, v in volumes.items():
        ctl(k, v)


def pactl():
    with open(F / "pactl-server", "a") as f:
        f.write(os.environ.get("PULSE_SERVER", "none") + "\n")
    now = get("profile", "HiFi (Headphones, Mic)")
    port = next(p for p in ("Earpiece", "Headphones", "Speaker") if p in now)
    if args == ["list", "cards"]:
        print("Card #0\n\tName: bluez_card.x\n\tActive Profile: a2dp\nCard #1\n\tName: alsa_card.platform-sound\n\tProfiles:")
        for p in ("Earpiece, Mic2", "Earpiece, Mic", "Mic, Speaker", "Headphones, Mic"):
            print(f"\t\tHiFi ({p}): x (sinks: 1)")
        print("\tActive Profile: " + now)
    elif args[:1] == ["set-card-profile"]:
        if get("refuses"):
            sys.exit(1)
        profile(args[2])
    elif args[:1] == ["get-sink-volume"]:
        v = get("volume-" + port, "70")
        print(f"Volume: front-left: {v} /  80% / -5.81 dB,   front-right: {v} /  80% / -5.81 dB")
    elif args[:1] == ["set-sink-volume"]:
        put("volume-" + port, args[2])
        ctl({"Earpiece": "Speaker Digital Volume"}.get(port, "HPOUT1 Digital Volume"), args[2] if port == "Earpiece" else f"{args[2]},{args[2]}")
    elif args == ["get-default-sink"]:
        print(f"alsa_output.platform-sound.HiFi__{port}__sink")
    else:
        print(f"1\talsa_output.platform-sound.HiFi__{port}__sink\tmodule\ts16le\tRUNNING")


def amixer():
    words = [a for a in args if a not in ("-q", "-c0")]
    if "Headphone Jack" in line:
        return print("  : values=" + get("plug", "on"))
    control = words[1].removeprefix("name=")
    if words[0] == "cset":
        if get("stuck") and control.startswith(("Speaker Digital V", "HPOUT1 Digital V")):
            sys.exit(1)
        put("loudest", max(int(get("loudest", "0")), int(words[2].split(",")[0]) if control.startswith("SPK Digital") else 0))
        ctl(control, words[2])
    top = {"SPK Digital PCM Volume": 817, "SPK Analog PCM Volume": 8}.get(control, 120)
    print(f"  ; type=INTEGER,access=rw,values=1,min=0,max={top},step=0\n  : values={ctl(control)}")


def kernel(text):
    fd = os.open(Path(os.environ["SATURDAY_ROOT"]) / "dev/kmsg", os.O_WRONLY | os.O_APPEND)     # see fake_kmsg.c
    os.write(fd, (text + "\n").encode())
    os.close(fd)


def voice(on):
    """q6voiced and the kernel, when a call becomes active or ends"""
    if on:
        kernel(f"route {get('profile')} levels {ctl('Speaker Digital Volume')} {ctl('HPOUT1 Digital Volume')} {ctl('SPK Digital PCM Volume')}")
        if get("path") == "fails":
            kernel("q6voice-dai x: failed to start path 6: -22")
            kernel("qcom-q6cvp x: failed to commit topology: -22")
            return
        kernel("q6voice-dai x: voice path 6 started, V3 vocproc, tx 0x4001 rx 0x4000")
    pcm(4, "state: PREPARED" if on else "closed")


def nmea(body):
    check = 0
    for c in body:
        check ^= ord(c)
    return "$" + f"{body}*{check:02X}"


def mmcli():
    if "--location-status" in args:
        print("modem.location.capabilities.length : 2\nmodem.location.enabled.length : 2")
        print("modem.location.enabled.value[1] : 3gpp-lac-ci")
        if get("gps") == "on":
            print("modem.location.enabled.value[2] : gps-nmea")
    elif "--location-enable-gps-nmea" in args:
        put("gps", "on"); put("gps-since", time.time())
    elif "--location-disable-gps-nmea" in args:
        put("gps", "off")
    elif "--location-get" in args:
        age = time.time() - float(get("gps-since", "0"))
        fix = get("sky", "open") == "open" and age > 0.3
        stamp = f"{int(time.time() * 10) % 100000:06d}.00"
        print("modem.location.3gpp.cid : 0SECRETCELL")
        if get("gps") == "on" and get("sky", "open") != "none":
            print("modem.location.gps.nmea.value[1] : " + nmea(
                "GPG" "GA" f",{stamp},1912.3456,N,09908.7654,W,1,07,1.1,2250.0,M,,M,," if fix else "GPG" "GA" f",{stamp},,,,,0,,,,,,,,") + "\\r\\n")
            print("modem.location.gps.nmea.value[2] : " + nmea("GPGSV,1,1,04,02,40,083,38,05,17,308,31,07,07,344,,12,60,010,42"))
    elif any(a.startswith("--messaging-create-sms=") for a in args):
        print("Successfully created new SMS: /org/freedesktop/ModemManager1/SMS/3")
    elif "-s" in args and "--send" in args:
        if get("credit") == "none":
            print("error: couldn't send the SMS: 'RP cause (21): sms-transfer-rejected'", file=sys.stderr)
            sys.exit(1)
        for n in get("arriving", "5").split():      # 4 is the operator's, 5 the second phone's, 6 cannot be read
            emit("/org/freedesktop/ModemManager1/Modem/0: org.freedesktop.ModemManager1.Modem.Messaging.Added "
                 f"(objectpath '/org/freedesktop/ModemManager1/SMS/{n}', true)")
    elif "-s" in args and "-K" in args:
        n = args[args.index("-s") + 1][-1]
        if n == "6":
            print("error: couldn't find SMS", file=sys.stderr)
            sys.exit(1)
        print("sms.content.number : " + {"4": "SECRETSENDER", "5": NUMBER}[n])
        print("sms.content.text   : " + {"4": "SECRETOFFER", "5": "River okay"}[n])
    elif any(a.startswith("--voice-create-call=") for a in args):
        print("Successfully created new call: /org/freedesktop/ModemManager1/Call/1")
        put("call1", 0)
    elif "--voice-hangup-all" in args:
        for n in "12":
            if get(f"call{n}") not in ("", "0", "7"):
                call_state(n, get(f"call{n}"), 7, 4)
    elif "-o" in args:
        n = args[args.index("-o") + 1][-1]
        now = get(f"call{n}")
        if "--start" in args:
            call_state(n, 0, 1, 1); call_state(n, 1, 2, 1)
            if get("app-chooses") and os.fork():        # answered a moment later, as by a person
                sys.exit(0)
            if get("app-chooses"):
                for fd in (1, 2):
                    os.dup2(os.open(os.devnull, os.O_WRONLY), fd)
                time.sleep(1.5)
            if get("answers", "yes") == "yes":
                call_state(n, 2, 4, 3)
        elif "--accept" in args:
            call_state(n, 3, 4, 3)
        elif "--hangup" in args:
            if now in ("", "7"):
                sys.exit(1)
            call_state(n, now, 7, 4)
        elif now == "":
            sys.exit(1)
        else:
            print("call.properties.number : +52" + NUMBER + "\ncall.properties.state : "
                  + {"0": "unknown", "1": "dialing", "2": "ringing-out", "3": "ringing-in", "4": "active", "7": "terminated"}[now])
    elif "-i" in args and "-K" in args:
        print("sim.properties.imsi : 334020SECRETIMSI\nsim.properties.emergency-numbers.value[1] : 87654321")
    elif any(a.startswith("--pin=") for a in args):
        put("sim", "registered")
    elif args == ["-m", "any", "-K"]:
        state = get("sim", "registered")
        print(f"modem.generic.state : {state}\nmodem.generic.state-failed-reason : {'sim-missing' if state == 'failed' else '--'}")
        print(f"modem.generic.unlock-required : {'sim-pin' if state == 'locked' else 'sim-pin2'}")
        print(f"modem.generic.unlock-retries.value[1] : sim-pin ({get('tries', '3')})")
        print("modem.generic.access-technologies.value[1] : lte")
        print("modem.generic.signal-quality.value : 65\nmodem.3gpp.operator-code : 334020\nmodem.3gpp.imei : SECRETIMEI")


def nmcli():
    if line == "-t radio wifi":
        print(get("wifi", "enabled"))
    elif args[:2] == ["radio", "wifi"]:
        put("wifi", "enabled" if args[2] == "on" else "disabled")
    elif line == "-t -f UUID,TYPE c show" and get("gsm") == "saved":
        print("aaaa-1:802-11-wireless\nbbbb-2:gsm")
    elif "c up" in line:
        sys.exit(int(get("data-fails", "0")))
    elif args[:1] == ["-g"]:
        print("qmapmux0.0")


def qmicli():
    if "--nas-get-signal-info" in args:
        print(f"LTE:\n\tRSSI: '-70 dBm'\n\tRSRQ: '-8 dB'\n\tRSRP: '{get('rsrp', '-98')} dBm'\n\tSNR: '23.0 dB'")
    elif "--nas-get-rf-band-info" in args:
        print("Band Information:\n\tRadio Interface:   'lte'\n\tActive Band Class: 'eutran-7'\n\tActive Channel:    '2825'")
    elif "--loc-get-engine-lock" in args:
        print("Successfully retrieved engine lock: " + get("engine", "none"))
    elif args[-1].startswith("--loc-set-engine-lock="):
        put("engine", args[-1].split("=")[1])


def systemctl():
    if "river-saturday-guard.service" in args:
        if "is-active" in args:
            sys.exit(0 if get("guard") == "on" else 3)
        put("guard", "off")
    elif "river-fm-audio.service" in args:
        put("audio", "stop")


def systemd_run():
    if "--unit=river-saturday-guard" in args:
        put("guard", "on")
    elif "--unit=river-fm-audio.service" in args:
        put("audio", "play")
        d = Path(os.environ["XDG_RUNTIME_DIR"]) / "river-fm"
        d.mkdir(exist_ok=True)
        (d / "audio.txt").write_text("1.0 live: until stopped\n")
        while get("audio") == "play" and os.getppid() != 1:
            time.sleep(0.02)


def hold(until_stdin=False):
    if until_stdin:
        sys.stdin.read()
        put("awake", "released")
    else:
        signal.pause()


if name == "mmcli":
    mmcli()
elif name == "nmcli":
    nmcli()
elif name == "qmicli":
    qmicli()
elif name == "systemctl":
    systemctl()
elif name == "systemd-run":
    systemd_run()
elif name == "systemd-inhibit":
    hold(True)
elif name == "gdbus":
    bus = F / "bus"
    bus.touch()
    with bus.open() as f:
        while os.getppid() != 1:
            text = f.read()
            if text:
                print(text, end="", flush=True)
            time.sleep(0.02)
elif name == "amixer":
    amixer()
elif name == "dmesg":
    print("[ 1.0] before\n" + (Path(os.environ["SATURDAY_ROOT"]) / "dev/kmsg").read_text())
elif name == "pactl":
    pactl()
elif name == "parec":
    while True:
        os.write(1, b"\x00\x10" * 2000)
        time.sleep(0.01)
elif name == "ping":
    print("10 packets transmitted, 10 packets received, 0% packet loss\nround-trip min/avg/max = 40.1/49.2/60.3 ms")
elif name == "curl":
    print("1000000 1250000", end="")
elif name == "pgrep":
    sys.exit(1)
elif name == "runuser":
    rest = args[args.index("--") + 1:]
    rest = [f"XDG_RUNTIME_DIR={F}" if a.startswith("XDG_RUNTIME_DIR=") else a for a in rest]
    os.execvp(rest[0], rest)
elif name == "buzz":
    pass
