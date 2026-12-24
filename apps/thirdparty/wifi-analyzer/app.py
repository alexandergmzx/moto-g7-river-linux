#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Daniel Nylander
# SPDX-FileCopyrightText: 2026 Alexander Gomez
# SPDX-License-Identifier: GPL-3.0-or-later
"""WiFi Analyzer — WiFi Network Analysis Tool. Changed for River, see ORIGIN.md."""
import gettext
import ipaddress
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango, PangoCairo

sys.dont_write_bytecode = True  # leave no files behind in the app's folder
from accessibility import AccessibilityManager
from export_helper import export_csv, export_html_report, export_json

__version__ = "0.1.38"
MONITOR_SECONDS = 10
HISTORY_SECONDS = 60  # between two snapshots while monitoring
APP_ID = "local.river.WifiAnalyzer"
GETTEXT_DOMAIN = "wifi-analyzer"
_locale_dir = os.environ.get("WIFI_ANALYZER_LOCALE_DIR")
if not _locale_dir or not os.path.isdir(_locale_dir):
    _package_locale_dir = Path(__file__).resolve().parent / "locale"
    if _package_locale_dir.is_dir():
        _locale_dir = str(_package_locale_dir)
    elif os.path.isdir("/app/share/locale"):
        _locale_dir = "/app/share/locale"
    else:
        _locale_dir = "/usr/share/locale"
gettext.bindtextdomain(GETTEXT_DOMAIN, _locale_dir)
gettext.textdomain(GETTEXT_DOMAIN)
_ = gettext.gettext

# 2.4 GHz channel center frequencies
CHANNEL_FREQ_24 = {1: 2412, 2: 2417, 3: 2422, 4: 2427, 5: 2432, 6: 2437,
                   7: 2442, 8: 2447, 9: 2452, 10: 2457, 11: 2462, 12: 2467, 13: 2472}
# 5 GHz common channels
CHANNEL_FREQ_5 = {36: 5180, 40: 5200, 44: 5220, 48: 5240, 52: 5260, 56: 5280,
                  60: 5300, 64: 5320, 100: 5500, 104: 5520, 108: 5540, 112: 5560,
                  116: 5580, 120: 5600, 124: 5620, 128: 5640, 132: 5660, 136: 5680,
                  140: 5700, 144: 5720, 149: 5745, 153: 5765, 157: 5785, 161: 5805, 165: 5825}

def freq_to_channel(freq):
    if freq == 2484:
        return 14
    for ch, f in {**CHANNEL_FREQ_24, **CHANNEL_FREQ_5}.items():
        if f == freq:
            return ch
    if 2412 <= freq <= 2484:
        return (freq - 2407) // 5
    if 5955 <= freq <= 7115:
        return (freq - 5950) // 5
    if 5925 <= freq <= 7125:
        return 0
    if freq >= 5000:
        return (freq - 5000) // 5
    return 0


def band_for_frequency(freq):
    """Return the Wi-Fi band containing *freq*, in MHz."""
    if 2400 <= freq < 2500:
        return "2.4 GHz"
    if 5955 <= freq <= 7115:
        return "6 GHz"
    if 5000 <= freq < 5925:
        return "5 GHz"
    return ""


def channel_width_mhz(freq):
    """Return a conservative fallback when NetworkManager reports no width.

    The AccessPoint D-Bus interface exposes the bandwidth announced by the AP.
    This helper is only used when that value is unavailable, so use the
    20 MHz primary-channel width rather than guessing a wider channel. Keep
    the source alongside the value so the UI does not present an estimate as
    a measurement.
    """
    return 20 if band_for_frequency(freq) else 0


def parse_iw_channel_width(output):
    """Read the connected radio's actual width from ``iw dev`` output."""
    match = re.search(r"width:\s*(\d+)\s*MHz", output, re.IGNORECASE)
    return int(match.group(1)) if match else None


def connected_radio_width(interface=None):
    command = ["iw", "dev"]
    if interface:
        command.extend([interface, "info"])
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=2, check=False)
    except (FileNotFoundError, subprocess.SubprocessError):
        return None
    return parse_iw_channel_width(result.stdout) if result.returncode == 0 else None


def parse_iw_wifi_standard(output, frequency=0):
    """Identify an active link's PHY generation from kernel ``iw`` output.

    This is intentionally limited to an active link. Beacon data supplied by
    NetworkManager does not uniquely identify a remote AP's PHY generation.
    """
    bitrate_lines = "\n".join(
        line for line in output.splitlines()
        if re.match(r"^\s*(?:RX|TX)\s+BITRATE\s*:", line, re.IGNORECASE)
    )
    upper = bitrate_lines.upper()
    for marker, standard in (("EHT", "Wi-Fi 7 (802.11be)"),
                             ("HE", "Wi-Fi 6/6E (802.11ax)"),
                             ("VHT", "Wi-Fi 5 (802.11ac)"),
                             ("HT", "Wi-Fi 4 (802.11n)")):
        if re.search(r"\bMCS\b" if marker == "HT" else rf"\b{marker}-MCS\b", upper):  # iw writes plain MCS for HT
            return standard
    if bitrate_lines:
        return "802.11a/g/b (legacy)" if frequency else "Legacy Wi-Fi"
    return ""


def connected_radio_standard(interface=None):
    """Return a measured PHY label for the connected interface, when known."""
    if interface:
        interfaces = [interface]
    else:
        try:
            device = subprocess.run(["iw", "dev"], capture_output=True, text=True, timeout=2, check=False)
        except (FileNotFoundError, subprocess.SubprocessError):
            return ""
        if device.returncode:
            return ""
        interfaces = re.findall(r"^\s*Interface\s+(\S+)", device.stdout, re.MULTILINE)
    for name in interfaces:
        try:
            link = subprocess.run(["iw", "dev", name, "link"], capture_output=True,
                                  text=True, timeout=2, check=False)
        except (FileNotFoundError, subprocess.SubprocessError):
            continue
        if link.returncode == 0:
            standard = parse_iw_wifi_standard(link.stdout)
            if standard:
                return standard
    return ""


def dbm_from_percent(percent):
    """Undo NetworkManager's scale: 0 % is -100 dBm or less, 100 % is -40 dBm or more."""
    return round(max(0, min(100, percent)) * 0.6 - 100)


def parse_iw_scan_signals(output):
    """Read ``{(BSSID, MHz): dBm}`` from ``iw dev ... scan dump`` output."""
    signals = {}
    bssid = freq = None
    for line in output.splitlines():
        match = re.match(r"BSS ([0-9a-fA-F:]{17})", line)
        if match:
            bssid, freq = match.group(1).upper(), None
            continue
        match = re.match(r"\s+freq: (\d+)", line)
        if match:
            freq = int(match.group(1))
            continue
        match = re.match(r"\s+signal: (-\d+(?:\.\d+)?) dBm", line)
        if match and bssid and freq:
            signals[bssid, freq] = round(float(match.group(1)))
    return signals


def command_output(command):
    """Return a program's output, or an empty string when it is missing or fails."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, errors="replace",
                                timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout if result.returncode == 0 else ""


def parse_regulatory_ranges(output):
    """Parse usable frequency ranges from ``iw reg get`` output."""
    ranges = []
    for line in output.splitlines():
        match = re.search(r"\((\d+)\s*-\s*(\d+)\s*@\s*\d+\).*?(?:,\s*(.*))?$", line)
        if match:
            start, end, flags = match.groups()
            ranges.append((int(start), int(end), flags or ""))
    return ranges


def local_regulatory_ranges():
    """Read the kernel regulatory database when the host provides ``iw``."""
    try:
        result = subprocess.run(
            ["iw", "reg", "get"], capture_output=True, text=True,
            timeout=2, check=False,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return []
    return parse_regulatory_ranges(result.stdout) if result.returncode == 0 else []


def _read_last_scan(wireless_proxy):
    reply = wireless_proxy.call_sync(
        "org.freedesktop.DBus.Properties.Get",
        GLib.Variant("(ss)", (NM_WIRELESS_IFACE, "LastScan")),
        Gio.DBusCallFlags.NONE, 2000, None,
    ).unpack()[0]
    return int(reply.unpack() if isinstance(reply, GLib.Variant) else reply)


def wait_for_scan_completion(wireless_proxy, previous_scan, timeout=15, poll_interval=0.25):
    """Wait for NetworkManager's LastScan timestamp to advance after RequestScan."""
    deadline = time.monotonic() + timeout
    while True:
        if _read_last_scan(wireless_proxy) > previous_scan:
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        time.sleep(min(poll_interval, remaining))


def channel_status(freq, channel, regulatory_ranges=()):
    """Return a concise regulatory hint for a channel.

    DFS channels are usable, but their availability can change while a radio
    performs radar detection.  Exact availability remains country dependent,
    so this intentionally does not claim that a channel is forbidden.
    """
    matching_ranges = [flags for start, end, flags in regulatory_ranges if start <= freq <= end]
    if regulatory_ranges and not matching_ranges:
        return _("Unavailable in the detected regulatory domain")
    if any("DFS" in flags for flags in matching_ranges):
        return _("DFS — radar detection may interrupt this channel")
    if band_for_frequency(freq) == "5 GHz" and (52 <= channel <= 64 or 100 <= channel <= 144):
        return _("DFS — availability depends on local regulations")
    return ""


