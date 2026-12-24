#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Network Scout on the PC: its parsers on output taken from Alpine 3.25 (BusyBox 1.38, iproute2 7.3), its limits,
and its window on a hidden display (weston, headless). Nothing leaves this computer, no sound, no window on this desktop.

Usage: test_network_scout.py [FOLDER for screenshots]. The window part is skipped when weston, dbus-run-session or
the GTK 4 typelibs (also looked for in build/river-apps/gi) are missing.
"""
import errno
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1] / "apps/thirdparty/network-scout/network-scout"
GI = HERE.parents[1] / "build/river-apps/gi/root/usr/lib/x86_64-linux-gnu/girepository-1.0"
SHOTS = sys.argv.pop(1) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else None
SOURCE = APP.read_text()

# everything before the window needs no GTK
ns = types.ModuleType("network_scout")
exec(compile(SOURCE.split("import gi  # noqa")[0], str(APP), "exec"), ns.__dict__)

ROUTES_BUSYBOX = """default via 172.16.42.2 dev usb0  metric 100 
default via 172.16.42.1 dev wlan0  src 172.16.42.20  metric 600 
"""
ROUTES_IPROUTE2 = """default via 172.16.42.2 dev usb0 metric 100 
default via 172.16.42.1 dev wlan0 proto dhcp src 172.16.42.20 metric 600 
"""
ADDR_BUSYBOX = """2: wlan0: <BROADCAST,NOARP,UP,LOWER_UP> mtu 1500 qdisc noqueue state UNKNOWN qlen 1000
    inet 172.16.42.20/22 brd 172.16.43.255 scope global wlan0
       valid_lft forever preferred_lft forever
