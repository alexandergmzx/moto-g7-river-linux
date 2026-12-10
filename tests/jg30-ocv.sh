#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Tests for scripts/jg30-ocv-to-dts.py with small made-up profiles. Usage: tests/jg30-ocv.sh
set -u
here=$(cd "$(dirname "$0")" && pwd); conv="$here/../scripts/jg30-ocv-to-dts.py"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
pass=0; fail=0
ok() { echo "ok   $1"; pass=$((pass+1)); }
bad() { echo "FAIL $1"; fail=$((fail+1)); }
profile() { # <file> <data rows...>
  local f=$1; shift
  { echo 'qcom,test { qcom,battery-type = "TEST-1";'
    echo '  qcom,pc-temp-v2-lut {'
    echo '    qcom,lut-col-legend = <(-10) 25>;'
    echo '    qcom,lut-row-legend = <10000 5000>, <0>;'
    echo "    qcom,lut-data = $*;"
    echo '  };'
    echo '};'; } > "$f"
}

profile "$tmp/good.dtsi" '<43000 44000>, <38000 38500>, <30000 31000>'
out=$(python3 -I "$conv" "$tmp/good.dtsi" 2>&1); rc=$?
[[ $rc -eq 0 ]] && ok "good profile converts" || bad "good profile converts (rc $rc: $out)"
grep -q 'ocv-capacity-celsius = <(-10) 25>;' <<<"$out" && ok "celsius list keeps the negative" || bad "celsius list"
grep -q 'ocv-capacity-table-0 = <4300000 100>, <3800000 50>, <3000000 0>;' <<<"$out" && ok "table 0 in uV and percent" || bad "table 0: $out"
grep -q 'ocv-capacity-table-1 = <4400000 100>, <3850000 50>, <3100000 0>;' <<<"$out" && ok "table 1 from the second column" || bad "table 1"
grep -q 'TEST-1' <<<"$out" && ok "battery type in the header" || bad "battery type"

profile "$tmp/rise.dtsi" '<43000 44000>, <38000 38500>, <39000 31000>'
out=$(python3 -I "$conv" "$tmp/rise.dtsi" 2>&1); rc=$?
[[ $rc -ne 0 && $out == *"does not fall"* ]] && ok "rising voltage refused" || bad "rising voltage refused (rc $rc)"

profile "$tmp/short.dtsi" '<43000 44000>, <38000 38500>, <30000>'
out=$(python3 -I "$conv" "$tmp/short.dtsi" 2>&1); rc=$?
[[ $rc -ne 0 && $out == *"expected 2 x 3"* ]] && ok "wrong cell count refused" || bad "wrong cell count refused (rc $rc: $out)"

if command -v dtc >/dev/null; then
  { echo '/dts-v1/; / { battery { compatible = "simple-battery";'; python3 -I "$conv" "$tmp/good.dtsi" | grep -v '^//'; echo '}; };'; } > "$tmp/t.dts"
  dtc -q -I dts -O dtb -o "$tmp/t.dtb" "$tmp/t.dts" && ok "output compiles with dtc" || bad "output compiles with dtc"
fi
echo; echo "$pass passed, $fail failed"; [[ $fail -eq 0 ]]
