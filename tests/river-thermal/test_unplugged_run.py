#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run scripts/river-unplugged.sh against a simulated clock, USB timeline and gauge."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/river-unplugged.sh"
SHELLS = [s for s in ("dash", "busybox") if shutil.which(s)]
assert SHELLS, "needs dash or busybox"

PRELUDE = r"""
B=@BASE@
Q=$B/q; SUSP=$B/susp; FOLLOW=$B/follow
now() { read -r clk < $B/clock; echo "$clk"; } # shell builtins only: these run every simulated second
tick() { read -r clk < $B/clock; clk=$((clk + $1)); echo $clk > $B/clock; [ $clk -gt @LIMIT@ ] && exit 0; }
sleep() { tick ${1%.*}; }
act() { echo "$(cat $B/clock) $*" >> $B/actions; }
adc_real() {
	read -r clk < $B/clock; uv=
	while IFS=: read -r from val; do [ "$clk" -ge "$from" ] && uv=$val; done < $B/usbplan
	echo "$uv"; }
freeze() { act "freeze $1"; echo $(( $(cat $SUSP/success) + 1 )) > $SUSP/success; tick $1; }
alarm() { :; }
panel() { act "panel $1"; }
buzz() { act "buzz $1"; }
poweroff_now() { act "poweroff"; }
sampler() { :; }
wifi() { act "wifi $1"; }
logger() { :; }
REGS=$B/regs; CLASS=$B/class; WAKEUPS=$B/wakeups
bt() { # fake adapter; nothing may reach the host's bluetoothd, audio or modules
	case $1 in get-property) echo "b $(cat $B/bt)" ;; *) act "bt ${2#b }"; echo ${2#b } > $B/bt ;; esac; }
session() {
	case "$*" in
	*get-default-sink) echo bluez_output.AA_BB_CC_DD_EE_FF.1 ;;
	*"short sinks") printf '7\tbluez_output.AA_BB_CC_DD_EE_FF.1\tPipeWire\ts16le 2ch 48000Hz\tRUNNING\n' ;;
	*) act "session $*" ;; esac; }
mod_loaded() { grep -q "^$1\$" $B/mods; }
modprobe() {
	act "modprobe $*"
	case $1 in -r) grep -vx "$2" $B/mods > $B/mods.n; mv $B/mods.n $B/mods ;; *) echo $1 >> $B/mods ;; esac; }
dd() { # the register file: one 9-byte line per register; every register read is logged
	for a in "$@"; do case $a in
		if=$REGS) ;; bs=9) ;; skip=*) sk=${a#skip=} ;; count=*) ct=${a#count=} ;;
		*) echo "unexpected $a" >> $B/regreads; return 1 ;; esac; done
	k=0
	while [ $k -lt $ct ]; do printf '%04x\n' $((sk + k)) >> $B/regreads; k=$((k + 1)); done
	[ $ct = 16 ] && [ -e $B/tear ] && { # value file changes between passes
		p=$(( $(cat $B/tear) - 1 )); [ $p -ge 0 ] && { echo $p > $B/tear; cat $B/torn.$((p % 2)); return; }; }
	sed -n "$((sk - 0x4800 + 1)),$((sk - 0x4800 + ct))p" $REGS
}
[ -z "$REAL_DD" ] || unset -f dd
"""

RAW_WORDS = [0x022B, 0x0150, 0xFF38, 0x0146, 0x0000, 0x8000, 0x014F, 0x0151]
ID_READS = ["4804", "4805"]
FIFO_READS = ["%04x" % r for r in range(0x48A0, 0x48B0)]


def regfile(regtype=0x0D):
    """Registers 0x4800-0x48ff as the kernel prints them (the fake dd seeks relative to 0x4800)."""
    v = {r: 0 for r in range(0x4800, 0x4900)}
    v[0x4804], v[0x4805] = regtype, 0x03
    for n, w in enumerate(RAW_WORDS):
        v[0x48A0 + 2 * n], v[0x48A1 + 2 * n] = w & 0xFF, w >> 8
    return "".join(f"{r:04x}: {x:02x}\n" for r, x in v.items())