def network_matches_query(network, query):
    """Match a user search against the fields shown in the network list."""
    query = query.casefold().strip()
    if not query:
        return True
    haystack = " ".join(str(network.get(field, "")) for field in (
        "ssid", "bssid", "band", "channel", "security", "width_mhz", "channel_status"
    )).casefold()
    return query in haystack


def recommend_channels(networks, band, regulatory_ranges=()):
    """Rank channels by observed overlap, excluding out-of-range channels.

    Do not manufacture a recommendation when this scan failed or contains no
    access points in the selected band: there is no evidence to rank against.
    """
    if not networks or any(net.get("error_code") for net in networks):
        return []
    observed = [
        net for net in networks
        if net.get("band") == band and net.get("channel", 0) > 0
    ]
    if not observed:
        return []

    candidates_by_band = {
        # When the regulatory domain is known, consider every permitted
        # 2.4 GHz primary channel. Without it, stay with the common 1/6/11 set.
        "2.4 GHz": list(CHANNEL_FREQ_24) if regulatory_ranges else [1, 6, 11],
        "5 GHz": sorted(CHANNEL_FREQ_5),
        # 20 MHz 6 GHz primary channels.  Regulatory status remains a host
        # responsibility and is shown separately in the UI.
        "6 GHz": list(range(1, 234, 4)),
    }
    candidates = candidates_by_band.get(band, [])
    scored = []
    for candidate in candidates:
        if regulatory_ranges:
            if band == "2.4 GHz":
                frequency = CHANNEL_FREQ_24.get(candidate)
            elif band == "5 GHz":
                frequency = CHANNEL_FREQ_5.get(candidate)
            else:
                frequency = 5950 + candidate * 5
            if frequency is None or not any(
                start <= frequency - 10 and frequency + 10 <= end  # all 20 MHz must be allowed
                and not any(
                    restricted in flags.upper()
                    for restricted in ("NO-IR", "PASSIVE-SCAN", "NO-BEACON")
                )
                for start, end, flags in regulatory_ranges
            ):
                continue
        score = 0.0
        for net in observed:
            distance = abs(candidate - net["channel"])
            # Compare observed APs against a 20 MHz candidate channel. Center
            # channel overlap ends when the channels' half-widths no longer meet.
            span = max((net.get("width_mhz", 20) + 20) / 10, 1)
            if distance < span:
                score += net.get("signal_pct", 0) * (1 - distance / span)
        scored.append((candidate, round(score, 1)))
    return sorted(scored, key=lambda item: (item[1], item[0]))


def channel_recommendation_text(recommendations, no_result_reason="no-observations"):
    """Explain the scan-based estimate without implying measured airtime."""
    if not recommendations:
        if no_result_reason == "scan-failed":
            return (
                _("No channel recommendation available"),
                _("The scan did not complete, so nearby access points could not be compared."),
            )
        if no_result_reason == "no-eligible-channels":
            return (
                _("No channel recommendation available"),
                _("Nearby access points were found, but the detected regulatory information lists no candidate channel that can initiate transmission. Check the router’s country and channel settings."),
            )
        return (
            _("No channel recommendation available"),
            _("Scan this band to compare nearby access points."),
        )
    channel, score = recommendations[0]
    return (
        _("Lowest estimated overlap in this scan: channel {channel} (score {score})").format(
            channel=channel, score=score,
        ),
        _("Lower scores mean less estimated overlap. The candidate is estimated at 20 MHz; reported access point widths are used when available. Only access points found in this scan count; client traffic and hidden networks are not measured."),
    )


def connected_security_advice(networks):
    """Give cautious security guidance for the connected access point only."""
    connected = next(
        (network for network in networks if network.get("connected")), None,
    )
    if connected is None:
        return ""
    security = connected.get("security")
    if not isinstance(security, str):
        security = ""

    if security in {"WEP", "WPA1", "WPA1/WPA2", "WPA Enterprise"}:
        return _(
            "Security advice: The connected access point advertises an older "
            "Wi-Fi security mode. If you manage it, use WPA2 with AES or WPA3 "
            "and disable WEP/WPA1. The scan cannot tell which cipher your "
            "connection uses."
        )
    if security == "Enhanced Open (OWE)":
        return _(
            "Security advice: Enhanced Open encrypts Wi-Fi traffic but does "
            "not authenticate the access point. Check the network name with "
            "the venue or network owner before using it."
        )
    if not security:
        return _(
            "Security advice: The connected access point reports no Wi-Fi "
            "security. Avoid sensitive activity on this network until you "
            "have checked what protection it provides. HTTPS protects only "
            "connections to sites that use it."
        )
    return ""


def interference_contributors(network, networks):
    """Explain which observed APs overlap the selected AP most."""
    contributors = []
    for other in networks:
        if other is network or other.get("band") != network.get("band"):
            continue
        distance = abs(other.get("channel", 0) - network.get("channel", 0))
        span = max((network.get("width_mhz", 20) + other.get("width_mhz", 20)) / 10, 1)
        if distance < span:
            impact = round(other.get("signal_pct", 0) * (1 - distance / span), 1)
            contributors.append((other.get("ssid", "<Hidden>"), other.get("bssid", ""), impact))
    return sorted(contributors, key=lambda item: item[2], reverse=True)


def parse_connection_diagnostics(route_output, dns_output, address_output="", link_output=""):
    """Extract gateway and DNS servers without retaining unrelated system data."""
    def ip_values(output, *, allow_prefix=False):
        values = []
        for candidate in re.findall(
            r"(?<![A-Za-z0-9_])[0-9A-Fa-f:.%]+(?:/\d{1,3})?(?![A-Za-z0-9_])", output,
        ):
            if "." not in candidate and ":" not in candidate:
                continue
            try:
                parsed = (
                    ipaddress.ip_interface(candidate)
                    if allow_prefix or "/" in candidate
                    else ipaddress.ip_address(candidate)
                )
            except ValueError:
                continue
            value = str(parsed)
            if value not in values:
                values.append(value)
        return values

    gateway = ""
    for line in route_output.splitlines():
        fields = line.split()
        if not fields or fields[0] != "default" or "via" not in fields:
            continue
        via_index = fields.index("via")
        if via_index + 1 >= len(fields):
            continue
        candidate = fields[via_index + 1]
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            continue
        gateway = candidate
        break
    servers = ip_values(dns_output)
    addresses = ip_values(address_output, allow_prefix=True)
    rates = re.findall(r"(?:tx|rx) bitrate:\s*([^\n]+)", link_output, re.IGNORECASE)
    return {"gateway": gateway, "dns_servers": list(dict.fromkeys(servers)),
            "ip_addresses": list(dict.fromkeys(addresses)), "link_rates": rates}


def connection_diagnostics():
    # Match link-rate diagnostics to the active NetworkManager radio when
    # several adapters are present. An inactive first radio may have no link.
    try:
        nm_proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None,
            NM_BUS_NAME, NM_OBJ_PATH, NM_IFACE, None,
        )
        wifi_device = _find_wifi_device(nm_proxy)
        interface = wifi_device[1] if wifi_device else None
    except Exception:  # Keep gateway, DNS and IP details useful without D-Bus.
        interface = None

    if not interface:
        return parse_connection_diagnostics("", "")
    # nmcli knows all of this; busybox ip and a system without resolvectl do not
    show = command_output(["nmcli", "-t", "-e", "no", "-f", "IP4,IP6", "device", "show", interface])
    fields = [line.partition(":")[::2] for line in show.splitlines()]
    def values(kind):
        return [value for name, value in fields if re.match(rf"IP[46]\.{kind}", name)]
    return parse_connection_diagnostics(
        "\n".join(f"default via {value}" for value in values("GATEWAY")),
        "\n".join(values("DNS")), "\n".join(values("ADDRESS")),
        command_output(["iw", "dev", interface, "link"]),
    )


def wifi_problem(networks, previous=()):
    """Return one actionable problem code and remedy, or ``None``."""
    if any(net.get("error_code") == "scan-failed" for net in networks):
        return (
            "scan-failed",
            _("Wi-Fi scan failed"),
            _(
                "Check that NetworkManager is running and your Wi-Fi adapter is enabled."
            ),
        )
    if any(net.get("error_code") == "no-device" for net in networks):
        return ("no-device", _("No Wi-Fi device found"),
                _("Enable Wi-Fi in system settings, disable airplane mode, and check the adapter driver."))
    if not networks:
        return (
            "no-access-points",
            _("No access points found"),
            _(
                "No nearby access points were found in this scan. Check that Wi-Fi is enabled, "
                "airplane mode is off, and move closer to the router before scanning again. "
                "Hidden networks may not appear."
            ),
        )
    connected = next((net for net in networks if net.get("connected")), None)
    if connected and connected.get("signal_pct", 0) < 25:
        return ("weak-signal", _("Wi-Fi signal is weak"),
                _("Move closer to the access point, reduce obstructions, or select a less congested channel."))
    old_connected = next((net for net in previous if net.get("connected")), None)
    if old_connected and not connected:
        return ("connection-lost", _("Wi-Fi connection was lost"),
                _("Check the access point, reconnect from system settings, and inspect the gateway and DNS diagnostics."))
    if old_connected and connected and old_connected.get("bssid") != connected.get("bssid"):
        return ("roamed", _("Wi-Fi access point changed"),
                _("Roaming can be normal. If it causes interruptions, compare signal history and access-point overlap."))
    return None


