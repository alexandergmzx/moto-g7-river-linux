#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Record River battery telemetry or analyze one uninterrupted segment. No charger writes."""
import argparse
import csv
import json
from pathlib import Path
import statistics
import sys
import time


def status(root=Path("/")):
    """Unprivileged sysfs and controller data. Never read USB voltage/current ADCs."""
    power = root / "sys/class/power_supply"
    battery, usb = power / "qcom-qg", power / "pmi632-charger"

    def read(path):
        try:
            return path.read_text().strip()
        except OSError:
            return None

    def number(path, scale=1):
        raw = read(path)
        return int(raw) / scale if raw is not None else None

    online = read(usb / "online")
    mode = read(root / "sys/class/typec/port0/power_operation_mode")
    selected = next((s[1:-1] for s in (read(usb / "usb_type") or "").split()
                     if s.startswith("[") and s.endswith("]")), None)
    voltage = number(battery / "voltage_now", 1e6)
    current = number(battery / "current_now", 1e3)
    values = dict(connected={"1": True, "0": False}.get(online),
                  usb_type=selected if online == "1" else None,
                  type_c_offer=mode if online == "1" else None,
                  effective_input_limit_mA=number(usb / "current_max", 1000) if online == "1" else None,
                  programmed_input_limit_mA=number(usb / "input_current_limit", 1000),
                  programmed_charge_mA=number(usb / "constant_charge_current", 1000),
                  programmed_float_mV=number(usb / "constant_charge_voltage", 1000),
                  status=read(battery / "status"), battery_V=voltage, battery_mA=current,
                  battery_W=round(voltage * current / 1000, 3) if None not in (voltage, current) else None,
                  battery_C=number(battery / "temp", 10), percent=number(battery / "capacity"),
                  configured_full_mAh=number(battery / "charge_full", 1000),
                  design_mAh=number(battery / "charge_full_design", 1000),
                  selected_limit=read(root / "var/lib/river-charging/limit"))
    # The controller publishes an atomic snapshot stamped with CLOCK_BOOTTIME.
    state = dict(line.split("=", 1) for line in (read(root / "run/river-charge/status") or "").splitlines()
                 if "=" in line)
    if 0 <= time.clock_gettime(time.CLOCK_BOOTTIME) - float(state.get("at", "-20")) <= 16:
        values.update(controller=state.get("state"), reason=state.get("why"))
    return values


def record():
    gauge = Path("/sys/class/power_supply/qcom-qg")
    writer = csv.writer(sys.stdout)
    writer.writerow(("t", "uv", "ua", "temp", "capacity", "status"))
    while True:
        writer.writerow([round(time.clock_gettime(time.CLOCK_BOOTTIME), 2)] +
                        [(gauge / key).read_text().strip() for key in
                         ("voltage_now", "current_now", "temp", "capacity", "status")])
        sys.stdout.flush()
        time.sleep(5)


def analyze(rows, float_mv=None):
    prev = None
    incoming = outgoing = seconds = 0
    vmin, vmax, tmax = 5_000_000, 0, -400
    hold = []
    tail = []
    for row in rows:
        t = float(row["t"])
        uv, ua, temp = (int(row[key]) for key in ("uv", "ua", "temp"))
        if not (0 <= t < 1e12 and 2500000 <= uv <= 5000000 and abs(ua) <= 10000000 and -400 <= temp <= 1000):
            raise ValueError("invalid sample")
        if prev:
            dt = t - prev[0]
            if not 0 < dt <= 15:
                raise ValueError("time gap or clock reset, split the trace")
            seconds += dt
            incoming += (max(ua, 0) + max(prev[1], 0)) * dt / 7_200_000
            outgoing += (max(-ua, 0) + max(-prev[1], 0)) * dt / 7_200_000
        prev = (t, ua)
        vmin, vmax, tmax = min(vmin, uv), max(vmax, uv), max(tmax, temp)
        if row.get("state") == "4" and ua > 0:
            hold.append(uv)
        if abs(ua) <= 15000:
            tail.append((t, uv))
        else:
            tail.clear()
    if not seconds:
        raise ValueError("need at least two samples")
    result = dict(seconds=round(seconds, 2), in_mAh=round(incoming, 2), out_mAh=round(outgoing, 2),
                  net_mAh=round(incoming - outgoing, 2), min_mV=vmin / 1000,
                  peak_mV=vmax / 1000, max_C=tmax / 10)
    if hold and float_mv is not None:
        result["median_taper_minus_setting_mV"] = round(statistics.median(hold) / 1000 - float_mv, 2)
        result["peak_minus_setting_mV"] = round(vmax / 1000 - float_mv, 2)
    if tail and tail[-1][0] - tail[0][0] >= 1800:
        result["rest_mV"] = statistics.median(v for t, v in tail if t >= tail[-1][0] - 60) / 1000
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="status, record or a CSV file")
    parser.add_argument("--float-mv", type=int, help="known setting for this trace, for comparison only")
    args = parser.parse_args()
    try:
        if args.source == "status":
            print(json.dumps(status(), indent=2))
        elif args.source == "record":
            record()
        else:
            with open(args.source, newline="") as stream:
                print(json.dumps(analyze(csv.DictReader(stream), args.float_mv), indent=2))
    except (OSError, ValueError, KeyError, csv.Error) as exc:
        parser.error(str(exc))
