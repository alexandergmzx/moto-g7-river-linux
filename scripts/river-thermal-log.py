#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Collect read-only River telemetry over SSH, with explicit gaps."""
import argparse
from datetime import datetime, timezone
from ipaddress import IPv4Address
import json
from pathlib import Path
import subprocess
import time

REMOTE = """
read_value() { cat "$1" 2>/dev/null || echo missing; }
g=/sys/class/power_supply/qcom-qg
echo "kernel $(uname -r)"
echo "uptime $(cut -d. -f1 /proc/uptime)"
for k in voltage_now current_now capacity temp status health; do
    echo "$k $(read_value "$g/$k")"
done
if [ -r /sys/module/qcom_qg/parameters/follow_current ]; then
    echo "follow_current $(read_value /sys/module/qcom_qg/parameters/follow_current)"
    for k in charge_counter charge_now current_avg; do
        echo "$k $(read_value "$g/$k")"
    done
fi
for z in /sys/class/thermal/thermal_zone*; do
    echo "$(read_value "$z/type") $(read_value "$z/temp")"
done
echo "usb_uv $(read_value /sys/bus/iio/devices/iio:device*/in_voltage_usb_in_v_div_16_input)"
echo "touch $(grep -ic himax /proc/bus/input/devices)"
if test -d /sys/module/qcom_smbx; then echo charger_module 1; else echo charger_module 0; fi
echo "suspend_success $(read_value /sys/power/suspend_stats/success)"
echo "guard $(systemctl is-active river-battguard 2>/dev/null)"
if test -e /tmp/battguard/STOP; then echo guard_trip 1; else echo guard_trip 0; fi
"""
REQUIRED = ("voltage_now", "current_now", "capacity", "temp", "usb_uv", "uptime",
            "qcom-qg", "chg-thermal", "pmi632-thermal", "pm8953-thermal",
            "msm-thermal", "quiet-thermal", "touch", "charger_module")


def sample(host="172.16.42.1"):
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=4",
           "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no",
           "-o", "UserKnownHostsFile=devices/river/.known_hosts",
           "-o", "HostKeyAlias=172.16.42.1", f"user@{host}", "sh"]
    output = subprocess.run(cmd, text=True, input=REMOTE, capture_output=True,
                            timeout=12, check=True).stdout
    row = {}
    for line in output.splitlines():
        key, value = line.split(maxsplit=1)
        row[key] = int(value) if value.lstrip("-").isdigit() else value
    return row


def flags(row, previous, unplugged=False):
    missing = [key for key in REQUIRED if not isinstance(row.get(key), int)]
    if row.get("follow_current") == "Y":
        missing.extend(key for key in ("charge_counter", "charge_now")
                       if not isinstance(row.get(key), int))
    if missing:
        return ["missing:" + key for key in missing]
    issues = []
    if abs(row["temp"] * 100 - row["qcom-qg"]) > 2000:
        issues.append("battery temperature disagreement")
    if row["temp"] >= 420 or row["temp"] < 100:
        issues.append("battery temperature outside monitoring range")
    if row["voltage_now"] + abs(row["current_now"]) // 4 < 3750000:
        issues.append("low battery")
    if unplugged:
        if row["usb_uv"] >= 4500000:
            issues.append("USB present")
        if row.get("guard") != "active":
            issues.append("battery guard not running")
    elif row["usb_uv"] < 4000000:
        issues.append("USB voltage low")
    if row.get("guard_trip") == 1:
        issues.append("battery guard tripped")
    if row["charger_module"]:
        issues.append("unexpected charger module")
    if row["touch"] == 0:
        issues.append("touchscreen missing")
    if previous:
        elapsed = row["uptime"] - previous["uptime"]
        if elapsed <= 0 or elapsed > 90:
            issues.append("boot or sampling gap")
        elif row["temp"] - previous["temp"] >= 20:
            issues.append("rapid battery temperature rise")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--until", type=int, required=True, help="end time in Unix seconds")
    parser.add_argument("--host", type=IPv4Address, default="172.16.42.1",
                        help="River USB or Wi-Fi IPv4 address, using the pinned River host key")
    parser.add_argument("--interval", type=int, choices=(5, 10, 30), default=30,
                        help="seconds between reads (default 30)")
    parser.add_argument("--unplugged", action="store_true",
                        help="an attended battery run: flag USB present and a missing or "
                             "tripped guard instead of every low USB reading")
    args = parser.parse_args()
    previous = None
    unchanged_since = None
    with args.output.open("a", buffering=1) as log:
        while time.time() < args.until:
            try:
                row = sample(args.host)
                issues = flags(row, previous, args.unplugged)
                if any(issue.startswith("missing:") for issue in issues):
                    previous = None
                else:
                    if previous is None or any(row[k] != previous[k] for k in
                                               ("temp", "voltage_now", "current_now")):
                        unchanged_since = time.monotonic()
                    elif time.monotonic() - unchanged_since >= 300:
                        issues.append("possible stale gauge")
                    previous = row
            except (subprocess.SubprocessError, OSError, ValueError) as error:
                row, issues, previous = {}, [type(error).__name__], None
            row["timestamp"] = datetime.now(timezone.utc).isoformat()
            row["issues"] = issues
            log.write(json.dumps(row) + "\n")
            if issues:
                print(row["timestamp"], issues, flush=True)
            time.sleep(max(0, min(args.interval, args.until - time.time())))


if __name__ == "__main__":
    main()