"""
NEIGH_BUSYBOX = """172.16.42.7 lladdr b8:27:eb:33:44:55 used 0/0/0 probes 0 STALE
172.16.42.1 lladdr 02:11:22:33:44:55 ref 1 used 0/0/0 probes 0 REACHABLE
172.16.42.9  used 0/0/0 probes 0 FAILED
"""
NEIGH_IPROUTE2 = """172.16.42.7 lladdr b8:27:eb:33:44:55 STALE 
172.16.42.1 lladdr 02:11:22:33:44:55 REACHABLE 
172.16.42.9 FAILED 
"""
DNS_HEAD = "Server:\t\t127.0.0.53\nAddress:\t127.0.0.53:53\n\n"
DNS_OK = DNS_HEAD + "Non-authoritative answer:\n"
DNS = {   # BusyBox nslookup: (output, what the app shows)
    "a": (DNS_OK + "Name:\texample.com\nAddress: 192.0.2.243\nName:\texample.com\nAddress: 198.51.100.154\n\n",
          "192.0.2.243\n198.51.100.154"),
    "aaaa": (DNS_OK + "Name:\texample.com\nAddress: 2606:4700:10::ac42:93f3\n\n", "2606:4700:10::ac42:93f3"),
    "mx": (DNS_OK + "example.com\tmail exchanger = 0 \n\n", "example.com\tmail exchanger = 0"),
    "txt": (DNS_OK + 'example.com\ttext = "v=spf1 -all"\n\n', 'example.com\ttext = "v=spf1 -all"'),
    "soa": (DNS_OK + "example.com\n\torigin = elliott.ns.cloudflare.com\n\tserial = 2422151317\n\n",
            "example.com\norigin = elliott.ns.cloudflare.com\nserial = 2422151317"),
    "none": (DNS_OK + "\n", ""),
    "reverse": (DNS_OK + "1.1.1.1.in-addr.arpa\tname = one.one.one.one\n\n", "1.1.1.1.in-addr.arpa\tname = one.one.one.one"),
    "unknown": (DNS_HEAD + "** server can't find nope.invalid: NXDOMAIN\n\n** server can't find nope.invalid: NXDOMAIN\n\n",
                "** server can't find nope.invalid: NXDOMAIN"),
    "no server": (";; connection timed out; no servers could be reached\n\n", ";; connection timed out; no servers could be reached"),
}


class Parsers(unittest.TestCase):
    def test_routes(self):
        for text in (ROUTES_BUSYBOX, ROUTES_IPROUTE2):
            self.assertEqual(ns.parse_routes(text), [(100, "usb0", "172.16.42.2"), (600, "wlan0", "172.16.42.1")])
        self.assertEqual(ns.parse_routes("default dev ppp0 scope link \n"), [(0, "ppp0", "")])
        self.assertEqual(ns.parse_routes(""), [])

    def test_address_and_range(self):
        self.assertEqual(ns.parse_addr(ADDR_BUSYBOX), "172.16.42.20/22")
        self.assertEqual(ns.parse_addr(ADDR_BUSYBOX.replace("scope global wlan0", "scope global dynamic noprefixroute wlan0")),
                         "172.16.42.20/22")
        self.assertEqual(ns.parse_addr("2: wlan0: <NO-CARRIER>\n"), "")
        for address, want in (("172.16.42.20/22", "172.16.42.0/24"), ("10.1.2.3/8", "10.1.2.0/24"),
                              ("172.16.42.20/24", "172.16.42.0/24"), ("172.16.42.20/28", "172.16.42.16/28")):
            self.assertEqual(str(ns.scan_range(address)), want)

    def test_neighbours(self):
        for text in (NEIGH_BUSYBOX, NEIGH_IPROUTE2):
            self.assertEqual(ns.parse_neigh(text), [("172.16.42.7", "b8:27:eb:33:44:55", "STALE"),
                                                    ("172.16.42.1", "02:11:22:33:44:55", "REACHABLE")])
        self.assertEqual(ns.parse_neigh("fe80::1 lladdr 02:11:22:33:44:55 router used 0/0/0 probes 0 STALE\n"),
                         [("fe80::1", "02:11:22:33:44:55", "STALE")])

    def test_dns_lookup(self):
        for text, want in DNS.values():
            self.assertEqual(ns.parse_nslookup(text), want)
        with mock.patch.object(ns, "run", return_value=DNS["none"][0]) as run:
            self.assertEqual(ns.dns_lookup("example.com", "MX"), "No MX record for example.com.")
            run.assert_called_with(["busybox", "nslookup", "-type=mx", "example.com"], timeout=12)
            ns.dns_lookup("1.1.1.1", "MX")   # an address is always a reverse question
            run.assert_called_with(["busybox", "nslookup", "1.1.1.1"], timeout=12)
            run.reset_mock()
            for bad in ("-debug", "a b", "a;b", "a\nb"):
                self.assertIn("not a name", ns.dns_lookup(bad))
            run.assert_not_called()
        for out in ("", DNS["no server"][0]):   # BusyBox without a network: only stderr, or a time-out
            with mock.patch.object(ns, "run", return_value=out):
                self.assertIn("No DNS server could be asked", ns.dns_lookup("example.com"))
        with mock.patch.object(ns, "run", return_value="** server can't find example.com: SERVFAIL\n"):
            self.assertIn("Check the connection", ns.dns_lookup("example.com"))

    def test_whois_says_what_is_missing(self):
        iana = mock.MagicMock()
        iana.__enter__.return_value.recv.side_effect = [b"refer: whois.example\n", b""]
        with mock.patch.object(ns.socket, "create_connection", side_effect=[iana, OSError(errno.ENETUNREACH, "gone")]):
            self.assertRegex(ns.whois("example.com"), r"(?s)^refer: .*whois\.example knows more, but it could not be asked")

    def test_icmp_error(self):
        from struct import pack
        err = pack("=IBBBBII", 113, 2, 11, 0, 0, 0, 0) + pack("=HH4s8x", socket.AF_INET, 0, socket.inet_aton("172.16.42.1"))
        self.assertEqual(ns.parse_icmp_error([(0, 11, err)]), ("172.16.42.1", 11, 0))
        self.assertIsNone(ns.parse_icmp_error([]))
        self.assertIsNone(ns.parse_icmp_error([(0, 11, err[:4] + b"\1" + err[5:])]), "an error of our own, not a router's")

    def test_names(self):
        with mock.patch.object(ns.socket, "gethostbyaddr", side_effect=lambda ip: (ip, [], [ip])):
            self.assertEqual(ns.dns_name("172.16.42.5"), "", "musl gives the address back")
        self.assertEqual(ns.display_name({"ip": "172.16.42.5", "dns": "printer.lan"}), "printer")
        self.assertEqual(ns.display_name({"ip": "172.16.42.5", "dns": ""}), "172.16.42.5")
        self.assertEqual(ns.vendor_of("02:11:22:33:44:55"), "Private MAC address")

    def test_makers(self):
        with tempfile.NamedTemporaryFile("w") as f:
            f.write("B8-27-EB   (hex)\t\tRaspberry Pi Foundation\nB827EB     (base 16)\t\tRaspberry Pi Foundation\n")
            f.flush()
            with mock.patch.multiple(ns, OUI_FILE=f.name, _OUI=None):
                self.assertEqual(ns.vendor_of("b8:27:eb:33:44:55"), "Raspberry Pi Foundation")
                self.assertEqual(ns.vendor_of("00:00:01:33:44:55"), "")

    def test_only_the_devices_own_description(self):
        self.assertTrue(ns.own_url("http://172.16.42.5:49152/d.xml", "172.16.42.5"))
        for url in ("http://172.16.42.6/d.xml", "file:///etc/passwd", "http://172.16.42.5@example.com/", "http://[", "ftp://172.16.42.5/"):
            self.assertFalse(ns.own_url(url, "172.16.42.5"), url)


class Limits(unittest.TestCase):
    NET = {"iface": "wlan0", "ip": "172.16.42.20", "gateway": "172.16.42.1", "mac": "02:00:00:00:00:20", "ssid": "Home",
           "subnet": "172.16.40.0/22", "scan_subnet": "172.16.42.0/24"}

    def test_wifi_first_and_never_mobile_data(self):
        kinds = {"wlan0": "wlan", "usb0": "lan", "wwan0": "", "tun0": ""}
        run = lambda cmd, timeout=5: {"route": ROUTES_BUSYBOX, "addr": ADDR_BUSYBOX}.get(cmd[2], "GENERAL.CONNECTION:Home\\: 5G\n")
        with mock.patch.multiple(ns, run=run, link_kind=kinds.get):
            net = ns.local_network()
            self.assertEqual((net["iface"], net["scan_subnet"], net["ssid"]), ("wlan0", "172.16.42.0/24", "Home: 5G"))
        only_mobile = lambda cmd, timeout=5: "default via 10.0.0.1 dev wwan0 metric 700\ndefault dev tun0\n"
        with mock.patch.multiple(ns, run=only_mobile, link_kind=kinds.get):
            self.assertIsNone(ns.local_network())
        self.assertEqual(ns.link_kind("lo"), "")

    def scan(self, answers, tables):
        asked, tables = [], iter(tables)
        with mock.patch.multiple(
                ns, local_network=lambda: dict(self.NET), bonjour=lambda: ({}, []), ssdp=lambda ip: {}, mdns_name=lambda ip: "",
                ping_sweep=lambda ips, stop=None: asked.extend(ips) or dict(answers), neighbours=lambda iface: (next(tables), {}),
                dns_name=lambda ip: "router.lan" if ip.endswith(".1") else "", netbios=lambda ip: ("", "")):
            stop = threading.Event()
            with mock.patch.object(stop, "wait"):
                return asked, ns.scan(stop=stop)[1]

    def test_scan(self):
        mac = "02:00:00:00:00:%02d"
        first = {"172.16.42.1": (mac % 1, "REACHABLE"), "172.16.42.7": (mac % 7, "DELAY"), "172.16.42.8": (mac % 8, "DELAY"),
                 "172.16.42.9": (mac % 9, "STALE"), "172.16.43.4": (mac % 4, "REACHABLE")}
        second = first | {"172.16.42.7": (mac % 7, "REACHABLE")}
        del second["172.16.42.8"]
        asked, found = self.scan({"172.16.42.1": 3.0, "172.16.42.30": 9.0, "172.16.42.31": 9.0}, [first, second])
        self.assertEqual((len(asked), asked[0], asked[-1]), (254, "172.16.42.1", "172.16.42.254"))
        self.assertEqual(sorted(found), ["172.16.42.1", "172.16.42.20", "172.16.42.30", "172.16.42.31", "172.16.42.7"])
        self.assertEqual((found["172.16.42.7"]["state"], found["172.16.42.1"]["type_guess"]), ("arp", "router"))
        self.assertTrue(found["172.16.42.20"]["self"])

    def test_few_at_a_time(self):
        opened, most, real = [0], [0], socket.socket

        class Counted(real):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                opened[0] += 1
                most[0] = max(most[0], opened[0])

            def close(self):
                opened[0] -= self.fileno() != -1
                super().close()
        with real() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            port = server.getsockname()[1]
            free = [p for p in range(20000, 20100) if p != port]
            with mock.patch.object(ns.socket, "socket", Counted):
                self.assertEqual([p for p, _ in ns.port_scan("127.0.0.1", [port, *free]) if p == port], [port])
                self.assertEqual(opened[0], 0)
                self.assertLessEqual(most[0], ns.JOBS)
                most[0] = 0
                ns.tcp_probe(["127.0.0.1"] * 60)
                self.assertLessEqual(most[0], ns.JOBS)
        stop = threading.Event()
        stop.set()
        self.assertEqual(ns.port_scan("127.0.0.1", stop=stop), [])

    def connecting(self, *errors):
        """Sockets whose connect_ex gives these errors, the last one for all that follow."""
        errors, made = list(errors), []

        class Fake(socket.socket):
            def connect_ex(self, _):
                made.append(self)
                err = errors.pop(0) if len(errors) > 1 else errors[0]
                return super().connect_ex(self.address) if err is None else err
        Fake.address = None
        return mock.patch.object(ns.socket, "socket", Fake), Fake, made

    def test_connection_that_cannot_start(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            for err in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN):
                patch, fake, made = self.connecting(None, err)   # the network goes away after the first
                fake.address = server.getsockname()
                with patch:
                    self.assertRaises(ns.NoNetwork, ns.port_scan, "127.0.0.1", [1, 2, 3])
                    self.assertEqual((len(made), [s.fileno() for s in made]), (2, [-1, -1]))
                patch, _, made = self.connecting(err)
                with patch:
                    self.assertRaises(ns.NoNetwork, ns.tcp_probe, ["127.0.0.1"])
                    self.assertEqual([s.fileno() for s in made], [-1, -1])
            for err, alive in ((errno.ECONNREFUSED, ["127.0.0.1"]), (errno.EACCES, [])):
                patch, _, made = self.connecting(err)
                with patch:
                    self.assertEqual(ns.port_scan("127.0.0.1", [1, 2, 3]), [])
                    self.assertEqual(list(ns.tcp_probe(["127.0.0.1"])), alive)
                    self.assertEqual({s.fileno() for s in made}, {-1})
            patch, fake, _ = self.connecting(errno.EACCES, None)
            fake.address = server.getsockname()
            with patch:
                self.assertEqual([p for p, _ in ns.port_scan("127.0.0.1", [1, 2])], [2])

    def test_ping_that_cannot_be_sent(self):
        for err, said in ((errno.ENETUNREACH, True), (errno.ENETDOWN, True), (errno.ENOBUFS, False)):
            with mock.patch.object(ns.socket, "socket") as sock, mock.patch.object(ns.select, "select", return_value=([], [], [])):
                sock.return_value.sendto.side_effect = OSError(err, "x")
                if said:
                    self.assertRaises(ns.NoNetwork, ns.ping_sweep, ["192.0.2.1"], 0.01)
                else:
                    self.assertEqual(ns.ping_sweep(["192.0.2.1"], 0.01), {})

    def test_really_without_a_network(self):
        """The same in an empty network namespace, where the kernel itself gives the errors."""
        code = f"""