def run(shell, mode, usb_plan, voltage=4_080_000, current=0, limit=5000, env=None, setup=None,
        files=None):
    with tempfile.TemporaryDirectory() as base:
        b = Path(base)
        (b / "clock").write_text("0\n")
        (b / "q").mkdir()
        (b / "q/voltage_now").write_text(str(voltage))
        (b / "q/current_now").write_text(str(current))
        (b / "susp").mkdir()
        (b / "susp/success").write_text("0")
        (b / "susp/fail").write_text("0")
        (b / "follow").write_text("counter_uah 0\n")
        (b / "usbplan").write_text("\n".join(f"{t}:{v}" for t, v in usb_plan) + "\n")
        for f, text in {"bt": "true\n", "mods": "s5k5e9\nqcom_camss\nmmc5633\n",
                        "wakeups": "name\t\tactive_count\tevent_count\n"
                                   "hid-aa:bb:cc:dd:ee:ff-battery\t3\t\t3\t\t0\t\t0\t\t0\n"
                                   "idle_one\t0\t\t0\t\t0\t\t0\t\t0\n"}.items():
            (b / f).write_text(text)
        for n, name in enumerate(("4080000.remoteproc", "a204000.remoteproc")):
            (b / f"class/remoteproc/remoteproc{n}").mkdir(parents=True)
            (b / f"class/remoteproc/remoteproc{n}/name").write_text(name + "\n")
            (b / f"class/remoteproc/remoteproc{n}/state").write_text("running\n")
        (b / "class/rfkill/rfkill0").mkdir(parents=True)
        for f, text in {"type": "bluetooth", "soft": "0", "hard": "0"}.items():
            (b / "class/rfkill/rfkill0" / f).write_text(text + "\n")
        if setup:
            setup(b)
        (b / "prelude.sh").write_text(PRELUDE.replace("@BASE@", base).replace("@LIMIT@", str(limit)))
        e = dict(os.environ, TEST_PRELUDE=str(b / "prelude.sh"), RUN_DIR=str(b / "run"),
                 PATH=os.environ["PATH"])
        e.update(env or {})
        cmd = ["busybox", "sh"] if shell == "busybox" else [shell]
        done = subprocess.run(cmd + [str(SCRIPT), mode], env=e, check=files is None, timeout=180,
                              capture_output=True, text=True)
        if files is not None:
            files["rc"], files["stderr"] = done.returncode, done.stderr
            for f in ("snapshots.log", "states.log", "rest.txt", "pending"):
                p = b / "run" / f
                files[f] = p.read_text() if p.exists() else ""
            p = b / "regreads"
            files["reads"] = p.read_text().splitlines() if p.exists() else []
            files["rproc"] = [(b / f"class/remoteproc/remoteproc{n}/state").read_text().strip()
                              for n in (0, 1)]
        acts = (b / "actions").read_text().splitlines() if (b / "actions").exists() else []
        log = (b / "run/phases.log").read_text() if (b / "run/phases.log").exists() else ""
        return [a.split(" ", 1)[1] for a in acts], log


