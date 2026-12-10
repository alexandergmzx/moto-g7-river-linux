# Building the touch module on the phone

River's replacement screen uses a Himax HX83112A touch controller, which the Nura v26.12
kernel's `himax_hx83112b` driver rejects. Fix 4 replaces the driver with a patched
out-of-tree build and swaps the device tree. This guide covers the module build, done on the
phone itself on 2026-12-09 because the PC had no matching clang. It works for any small
out-of-tree module against the running Nura kernel. The device tree half, the test history
and the undo steps are in [fixes/README.md](../../devices/river/fixes/README.md) (fix 4).

This module is a stopgap. Luca Weiss posted an upstream HX83112A series (binding acked,
driver unanswered as of 2026-12-10); the route upstream is testing that series, see
`docs/upstream/kernel.md`.

## Prerequisites

- SSH to the phone ([shell-without-touch.md](shell-without-touch.md)) and internet on it
  (Wi-Fi or mobile data).
- About 2 GB free on the phone (the unpacked source is 1.7 GB).
- The sources from this repo: `devices/river/fixes/touch/himax_hx83112b.c` (patched) and
  `devices/river/fixes/touch/Kbuild` (`obj-m += himax_hx83112b.o`).

## Steps (on the phone unless noted)

1. Look at what the running kernel was built with:

       cat /proc/version
       zcat /proc/config.gz | grep -E 'CONFIG_CC_VERSION_TEXT|CONFIG_PAHOLE_VERSION|CONFIG_MODVERSIONS|CONFIG_MODULE_SIG='
       modinfo -F vermagic himax_hx83112b

   On 2026-12-09: kernel `7.1.3-msm8953`, `Alpine clang version 23.1.6, LLD 23.1.6`,
   `CONFIG_PAHOLE_VERSION=132`, `# CONFIG_MODVERSIONS is not set`, `CONFIG_MODULE_SIG=y`,
   vermagic `7.1.3-msm8953 SMP preempt mod_unload aarch64`.

2. Install the toolchain. `pahole` is required, not optional (see "What can go wrong"):

       sudo apk add clang lld llvm make bc flex bison perl openssl-dev elfutils-dev \
           linux-headers findutils diffutils tar xz gzip build-base musl-dev binutils pahole

3. Get the kernel source of the running kernel. Nura builds from msm8953-mainline/linux; tag
   `v7.1.3-r0` matched kernel 7.1.3 (262 MB download):

       mkdir -p ~/kbuild && cd ~/kbuild
       wget -O src.tar.gz https://github.com/msm8953-mainline/linux/archive/refs/tags/v7.1.3-r0.tar.gz
       tar xzf src.tar.gz && rm src.tar.gz

   After a kernel upgrade, pick the tag that matches the new package version
   (`apk info -v linux-postmarketos-qcom-msm8953`). This mapping was not checked beyond 7.1.3.

4. Configure exactly like the running kernel and prepare for module builds:

       cd ~/kbuild/linux-7.1.3-r0
       zcat /proc/config.gz > .config
       make -s LLVM=1 olddefconfig
       zcat /proc/config.gz | diff - .config
       make -s LLVM=1 -j8 modules_prepare

   The `diff` should show only `CONFIG_CC_CAN_LINK=y` added. If it shows
   `CONFIG_PAHOLE_VERSION=0`, `pahole` is missing: install it and repeat this step.
   `modules_prepare` took about 30 s.

5. Copy the module source over (on the PC):

       scp -o UserKnownHostsFile=devices/river/.known_hosts \
           devices/river/fixes/touch/himax_hx83112b.c devices/river/fixes/touch/Kbuild \
           user@172.16.42.1:/tmp/

   Then on the phone: `mkdir -p ~/kbuild/himax && mv /tmp/himax_hx83112b.c /tmp/Kbuild ~/kbuild/himax/`.