def _history_path():
    base = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
    directory = os.path.join(base, "wifi-analyzer")
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, "history.json")


MAX_HISTORY_PROFILE_LENGTH = 64


def _load_history_records(path):
    """Load structurally valid local history records, ignoring malformed data."""
    try:
        with open(path, encoding="utf-8") as handle:
            history = json.load(handle)
    except (OSError, ValueError):
        return []
    if not isinstance(history, list):
        return []
    return [
        scan for scan in history
        if isinstance(scan, dict)
        and isinstance(scan.get("scanned_at"), str)
        and isinstance(scan.get("profile", "Default"), str)
        and isinstance(scan.get("networks"), list)
    ]


def save_history_snapshot(networks, now=None, profile="Default"):
    """Keep local, bounded scan summaries. No scan data leaves the device."""
    now = now or datetime.now().astimezone().isoformat(timespec="seconds")
    profile = profile.strip()[:MAX_HISTORY_PROFILE_LENGTH] if isinstance(profile, str) else "Default"
    profile = profile or "Default"
    descriptor = None
    temporary_path = None
    try:
        path = _history_path()
        history = _load_history_records(path)
        history.append({"scanned_at": now, "profile": profile, "networks": [
            {key: net.get(key) for key in ("ssid", "bssid", "band", "channel", "signal_pct", "dbm", "security")}
            for net in networks if net.get("bssid")
        ]})
        # Network names and BSSIDs are sensitive local data.  A private,
        # atomic replacement avoids both accidental sharing and torn JSON files.
        descriptor, temporary_path = tempfile.mkstemp(
            prefix="history-", dir=os.path.dirname(path),
        )
        handle = os.fdopen(descriptor, "w", encoding="utf-8")
        descriptor = None
        with handle:
            json.dump(history[-100:], handle, ensure_ascii=False)
        os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, path)
        temporary_path = None
        return True
    except OSError:
        return False
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if temporary_path is not None:
            try:
                os.unlink(temporary_path)
            except OSError:
                pass


def clear_history():
    try:
        os.unlink(_history_path())
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


def load_signal_history(bssid, profile=None):
    """Return local time-series points for one AP, optionally per location profile."""
    points = []
    for scan in _load_history_records(_history_path()):
        if profile is not None and profile != scan.get("profile", "Default"):
            continue
        for net in scan["networks"]:
            if not isinstance(net, dict) or net.get("bssid") != bssid:
                continue
            signal = net.get("signal_pct")
            channel = net.get("channel")
            if (
                isinstance(signal, bool)
                or not isinstance(signal, (int, float))
                or not math.isfinite(signal)
                or not 0 <= signal <= 100
                or isinstance(channel, bool)
                or not isinstance(channel, int)
                or channel < 0
            ):
                continue
            points.append({
                "scanned_at": scan["scanned_at"],
                "signal_pct": signal,
                "channel": channel,
            })
    return points


def signal_history_summary(points):
    """Summarize valid signal values for sighted and screen-reader users."""
    signals = [
        float(signal)
        for point in points
        if isinstance(point, dict)
        for signal in [point.get("signal_pct")]
        if not isinstance(signal, bool)
        and isinstance(signal, (int, float))
        and math.isfinite(signal)
        and 0 <= signal <= 100
    ]
    if not signals:
        return _("No local signal history yet")
    return _(
        "Signal history: {count} measurements, range {minimum}% to {maximum}%, "
        "latest {latest}%."
    ).format(
        count=len(signals),
        minimum=f"{min(signals):.0f}",
        maximum=f"{max(signals):.0f}",
        latest=f"{signals[-1]:.0f}",
    )


def set_signal_history_accessibility(widget, points):
    """Expose the signal plot's role, name and non-visual summary."""
    widget.set_accessible_role(Gtk.AccessibleRole.IMG)
    widget.update_property(
        [Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION],
        [_("Signal history"), signal_history_summary(points)],
    )


def format_signal_history_time(value):
    """Format stored local scan times, keeping malformed legacy values safe."""
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%x %X")
    except (TypeError, ValueError, OverflowError):
        return str(value)[:32]


def format_signal_history_measurements(points):
    """Return localized measurement rows, with the latest scan first."""
    return [
        _("{time}: {signal}%").format(
            time=format_signal_history_time(point.get("scanned_at")),
            signal=f"{float(point['signal_pct']):.0f}",
        )
        for point in reversed(points)
    ]


def compare_scans(previous, current):
    """Return APs that appeared, disappeared, or changed channel/signal."""
    before = {net.get("bssid"): net for net in previous if net.get("bssid")}
    after = {net.get("bssid"): net for net in current if net.get("bssid")}
    return {
        "new": sorted(set(after) - set(before)),
        "gone": sorted(set(before) - set(after)),
        "changed": sorted(bssid for bssid in set(before) & set(after)
                          if before[bssid].get("channel") != after[bssid].get("channel")
                          or abs(before[bssid].get("signal_pct", 0) - after[bssid].get("signal_pct", 0)) >= 15),
    }


def anonymize_network(network):
    """Return only allowlisted radio measurements without connection identifiers."""
    allowed_fields = (
        "band", "freq", "channel", "width_mhz", "signal_pct", "dbm", "dbm_source",
        "security", "channel_status",
    )
    record = {field: network[field] for field in allowed_fields if field in network}
    record["ssid"] = "hidden"
    record["bssid"] = "hidden"
    return record

NM_BUS_NAME = "org.freedesktop.NetworkManager"
NM_OBJ_PATH = "/org/freedesktop/NetworkManager"
NM_IFACE = "org.freedesktop.NetworkManager"
NM_DEVICE_IFACE = "org.freedesktop.NetworkManager.Device"
NM_WIRELESS_IFACE = "org.freedesktop.NetworkManager.Device.Wireless"
NM_AP_IFACE = "org.freedesktop.NetworkManager.AccessPoint"
NM_DEVICE_TYPE_WIFI = 2
NM_AP_SEC_KEY_MGMT_802_1X = 0x0200
NM_AP_SEC_KEY_MGMT_PSK = 0x0100
NM_AP_SEC_KEY_MGMT_SAE = 0x0400
NM_AP_SEC_KEY_MGMT_OWE = 0x0800
NM_AP_SEC_KEY_MGMT_OWE_TM = 0x1000
NM_AP_SEC_KEY_MGMT_EAP_SUITE_B_192 = 0x2000

def _security_string(flags, wpa_flags, rsn_flags):
    if (rsn_flags & NM_AP_SEC_KEY_MGMT_EAP_SUITE_B_192
            and rsn_flags & NM_AP_SEC_KEY_MGMT_802_1X):
        return "WPA2/WPA3 Enterprise"
    if rsn_flags & NM_AP_SEC_KEY_MGMT_EAP_SUITE_B_192:
        return "WPA3 Enterprise"
    if rsn_flags & NM_AP_SEC_KEY_MGMT_SAE and rsn_flags & NM_AP_SEC_KEY_MGMT_PSK:
        return "WPA2/WPA3 Personal"
    if rsn_flags & NM_AP_SEC_KEY_MGMT_SAE:
        return "WPA3"
    if rsn_flags & (NM_AP_SEC_KEY_MGMT_OWE | NM_AP_SEC_KEY_MGMT_OWE_TM):
        return "Enhanced Open (OWE)"
    if rsn_flags:
        if rsn_flags & NM_AP_SEC_KEY_MGMT_802_1X:
            # RSN with 802.1X does not by itself reveal whether an AP supports
            # WPA2 Enterprise, WPA3 Enterprise, or a transition configuration.
            return "Enterprise (802.1X)"
        return "WPA1/WPA2" if wpa_flags else "WPA2"
    if wpa_flags:
        if wpa_flags & 0x200:
            return "WPA Enterprise"
        return "WPA1"
    if flags & 0x1:
        return "WEP"
    return ""

def network_name(ssid):
    """Return an SSID's bytes as text that can be shown: any byte may be in it, also zero."""
    name = ssid.decode("utf-8", errors="replace") if ssid.strip(b"\0") else ""
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", "\ufffd", name) or _("<Hidden>")


def _find_wifi_device(nm_proxy):
    devices = nm_proxy.call_sync(
        "GetDevices", None, Gio.DBusCallFlags.NONE, -1, None
    ).unpack()[0]
    candidates = []
    for path in devices:
        dev_props = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None,
            NM_BUS_NAME, path, "org.freedesktop.DBus.Properties", None
        )
        device_type = dev_props.call_sync(
            "Get", GLib.Variant("(ss)", (NM_DEVICE_IFACE, "DeviceType")),
            Gio.DBusCallFlags.NONE, -1, None
        ).unpack()[0]
        if device_type == NM_DEVICE_TYPE_WIFI:
            device_interface = dev_props.call_sync(
                "Get", GLib.Variant("(ss)", (NM_DEVICE_IFACE, "Interface")),
                Gio.DBusCallFlags.NONE, -1, None
            ).unpack()[0]
            wireless_props = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None,
                NM_BUS_NAME, path, "org.freedesktop.DBus.Properties", None
            )
            active_ap = wireless_props.call_sync(
                "Get", GLib.Variant("(ss)", (NM_WIRELESS_IFACE, "ActiveAccessPoint")),
                Gio.DBusCallFlags.NONE, -1, None
            ).unpack()[0]
            candidates.append((path, device_interface, active_ap))
    return select_wifi_device(candidates)