class UnpluggedRun(unittest.TestCase):
    def each(self, *a, **k):
        for sh in SHELLS:
            with self.subTest(shell=sh):
                yield run(sh, *a, **k)

    def test_full_run_then_return(self):
        for acts, log in self.each("run", [(0, 5_000_000), (10, 0), (3600, 5_000_000)]):
            self.assertEqual(acts[:2], ["buzz 1", "panel off"])
            freezes = [a for a in acts if a.startswith("freeze")]
            self.assertEqual(freezes[:4], ["freeze 120", "freeze 540", "freeze 900", "freeze 540"])
            self.assertIn("USB_BACK", log)
            self.assertEqual(acts[-2:], ["panel on", "buzz 2"])
            self.assertNotIn("poweroff", acts)

    def test_below_floor_refuses(self):
        for acts, log in self.each("run", [(0, 5_000_000), (10, 0), (200, 5_000_000)],
                                   voltage=3_900_000):
            self.assertEqual(acts, ["buzz 3"])
            self.assertIn("below start floor", log)

    def test_usb_back_during_first_awake_phase(self):
        for acts, log in self.each("run", [(0, 5_000_000), (10, 0), (100, 5_000_000)]):
            self.assertFalse([a for a in acts if a.startswith("freeze")])
            self.assertEqual(acts, ["buzz 1", "panel off", "panel on", "buzz 2"])

    def test_unplug_again_after_return_parks(self):
        plan = [(0, 5_000_000), (10, 0), (100, 5_000_000), (300, 0), (4000, 5_000_000)]
        for acts, log in self.each("run", plan, limit=6000):
            self.assertIn("USB gone again: park", log)
            self.assertIn("freeze 540", acts)
            self.assertNotIn("poweroff", acts)

    def test_wifi_steps_and_restore(self):
        env = {"SCHED": "awake:20,wifi:off,sleep:120,wifi:on,sleep:120,wifi:off,sleep:60"}
        for acts, log in self.each("run", [(0, 5_000_000), (10, 0), (330, 5_000_000)], env=env):
            self.assertEqual([a for a in acts if a.startswith(("wifi", "freeze"))][:5],
                             ["wifi off", "freeze 120", "wifi on", "freeze 120", "wifi off"])
            self.assertIn("wifi on", acts[acts.index("panel on") - 1:])

    def test_stop_hook(self):
        for acts, log in self.each("stop-hook", [(0, 0)]):
            self.assertEqual(acts, ["poweroff"])
        for acts, log in self.each("stop-hook", [(0, 5_000_000)]):
            self.assertEqual(acts, [])
        for acts, log in self.each("stop-hook", [(0, -1)]):
            self.assertEqual(acts, [], "unreadable ADC must not power off")

    def test_stop_hook_ignores_fake_usb(self):
        with tempfile.NamedTemporaryFile("w") as fake:
            fake.write("0"); fake.flush()
            for acts, log in self.each("stop-hook", [(0, 5_000_000)], env={"FAKE_USB": fake.name}):
                self.assertEqual(acts, [])

    def test_rehearsal_stops_on_real_disconnect(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "fake"
            for initial, disconnect in (("5000000", 5), ("0", 9), ("0", 30)):
                fake.write_text(initial)
                env = {"FAKE_USB": str(fake), "SCHED": "awake:20,sleep:15"}
                result = {}
                for actions, log in self.each("run", [(0, 5_000_000), (disconnect, 0)],
                                              env=env, limit=90, files=result):
                    self.assertEqual(result["rc"], 1)
                    self.assertIn("REHEARSAL STOP", log)
                    self.assertNotIn("measurement done: park", log)
                    self.assertLessEqual(actions.count("freeze 15"), 1)

    def test_dry_run_with_fake_usb(self):
        with tempfile.TemporaryDirectory() as t:
            fake = Path(t) / "fake"
            fake.write_text("0")
            env = {"FAKE_USB": str(fake), "SCHED": "awake:20,sleep:15", "PARK_AWAKE": "5",
                   "PARK_SLEEP": "15"}
            for acts, log in self.each("run", [(0, 5_000_000)], env=env, limit=300):
                self.assertEqual(acts[:3], ["buzz 1", "panel off", "freeze 15"])
                self.assertIn("fake=" + str(fake), log)

    # river29: no follow debugfs, raw FIFO reads instead
    RETURN = [(0, 5_000_000), (10, 0), (330, 5_000_000)]
    SHORT = {"SCHED": "awake:20,sleep:120,awake:600"}

    @staticmethod
    def raw(regtype=0x0D, tear=None):
        def setup(b):
            (b / "follow").unlink()
            (b / "regs").write_text(regfile(regtype))
            if tear is not None:
                (b / "tear").write_text(str(tear))
                for n in (0, 1):
                    (b / f"torn.{n}").write_text("".join(
                        f"{r}: {n}{n}\n" for r in FIFO_READS))
        return setup

    def test_raw_fifo_words_and_addresses(self):
        f = {}
        for acts, log in self.each("run", self.RETURN, limit=450, env=self.SHORT, setup=self.raw(), files=f):
            want = "i_fifo_raw " + " ".join("%04x" % w for w in RAW_WORDS)
            lines = [x for x in f["snapshots.log"].splitlines() if x.startswith("i_fifo_raw")]
            snaps = f["snapshots.log"].count("== ")
            self.assertGreaterEqual(snaps, 3)
            self.assertEqual(lines, [want] * snaps)
            self.assertIn("gauge source: raw FIFO (type [4804: 0d] subtype [4805: 03])", log)
            self.assertNotIn("4809", f["reads"])
            self.assertEqual(f["reads"], ID_READS + FIFO_READS * 2 * snaps)
            self.assertEqual(f["stderr"], "")

    def test_real_dd_finds_the_registers_in_a_whole_file(self):
        def setup(b):
            (b / "follow").unlink()
            body = regfile()
            (b / "regs").write_text("".join(f"{r:04x}: ee\n" for r in range(0x4800)) + body
                                    + "".join(f"{r:04x}: ee\n" for r in range(0x4900, 0x10000)))
        f = {}
        for acts, log in self.each("run", self.RETURN, limit=450, env=dict(self.SHORT, REAL_DD="1"),
                                   setup=setup, files=f):
            self.assertEqual(f["reads"], [], "the fake dd must not be in use")
            self.assertIn("type [4804: 0d] subtype [4805: 03]", log)
            self.assertIn("i_fifo_raw " + " ".join("%04x" % w for w in RAW_WORDS), f["snapshots.log"])

    def test_raw_reads_off_when_type_is_wrong_or_file_missing(self):
        f = {}
        for acts, log in self.each("run", self.RETURN, limit=450, env=self.SHORT, setup=self.raw(0x2B), files=f):
            self.assertIn("type check failed", log)
            self.assertEqual(f["reads"], ID_READS)
            self.assertIn("i_fifo_raw off", f["snapshots.log"])
        for acts, log in self.each("run", self.RETURN, limit=450, env=self.SHORT, files=f,
                                   setup=lambda b: (b / "follow").unlink()):
            self.assertIn("no register file", log)
            self.assertEqual(f["reads"], [])

    def test_follow_debugfs_means_no_raw_reads(self):
        f = {}
        for acts, log in self.each("run", self.RETURN, limit=450, env=self.SHORT, files=f,
                                   setup=lambda b: (b / "regs").write_text(regfile())):
            self.assertEqual(f["reads"], [])
            self.assertIn("counter_uah 0", f["snapshots.log"])

    def test_torn_reads_are_retried_then_refused(self):
        f = {}
        # one odd pass, then stable: accepted from the third pass on
        for acts, log in self.each("run", self.RETURN, limit=450, env=self.SHORT, setup=self.raw(tear=1), files=f):
            self.assertNotIn("torn", f["snapshots.log"])
            self.assertIn("i_fifo_raw 022b", f["snapshots.log"])
        for acts, log in self.each("run", self.RETURN, limit=450, env=self.SHORT, setup=self.raw(tear=4), files=f):
            lines = [x for x in f["snapshots.log"].splitlines() if x.startswith("i_fifo_raw")]
            self.assertEqual(lines[0], "i_fifo_raw torn")
            self.assertTrue(lines[1].startswith("i_fifo_raw 022b"))

    def test_unreadable_register_is_bad(self):
        def setup(b):
            self.raw()(b)
            (b / "regs").write_text(regfile().replace("48a5: ff", "48a5: XX"))
        f = {}
        for acts, log in self.each("run", self.RETURN, limit=450, env=self.SHORT, setup=setup, files=f):
            self.assertIn("i_fifo_raw bad", f["snapshots.log"])

    def test_states_have_no_addresses(self):
        f = {}
        for acts, log in self.each("run", self.RETURN, limit=450, env=self.SHORT, files=f):
            text = f["states.log"]
            self.assertEqual([x.split(" uptime")[0] for x in text.splitlines() if x.startswith("==")],
                             ["== ARMED", "== T0", "== USB back"])
            for want in ("bluetooth_powered true", "rfkill bluetooth soft 0 hard 0", "default_sink bluez RUNNING",
                         "remoteproc 4080000.remoteproc running", "suspend_success 1",
                         "wakeup hid-ADDR-battery 3 3 0 0"):
                self.assertIn(want, text)
            self.assertNotIn("idle_one", text)
            self.assertNotRegex(text, r"(?i)aa[:_-]bb")

    def test_unknown_steps_refuse_before_arming(self):
        for bad in ("cmd:reboot", "cmd:", "cmd:bt-off;x", "slep:20", "awake:2m", "sleep:"):
            f = {}
            for acts, log in self.each("run", self.RETURN, limit=450, env={"SCHED": "awake:20," + bad}, files=f):
                self.assertEqual(f["rc"], 2)
                self.assertEqual(acts, [])
                self.assertIn(f"REFUSED: unknown step [{bad}]", log)
                self.assertNotIn("ARMED", log)

    ALL = "awake:20,cmd:bt-off,cmd:audio-suspend,cmd:cam-out,cmd:sensors-out,cmd:wcnss-stop,cmd:modem-stop"

    def test_cmd_steps_and_restore_on_return(self):
        f = {}
        env = {"SCHED": self.ALL + ",sleep:120,cmd:modem-start,awake:600"}
        for acts, log in self.each("run", self.RETURN, limit=450, env=env, files=f):
            done = [a for a in acts if a.startswith(("bt", "session", "modprobe", "panel on"))]
            self.assertEqual(done, [
                "bt false", "session pactl suspend-sink @DEFAULT_SINK@ 1",
                "modprobe -r qcom_camss", "modprobe -r s5k5e9", "modprobe -r mmc5633",
                "panel on",
                "modprobe mmc5633", "modprobe s5k5e9", "modprobe qcom_camss",
                "session pactl suspend-sink @DEFAULT_SINK@ 0", "bt true"])
            self.assertEqual(f["rproc"], ["start", "start"])
            self.assertEqual(log.count(" cmd modem-start rc=0"), 1, "already undone by its own step")
            self.assertEqual(f["pending"], "")
            self.assertNotIn("INCOMPLETE", log)

    def test_what_was_already_off_stays_off(self):
        def setup(b):
            (b / "bt").write_text("false\n")
            (b / "class/remoteproc/remoteproc0/state").write_text("offline\n")
        f = {}
        env = {"SCHED": "cmd:bt-off,cmd:modem-stop,awake:600"}
        for acts, log in self.each("run", self.RETURN, limit=450, env=env, setup=setup, files=f):
            self.assertNotIn("bt true", acts)
            self.assertEqual(f["rproc"], ["offline", "running"])

    def test_stop_hook_restores_on_usb_only(self):
        def setup(b):
            (b / "run").mkdir()
            (b / "run/pending").write_text("bt-on\naudio-resume\n")
        f = {}
        for acts, log in self.each("stop-hook", [(0, 5_000_000)], setup=setup, files=f):
            self.assertEqual(acts, ["session pactl suspend-sink @DEFAULT_SINK@ 0", "bt true"])
            self.assertEqual(f["pending"], "")
        for acts, log in self.each("stop-hook", [(0, 0)], setup=setup, files=f):
            self.assertEqual(acts, ["poweroff"])

    def test_rest_voltage_once_a_minute(self):
        f = {}
        plan = [(0, 5_000_000), (600, 0), (900, 5_000_000)]
        for acts, log in self.each("run", plan, limit=1800,
                                   env={"SCHED": "awake:600", "REST_MIN": "10"}, files=f):
            rows = [x.split() for x in f["rest.txt"].splitlines()]
            armed = [int(r[0]) for r in rows if r[1] == "armed"]
            hold = [int(r[0]) for r in rows if r[1] == "hold"]
            self.assertIn(len(armed), (10, 11))
            self.assertTrue(all(60 <= b - a <= 62 for a, b in zip(armed, armed[1:])))
            self.assertTrue(600 <= hold[-1] - hold[0] + 66 <= 700, hold)
            self.assertTrue(all(60 <= b - a <= 67 for a, b in zip(hold, hold[1:])))
            self.assertTrue(all(len(r) == 6 for r in rows))
            self.assertEqual(log.count("REST_DONE"), 1)


if __name__ == "__main__":
    unittest.main()