import types
ns = types.ModuleType("network_scout")
exec(open({str(APP)!r}).read().split("import gi  # noqa")[0], ns.__dict__)
open("/proc/sys/net/ipv4/ping_group_range", "w").write("0 0")
for f in (lambda: ns.port_scan("192.0.2.1"), lambda: ns.tcp_probe(["192.0.2.1"]), lambda: ns.ping_sweep(["192.0.2.1"])):
    try:
        print("wrong:", f())
    except ns.NoNetwork:
        print("no network")
"""
        if not shutil.which("unshare") or subprocess.run(["unshare", "-rn", "true"], capture_output=True).returncode:
            self.skipTest("needs unshare and user namespaces")
        p = subprocess.run(["unshare", "-rn", sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.stdout, "no network\n" * 3, p.stderr)

    def test_trace_to_nobody(self):
        """The kernel's own 'host unreachable' must not look like a router. A real address without a device."""
        code = f"""
import os, subprocess, sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
open("/proc/sys/net/ipv4/ping_group_range", "w").write("0 0")
for a in ("link set lo up", "link add name va type veth peer name vb", "addr add 172.16.42.2/24 dev va", "link set va up", "link set vb up"):
    subprocess.run(["ip", *a.split()], check=True)
sys.argv = ["network-scout"]
loader = SourceFileLoader("ns", {str(APP)!r})
ns = module_from_spec(spec_from_loader("ns", loader))
try:
    loader.exec_module(ns)
except (ImportError, ValueError):
    pass        # no GTK here: the functions above it are there
hops = [ns.trace_hop("172.16.42.9", ttl, timeout=4) for ttl in (1, 2)]
print([h and (h[0], h[2]) for h in hops])
"""
        if not shutil.which("unshare") or subprocess.run(["unshare", "-rn", "true"], capture_output=True).returncode:
            self.skipTest("needs unshare and user namespaces")
        p = subprocess.run(["unshare", "-rn", sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.stdout, "[('172.16.42.2', -1), ('172.16.42.2', -1)]\n", p.stderr)

    def test_left_out(self):
        for word in ("pkexec", "ufw", "nft", "bluetoothctl", "bluez", "shutdown", "poweroff", "reboot", "suspend", "pmset",
                     "Wake", "secret-tool", "smbclient", "ssh ", "ipinfo", "Popen", "paplay", "webhook"):
            self.assertIsNone(re.search(rf"\b{re.escape(word)}", SOURCE), word)
        commands = set(re.findall(r'run\(\["([\w-]+)"', SOURCE))
        self.assertEqual(commands, {"ip", "nmcli", "avahi-browse", "avahi-resolve", "nmblookup", "busybox"})

    def test_nothing_is_saved(self):
        self.assertNotRegex(SOURCE, r'open\([^)]*"[wa]b?"')


class WindowOnHiddenDisplay(unittest.TestCase):
    def test_window(self):
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "PULSE_SERVER")}
        if GI.is_dir():
            env["GI_TYPELIB_PATH"] = str(GI)
        probe = "import cairo, gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1'); gi.require_foreign('cairo')"
        missing = [t for t in ("weston", "dbus-run-session") if not shutil.which(t)]
        if missing or subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True).returncode:
            print("network scout window: SKIPPED, needs", ", ".join(missing) or "the GTK 4 typelibs and pycairo")
            return
        with tempfile.TemporaryDirectory() as t:
            out = Path(SHOTS or t)
            out.mkdir(parents=True, exist_ok=True)
            for d in ("run", "data", "config"):
                Path(t, d).mkdir(mode=0o700)
            env |= {"XDG_RUNTIME_DIR": f"{t}/run", "XDG_DATA_HOME": f"{t}/data", "XDG_CONFIG_HOME": f"{t}/config",
                    "GSK_RENDERER": "cairo", "GDK_BACKEND": "wayland", "GSETTINGS_BACKEND": "memory", "GTK_A11Y": "none"}
            # a bus that starts no services: no portal, no keyring
            Path(t, "bus.conf").write_text(
                '<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context="default">'
                '<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>')
            weston = subprocess.Popen(["weston", "--backend=headless", "--socket=hidden", "--width=540", "--height=1200",
                                       "--idle-time=0", "--no-config"], env=env, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL)
            try:
                end = time.monotonic() + 10
                while not Path(t, "run/hidden").exists() and time.monotonic() < end:
                    time.sleep(0.05)
                for mode in ("devices", "tools", "nograph"):
                    p = subprocess.run(["dbus-run-session", f"--config-file={t}/bus.conf", "--", sys.executable, HERE / "network_scout_window.py", mode, out],
                                       env=env | {"WAYLAND_DISPLAY": "hidden"}, timeout=60,
                                       stderr=subprocess.PIPE, text=True)
                    sys.stderr.write(p.stderr)
                    self.assertEqual(p.returncode, 0, mode)
                    self.assertNotRegex(p.stderr, "(?i)foreign|cairo|Traceback", mode)
            finally:
                weston.terminate()
                weston.wait()


if __name__ == "__main__":
    unittest.main()
