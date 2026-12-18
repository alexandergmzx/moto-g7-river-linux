#!/bin/sh
# SPDX-License-Identifier: MIT
# Check charger register tracing on River without loading the charger driver.
set -eu
case "${1:-}" in
    ""|--stop-probe) ;;
    *) exit 2 ;;
esac

trace_root=/sys/kernel/tracing
if [ ! -d "$trace_root/instances" ]; then
    trace_root=/sys/kernel/debug/tracing
fi
if [ -d /sys/module/qcom_smbx ]; then
    echo "Expected the charger module to be absent" >&2
    exit 1
fi

instance=$trace_root/instances/river-charger-check-$$
probe_group=river_cutoff_$$
probe_added=0
mkdir "$instance"
cleanup() {
    echo '0' > "$instance/tracing_on" || :
    rmdir "$instance"
    if [ "$probe_added" -eq 1 ]; then
        echo "-:$probe_group/river_cutoff_update" >> "$trace_root/kprobe_events"
    fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

echo '0' > "$instance/tracing_on"
echo 'boot' > "$instance/trace_clock"
for event_name in regmap_reg_read regmap_reg_write; do
    event=$instance/events/regmap/$event_name
    echo 'reg == 4162 && name == "0-02"' > "$event/filter"
    echo '1' > "$event/enable"
done
if [ "${1:-}" = --stop-probe ]; then
    echo "p:$probe_group/river_cutoff_update regmap_update_bits_base reg=%x1:x32 mask=%x2:x32 val=%x3:x32" >> "$trace_root/kprobe_events"
    probe_added=1
    probe=$instance/events/$probe_group/river_cutoff_update
    echo 'reg == 4162 && mask & 1' > "$probe/filter"
    echo '1' > "$probe/enable"
    cat "$probe/format"
fi
echo '1' > "$instance/tracing_on"
echo 'river_charger_read_begin' > "$instance/trace_marker"
record=$(dd if=/sys/kernel/debug/regmap/0-02/registers bs=9 skip=4162 count=1 2>/dev/null)
echo 'river_charger_read_end' > "$instance/trace_marker"
echo '0' > "$instance/tracing_on"

test "$record" = '1042: 00'
awk '
    /river_charger_read_begin$/ { started = 1 }
    started && /regmap_reg_read: 0-02 reg=1042 val=0$/ { sampled = 1 }
    sampled && /river_charger_read_end$/ { finished = 1 }
    /regmap_reg_write: 0-02 reg=1042 / { write_seen = 1; print }
    /river_cutoff_update:/ { write_seen = 1; print }
    /river_charger_read_(begin|end)$/ || /regmap_reg_read: 0-02 reg=1042 val=0$/ { print }
    END { exit (!finished || write_seen) }
' "$instance/trace"