def select_wifi_device(candidates):
    """Prefer the NetworkManager Wi-Fi device with an active access point."""
    candidates = list(candidates)
    if not candidates:
        return None
    return next(
        (candidate for candidate in candidates if candidate[2] not in (None, "", "/")),
        candidates[0],
    )


def scan_networks_dbus(regulatory_ranges=None):
    """Scan WiFi networks via NetworkManager D-Bus"""
    networks = []
    if regulatory_ranges is None:
        regulatory_ranges = local_regulatory_ranges()
    try:
        nm_proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None,
            NM_BUS_NAME, NM_OBJ_PATH, NM_IFACE, None
        )
        wifi_device = _find_wifi_device(nm_proxy)
        if not wifi_device:
            networks.append({"ssid": _("Error: no WiFi device found"), "bssid": "", "freq": 0,
                             "channel": 0, "signal_pct": 0, "dbm": -100, "security": "", "band": "",
                             "error_code": "no-device", "error_message": _("No Wi-Fi device found")})
            return networks
        wifi_path, wifi_interface, active_ap = wifi_device

        actual_width = connected_radio_width(wifi_interface)
        active_standard = connected_radio_standard(wifi_interface)

        wireless_proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None,
            NM_BUS_NAME, wifi_path, NM_WIRELESS_IFACE, None
        )

        previous_scan = _read_last_scan(wireless_proxy)
        # NetworkManager refuses a scan while it connects or already scans. Its last list is still useful.
        try:
            wireless_proxy.call_sync(
                "RequestScan", GLib.Variant("(a{sv})", ({},)),
                Gio.DBusCallFlags.NONE, 5000, None
            )
            fresh = wait_for_scan_completion(wireless_proxy, previous_scan)
        except GLib.Error:
            fresh = False
        # Signals as the radio measured them; reading the last results needs no root and starts no scan
        measured = parse_iw_scan_signals(command_output(["iw", "dev", wifi_interface, "scan", "dump"]))

        ap_paths = wireless_proxy.call_sync(
            "GetAllAccessPoints", None, Gio.DBusCallFlags.NONE, -1, None
        ).unpack()[0]

        for ap_path in ap_paths:
            ap_props_proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None,
                NM_BUS_NAME, ap_path, "org.freedesktop.DBus.Properties", None
            )
            try:
                props = ap_props_proxy.call_sync(
                    "GetAll", GLib.Variant("(s)", (NM_AP_IFACE,)),
                    Gio.DBusCallFlags.NONE, -1, None
                ).unpack()[0]
            except GLib.Error:  # gone since the list was read
                continue

            ssid = network_name(bytes(props.get("Ssid", [])))
            bssid = props.get("HwAddress", "")
            freq = props.get("Frequency", 0)
            signal_pct = props.get("Strength", 0)
            flags = props.get("Flags", 0)
            wpa_flags = props.get("WpaFlags", 0)
            rsn_flags = props.get("RsnFlags", 0)
            last_seen = props.get("LastSeen", -1)
            security = _security_string(flags, wpa_flags, rsn_flags)
            channel = freq_to_channel(freq)
            band = band_for_frequency(freq)
            connected = ap_path == active_ap
            announced_width = props.get("Bandwidth", 0)
            width_mhz = actual_width if connected and actual_width else announced_width or channel_width_mhz(freq)
            dbm = measured.get((bssid.upper(), freq))
            dbm_source = "estimated" if dbm is None else "measured"
            if dbm is None:
                dbm = dbm_from_percent(signal_pct)

            networks.append({
                "ssid": ssid, "bssid": bssid, "freq": freq, "channel": channel,
                "signal_pct": signal_pct, "dbm": dbm, "dbm_source": dbm_source, "security": security,
                "band": band, "width_mhz": width_mhz,
                "channel_status": channel_status(freq, channel, regulatory_ranges),
                "last_seen": last_seen, "fresh": fresh,
                "connected": connected,
                "width_source": "measured" if connected and actual_width
                                else "announced" if announced_width else "estimated",
                "wifi_standard": active_standard if connected else "",
            })
    except (GLib.Error, TypeError, ValueError, TimeoutError) as error:
        networks.append({"ssid": f"Error: {error}", "bssid": "", "freq": 0, "channel": 0,
                         "signal_pct": 0, "dbm": -100, "security": "", "band": "",
                         "error_code": "scan-failed", "error_message": str(error)})
    return networks



CHART_COLORS = [
    (0.2, 0.6, 1.0), (1.0, 0.4, 0.3), (0.3, 0.9, 0.4), (1.0, 0.8, 0.2),
    (0.8, 0.3, 0.9), (0.2, 0.9, 0.9), (1.0, 0.5, 0.0), (0.6, 0.6, 1.0),
]
_color_of = {}


def network_color(net):
    """Keep one colour per access point, the same in the chart and in the list."""
    return CHART_COLORS[_color_of.setdefault(net.get("bssid"), len(_color_of)) % len(CHART_COLORS)]


def chart_segments(band, channels):
    """Return the channel ranges to draw. The wide empty parts of 5 GHz are left out."""
    if band == "2.4 GHz":
        return [(-1, 15)]
    if band == "5 GHz":
        blocks = [(32, 68), (96, 148), (145, 181)]
        used = [b for b, (low, high) in zip(blocks, ((0, 80), (81, 146), (147, 999)))
                if any(low <= channel <= high for channel in channels)]
        return used or blocks[:1]
    return [(min(channels) - 4, max(channels) + 4)] if channels else [(0, 1)]


