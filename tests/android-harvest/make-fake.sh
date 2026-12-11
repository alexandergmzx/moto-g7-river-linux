#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Build the fake phone tree for tests/android-harvest/run.sh.
# Usage: make-fake.sh <dir> [variant]   variant: full (default) | no-amp
# Register files follow the kernel's regmap debugfs layout (drivers/base/regmap/
# regmap-debugfs.c): fixed-width lines "<reg>: <val>\n", blocks listed in "range", file
# offsets counted over readable registers only. Values: PMIC = low byte of the address,
# codec = low 16 bits, amplifier = the address itself; so a test can check every read.
set -euo pipefail
F="$1"; variant="${2:-full}"
rm -rf "$F"; mkdir -p "$F"
mk() { mkdir -p "$(dirname "$F/$1")"; printf '%b' "$2" >"$F/$1"; }

# --- regmap maps -------------------------------------------------------------------
R="$F/sys/kernel/debug/regmap"
pmic() { # <dir>
  mkdir -p "$R/$1"; echo spmi-pmic >"$R/$1/name"; echo 0-ffff >"$R/$1/range"
  awk 'BEGIN{for(i=0;i<65536;i++) printf "%04x: %02x\n", i, i%256}' >"$R/$1/registers"
}
pmic 0-00; pmic 0-02; pmic 0-03
# sparse map: <dir> <name> <regdigits> <valdigits> <stride> <valmode> <blocks "lo-hi" ...>
sparse() {
  local d="$1" n="$2" rd="$3" vd="$4" st="$5" vm="$6"; shift 6
  mkdir -p "$R/$d"; echo "$n" >"$R/$d/name"; : >"$R/$d/range"; : >"$R/$d/registers"
  local b
  for b in "$@"; do
    printf '%x-%x\n' $((16#${b%-*})) $((16#${b#*-})) >>"$R/$d/range"
    awk -v lo=$((16#${b%-*})) -v hi=$((16#${b#*-})) -v rd="$rd" -v vd="$vd" -v st="$st" -v vm="$vm" \
      'BEGIN{for(i=lo;i<=hi;i+=st){v=(vm=="low16")?i%65536:i; printf "%0" rd "x: %0" vd "x\n", i, v}}' >>"$R/$d/registers"
  done
}
sparse spi7.0-cs47l35_16bit madera 8 4 1 low16 0-3 100-1ff 200-2ff 300-4ff 500-5ff 680-7ff 1800-18ff
sparse spi7.0-cs47l35_32bit madera 8 8 2 low16 2800000-2800010
if [[ $variant != no-amp ]]; then
  sparse 1-0040 cs35l41 7 8 4 addr 0-14 2014-2024 242c-242c 2c04-2c0c 3800-3830 4800-4840 4c00-4c5c 6000-6000 6404-6408 6c04-6c04 10004-1011c 13000-13004 2800000-2800010
fi
sparse 1-005b aw869x 2 2 1 low16 0-42

# --- debugfs ------------------------------------------------------------------------
D="sys/kernel/debug"
mk "$D/regulator/regulator_summary" ' regulator  use open bypass voltage\n pm8953_l6 1 1 0 1800mV\n'
mk "$D/clk/clk_summary" '   clock  enable_cnt  prepare_cnt  rate\n xo_board 1 1 19200000\n'
mk "$D/rpm_stats" 'RPM Mode:vdd-min\n count: 0\n'
mk "$D/wakeup_sources" 'name active_count\nfake 1\n'
mk "$D/suspend_stats" 'success: 0\n'
mk "$D/asoc/river-snd-card/dapm/bias_level" 'Off\n'
mk "$D/asoc/river-snd-card/cs47l35-codec/dapm/IN1L PGA" 'IN1L PGA: Off  in 0 out 0\n'
mk "$D/asoc/river-snd-card/cs47l35-codec/dapm/MICBIAS2A" 'MICBIAS2A: Off  in 0 out 0\n'

# --- tracefs and the instance template (what mkdir in tracefs would create) -------------
T="sys/kernel/tracing"
mkdir -p "$F/$T/instances"
for e in regmap/regmap_reg_write regmap/regmap_reg_read i2c/i2c_write; do mk "$T/events/$e/enable" '0\n'; mk "$T/events/$e/filter" 'none\n'; done
I=".instance-template"
mk "$I/tracing_on" '0\n'; mk "$I/buffer_size_kb" '1408\n'; mk "$I/events/enable" '0\n'
for e in regmap/regmap_reg_write regmap/regmap_reg_read i2c/i2c_write; do mk "$I/events/$e/enable" '0\n'; mk "$I/events/$e/filter" 'none\n'; done
mk "$I/trace" '# tracer: nop\n   kworker/0:1-20 [000] ....  100.000001: regmap_reg_write: 0-02 reg=1042 val=0\n   audio-hal-1-300 [001] ....  100.000002: regmap_reg_write: spi7.0 reg=218 val=816d\n'
mk "$I/per_cpu/cpu0/stats" 'entries: 2\noverrun: 0\ndropped events: 0\n'

# --- proc ---------------------------------------------------------------------------
mk proc/interrupts '           CPU0\n 46:  0  msmgpio  46 madera\n'
mk proc/cmdline 'androidboot.hardware=qcom androidboot.serialno=ZY000FAKE01 androidboot.hwrev=0xB1B0\n'
mk proc/version 'Linux version 4.9.206-perf+ (builder@host) #1 SMP PREEMPT\n'
mk proc/cpuinfo 'Hardware\t: Qualcomm Technologies, Inc SDM632\n'
mk proc/modules 'cirrus_cs47l35 100000 0 - Live 0x0\n'
mk proc/iomem '00000000-00000fff : reserved\n'
mk proc/partitions 'major minor  #blocks  name\n 179 0 61071360 mmcblk0\n'
mk proc/mounts '/dev/block/dm-0 / ext4 ro 0 0\n'
mk proc/uptime '1234.56 2345.67\n'
mk proc/bus/input/devices 'N: Name="gpio-keys"\n'
mk proc/asound/cards ' 0 [rivercs47l35   ]: sdm632 - sdm632-cs47l35-snd-card\n'
mk proc/asound/pcm '00-00: MultiMedia1 (*) :  : playback 1 : capture 1\n'
mk proc/asound/devices '  2: [ 0- 0]: digital audio playback\n'
mk proc/asound/card0/id 'rivercs47l35\n'
mk proc/asound/card0/pcm0p/sub0/status 'closed\n'
printf 'CONFIG_REGMAP=y\n' | gzip -c >"$F/proc/config.gz"

# --- sysfs --------------------------------------------------------------------------
mk sys/firmware/fdt '\xd0\x0d\xfe\xed fake fdt'
mk sys/firmware/devicetree/base/model 'Motorola river\0'
mk sys/firmware/devicetree/base/compatible 'qcom,sdm632\0'
mk sys/devices/soc0/soc_id '349\n'
mk sys/devices/soc0/serial_number '123456789\n'
mk sys/module/madera/parameters/debug '0\n'
mk sys/bus/i2c/devices/1-0040/name 'cs35l41\n'
mk sys/bus/i2c/drivers/cs35l41/uevent ''
mk sys/bus/spi/devices/spi7.0/modalias 'spi:cs47l35\n'
mk sys/class/power_supply/battery/uevent 'POWER_SUPPLY_NAME=battery\nPOWER_SUPPLY_STATUS=Charging\nPOWER_SUPPLY_CAPACITY=77\nPOWER_SUPPLY_VOLTAGE_NOW=4012000\nPOWER_SUPPLY_CURRENT_NOW=-450000\nPOWER_SUPPLY_TEMP=281\n'
mk sys/class/power_supply/battery/capacity '77\n'
mk sys/class/power_supply/usb/uevent 'POWER_SUPPLY_NAME=usb\nPOWER_SUPPLY_STATUS=Charging\nPOWER_SUPPLY_REAL_TYPE=USB\nPOWER_SUPPLY_TYPE=USB\n'
mk sys/class/thermal/thermal_zone0/type 'battery\n'
mk sys/class/thermal/thermal_zone0/temp '28100\n'
mk sys/class/extcon/extcon0/name 'madera-extcon\n'
mk sys/class/extcon/extcon0/state 'HEADPHONE=0\n'
mk sys/class/backlight/panel0-backlight/brightness '512\n'
mk sys/class/leds/vibrator/activate '0\n'
mk sys/class/leds/vibrator/f0 'MUST NOT BE READ\n'
mk sys/class/graphics/fb0/msm_fb_type 'mipi dsi video panel\n'
mk sys/power/state 'freeze mem\n'

# --- vendor, data, sdcard -----------------------------------------------------------
mk vendor/bin/tinymix '#!/bin/sh\nfor a in "$@"; do case "$a" in -D|0|-t|-a) ;; *) echo "fake tinymix: write refused ($*)" >&2; exit 1;; esac; done\necho "Mixer name: sdm632-cs47l35-snd-card"\ni=0; while [ $i -lt 40 ]; do echo "$i\tBOOL\t1\tFake Control $i\tOff"; i=$((i+1)); done\n'
chmod +x "$F/vendor/bin/tinymix"
mk vendor/etc/init/hw/init.mmi.rc 'service fake /vendor/bin/fake\n'
mk vendor/firmware/cs35l41-dsp1-spk-prot.wmfw 'fw'
mk data/vendor/hardware_revisions/ram 'MOTHREV-v2\nhw_name=fake\n'
mk mnt/vendor/persist/sensors/sns.reg 'MUST NOT BE READ'
mk sdcard/DCIM/Camera/IMG_0001.jpg 'jpeg'
mk sdcard/Recordings/rec1.m4a 'm4a'
echo device >"$F/.adb-state"
