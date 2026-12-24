#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Walks through Network Scout's window with a made-up network. Run by test_network_scout.py on a hidden display.
Usage: network_scout_window.py devices|tools|nograph FOLDER (screenshots go there); nograph: as if py3-cairo were missing."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
APP = Path(__file__).resolve().parents[2] / "apps/thirdparty/network-scout/network-scout"
mode, OUT = sys.argv[1], Path(sys.argv[2])
sys.argv = [str(APP)]
if mode == "nograph":
    sys.modules["cairo"] = sys.modules["gi._gi_cairo"] = None
loader = SourceFileLoader("network_scout", str(APP))
app = module_from_spec(spec_from_loader("network_scout", loader))
loader.exec_module(app)
from gi.repository import GLib, Graphene, Gtk  # noqa: E402

NET = {"iface": "wlan0", "ip": "172.16.42.20", "gateway": "172.16.42.1", "mac": "02:00:00:00:00:20", "ssid": "A home",
       "subnet": "172.16.40.0/22", "scan_subnet": "172.16.42.0/24"}
asked, fault = [], {}


def device(n, name="", vendor="", kind="unknown"):
    return {"ip": f"172.16.42.{n}", "mdns": name, "vendor": vendor, "type_guess": kind, "self": n == 20}


def scan(progress, stop):
    asked.append("scan")
    if "error" in fault:
        raise fault["error"]
    progress("Looking for devices…", 0.05)
    stop.wait(0.6)
    if "net" in fault:
        return None, {}, []
    found = [device(1, "router.local", "A maker of routers", "router"), device(20, "phone", "x", "phone"),
             device(7, "a-very-long-name-that-somebody-gave-to-a-television-in-the-living-room.local",
                    "A Company With A Long Name Electronics (Shenzhen) Co., Ltd. <&>", "tv"),
             *(device(n) for n in range(40, 60))]
    return NET, {d["ip"]: d for d in found}, []


pings = iter([12.0, 14.5, None, 80.2, 11.0] * 40)
app.scan = scan
app.local_network = lambda: dict(NET)
app.ping_sweep = lambda ips, **_: asked.append("ping") or {ip: v for ip in ips if (v := next(pings)) is not None}
app.tcp_probe = lambda ips, **_: asked.append("knock") or {}
app.trace_hop = lambda ip, ttl, stop=None: [("172.16.42.1", 2.1, 11), None, ("10.0.0.9", 9.9, 11), (ip, 15.2, 0)][ttl - 1]
app.dns_name = lambda ip: "a.long.router.name.example.net"
app.whois = lambda q: time.sleep(0.5) or "Domain Name: EXAMPLE.COM\nRegistrar: somebody\n"
app.run = lambda cmd, timeout=5: "Server:\t\t1\nAddress:\t1:53\n\nName:\tx\nAddress: 192.0.2.5\n\n"
app.port_scan = lambda ip, ports, stop, progress: asked.append(("ports", ip, len(ports))) or progress(22) or [(22, "SSH")]


def shot(win, name):
    w, h = win.get_width(), win.get_height()
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(win).snapshot(snap, w, h)
    win.get_native().get_renderer().render_texture(snap.to_node(), Graphene.Rect().init(0, 0, w, h)).save_to_png(
        str(OUT / f"scout-{mode}-{name}.png"))


def fits(win):
    page = win.nav.get_visible_page()
    width = page.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
    height = page.measure(Gtk.Orientation.VERTICAL, 360)[0]
    assert width <= 360 and height <= 560, f"needs {width} x {height} px"


def text(panel):
    return panel.buf.get_property("text")


def rows(page):
    return [r for r in iter_children(page.list)]


def iter_children(w):
    c = w.get_first_child()
    while c:
        yield c
        c = c.get_next_sibling()


def walk_devices(win):
    page = win.first
    yield 600
    assert not asked, "nothing is scanned before the button"
    fits(win)
    shot(win, "1-start")
    page.scan_button.emit("clicked")
    yield 300
    assert page.scan_button.get_label() == "Stop" and page.bar.get_visible()
    shot(win, "2-scanning")
    page.scan_button.emit("clicked")
    yield 700
    assert page.status.get_label() == "Stopped." and not rows(page), "a stopped scan shows nothing"
    page.scan_button.emit("clicked")
    yield 1000
    assert len(rows(page)) == 23 and "23 found" in page.status.get_label() and "Only this part" in page.status.get_label()
    assert [r.get_title() for r in rows(page)[:3]][0::2] == ["router", "This phone"], [r.get_title() for r in rows(page)[:3]]
    fits(win)
    shot(win, "3-list")
    rows(page)[0].emit("activated")
    yield 900
    tools = win.nav.get_visible_page()
    assert tools is not page and tools.panel.entry.get_text() == "172.16.42.1" and "ping" not in asked
    tools.panel.on_go()
    yield 400
    assert "ping" in asked
    shot(win, "4-tools")
    win.nav.pop()
    yield 900
    assert tools.panel.stop.is_set(), "leaving the page stops the tool"
    n = asked.count("ping")
    yield 1200
    assert asked.count("ping") == n
    for key, value, want in (("net", None, "Wi-Fi"), ("error", PermissionError(), "ping_group_range"), ("error", OSError("no"), "failed"),
                             ("error", app.NoNetwork(), "There is no network")):
        fault.clear()
        fault[key] = value
        page.scan_button.emit("clicked")
        yield 900
        assert want in page.status.get_label() and page.scan_button.get_label() != "Stop", page.status.get_label()
        assert ("failed" in page.status.get_label()) == (want == "failed"), page.status.get_label()
    assert asked.count("scan") == 6