6. Build:

       cd ~/kbuild/himax
       make -s -C ~/kbuild/linux-7.1.3-r0 LLVM=1 -j8 M=$PWD KBUILD_MODPOST_WARN=1 modules

   `KBUILD_MODPOST_WARN=1` is needed because there is no `Module.symvers` for the running
   kernel: modpost cannot see the kernel's exported symbols and would fail with
   `ERROR: modpost: "regmap_raw_read" [himax_hx83112b.ko] undefined!` (and 20 more, suppressed).
   With the flag these become warnings. With `CONFIG_MODVERSIONS` off, the kernel does not
   check symbol CRCs at load time, so this is safe as long as the symbols exist; check
   with `grep -E ' (regmap_raw_read|__dynamic_dev_dbg|dump_stack)$' /proc/kallsyms`.

7. Check the result before installing:

       modinfo himax_hx83112b.ko | grep -E 'vermagic|83112a'
       modinfo -F vermagic himax_hx83112b

   The two vermagic strings must be identical, and the aliases must include
   `of:N*T*Chimax,hx83112a` and `i2c:hx83112a`.

8. Install into `updates/`, which takes precedence over the in-tree module:

       K=$(uname -r)
       sudo install -Dm644 ~/kbuild/himax/himax_hx83112b.ko /lib/modules/$K/updates/himax_hx83112b.ko
       sudo depmod -a $K
       modinfo -n himax_hx83112b     # /lib/modules/7.1.3-msm8953/updates/himax_hx83112b.ko

9. Install the device tree from fix 4 if it is not in place yet (fixes/README.md), then
   reboot with the screen on.

10. Keep a copy: on the PC, `scp` the `.ko` to
    `artifacts/river/himax_hx83112b-7.1.3-msm8953.ko` and add its SHA-256 to
    `artifacts/SHA256SUMS` (the 2026-12-09 build is `f19f44ed…172860510`).

## Verify

    grep -E '^N: Name' /proc/bus/input/devices     # includes N: Name="Himax Touchscreen"
    grep hx83112a /proc/interrupts                 # count grows while touching
    lsmod | grep himax

On 2026-12-09: 1,246 positions in 45 s, X 16..1075, Y 586..2253, no checksum errors, and it
survived a reboot. The module is unsigned, so loading it taints the kernel; that is expected.

## What can go wrong

| What you see | Cause | What to do |
| --- | --- | --- |
| `clang: error: unable to execute command: posix_spawn failed: No such file or directory` at `HOSTCC scripts/basic/fixdep` | clang cannot link host programs: no libc development files / linker | `sudo apk add build-base musl-dev binutils` |
| `include/config/auto.conf: No such file or directory` | `olddefconfig` failed earlier | Fix the first error, rerun step 4 |
| `ERROR: modpost: "…" [himax_hx83112b.ko] undefined!` | No `Module.symvers` | Add `KBUILD_MODPOST_WARN=1` |
| `insmod: ERROR: could not insert module …: Invalid module format`; dmesg: `.gnu.linkonce.this_module section size must match the kernel's built struct module size at run time` | Built without `pahole` (`CONFIG_PAHOLE_VERSION=0`), so `struct module` came out a different size than in the running kernel | `sudo apk add pahole`, redo step 4, `make … M=$PWD clean`, rebuild |
| Module loads but no touch device; probe failed with `-ENXIO` | The touch part of this combined display/touch chip only answers while the panel is on, and the driver probed with the screen off | Turn the screen on, then `echo 0-0048 \| sudo tee /sys/bus/i2c/drivers/Himax-hx83112b-TS/bind` |
| No touch device and `lsmod` shows no `himax_hx83112b` | The stock module has no `himax,hx83112a` match, so only the one in `updates/` binds; it is missing or `depmod` was not run | `sudo depmod -a`, check `modinfo -n himax_hx83112b` |
| `Unknown product id: 83112a` | The device tree still says `himax,hx83112b` (test 1 in fix 4) | Install the fix 4 dtb |
| Touch gone after `apk upgrade` | A kernel package upgrade replaces `/boot` (the patched dtb) and the module no longer matches the new kernel | Do not upgrade the kernel package on river until ready to rebuild; then repeat steps 1 to 9 against the new version and re-apply the dtb |
