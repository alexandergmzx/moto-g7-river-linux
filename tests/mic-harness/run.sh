#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Tests for the river24 microphone harness. Desktop only, never touches a phone.
#
#   tests/mic-harness/run.sh                 everything (about 4 minutes: takes run in real time)
#   MIC_TESTS_SHELLS="dash" tests/mic-harness/run.sh     one shell only
#   MIC_TESTS_FULL=1 ...                     also the full 40-take matrix under dash (+3 min)
#   MIC_TEST_RECORDINGS=DIR ...              also validate the analysis on the river22 sweep and
#                                            the river9 recordings in DIR (see test_analyse.py)
#
# Part 1 runs mic-run.sh under busybox ash and dash against a fake /proc, /sys, /dev and /tmp
# (ROOT=) with stub amixer/arecord/aplay/fuser/sha256sum/systemctl/systemd-run
# first in PATH. Part 2 runs the desktop driver end to end against a fake ssh (local) with the
# same fake tree. Part 3 runs the analysis tests (tests/mic-harness/test_analyse.py).
#
# mic-run.sh is taken from $MIC_RUN, else artifacts/river/river24/test-files/mic-run.sh.
# The two tone files are copied (never opened in place) from artifacts/river/river9 and
# artifacts/river/river23/test-files.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
MIC_RUN=${MIC_RUN:-$repo/artifacts/river/river24/test-files/mic-run.sh}
LOOP_SRC=$repo/artifacts/river/river9/sine997_-20dBFS_48k_s16_5s.wav
SPK_SRC=$repo/artifacts/river/river23/test-files/spk-997-m20-2s.wav
STUBS=$here/stubs
read -r -a SHELLS <<<"${MIC_TESTS_SHELLS:-busybox_ash dash}"

die() { echo "run.sh: $*" >&2; exit 2; }
[[ -r $MIC_RUN ]] || die "no mic-run.sh at $MIC_RUN (set MIC_RUN=)"
[[ -r $LOOP_SRC && -r $SPK_SRC ]] || die "tone files missing under artifacts/"
command -v busybox >/dev/null || die "busybox needed"
command -v dash >/dev/null || die "dash needed"

tmp=$(mktemp -d "${TMPDIR:-/tmp}/mic-harness-tests.XXXXXX")
cleanup_tmp() {
	# no stub process may outlive the tests
	pkill -f "$tmp" 2>/dev/null
	rm -rf "$tmp"
}
trap cleanup_tmp EXIT
pass=0
fails=0
ok() { pass=$((pass + 1)); echo "  ok   $*"; }
bad() { fails=$((fails + 1)); echo "  FAIL $*"; }
check() { # description command...
	local d=$1
	shift
	if "$@"; then ok "$d"; else bad "$d"; fi
}