def walk_tools(win):
    p = win.first.panel
    yield 600
    assert p.entry.get_text() == "example.com" and not asked, "nothing runs by itself"
    app.socket.getaddrinfo = lambda host, *_: [(0, 0, 0, "", ("172.16.42.7" if host == "tv" else "192.0.2.9", 0))]
    for i, name in enumerate(p.tools):
        p.dropdown.set_selected(i)
        yield 200
        fits(win)
        shot(win, name)
    p.dropdown.set_selected(0)
    p.every.set_value(0.5)
    p.count.set_value(5)
    p.on_go()
    yield 3000
    assert text(p).count(" ms\n") == 4 and "no answer" in text(p) and "20 % lost" in p.stats.get_label(), text(p)
    assert "knock" not in asked, "a lost ping stays lost"
    assert p.go.get_label() == "Start"
    shot(win, "ping-done")
    p.dropdown.set_selected(1)
    p.on_go()
    yield 400
    assert " 2  no answer" in text(p) and "Arrived." in text(p), text(p)
    shot(win, "trace-done")
    p.dropdown.set_selected(2)
    p.on_go()
    yield 400
    assert "not on your network" in text(p) and not [a for a in asked if a[0] == "ports"], text(p)
    p.entry.set_text("tv")
    p.on_go()
    yield 400
    assert ("ports", "172.16.42.7", len(app.PORTS)) in asked and "1 open." in text(p), text(p)
    shot(win, "ports-done")
    # an answer that comes after the tool was changed is dropped
    p.dropdown.set_selected(3)
    p.on_go()
    yield 100
    p.dropdown.set_selected(4)
    yield 800
    assert text(p) == "", text(p)
    p.on_go()
    yield 400
    assert text(p) == "192.0.2.5\n", text(p)
    # the network is gone: from the start, then in the middle of a ping, then for each other tool
    def gone(*_, **__):
        raise app.NoNetwork
    answers = app.ping_sweep
    p.count.set_value(3)
    p.dropdown.set_selected(0)
    app.ping_sweep = gone
    p.on_go()
    yield 400
    assert "There is no network" in text(p) and "ms" not in text(p) and p.go.get_label() == "Start", text(p)
    app.ping_sweep = lambda ips, **_: {ips[0]: 5.0} if not p.stats.get_label() else gone()
    p.on_go()
    yield 2000
    assert text(p).count("no network\n") == 2 and "67 % lost" in p.stats.get_label(), text(p)
    app.ping_sweep = answers
    app.port_scan = gone
    app.trace_hop = app.whois = lambda *_, **__: (_ for _ in ()).throw(OSError(app.errno.ENETUNREACH, "x"))
    for tool in (1, 2, 3):
        p.dropdown.set_selected(tool)
        p.on_go()
        yield 400
        assert "There is no network" in text(p) and " open." not in text(p) and "Errno" not in text(p), text(p)


def walk_nograph(win):
    p = win.first.panel
    yield 600
    assert not p.graph.get_visible()
    app.socket.getaddrinfo = lambda *_: [(0, 0, 0, "", ("192.0.2.9", 0))]
    p.every.set_value(0.5)
    p.count.set_value(5)
    p.on_go()
    yield 3000
    assert text(p).count(" ms\n") == 4 and "20 % lost" in p.stats.get_label(), text(p)
    fits(win)
    shot(win, "ping-done")


failure = ["did not finish"]
a = app.App(mode != "devices", "example.com" if mode != "devices" else "")


def begin(_app):
    steps = {"devices": walk_devices, "tools": walk_tools, "nograph": walk_nograph}[mode](a.win)

    def step():
        try:
            wait = next(steps)
        except StopIteration:
            failure.clear()
            a.quit()
        except BaseException as e:
            import traceback
            traceback.print_exc()
            failure[:] = [repr(e)]
            a.quit()
        else:
            GLib.timeout_add(wait, step)
        return False
    step()


a.connect_after("activate", begin)
GLib.timeout_add_seconds(40, a.quit)
a.run([])
sys.exit(1 if failure else 0)