class ChannelDrawingArea(Gtk.DrawingArea):
    """Custom drawing area for channel overlap visualization."""
    def __init__(self):
        super().__init__()
        self.networks = []
        self.band_filter = "2.4 GHz"
        self.on_channel_selected = None
        self.selectable_channels = []
        self.focused_channel = None
        self.set_draw_func(self._draw)
        self.set_content_height(280)
        self.set_focusable(True)
        self.set_accessible_role(Gtk.AccessibleRole.IMG)
        instructions = _("Focus the chart and use the Left and Right Arrow keys to choose a channel. Press Home or End to jump to the first or last channel. Press Enter or Space to filter the network list. Tap a curve to filter by its channel, tap again to show all.")
        self.update_property(
            [Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION],
            [_("Channel overlap chart"), instructions],
        )
        keys = Gtk.EventControllerKey.new()
        keys.connect("key-pressed", self._on_key_pressed)
        self.add_controller(keys)
        click = Gtk.GestureClick.new()
        click.connect("released", self._on_click)  # not at the start of a scroll
        self.add_controller(click)

    def set_networks(self, networks, band="2.4 GHz", selectable_channels=None):
        self.networks = networks
        self.band_filter = band
        if selectable_channels is None:
            selectable_channels = [
                net["channel"] for net in networks
                if net["band"] == band and net["channel"] > 0
            ]
        self.selectable_channels = sorted(set(selectable_channels))
        if self.focused_channel not in self.selectable_channels:
            self.focused_channel = None
        self.queue_draw()

    def _announce(self, message):
        Gtk.Accessible.announce(
            self, message, Gtk.AccessibleAnnouncementPriority.MEDIUM,
        )

    def _on_key_pressed(self, _controller, keyval, _keycode, _state):
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Home, Gdk.KEY_End):
            if not self.selectable_channels:
                return False
            if keyval == Gdk.KEY_Home:
                index = 0
            elif keyval == Gdk.KEY_End:
                index = len(self.selectable_channels) - 1
            else:
                direction = 1 if keyval == Gdk.KEY_Right else -1
                if self.focused_channel in self.selectable_channels:
                    index = self.selectable_channels.index(self.focused_channel)
                else:
                    index = -1 if direction > 0 else 0
                index = (index + direction) % len(self.selectable_channels)
            self.focused_channel = self.selectable_channels[index]
            self.queue_draw()
            self._announce(_("Channel {channel}. Press Enter to filter the network list.").format(
                channel=self.focused_channel,
            ))
            return True

        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            if self.focused_channel is None or self.on_channel_selected is None:
                return False
            selected = self.on_channel_selected(self.focused_channel)
            if selected is False:
                message = _("Channel filter cleared.")
            else:
                message = _("Filtering access points by channel {channel}.").format(
                    channel=self.focused_channel,
                )
            self._announce(message)
            return True

        return False

    def _visible_channels(self):
        return {n["channel"] for n in self.networks
                if n["band"] == self.band_filter and n["channel"] > 0}

    def _plot_segments(self, width):
        """Return (first channel, last channel, left x, right x) for each part of the chart."""
        segments = chart_segments(self.band_filter, self._visible_channels())
        left, right, gap = 40, width - 8, 10
        scale = (right - left - gap * (len(segments) - 1)) / sum(high - low for low, high in segments)
        placed, x = [], left
        for low, high in segments:
            placed.append((low, high, x, x + (high - low) * scale))
            x = placed[-1][3] + gap
        return placed

    def _on_click(self, _gesture, _presses, x, y):
        visible_channels = self._visible_channels()
        if not self.on_channel_selected:
            return
        def distance(channel):
            return min((abs(x0 + (channel - low) / (high - low) * (x1 - x0) - x)
                        for low, high, x0, x1 in self._plot_segments(self.get_width())
                        if low <= channel <= high), default=math.inf)
        channel = min(visible_channels, key=distance, default=None)  # None on an empty chart: show all
        self.focused_channel = channel
        self.queue_draw()
        self.on_channel_selected(channel)

    def _font_scale(self):
        """Follow the desktop text scale for Cairo-drawn chart labels."""
        settings = Gtk.Settings.get_default()
        dpi = settings.get_property("gtk-xft-dpi") if settings else -1
        return dpi / (96 * 1024) if dpi > 0 else 1.0

    def _draw(self, area, cr, width, height):
        font_scale = self._font_scale()
        # Background
        cr.set_source_rgb(0.15, 0.15, 0.18)
        cr.rectangle(0, 0, width, height)
        cr.fill()

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(12 * font_scale)
        filtered = [n for n in self.networks if n["band"] == self.band_filter and n["channel"] > 0]
        if not filtered:
            cr.set_source_rgb(0.75, 0.75, 0.75)
            text = _("No networks found")
            cr.move_to((width - cr.text_extents(text).width) / 2, height / 2)
            cr.show_text(text)
            return

        top, bottom = 24, height - 24 * font_scale
        dbm_min, dbm_max = -100, -20

        def dbm_to_y(dbm):
            return bottom - (max(dbm_min, min(dbm_max, dbm)) - dbm_min) / (dbm_max - dbm_min) * (bottom - top)

        for dbm in range(dbm_min, dbm_max + 1, 20):
            y = dbm_to_y(dbm)
            cr.set_source_rgba(0.5, 0.5, 0.5, 0.4)
            cr.set_line_width(0.5)
            cr.move_to(40, y)
            cr.line_to(width - 8, y)
            cr.stroke()
            cr.set_source_rgb(0.75, 0.75, 0.75)
            cr.move_to(4, y + 4)
            cr.show_text(str(dbm))
        cr.move_to(4, 12 * font_scale)
        cr.show_text("dBm")

        # Channel numbers: those in use first, then the others where there is room
        placed = self._plot_segments(width)
        used = self._visible_channels()
        labels = []
        for low, high, x0, x1 in placed:
            def ch_to_x(channel):
                return x0 + (channel - low) / (high - low) * (x1 - x0)
            others = range(1, 14) if self.band_filter == "2.4 GHz" else sorted(CHANNEL_FREQ_5)
            for channel in sorted(used) + [c for c in others if c not in used]:
                if not low <= channel <= high or (self.band_filter == "6 GHz" and channel not in used):
                    continue
                x = ch_to_x(channel)
                half = cr.text_extents(str(channel)).x_advance / 2
                if any(abs(x - other_x) < half + other_half + 3 for other_x, other_half in labels):
                    continue
                labels.append((x, half))
                shade = 1.0 if channel in used else 0.6
                cr.set_source_rgb(shade, shade, shade)
                cr.move_to(x - half, height - 7 * font_scale)
                cr.show_text(str(channel))

            # Draw networks as bell curves
            cr.save()
            cr.rectangle(x0, 0, x1 - x0, height)
            cr.clip()
            for net in filtered:
                center = net["channel"]
                if not low <= center <= high:
                    continue
                # Channels are 5 MHz apart. The curve reaches its baseline at
                # approximately the advertised channel width.
                bw = max(net.get("width_mhz", 20) / 10, 1)
                peak_y = dbm_to_y(net["dbm"])
                steps = 40
                points = []
                for s in range(steps + 1):
                    ch = center - bw * 2 + (bw * 4) * s / steps
                    dist = (ch - center) / bw
                    points.append((ch_to_x(ch), bottom + (peak_y - bottom) * math.exp(-dist * dist * 2)))
                cr.move_to(points[0][0], bottom)
                for point in points:
                    cr.line_to(*point)
                cr.line_to(points[-1][0], bottom)
                cr.close_path()
                cr.set_source_rgba(*network_color(net), 0.15)
                cr.fill()
                cr.move_to(*points[0])
                for point in points[1:]:
                    cr.line_to(*point)
                cr.set_source_rgba(*network_color(net), 0.9)
                cr.set_line_width(2)
                cr.stroke()
            cr.restore()

            if self.focused_channel is not None and low <= self.focused_channel <= high:
                x = ch_to_x(self.focused_channel)
                cr.set_source_rgb(1.0, 0.85, 0.1)
                cr.set_line_width(2)
                cr.set_dash([5, 3])
                cr.move_to(x, top)
                cr.line_to(x, bottom)
                cr.stroke()
                cr.set_dash([])

        # Names on top of the curves, the strongest first; a name without room is only in the list
        names = []
        line = 14 * font_scale
        # Pango finds a font for every script, cairo's own text does not
        layout = PangoCairo.create_layout(cr)
        font = Pango.FontDescription("Sans")
        font.set_absolute_size(12 * font_scale * Pango.SCALE)
        layout.set_font_description(font)
        layout.set_single_paragraph_mode(True)
        for net in sorted(filtered, key=lambda n: -n["dbm"]):
            low, high, x0, x1 = next((p for p in placed if p[0] <= net["channel"] <= p[1]), placed[0])
            label = net["ssid"][:14] + ("…" if len(net["ssid"]) > 14 else "")
            layout.set_text(label, -1)
            size = layout.get_pixel_size()[0]
            x = x0 + (net["channel"] - low) / (high - low) * (x1 - x0) - size / 2
            x = max(42, min(width - 8 - size, x))
            y = dbm_to_y(net["dbm"]) - 5
            for _try in range(3):
                if all(abs(y - other_y) >= line or x + size + 4 < other_x or other_x + other_size + 4 < x
                       for other_x, other_y, other_size in names):
                    names.append((x, y, size))
                    # Mixed with white, so it reads well on the curves
                    cr.set_source_rgb(*((c + 1) / 2 for c in network_color(net)))
                    cr.move_to(x, y)
                    PangoCairo.show_layout_line(cr, layout.get_line_readonly(0))
                    break
                y += line


class NetworkRow(Gtk.ListBoxRow):
    def __init__(self, net):
        super().__init__()
        self.net = net
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        box.set_margin_start(12); box.set_margin_end(12)
        box.set_margin_top(6); box.set_margin_bottom(6)

        if net.get("error_code"):
            problem = wifi_problem([net])
            title = problem[1] if problem else _("Wi-Fi scan failed")
            explanation = problem[2] if problem else _("Check your Wi-Fi settings and try again.")
            icon = Gtk.Image.new_from_icon_name("dialog-warning-symbolic")
            icon.set_valign(Gtk.Align.START)
            box.append(icon)

            message_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            message_box.set_hexpand(True)
            title_label = Gtk.Label(label=title, xalign=0, wrap=True)
            title_label.add_css_class("heading")
            message_box.append(title_label)
            explanation_label = Gtk.Label(label=explanation, xalign=0, wrap=True)
            explanation_label.add_css_class("dim-label")
            message_box.append(explanation_label)
            box.append(message_box)
            self.set_child(box)
            return

        # Signal strength icon
        if net["signal_pct"] > 75:
            icon = "network-wireless-signal-excellent-symbolic"
        elif net["signal_pct"] > 50:
            icon = "network-wireless-signal-good-symbolic"
        elif net["signal_pct"] > 25:
            icon = "network-wireless-signal-ok-symbolic"
        else:
            icon = "network-wireless-signal-weak-symbolic"
        img = Gtk.Image.new_from_icon_name(icon)
        box.append(img)

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        vbox.set_hexpand(True)
        ssid_label = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR)
        red, green, blue = (int(c * 255) for c in network_color(net))
        ssid_label.set_markup(f'<span foreground="#{red:02x}{green:02x}{blue:02x}">●</span> '
                              + GLib.markup_escape_text(net["ssid"]))
        ssid_label.add_css_class("heading")
        if net.get("connected"):
            ssid_label.add_css_class("accent")
        vbox.append(ssid_label)
        width = net.get("width_mhz", 0)
        about = "≈ " if net.get("width_source") == "estimated" else ""
        width_detail = " · " + _("{width} MHz wide").format(width=f"{about}{width}") if width else ""
        standard_detail = f" · {net['wifi_standard']}" if net.get("wifi_standard") else ""
        active_detail = _(" · Connected") if net.get("connected") else ""
        detail = (_("Ch {channel} · {frequency} MHz{width}{active} · {security} · {bssid}").format(
            channel=net["channel"], frequency=net.get("freq", 0), width=width_detail,
            active=active_detail + standard_detail, security=net["security"] or _("Open"),
            bssid=net.get("bssid", "")))
        sub = Gtk.Label(label=detail, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR)
        sub.add_css_class("dim-label")
        vbox.append(sub)
        if net.get("access_point_count", 1) > 1:
            count_label = Gtk.Label(
                label=_("{count} access points share this network name").format(count=net["access_point_count"]),
                xalign=0, wrap=True,
            )
            count_label.add_css_class("dim-label")
            vbox.append(count_label)
        if net.get("channel_status"):
            status = Gtk.Label(label=net["channel_status"], xalign=0)
            status.add_css_class("warning")
            status.set_wrap(True)
            vbox.append(status)
        box.append(vbox)

        # Signal bar
        signal_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        about = "" if net.get("dbm_source") == "measured" else "≈ "
        dbm_label = Gtk.Label(label=f"{about}{net['dbm']} dBm", xalign=1)
        dbm_label.add_css_class("numeric")
        signal_box.append(dbm_label)
        pct_label = Gtk.Label(label=f"{net['signal_pct']}%", xalign=1)
        pct_label.add_css_class("numeric")
        pct_label.add_css_class("dim-label")
        signal_box.append(pct_label)
        box.append(signal_box)

        self.set_child(box)