# ---------------------------------------------------------------- fake phone
# mkcase NAME -> $tmp/NAME/root (fake tree) and $tmp/NAME/dir (mic-run.sh + tone copies)
mkcase() {
	local c=$tmp/$1 r
	r=$c/root
	mkdir -p "$r/proc/asound/card0/pcm1c/sub0" "$r/proc/asound/card0/pcm0p/sub0" \
		"$r/sys/kernel/debug/regmap/spi0.0-cs47l35_16bit" "$r/sys/kernel/debug/regulator" \
		"$r/sys/class/power_supply/qcom-qg" "$r/dev/snd" "$r/tmp" "$c/dir"
	touch "$r/.mic-run-fake-tree" "$r/dev/snd/controlC0" "$r/dev/snd/pcmC0D0p" "$r/dev/snd/pcmC0D1c"
	ln -s /proc/uptime "$r/proc/uptime"
	cat >"$r/proc/asound/cards" <<-'EOF'
	 0 [rivercs47l35   ]: river-cs47l35 - rivercs47l35
	                      rivercs47l35
	EOF
	cat >"$r/proc/asound/pcm" <<-'EOF'
	00-00: MultiMedia1 (*) :  : playback 1
	00-01: MultiMedia2 (*) :  : capture 1
	00-10: MultiMedia10 (*) :  : playback 1
	EOF
	echo closed >"$r/proc/asound/card0/pcm1c/sub0/status"
	cat >"$r/proc/interrupts" <<-'EOF'
	           CPU0       CPU1
	 46:          0          0  msmgpio  46 Edge      madera
	 95:          0          0  msmgpio  63 Edge      cs35l41
	EOF
	local reg
	for reg in 0200:0006 0213:0444 0218:816c 0219:816c 021c:0022 021e:0022 02c8:0000 0300:0000 \
		0301:0000 0310:8080 0311:0180 0314:0080 0315:0180 0318:8080 0319:0180 031c:8080 031d:0180 \
		05f6:0000 05f8:0000; do
		echo "${reg%%:*}: ${reg#*:}"
	done >"$r/sys/kernel/debug/regmap/spi0.0-cs47l35_16bit/registers"
	cat >"$r/sys/kernel/debug/regulator/regulator_summary" <<-'EOF'
	 regulator                      use open bypass  opmode voltage current     min     max
	 MICVDD                           0    1      1 unknown  1800mV     0mA  2800mV  2800mV
	    cs47l35-codec-MICVDD                                   0mA     0mV     0mV
	EOF
	echo 3980000 >"$r/sys/class/power_supply/qcom-qg/voltage_now"
	echo "[    1.000000] Booting Linux" >"$r/dmesg.txt"
	cp "$here/fake-controls.db" "$r/amixer.db"
	cp "$MIC_RUN" "$c/dir/mic-run.sh"
	cp "$LOOP_SRC" "$SPK_SRC" "$c/dir/"
	chmod u+w "$c/dir/"*  # the artifacts are read-only; these are copies
	mkdir -p "$r/proc/sys/kernel"
	echo "${STUB_KREL:-7.1.3-river24-g0123456789ab}" >"$r/proc/sys/kernel/osrelease"
}
# mic SHELL CASE ARGS... -> runs mic-run.sh, sets $rc
mic() {
	local sh=$1 c=$tmp/$2
	shift 2
	local -a cmd
	read -r -a cmd <<<"${sh//_/ }"
	ROOT=$c/root PATH="$STUBS:$PATH" "${cmd[@]}" "$c/dir/mic-run.sh" "$@" >"$c/out.txt" 2>&1
	rc=$?
}
# stage CASE RUNID -> a run folder staged as the driver does (only files/, mode 755/644)
stage() {
	local d=$tmp/$1/root/tmp/rmic/$2/files
	mkdir -p "$d"
	chmod 755 "$tmp/$1/root/tmp/rmic" "$tmp/$1/root/tmp/rmic/$2" "$d"
	cp "$tmp/$1/dir/mic-run.sh" "$LOOP_SRC" "$SPK_SRC" "$d/"
	chmod 644 "$d/"*
}
# mic_staged SHELL CASE MODE RUNID ARGS... -> runs the staged copy, sets $rc
mic_staged() {
	local sh=$1 c=$tmp/$2 m=$3 id=$4
	shift 4
	local -a cmd
	read -r -a cmd <<<"${sh//_/ }"
	ROOT=$c/root PATH="$STUBS:$PATH" "${cmd[@]}" "$c/root/tmp/rmic/$id/files/mic-run.sh" "$m" "$id" "$@" >"$c/out.txt" 2>&1
	rc=$?
}
# first N csets after a marker line in amixer.calls, joined with |
csets_after() { # case marker n
	awk -v mk="$2" -v n="$3" '$0 == mk { f = 1; next } f && / cset / { sub(/.* cset name=/, ""); k++; if (k <= n) s = s $0 "|" } END { print s }' "$tmp/$1/root/amixer.calls"
}
status_of() { cat "$tmp/$1/root/tmp/rmic/$2/status" 2>/dev/null; }
dbval() { awk -F'|' -v n="$2" '$1 == n { print $6 }' "$tmp/$1/root/amixer.db"; }
# the mixer is quiet: every route None, bias off, PGA 0, speaker at its floor
quiet() {
	local c=$1 n v bad=0
	while IFS='=' read -r n v; do
		[[ $(dbval "$c" "$n") == "$v" ]] || { echo "    $n = $(dbval "$c" "$n"), want $v"; bad=1; }
	done <<-'EOF'
	SPK Analog PCM Volume=0
	SPK Digital PCM Volume=577
	AIF1TX1 Input 1=None
	LHPF1 Input 1=None
	LHPF1 Input 2=None
	SLIMTX1 Input 1=None
	SLIMTX2 Input 1=None
	SLIMBUS_0_RX Audio Mixer MultiMedia1=off
	Test MICBIAS1A Force Switch=off
	Test MICBIAS1B Force Switch=off
	Test MICBIAS2A Force Switch=off
	Test MICBIAS2B Force Switch=off
	Test GPSW Force Switch=off
	IN1L Volume=0
	IN1R Volume=0
	IN2L Volume=0
	IN2R Volume=0
	EOF
	return $bad
}
# manifest rows complete, names unique and safe, sizes as expected, END count right
manifest_ok() { # case runid expected-takes
	local m=$tmp/$1/root/tmp/rmic/$2/manifest.tsv
	[[ -f $m ]] || { echo "    no manifest"; return 1; }
	awk -F'\t' -v want="$3" -v dir="${m%/*}" '
		/^#/ { next }
		$1 == "sha256" { sums++; next }
		$1 == "END" { endn = $2; next }
		{
			rows++
			if (NF != 21) { print "    row " $1 ": " NF " fields"; bad = 1 }
			for (i = 1; i <= NF; i++) if ($i == "") { print "    row " $1 ": field " i " empty"; bad = 1 }
			if ($1 !~ /^[a-z0-9_-]+$/) { print "    bad name " $1; bad = 1 }
			if (seen[$1]++) { print "    duplicate " $1; bad = 1 }
			if ($9 != $10) { print "    " $1 ": bytes " $9 " != " $10; bad = 1 }
			if ($11 != 0 || $13 != 1) { print "    " $1 ": arecord rc " $11 " running " $13; bad = 1 }
		}
		END {
			if (rows != want) { print "    rows " rows ", want " want; bad = 1 }
			if (endn != want) { print "    END " endn ", want " want; bad = 1 }
			if (sums != want) { print "    sha256 rows " sums ", want " want; bad = 1 }
			exit bad
		}' "$m" || return 1
	(cd "${m%/*}" && sha256sum -c --quiet SHA256SUMS) || return 1
	local f
	for f in "${m%/*}"/*.wav; do [[ $(basename "$f") =~ ^[a-z0-9_-]+\.wav$ ]] || { echo "    bad file $f"; return 1; }; done
}
no_strays() { ! pgrep -f "$tmp/$1/root/tmp/rmic/$2" >/dev/null; }
wait_file_grep() { # max-seconds file pattern
	local i
	for ((i = 0; i < $1 * 10; i++)); do
		grep -q -- "$3" "$2" 2>/dev/null && return 0
		sleep 0.1
	done
	return 1
}

# ---------------------------------------------------------------- part 1: mic-run.sh
for sh in "${SHELLS[@]}"; do
	echo "== mic-run.sh under ${sh//_/ }"
	s=${sh%%_*}
	check "lint (${sh//_/ } -n)" bash -c "${sh//_/ } -n '$MIC_RUN'"

	c=$s-self
	mkcase $c
	mic "$sh" $c selftest st1
	check "selftest rc 0" test $rc = 0
	check "selftest status DONE" grep -q '^state=DONE .*rc=0' <<<"$(status_of $c st1)"
	check "selftest report OK" grep -q '^SELFTEST OK' "$tmp/$c/root/tmp/rmic/st1/selftest.txt"
	check "selftest wrote nothing to the mixer" bash -c "! grep -q cset '$tmp/$c/root/amixer.calls'"
	mic "$sh" $c selftest st1
	check "existing run dir refused (rc 5)" test $rc = 5
	mic "$sh" $c selftest 'Bad/Id'
	check "bad run id refused (rc 5)" test $rc = 5
	mic "$sh" $c selftest st2 krel='*river99*'
	check "wrong kernel refused (rc 8)" test $rc = 8

	c=$s-env
	mkcase $c
	STUB_FUSER_BUSY=1 mic "$sh" $c selftest e1
	check "/dev/snd in use refused (rc 9)" test $rc = 9
	echo 3600000 >"$tmp/$c/root/sys/class/power_supply/qcom-qg/voltage_now"
	mic "$sh" $c selftest e2
	check "battery below floor refused (rc 12)" test $rc = 12
	echo 3980000 >"$tmp/$c/root/sys/class/power_supply/qcom-qg/voltage_now"
	mv "$tmp/$c/root/sys/kernel/debug/regmap/spi0.0-cs47l35_16bit" "$tmp/$c/root/sys/kernel/debug/regmap/x"
	mic "$sh" $c selftest e3
	check "regmap registers missing (rc 6)" test $rc = 6
	mv "$tmp/$c/root/sys/kernel/debug/regmap/x" "$tmp/$c/root/sys/kernel/debug/regmap/spi0.0-cs47l35_16bit"
	sed -i 's/MICVDD/MICXXX/' "$tmp/$c/root/sys/kernel/debug/regulator/regulator_summary"
	mic "$sh" $c selftest e4
	check "MICVDD missing (rc 7)" test $rc = 7
	sed -i 's/MICXXX/MICVDD/' "$tmp/$c/root/sys/kernel/debug/regulator/regulator_summary"
	sed -i 's/MultiMedia2/MultiMediaX/' "$tmp/$c/root/proc/asound/pcm"
	mic "$sh" $c selftest e5
	check "capture PCM missing (rc 10)" test $rc = 10
	sed -i 's/MultiMediaX/MultiMedia2/' "$tmp/$c/root/proc/asound/pcm"
	printf 'x' >>"$tmp/$c/dir/spk-997-m20-2s.wav"
	mic "$sh" $c selftest e6
	check "test file sum mismatch (rc 13)" test $rc = 13
	cp "$SPK_SRC" "$tmp/$c/dir/"
	chmod u+w "$tmp/$c/dir/"*
	sed -i '/^Test GPSW/d' "$tmp/$c/root/amixer.db"
	mic "$sh" $c selftest e7
	check "missing force switch fails selftest (rc 2)" test $rc = 2
	check "  ... and is named in selftest.txt" grep -q "MISSING 'Test GPSW Force Switch'" "$tmp/$c/root/tmp/rmic/e7/selftest.txt"
	cp "$here/fake-controls.db" "$tmp/$c/root/amixer.db"
	sed -i 's/^SPK Digital PCM Volume|INTEGER|0|817|/SPK Digital PCM Volume|INTEGER|0|913|/' "$tmp/$c/root/amixer.db"
	mic "$sh" $c selftest e9
	check "speaker cap not in place (max 913, not 817) fails selftest (rc 2)" test $rc = 2
	check "  ... and is named in selftest.txt" grep -q "^CAP 'SPK Digital PCM Volume' max=913" "$tmp/$c/root/tmp/rmic/e9/selftest.txt"
	cp "$here/fake-controls.db" "$tmp/$c/root/amixer.db"
	sed -i 's/^IN2R Volume|INTEGER|0|18|/IN2R Volume|INTEGER|0|31|/' "$tmp/$c/root/amixer.db"
	mic "$sh" $c selftest e10
	check "PGA cap not in place (max 31, not 18) fails selftest (rc 2)" test $rc = 2
	cp "$here/fake-controls.db" "$tmp/$c/root/amixer.db"
	mic "$sh" $c matrix e11 inputs=IN1L:C
	check "unknown input token refused (rc 1)" test $rc = 1
	mic "$sh" $c matrix e12 sets=none,1c
	check "unknown bias set token refused (rc 1)" test $rc = 1
	mic "$sh" $c matrix e13 inputs=IN1L:A,,IN2L
	check "empty input token refused (rc 1)" test $rc = 1
	check "  ... before any mixer write" bash -c "! grep -q cset '$tmp/$c/root/amixer.calls'"
	rm "$tmp/$c/root/.mic-run-fake-tree"
	mic "$sh" $c selftest e8
	check "ROOT without the fake-tree marker refused (rc 15)" test $rc = 15

	# control table, through the functions themselves
	c=$s-cs
	mkcase $c
	mkdir -p "$tmp/$c/rd"
	cs_try() { # expected-rc name value
		local -a cmd
		read -r -a cmd <<<"${sh//_/ }"
		ROOT=$tmp/$c/root PATH="$STUBS:$PATH" MIC_RUN_LIB=1 "${cmd[@]}" -c \
			'. "$1"; RUNDIR=$2; LOG=$2/log.txt; CARD=0; cs "$3" "$4"' sh "$tmp/$c/dir/mic-run.sh" "$tmp/$c/rd" "$2" "$3" \
			>/dev/null 2>&1
		test $? = "$1"
	}
	check "unknown control refused" cs_try 2 'Bogus Control' on
	check "  ... without calling amixer" bash -c "! grep -q 'Bogus' '$tmp/$c/root/amixer.calls' 2>/dev/null"
	check "IN1 Mode Digital refused" cs_try 2 'IN1 Mode' Digital
	check "IN2 Mode Digital refused" cs_try 2 'IN2 Mode' Digital
	check "  ... without calling amixer" bash -c "! grep -q 'Digital' '$tmp/$c/root/amixer.calls' 2>/dev/null"
	check "PGA 13 refused" cs_try 2 'IN1L Volume' 13
	check "SPK Digital 818 refused" cs_try 2 'SPK Digital PCM Volume' 818
	check "SPK Analog 9 refused" cs_try 2 'SPK Analog PCM Volume' 9
	check "HPOUT1L Input 1 = SLIMRX1 refused" cs_try 2 'HPOUT1L Input 1' SLIMRX1
	check "PGA 12 accepted and read back" cs_try 0 'IN1L Volume' 12
	check "  ... and set" test "$(dbval $c 'IN1L Volume')" = 12
	check "bytes accepted" cs_try 0 'LHPF1 Coefficients' 0xf0,0xc4
	check "MultiMedia2 mixer '1' accepted as on" cs_try 0 'MultiMedia2 Mixer SLIMBUS_0_TX' 1
	STUB_AMIXER_LIE='IN2L Volume' check "read-back mismatch fails" cs_try 2 'IN2L Volume' 5
	unset STUB_AMIXER_LIE

	c=$s-loop
	mkcase $c
	mic "$sh" $c loopdigital lp1
	check "loopdigital rc 0" test $rc = 0
	check "loopdigital status DONE" grep -q '^state=DONE .*rc=0' <<<"$(status_of $c lp1)"
	check "loopdigital manifest complete" manifest_ok $c lp1 1
	check "loopdigital played the loop file once" test "$(grep -c sine997 "$tmp/$c/root/aplay.calls")" = 1
	check "loopdigital left the mixer quiet" quiet $c
	check "manifest check passes" python3 -I "$repo/scripts/mic-manifest-check.py" -q "$tmp/$c/root/tmp/rmic/lp1"
	check "  ... played the copy in the run folder (files/)" grep -q "/tmp/rmic/lp1/files/sine997" "$tmp/$c/root/aplay.calls"

	c=$s-stg
	mkcase $c
	stage $c sg1
	mic_staged "$sh" $c loopdigital sg1
	check "staged run folder (only files/): loopdigital rc 0" test $rc = 0
	check "  ... played the staged copy" grep -q "/tmp/rmic/sg1/files/sine997" "$tmp/$c/root/aplay.calls"
	mic_staged "$sh" $c loopdigital sg1
	check "  ... a used staged folder is refused (rc 5)" test $rc = 5
	stage $c sg2
	chmod g+w "$tmp/$c/root/tmp/rmic/sg2/files/spk-997-m20-2s.wav"
	mic_staged "$sh" $c selftest sg2
	check "staged file group-writable refused (rc 5)" test $rc = 5
	stage $c sg3
	chmod o+w "$tmp/$c/root/tmp/rmic/sg3"
	mic_staged "$sh" $c selftest sg3
	check "staged run folder other-writable refused (rc 5)" test $rc = 5
	chmod 775 "$tmp/$c/root/tmp/rmic"
	mic "$sh" $c selftest sg4
	check "group-writable /tmp/rmic refused (rc 5)" test $rc = 5

	c=$s-mx
	mkcase $c
	mic "$sh" $c matrix mx1 inputs=IN1L:A,IN2L,IN1L:B sets=none,1a,all,stock
	check "matrix subset rc 0" test $rc = 0
	check "matrix manifest complete (11 takes)" manifest_ok $c mx1 11
	check "matrix status DONE step 11/11" grep -q '^state=DONE step=11/11 .*rc=0' <<<"$(status_of $c mx1)"
	m=$tmp/$c/root/tmp/rmic/mx1/manifest.tsv
	check "toggle takes carry t_on ~1000 ms and t_off ~3000 ms" \
		awk -F'\t' '$4 == "1a" || $4 == "all" { n++; if ($16 < 900 || $16 > 1500 || $17 < 2900 || $17 > 3500) bad = 1 } END { exit bad || n != 6 }' "$m"
	check "stock IN2L forces 2a+gpsw" grep -qP '^m\d+-in2l-stock\t.*\t2a\+gpsw\t' "$m"
	check "no stock take for IN1L:B" bash -c "! grep -q 'in1lb-stock' '$m'"
	check "registers and MICVDD recorded per take" awk -F'\t' '!/^#|^sha256|^END/ { if ($20 !~ /^0200: / || $21 !~ /MICVDD/) bad = 1 } END { exit bad }' "$m"
	check "bias forced on and off through the table" grep -q "cset name=Test MICBIAS1A Force Switch on" "$tmp/$c/root/amixer.calls"
	check "matrix left the mixer quiet" quiet $c
	check "manifest check passes" python3 -I "$repo/scripts/mic-manifest-check.py" -q "$tmp/$c/root/tmp/rmic/mx1"
	check "analysis runs on the matrix run" bash -c "python3 -I '$repo/scripts/mic-analyse.py' '$tmp/$c/root/tmp/rmic/mx1' -o '$tmp/$c/an-mx1' >/dev/null"

	c=$s-late
	mkcase $c
	STUB_ARECORD_DELAY=0.5 mic "$sh" $c matrix lt1 inputs=IN1L:A sets=1a
	check "capture starting 0.5 s after launch: rc 0" test $rc = 0
	check "  ... t_on/t_off are file times (~1000/~3000 ms after the first frame)" \
		awk -F'\t' '$1 == "m01-in1la-1a" { n++; if ($16 < 950 || $16 > 1250 || $17 < 2950 || $17 > 3250) bad = 1 } END { exit bad || n != 1 }' \
		"$tmp/$c/root/tmp/rmic/lt1/manifest.tsv"
	check "  ... first frame logged about 500 ms after launch" \
		grep -qE 'first frame (4[0-9]{2}|5[0-9]{2}|6[0-9]{2}) ms after launch' "$tmp/$c/root/tmp/rmic/lt1/log.txt"

	c=$s-pw
	mkcase $c
	STUB_FUSER_BUSY_FROM=3 mic "$sh" $c matrix pw1 inputs=IN1L:A sets=none,1a
	check "/dev/snd taken between takes (PipeWire back): rc 9" test $rc = 9
	check "  ... status FAIL rc=9 at take 2" grep -q '^state=FAIL step=2/2 .*rc=9' <<<"$(status_of $c pw1)"
	check "  ... take 1 complete in the manifest, no take 2" \
		bash -c "grep -q '^m01-in1la-none' '$tmp/$c/root/tmp/rmic/pw1/manifest.tsv' && ! grep -q '^m02' '$tmp/$c/root/tmp/rmic/pw1/manifest.tsv'"
	check "  ... mixer quiet" quiet $c

	c=$s-ac
	mkcase $c
	mic "$sh" $c acoustic ac1 inputs=IN2L spkdig=721 spkana=8
	check "acoustic rc 0" test $rc = 0
	check "acoustic manifest complete (4 takes)" manifest_ok $c ac1 4
	m=$tmp/$c/root/tmp/rmic/ac1/manifest.tsv
	check "acoustic takes: control, stock, off, amp None" \
		bash -c "cut -f1 '$m' | grep -E '^a0' | tr '\n' ' ' | grep -qx 'a01-in1lb-none a02-in2l-stock a03-in2l-none a04-in2l-stock-ampnone '"
	check "speaker set to 721/8 during the run" grep -q "cset name=SPK Digital PCM Volume 721" "$tmp/$c/root/amixer.calls"
	check "amp route None for the ampnone take (and LHPF1 for the others)" awk '
		/# take a03/ { a = 1 } /# take a04/ { a = 0; b = 1 }
		a && /cs AIF1TX1 Input 1 = None/ { none = 1 }
		/# take a02/ { c = 1 } /# take a03/ { c = 0 }
		c && /cs AIF1TX1 Input 1 = LHPF1/ { lhpf = 1 }
		END { exit !(b && none && lhpf) }' "$tmp/$c/root/tmp/rmic/ac1/controls.log"
	check "acoustic left the mixer quiet" quiet $c
	check "manifest check passes" python3 -I "$repo/scripts/mic-manifest-check.py" -q "$tmp/$c/root/tmp/rmic/ac1"
	check "analysis runs on the acoustic run" bash -c "python3 -I '$repo/scripts/mic-analyse.py' '$tmp/$c/root/tmp/rmic/ac1' -o '$tmp/$c/an-ac1' >/dev/null"
	mic "$sh" $c acoustic ac2 spkdig=900
	check "spkdig over the cap refused (rc 1)" test $rc = 1

	c=$s-amp
	mkcase $c
	STUB_AMP_IRQ_BUMP=1 mic "$sh" $c acoustic irq1 inputs=IN2L
	check "amp IRQ change aborts (rc 4)" test $rc = 4
	check "  ... status FAIL rc=4" grep -q '^state=FAIL .*rc=4' <<<"$(status_of $c irq1)"
	check "  ... mixer quiet" quiet $c
	check "  ... manifest check fails" bash -c "! python3 -I '$repo/scripts/mic-manifest-check.py' '$tmp/$c/root/tmp/rmic/irq1' >/dev/null"
	mkcase $c-d
	STUB_DMESG_ERR=1 mic "$sh" $c-d acoustic dm1 inputs=IN2L
	check "cs35l41 dmesg error aborts (rc 4)" test $rc = 4
	check "  ... mixer quiet" quiet $c-d
	mkcase $c-r
	STUB_DMESG_ROTATE=1 mic "$sh" $c-r acoustic dr1 inputs=IN1L:B
	check "cs35l41 error with a full ring buffer (line count unchanged) aborts (rc 4)" test $rc = 4
	check "  ... mixer quiet" quiet $c-r
	mkcase $c-i
	STUB_DMESG_LINE='[  99.500000] i2c_qup 78b6000.i2c: 1-0040: transfer timeout' mic "$sh" $c-i acoustic di1 inputs=IN1L:B
	check "i2c timeout at the amp's address aborts (rc 4)" test $rc = 4
	mkcase $c-a
	STUB_DMESG_LINE='[  99.500000] msm-pcm-routing: ASoC: error at soc_component_read: -5' mic "$sh" $c-a acoustic da1 inputs=IN1L:B
	check "ASoC error aborts (rc 4)" test $rc = 4
	mkcase $c-o
	printf '%s\n' '[    0.500000] cs35l41 1-0040: Amp short error' '[    1.000000] Booting Linux' >"$tmp/$c-o/root/dmesg.txt"
	STUB_DMESG_LINE='[  99.500000] cs35l41 1-0040: Firmware loaded' mic "$sh" $c-o acoustic do1 inputs=IN1L:B
	check "an amp error from before the burst and a harmless new amp line: rc 0" test $rc = 0
	mkcase $c-u
	echo 'Booting Linux (no timestamps)' >"$tmp/$c-u/root/dmesg.txt"
	mic "$sh" $c-u acoustic du1 inputs=IN1L:B
	check "kernel log without timestamps refused (rc 4)" test $rc = 4
	check "  ... before the speaker was set up" bash -c "! grep -q 'cset name=SPK Analog PCM Volume 8' '$tmp/$c-u/root/amixer.calls'"
	mkcase $c-n
	sed -i '/cs35l41/d' "$tmp/$c-n/root/proc/interrupts"
	mic "$sh" $c-n acoustic ni1
	check "no amp IRQ line refused (rc 16)" test $rc = 16

	c=$s-fail
	mkcase $c
	STUB_ARECORD_FAIL=1 mic "$sh" $c matrix f1 inputs=IN1L:A sets=1a
	check "arecord failure (rc 3)" test $rc = 3
	check "  ... status FAIL rc=3" grep -q '^state=FAIL .*rc=3' <<<"$(status_of $c f1)"
	check "  ... cleanup ran: mixer quiet" quiet $c
	check "  ... final state written" test -s "$tmp/$c/root/tmp/rmic/f1/final-state.txt"
	check "  ... failed take still has a manifest row" grep -q '^m01-in1la-1a' "$tmp/$c/root/tmp/rmic/f1/manifest.tsv"
	mkcase $c-s
	STUB_ARECORD_STALL=1 mic "$sh" $c-s matrix f2 inputs=IN1L:A sets=none
	check "capture never RUNNING (rc 3)" test $rc = 3
	check "  ... mixer quiet" quiet $c-s
	check "  ... no stray recorder" no_strays $c-s f2
	mkcase $c-short
	STUB_ARECORD_SHORT=1 mic "$sh" $c-short loopdigital f3
	check "short capture file (rc 3)" test $rc = 3
	mkcase $c-p
	STUB_APLAY_FAIL=1 mic "$sh" $c-p loopdigital f4
	check "aplay failure (rc 14)" test $rc = 14
	check "  ... mixer quiet" quiet $c-p

	c=$s-term
	mkcase $c
	read -r -a cmd <<<"${sh//_/ }"
	ROOT=$tmp/$c/root PATH="$STUBS:$PATH" "${cmd[@]}" "$tmp/$c/dir/mic-run.sh" matrix t1 inputs=IN1L:A,IN2L sets=1a \
		>"$tmp/$c/out.txt" 2>&1 &
	pid=$!
	wait_file_grep 15 "$tmp/$c/root/tmp/rmic/t1/status" 'step=2/2' || bad "status never reached step 2"
	sleep 1.5
	kill -TERM $pid
	wait $pid
	rc=$?
	check "SIGTERM mid-take: rc 20" test $rc = 20
	check "  ... status FAIL rc=20" grep -q '^state=FAIL .*rc=20' <<<"$(status_of $c t1)"
	check "  ... mixer quiet" quiet $c
	check "  ... no stray recorder" no_strays $c t1
	mic "$sh" $c cleanup t1
	check "ExecStopPost cleanup after it: rc 0" test $rc = 0
	mic "$sh" $c cleanup t1
	check "  ... and again (idempotent): rc 0" test $rc = 0
	check "  ... status left as FAIL rc=20" grep -q '^state=FAIL .*rc=20' <<<"$(status_of $c t1)"

	c=$s-kill
	mkcase $c
	ROOT=$tmp/$c/root PATH="$STUBS:$PATH" "${cmd[@]}" "$tmp/$c/dir/mic-run.sh" matrix k1 inputs=IN2L sets=stock \
		>"$tmp/$c/out.txt" 2>&1 &
	pid=$!
	wait_file_grep 15 "$tmp/$c/root/tmp/rmic/k1/status" 'step=1/1' || bad "status never reached step 1"
	sleep 1
	kill -KILL $pid
	wait $pid 2>/dev/null
	sleep 1.5
	check "SIGKILL: recorder still running before cleanup" bash -c "pgrep -f '$tmp/$c/root/tmp/rmic/k1' >/dev/null"
	mic "$sh" $c cleanup k1
	check "cleanup after SIGKILL: rc 0" test $rc = 0
	sleep 0.5
	check "  ... killed the orphaned recorder" no_strays $c k1
	check "  ... mixer quiet (stock bias off)" quiet $c
	check "  ... status FAIL note=killed" grep -q '^state=FAIL .*note=killed' <<<"$(status_of $c k1)"
	check "  ... manifest check fails (no END)" bash -c "! python3 -I '$repo/scripts/mic-manifest-check.py' '$tmp/$c/root/tmp/rmic/k1' >/dev/null"

	c=$s-termac
	mkcase $c
	ROOT=$tmp/$c/root PATH="$STUBS:$PATH" "${cmd[@]}" "$tmp/$c/dir/mic-run.sh" acoustic ta1 inputs=IN1L:B \
		>"$tmp/$c/out.txt" 2>&1 &
	pid=$!
	wait_file_grep 15 "$tmp/$c/root/tmp/rmic/ta1/status" 'step=1/1' || bad "status never reached step 1"
	sleep 2
	echo '### TERM' >>"$tmp/$c/root/amixer.calls"
	kill -TERM $pid
	wait $pid
	rc=$?
	check "SIGTERM during a speaker burst: rc 20" test $rc = 20
	got=$(csets_after $c '### TERM' 3)
	check "  ... first writes: SPK Analog 0, SPK Digital 577, AIF1TX1 None (got '$got')" \
		test "$got" = 'SPK Analog PCM Volume 0|SPK Digital PCM Volume 577|AIF1TX1 Input 1 None|'
	check "  ... no stray recorder or player" no_strays $c ta1
	check "  ... mixer quiet" quiet $c

	c=$s-stuck
	mkcase $c
	ROOT=$tmp/$c/root PATH="$STUBS:$PATH" STUB_ARECORD_STUCK=1 "${cmd[@]}" "$tmp/$c/dir/mic-run.sh" matrix sk1 inputs=IN1L:A sets=none \
		>"$tmp/$c/out.txt" 2>&1 &
	pid=$!
	wait_file_grep 15 "$tmp/$c/root/tmp/rmic/sk1/status" 'step=1/1' || bad "status never reached step 1"
	sleep 1
	t0=$(date +%s)
	kill -TERM $pid
	wait $pid
	rc=$?
	el=$(($(date +%s) - t0))
	check "recorder ignoring TERM: the runner still ends (rc 20) within 15 s (took $el s)" test $rc = 20 -a $el -le 15
	check "  ... the recorder was KILLed (no stray)" no_strays $c sk1
	check "  ... mixer quiet" quiet $c
done

if [[ -n ${MIC_TESTS_FULL:-} ]]; then
	echo "== full matrix under dash (40 takes)"
	c=full
	mkcase $c
	mic dash $c matrix full1
	check "full matrix rc 0" test $rc = 0
	check "full matrix manifest complete (40 takes)" manifest_ok $c full1 40
	check "full matrix left the mixer quiet" quiet $c
fi

# ---------------------------------------------------------------- part 2: desktop driver
echo "== river-mic-harness.sh against a fake ssh"
c=drv
mkcase $c
mkdir -p "$tmp/$c/bin" "$tmp/$c/files" "$tmp/$c/out"
cp "$tmp/$c/dir/mic-run.sh" "$tmp/$c/files/"
printf '000000\n' >"$tmp/$c/pin"
chmod 600 "$tmp/$c/pin"
check "driver lint (bash -n)" bash -n "$repo/scripts/river-mic-harness.sh"
drv() {
	ROOT=$tmp/$c/root PATH="$here/fake-ssh:$STUBS:$PATH" MIC_HARNESS_RUN_BASE=$tmp/$c/root/tmp/rmic \
		MIC_HARNESS_PIN_FILE=$tmp/$c/pin MIC_HARNESS_PHONE_DIR=$tmp/$c/root/tmp/rmic-files \
		MIC_HARNESS_FILES=$tmp/$c/files MIC_HARNESS_POLL=0.5 \
		"$repo/scripts/river-mic-harness.sh" "$@" >"$tmp/$c/drv.txt" 2>&1
	rc=$?
}
drv loopdigital --runid dl1 --out "$tmp/$c/out/dl1"
check "driver loopdigital rc 0" test $rc = 0 || sed 's/^/    /' "$tmp/$c/drv.txt" | tail -20
check "  ... local copy with a complete manifest" test -f "$tmp/$c/out/dl1/manifest.tsv"
check "  ... analysis written" test -f "$tmp/$c/out/dl1/analysis/takes.tsv"
check "  ... the PIN never reached argv or the log" bash -c "! grep -q 000000 '$tmp/$c/drv.txt' '$tmp/$c/root/systemd-run.calls' 2>/dev/null"
check "  ... started through systemd-run with RuntimeMaxSec and ExecStopPost" \
	grep -q -- '--unit=rmic-dl1 --collect -p RuntimeMaxSec=.* -p ExecStopPost=/bin/sh .*/mic-run.sh cleanup dl1' "$tmp/$c/root/systemd-run.calls"
check "  ... with TimeoutStopSec=60" grep -q -- '--unit=rmic-dl1 .*-p TimeoutStopSec=60 ' "$tmp/$c/root/systemd-run.calls"
check "  ... running the staged copy in the run folder (main and ExecStopPost)" \
	grep -q -- "ExecStopPost=/bin/sh $tmp/$c/root/tmp/rmic/dl1/files/mic-run.sh cleanup dl1 /bin/sh $tmp/$c/root/tmp/rmic/dl1/files/mic-run.sh loopdigital dl1" "$tmp/$c/root/systemd-run.calls"
check "  ... the fetched folder holds the copies that ran (files/, sums as pushed)" \
	bash -c "cd '$tmp/$c/out/dl1/files' && [[ \$(sha256sum mic-run.sh | cut -d' ' -f1) == \$(sha256sum '$tmp/$c/files/mic-run.sh' | cut -d' ' -f1) ]]"
t0=$(date +%s)
STUB_UNIT_CRASH=1 drv matrix --runid dc1 --budget 300 --out "$tmp/$c/out/dc1" --args 'inputs=IN2L sets=none'
el=$(($(date +%s) - t0))
check "unit gone without a status: driver fails (rc != 0)" test $rc != 0
check "  ... early, not after budget + 30 s (took $el s)" test $el -le 30
check "  ... and says so" grep -q 'without a final status' "$tmp/$c/drv.txt"
STUB_SSH_FAIL_PATTERN='tar -C' drv loopdigital --runid dl2 --out "$tmp/$c/out/dl2"
check "fetch failing after DONE: driver fails" test $rc != 0
check "  ... leaves no local folder behind" test ! -e "$tmp/$c/out/dl2"
drv loopdigital --runid dl2 --fetch-only --out "$tmp/$c/out/dl2"
check "--fetch-only fetches the finished run again: rc 0" test $rc = 0 || sed 's/^/    /' "$tmp/$c/drv.txt" | tail -20
check "  ... with its analysis" test -f "$tmp/$c/out/dl2/analysis/takes.tsv"
check "  ... and started nothing" bash -c "[[ \$(grep -c 'rmic-dl2' '$tmp/$c/root/systemd-run.calls') == 1 ]]"
drv loopdigital --fetch-only --out "$tmp/$c/out/dl2b"
check "--fetch-only without --runid refused" test $rc != 0
STUB_SSH_FAIL_PATTERN='is-active' MIC_HARNESS_GONE_WAIT=3 drv loopdigital --runid dl3 --out "$tmp/$c/out/dl3"
check "ssh failing on is-active is not taken for 'unit gone': rc 0" test $rc = 0 || sed 's/^/    /' "$tmp/$c/drv.txt" | tail -20
check "  ... it waited and said so" grep -q 'unit not seen gone within 3 s' "$tmp/$c/drv.txt"
drv loopdigital --runid dl1 --out "$tmp/$c/out/dl1"
check "driver refuses an existing local folder" test $rc != 0
STUB_ARECORD_FAIL=1 drv matrix --runid df1 --out "$tmp/$c/out/df1" --args 'inputs=IN2L sets=none'
check "driver reports a failed run (rc != 0)" test $rc != 0
check "  ... and fetched its logs" test -f "$tmp/$c/out/df1/log.txt"
check "  ... and stopped the unit" grep -q 'stop rmic-df1' "$tmp/$c/root/systemctl.calls"

# ---------------------------------------------------------------- part 3: analysis
echo "== analysis (test_analyse.py)"
if python3 -I "$here/test_analyse.py"; then ok "test_analyse.py"; else bad "test_analyse.py"; fi

echo
echo "mic-harness tests: $pass passed, $fails failed"
[[ $fails == 0 ]]