class SignalHistoryDrawingArea(Gtk.DrawingArea):
    """Render locally stored signal points for one selected access point."""
    def __init__(self, points):
        super().__init__()
        self.points = points
        self.set_content_height(220)
        set_signal_history_accessibility(self, points)
        self.set_draw_func(self._draw)

    def _draw(self, _area, cr, width, height):
        cr.set_source_rgb(0.15, 0.15, 0.18)
        cr.paint()
        if not self.points:
            cr.set_source_rgb(0.7, 0.7, 0.7)
            cr.set_font_size(14)
            cr.move_to(20, height / 2)
            cr.show_text(_("No local signal history yet"))
            return
        left, right, top, bottom = 42, 18, 18, 30
        plot_w, plot_h = width - left - right, height - top - bottom
        def point(index, signal):
            x = left + index / max(len(self.points) - 1, 1) * plot_w
            y = top + plot_h - max(0, min(100, signal or 0)) / 100 * plot_h
            return x, y
        cr.set_source_rgba(0.55, 0.55, 0.55, 0.35)
        for signal in range(0, 101, 25):
            y = top + plot_h - signal / 100 * plot_h
            cr.move_to(left, y); cr.line_to(width - right, y); cr.stroke()
            cr.set_source_rgb(0.7, 0.7, 0.7); cr.move_to(4, y + 4); cr.show_text(f"{signal}%")
            cr.set_source_rgba(0.55, 0.55, 0.55, 0.35)
        cr.set_source_rgb(0.25, 0.65, 1.0); cr.set_line_width(2)
        for index, item in enumerate(self.points):
            x, y = point(index, item.get("signal_pct"))
            if index: cr.line_to(x, y)
            else: cr.move_to(x, y)
        cr.stroke()
        cr.arc(x, y, 4, 0, 2 * math.pi)  # the latest one, also when it is the only one
        cr.fill()


class WifiAnalyzerWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=_("WiFi Analyzer"), default_width=540, default_height=1000)
        self.networks = []
        self.regulatory_ranges = []
        self.dark_mode = False
        self._monitor_source = None
        self._scanning = False
        self._history_saved_at = -math.inf
        self.selected_channel = None

        header = Adw.HeaderBar()
        # Menu
        menu = Gio.Menu()
        menu.append(_("Export CSV"), "win.export-csv")
        menu.append(_("Export JSON"), "win.export-json")
        menu.append(_("Export anonymized JSON"), "win.export-anonymous-json")
        menu.append(_("Export diagnostic report"), "win.export-report")
        menu.append(_("Connection diagnostics"), "win.connection-diagnostics")
        menu.append(_("Clear local history"), "win.clear-history")
        menu.append(_("Toggle theme"), "win.toggle-theme")
        menu.append(_("About"), "win.about")
        menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu)
        header.pack_end(menu_btn)
        # Refresh
        self.refresh_button = refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic")
        refresh_btn.add_css_class("suggested-action")
        refresh_btn.set_tooltip_text(_("Scan nearby Wi-Fi networks now"))
        refresh_btn.connect("clicked", lambda b: self._scan())
        header.pack_end(refresh_btn)
        self.monitor_button = Gtk.ToggleButton(label=_("Monitor"), tooltip_text=_("Scan every {seconds} seconds while the window is in use").format(seconds=MONITOR_SECONDS))
        self.monitor_button.connect("toggled", self._toggle_monitor)
        header.pack_start(self.monitor_button)

        about_action = Gio.SimpleAction.new("about", None)
        about_action.connect("activate", self._show_about)
        self.add_action(about_action)
        for action_name, callback in (("export-csv", self._export_csv),
                                      ("export-json", self._export_json),
                                      ("export-anonymous-json", self._export_anonymous_json),
                                      ("export-report", self._export_report),
                                      ("connection-diagnostics", self._show_connection_diagnostics),
                                      ("toggle-theme", self._toggle_theme),
                                      ("clear-history", self._clear_history)):
            action = Gio.SimpleAction.new(action_name, None)
            action.connect("activate", callback)
            self.add_action(action)

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        main_box.append(header)

        # Everything below scrolls together, so the list can use the whole screen
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(page)
        main_box.append(scroller)

        # Band selector. River's radio has no 6 GHz band.
        band_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        band_box.set_margin_start(12); band_box.set_margin_end(12); band_box.set_margin_top(8)
        band_box.add_css_class("linked")
        band_box.set_spacing(0)
        self.band_buttons = {}
        for name in ("2.4 GHz", "5 GHz"):
            toggle = Gtk.ToggleButton(label=name, hexpand=True, active=name == "2.4 GHz",
                                      group=self.band_buttons.get("2.4 GHz"))
            toggle.connect("toggled", self._on_band_changed)
            self.band_buttons[name] = toggle
            band_box.append(toggle)
        page.append(band_box)

        self.search_entry = Gtk.SearchEntry(placeholder_text=_("Filter by name, BSSID, channel or security"))
        self.search_entry.set_margin_start(12); self.search_entry.set_margin_end(12)
        self.search_entry.set_margin_top(8)
        self.search_entry.connect("search-changed", self._on_search_changed)
        page.append(self.search_entry)

        filters_expander = Gtk.Expander(label=_("Filters and profile"))
        filters_expander.set_margin_start(12); filters_expander.set_margin_end(12)
        filters_expander.set_margin_top(6)
        filter_box = Gtk.FlowBox()
        filter_box.set_selection_mode(Gtk.SelectionMode.NONE)
        filter_box.set_homogeneous(False)
        filter_box.set_row_spacing(8)
        filter_box.set_column_spacing(12)
        filter_box.set_min_children_per_line(1)
        filter_box.set_max_children_per_line(5)
        filter_box.set_margin_top(8)
        filter_box.set_margin_bottom(8)
        signal_label = Gtk.Label(label=_("Minimum signal"))
        def add_pair(label, field):
            pair = Gtk.Box(spacing=8)
            label.set_xalign(0)
            label.set_hexpand(True)
            pair.append(label)
            pair.append(field)
            filter_box.append(pair)

        self.signal_threshold = Gtk.SpinButton.new_with_range(-100, 0, 5)
        self.signal_threshold.update_property(
            [Gtk.AccessibleProperty.LABEL], [_("Minimum signal")],
        )
        self.signal_threshold.set_value(-100)
        self.signal_threshold.set_tooltip_text(_("Only show access points at or above this dBm value"))
        self.signal_threshold.connect("value-changed", self._on_filter_changed)
        add_pair(signal_label, self.signal_threshold)

        security_label = Gtk.Label(label=_("Security"))
        self.security_filter = Gtk.DropDown.new_from_strings([
            _("All security"), _("Open"), "WEP", "WPA1", "WPA2", "WPA1/WPA2",
            "Enterprise (802.1X)", "WPA2/WPA3 Personal", "WPA2/WPA3 Enterprise",
            "WPA3", "WPA3 Enterprise", "Enhanced Open (OWE)",
        ])
        self.security_filter.update_property(
            [Gtk.AccessibleProperty.LABEL], [_("Security")],
        )
        self.security_filter.connect("notify::selected", self._on_filter_changed)
        add_pair(security_label, self.security_filter)

        self.hidden_filter = Gtk.CheckButton(label=_("Hidden SSIDs only"))
        self.hidden_filter.connect("toggled", self._on_filter_changed)
        filter_box.append(self.hidden_filter)

        sort_label = Gtk.Label(label=_("Sort"))
        self.sort_filter = Gtk.DropDown.new_from_strings([_("Signal"), _("Channel"), _("Security")])
        self.sort_filter.update_property(
            [Gtk.AccessibleProperty.LABEL], [_("Sort")],
        )
        self.sort_filter.connect("notify::selected", self._on_filter_changed)
        add_pair(sort_label, self.sort_filter)
        profile_label = Gtk.Label(label=_("Profile"))
        self.profile_entry = Gtk.Entry(text="Default", width_chars=10)
        self.profile_entry.set_max_length(MAX_HISTORY_PROFILE_LENGTH)
        self.profile_entry.update_property(
            [Gtk.AccessibleProperty.LABEL], [_("Profile")],
        )
        self.profile_entry.set_tooltip_text(_("Keep local scan history separate for this location"))
        add_pair(profile_label, self.profile_entry)
        filters_expander.set_child(filter_box)
        page.append(filters_expander)

        recommendation_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        recommendation_box.set_margin_start(12); recommendation_box.set_margin_end(12)
        recommendation_box.set_margin_top(6)
        self.recommendation = Gtk.Label(xalign=0, wrap=True)
        self.recommendation.add_css_class("dim-label")
        self.recommendation_detail = Gtk.Label(xalign=0, wrap=True)
        self.recommendation_detail.add_css_class("dim-label")
        self.security_advice = Gtk.Label(xalign=0, wrap=True)
        self.security_advice.set_margin_top(4)
        # The explanation is long: tap the line to read it
        recommendation_expander = Gtk.Expander(label_widget=self.recommendation, child=self.recommendation_detail)
        recommendation_box.append(recommendation_expander)
        recommendation_box.append(self.security_advice)
        page.append(recommendation_box)

        # Channel overlap visualization
        frame = Gtk.Frame()
        frame.set_margin_start(12); frame.set_margin_end(12); frame.set_margin_top(8)
        self.channel_chart = ChannelDrawingArea()
        self.channel_chart.on_channel_selected = self._select_channel
        frame.set_child(self.channel_chart)
        page.append(frame)

        self.channel_note = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.channel_note.set_margin_start(12); self.channel_note.set_margin_end(12)
        self.channel_note.set_margin_top(8)
        page.append(self.channel_note)

        # Network list
        self.listbox = Gtk.ListBox()
        self.listbox.set_margin_start(12); self.listbox.set_margin_end(12)
        self.listbox.set_margin_top(8); self.listbox.set_margin_bottom(12)
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.connect("row-activated", self._on_network_selected)
        self.listbox.add_css_class("boxed-list")
        self.list_placeholder = Gtk.Label(wrap=True, margin_top=18, margin_bottom=18,
                                          margin_start=12, margin_end=12)
        self.listbox.set_placeholder(self.list_placeholder)
        page.append(self.listbox)

        # Status bar
        self.statusbar = Gtk.Label(xalign=0, wrap_mode=Pango.WrapMode.WORD_CHAR)
        self.statusbar.set_margin_start(12); self.statusbar.set_margin_end(12)
        self.statusbar.set_margin_top(4); self.statusbar.set_margin_bottom(4)
        self.statusbar.add_css_class("dim-label")
        self.statusbar.set_wrap(True)
        main_box.append(self.statusbar)

        self.set_content(main_box)
        self.accessibility = AccessibilityManager(self, app)

    def _set_status(self, msg):
        ts = datetime.now().strftime("%H:%M:%S")
        self.statusbar.set_label(f"[{ts}] {msg}")

    def _toggle_theme(self, *_args):
        mgr = Adw.StyleManager.get_default()
        self.dark_mode = not mgr.get_dark()  # the first tap must change something in a dark system too
        mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK if self.dark_mode else Adw.ColorScheme.FORCE_LIGHT)

    def _get_band(self):
        return next((name for name, button in self.band_buttons.items() if button.get_active()), "2.4 GHz")

    def _on_band_changed(self, button):
        if button.get_active():
            self.selected_channel = None
            self._update_ui()

    def _on_search_changed(self, entry):
        self._update_ui()

    def _on_filter_changed(self, *_args):
        self._update_ui()

    def _select_channel(self, channel):
        """Filter visible APs by a clicked channel; click it again (or None) to clear."""
        self.selected_channel = None if self.selected_channel == channel else channel
        self._update_ui()
        return self.selected_channel == channel

    def _on_network_selected(self, _listbox, row):
        if not row.net.get("bssid"):
            return
        self._show_signal_history(row.net)
        contributors = interference_contributors(row.net, self.networks)
        if contributors:
            names = ", ".join(f"{ssid} ({impact})" for ssid, _bssid, impact in contributors[:3])
            self._set_status(_("Main overlapping access points: {names}").format(names=names))
        else:
            self._set_status(_("No overlapping access points detected"))

    def _show_signal_history(self, network):
        """Show the selected AP's private, profile-scoped local signal graph."""
        profile = self.profile_entry.get_text().strip() or "Default"
        points = load_signal_history(network.get("bssid", ""), profile)
        dialog = Adw.Dialog()
        dialog.set_title(_("Signal history"))
        dialog.set_content_width(600)
        page = Adw.StatusPage()
        page.set_title(network.get("ssid") or _("<Hidden>"))
        page.set_description(_("Local history for profile: {profile}").format(profile=profile))
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.append(SignalHistoryDrawingArea(points))
        if points:
            history_label = Gtk.Label(label=_("Recent measurements"), xalign=0)
            history_label.add_css_class("heading")
            content.append(history_label)
            history_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
            history_list.add_css_class("boxed-list")
            for label in format_signal_history_measurements(points):
                measurement = Gtk.Label(
                    label=label,
                    xalign=0,
                )
                measurement.set_margin_start(12)
                measurement.set_margin_end(12)
                measurement.set_margin_top(6)
                measurement.set_margin_bottom(6)
                history_list.append(measurement)
            history_scroll = Gtk.ScrolledWindow(
                vexpand=True, min_content_height=100,
            )
            history_scroll.set_child(history_list)
            content.append(history_scroll)
        page.set_child(content)
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        view.set_content(page)
        dialog.set_child(view)
        dialog.present(self)

    def _scan(self, monitoring=False):
        if self._scanning:
            return
        # Monitoring would fill the history within minutes
        save = not monitoring or time.monotonic() - self._history_saved_at >= HISTORY_SECONDS
        self._scanning = True
        self.refresh_button.set_sensitive(False)
        self._set_status(_("Scanning..."))
        profile = self.profile_entry.get_text().strip() or "Default"
        def worker():
            try:
                regulatory_ranges = local_regulatory_ranges()
                nets = scan_networks_dbus(regulatory_ranges=regulatory_ranges)
            except Exception as error:  # Preserve a usable UI for unforeseen D-Bus failures.
                regulatory_ranges = []
                nets = [{"ssid": f"Error: {error}", "bssid": "", "freq": 0,
                         "channel": 0, "signal_pct": 0, "dbm": -100, "security": "", "band": "",
                         "error_code": "scan-failed", "error_message": str(error)}]
            saved = None
            if save and any(net.get("bssid") for net in nets):
                saved = save_history_snapshot(nets, profile=profile)
            GLib.idle_add(self._on_scan_done, nets, regulatory_ranges, saved)
        threading.Thread(target=worker, daemon=True).start()

    def _toggle_monitor(self, button):
        if button.get_active():
            self._monitor_source = GLib.timeout_add_seconds(MONITOR_SECONDS, self._monitor_scan)
            self._scan(monitoring=True)
        elif self._monitor_source:
            GLib.source_remove(self._monitor_source)
            self._monitor_source = None
            self._set_status(_("Monitoring disabled"))

    def _in_use(self):
        return self.is_active() and not self.is_suspended()

    def _monitor_scan(self):
        # Behind another app or with the screen off, scans would only cost battery
        if self._in_use():
            self._scan(monitoring=True)
        return True

    def _on_scan_done(self, nets, regulatory_ranges=(), history_saved=None):
        self._scanning = False
        self.refresh_button.set_sensitive(True)
        if history_saved:
            self._history_saved_at = time.monotonic()
        self.regulatory_ranges = regulatory_ranges
        previous = self.networks
        counts = {}
        for net in nets:
            if net.get("ssid"):
                counts[net["ssid"]] = counts.get(net["ssid"], 0) + 1
        for net in nets:
            net["access_point_count"] = counts.get(net.get("ssid"), 1)
        self.networks = sorted(nets, key=lambda n: n["signal_pct"], reverse=True)
        scan_error = next((net for net in self.networks if net.get("error_code") == "scan-failed"), None)
        problem = wifi_problem(self.networks, previous)
        band = self._get_band()
        if not any(net["band"] == band and net["channel"] == self.selected_channel for net in self.networks):
            self.selected_channel = None  # nothing left on it
        self._update_ui()
        changes = compare_scans(previous, self.networks) if previous else None
        suffix = _(" · {new} new, {gone} gone").format(
            new=len(changes["new"]), gone=len(changes["gone"]),
        ) if changes else ""
        if scan_error:
            self._set_status(_("Scan failed: {error}").format(error=scan_error["error_message"]))
        else:
            message = _("Found {count} networks{suffix}").format(
                count=sum(bool(net.get("bssid")) for net in self.networks), suffix=suffix,
            )
            if any(net.get("fresh") is False for net in self.networks):
                message += " · " + _("no new scan just now, this is the last list")
            if problem:
                message += " · " + problem[1]
            if history_saved is False:
                message += " · " + _("Local scan history could not be saved")
            self._set_status(message)
    def _update_ui(self):
        band = self._get_band()
        # The reason for an empty list, in the list's place
        self.list_placeholder.set_label(
            _("Scanning...") if self._scanning
            else _("No network matches the band and filters") if any(net.get("bssid") for net in self.networks)
            else wifi_problem([])[2])
        self.channel_note.set_visible(self.selected_channel is not None)
        self.channel_note.set_label(
            _("Only channel {channel}, tap the chart to show all").format(channel=self.selected_channel))
        # Update list
        while row := self.listbox.get_row_at_index(0):  # rows only: the placeholder stays
            self.listbox.remove(row)
        selected_security = self.security_filter.get_selected_item().get_string()
        filtered = [n for n in self.networks
                    if n.get("error_code") or n["band"] == band
                    and (self.selected_channel is None or n["channel"] == self.selected_channel)
                    and n["dbm"] >= self.signal_threshold.get_value_as_int()
                    and (selected_security == _("All security")
                         or (selected_security == _("Open") and not n["security"])
                         or n["security"] == selected_security)
                    and (not self.hidden_filter.get_active() or n["ssid"] == _("<Hidden>"))
                    and network_matches_query(n, self.search_entry.get_text())]
        sort_name = self.sort_filter.get_selected_item().get_string()
        if sort_name == _("Channel"):
            filtered.sort(key=lambda net: (net.get("channel", 0), -net.get("signal_pct", 0)))
        elif sort_name == _("Security"):
            filtered.sort(key=lambda net: (net.get("security", ""), -net.get("signal_pct", 0)))
        else:
            filtered.sort(key=lambda net: net.get("signal_pct", 0), reverse=True)
        for net in filtered:
            self.listbox.append(NetworkRow(net))
        self.visible_networks = filtered
        # Update chart
        selectable_channels = [
            net["channel"] for net in self.networks
            if net["band"] == band and net["channel"] > 0
        ]
        self.channel_chart.set_networks(filtered, band, selectable_channels)
        recommendations = recommend_channels(
            self.networks, band, getattr(self, "regulatory_ranges", ()),
        )
        if any(net.get("error_code") for net in self.networks):
            no_result_reason = "scan-failed"
        elif any(
            net.get("band") == band and net.get("channel", 0) > 0
            for net in self.networks
        ) and getattr(self, "regulatory_ranges", ()):
            no_result_reason = "no-eligible-channels"
        else:
            no_result_reason = "no-observations"
        recommendation, explanation = channel_recommendation_text(
            recommendations, no_result_reason,
        )
        security_advice = connected_security_advice(self.networks)
        self.recommendation.set_label(recommendation)
        self.recommendation_detail.set_label(explanation)
        self.security_advice.set_label(security_advice)
        self.security_advice.set_visible(bool(security_advice))

    def _export_rows(self):
        fields = ("ssid", "bssid", "band", "freq", "channel", "width_mhz", "signal_pct", "dbm", "dbm_source", "security", "channel_status", "last_seen")
        return [[net.get(field, "") for field in fields] for net in getattr(self, "visible_networks", self.networks) if net.get("bssid")]

    def _choose_export_path(self, title, filename, callback):
        """Let the user choose an export location before writing any data."""
        dialog = Gtk.FileChooserNative.new(
            title, self, Gtk.FileChooserAction.SAVE, _("Export"), _("Cancel"),
        )
        dialog.set_current_name(filename)
        self._chooser = dialog  # keep it until it is answered

        def on_response(chooser, response):
            if response == Gtk.ResponseType.ACCEPT:
                selected = chooser.get_file()
                path = selected.get_path() if selected else None
                if path:
                    try:
                        callback(path)
                    except OSError as error:
                        self._set_status(_("Export failed: {error}").format(error=error))
            chooser.destroy()

        dialog.connect("response", on_response)
        dialog.show()

    def _export_csv(self, *_args):
        headers = ["SSID", "BSSID", "Band", "Frequency MHz", "Channel", "Width MHz", "Signal %", "dBm", "dBm source", "Security", "Channel status", "Last seen s"]
        def write(path):
            export_csv(self._export_rows(), headers, path)
            self._set_status(_("Exported CSV to {path}").format(path=path))
        self._confirm_identifiable_export(_("Export CSV"), "wifi-analyzer.csv", write)

    def _export_json(self, *_args):
        headers = ["ssid", "bssid", "band", "frequency_mhz", "channel", "width_mhz", "signal_percent", "dbm", "dbm_source", "security", "channel_status", "last_seen_seconds"]
        def write(path):
            export_json(self._export_rows(), headers, path)
            self._set_status(_("Exported JSON to {path}").format(path=path))
        self._confirm_identifiable_export(_("Export JSON"), "wifi-analyzer.json", write)

    def _export_anonymous_json(self, *_args):
        dialog = Adw.AlertDialog.new(_("Export anonymized JSON"), None)
        dialog.set_body(_("This export hides network names (SSIDs), access point MAC addresses (BSSIDs) and connection-specific details. It keeps band, frequency, channel, signal, width and security or regulatory details. Those details may still identify a location, so review the file before sharing it."))
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("export", _("Continue to export"))
        dialog.set_response_appearance("export", Adw.ResponseAppearance.SUGGESTED)

        def write(path):
            records = [anonymize_network(net) for net in getattr(self, "visible_networks", self.networks)
                       if net.get("bssid")]
            export_json(records, None, path)
            self._set_status(_("Exported anonymized JSON to {path}").format(path=path))

        def on_response(_dialog, response):
            if response == "export":
                self._choose_export_path(_("Export anonymized JSON"), "wifi-analyzer-anonymous.json", write)

        dialog.connect("response", on_response)
        dialog.present(self)

    def _confirm_identifiable_export(self, title, filename, write):
        """Warn before exporting scan data that identifies nearby networks."""
        dialog = Adw.AlertDialog.new(_("Export network details?"), None)
        dialog.set_body(_("This export includes visible network names (SSIDs) and access point MAC addresses (BSSIDs). Save it locally and review it before sharing; these details can reveal nearby networks and your location."))
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("export", _("Continue to export"))
        dialog.set_default_response("cancel")
        dialog.set_response_appearance("export", Adw.ResponseAppearance.SUGGESTED)

        def on_response(_dialog, response):
            if response == "export":
                self._choose_export_path(title, filename, write)

        dialog.connect("response", on_response)
        dialog.present(self)

    def _export_report(self, *_args):
        def write(path):
            regulatory_ranges = getattr(self, "regulatory_ranges", ())
            report_networks = [
                net for net in getattr(self, "visible_networks", self.networks)
                if net.get("bssid")
            ]
            recommendations = {}
            for band in ("2.4 GHz", "5 GHz", "6 GHz"):
                ranked = recommend_channels(report_networks, band, regulatory_ranges)
                recommendations[band] = ranked[0] if ranked else (None, None)
            export_html_report(report_networks, recommendations, path)
            self._set_status(_("Exported diagnostic report to {path}").format(path=path))
        self._confirm_identifiable_export(_("Export diagnostic report"), "wifi-analyzer-report.html", write)

    def _show_connection_diagnostics(self, *_args):
        def worker():
            GLib.idle_add(self._present_diagnostics, connection_diagnostics())
        threading.Thread(target=worker, daemon=True).start()

    def _present_diagnostics(self, info):
        dns = ", ".join(info["dns_servers"]) or _("unavailable")
        addresses = ", ".join(info["ip_addresses"]) or _("unavailable")
        rates = "; ".join(info["link_rates"]) or _("unavailable")
        dialog = Adw.AlertDialog.new(_("Connection diagnostics"), None)
        dialog.set_body(_("Gateway: {gateway}\nDNS: {dns}\nIP addresses: {addresses}\nLink rate: {rates}").format(
            gateway=info["gateway"] or _("unavailable"), dns=dns, addresses=addresses, rates=rates))
        dialog.add_response("close", _("Close"))
        dialog.present(self)

    def _clear_history(self, *_args):
        if clear_history():
            self._set_status(_("Cleared local scan history"))
        else:
            self._set_status(_("Could not clear local scan history"))

    def _show_about(self, *args):
        about = Adw.AboutDialog(
            application_name="WiFi Analyzer",
            application_icon=APP_ID,
            version=__version__,
            developer_name="Daniel Nylander",
            license_type=Gtk.License.GPL_3_0,
            website="https://www.danielnylander.se",
            issue_url="https://github.com/yeager/wifi-analyzer/issues",
            translator_credits="https://www.danielnylander.se/translations",
            developers=["Daniel Nylander"],
            copyright="© 2026 Daniel Nylander",
            comments=_("WiFi Network Analysis Tool") + "\n" + "Changed for River, see ORIGIN.md",
        )
        about.add_credit_section(_("Created by"), ["Daniel Nylander"])
        about.add_credit_section(_("With thanks to"), [
            "GTK", "libadwaita", "NetworkManager", "Flatpak", "GNU gettext",
        ])
        about.add_link(_("Project on GitHub"), "https://github.com/yeager/wifi-analyzer")
        about.present(self)


class WifiAnalyzerApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        GLib.set_application_name(_("WiFi Analyzer"))

    def do_activate(self):
        win = self.get_active_window()
        if not win:
            win = WifiAnalyzerWindow(self)
            win._scan()
            win._update_ui()
        win.present()

    def do_startup(self):
        Adw.Application.do_startup(self)
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *a: self.quit())
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Control>q"])
        self.set_accels_for_action("win.export-csv", ["<Control><Shift>e"])
        self.set_accels_for_action("win.connection-diagnostics", ["<Control>d"])


def main():
    app = WifiAnalyzerApp()
    app.run()

if __name__ == "__main__":
    main()
