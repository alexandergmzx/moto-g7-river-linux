# River: Mobian on the microSD card (2026-12-24)

**State: started on the phone from the card on the first try, 2026-12-24** ([result](#first-start-2026-12-24)). The installed system (riverX12) is not changed by any step.
No text here is meant for submission. The kit is in `build/mobian/` (not in Git).

## What it is

| Part | Choice |
| --- | --- |
| Root | Debian trixie arm64 with Mobian's packages, 947 packages: Phosh 0.46.0, phoc 0.46.0, phrog 0.46.0 on greetd, systemd 257.13, ModemManager 1.24.0 |
| Kernel | riverX12 as installed, with its own modules. No Debian or Mobian kernel, no charger driver |
| Boot | a RAM image, started from fastboot through lk2nd. Nothing is flashed |
| Card | one ext4 partition, found by UUID on a disk that reports type `SD` |
| Internal storage | write-protected before the root is mounted; no `fstab` entry, hidden from the desktop |
| Way back | a restart, by hand or by the trial's 30-minute limit. It can stop once in Motorola's fastboot; the PC script then sends `fastboot reboot` (see [Way back](#way-back)) |
| Access | SSH over USB at the usual address, user `mobian`, public key only. The screen password is random, in a file that Git ignores |

apt checks the signatures of both repositories. The Mobian key was fetched from two of the project's hosts and was the same
file; it verified the signature of the `trixie` release file.

These packages are blocked, because they write to the internal storage or bring another kernel: `qcom-phone-utils`,
`droid-juicer`, `qbootctl`, `flash-kernel`, `u-boot-menu`, `fwupd`, `linux-image-*` and a few more. Mobian's usual way
to get firmware, `droid-juicer`, is therefore replaced by files copied from our own backups.

## Why Wi-Fi and the modem stayed off on 2026-12-17

Measured then: `wcnss` and `adsp` ran, `4080000.remoteproc` (the modem) stayed `offline`, no WLAN interface.

| Part | Cause | Evidence | Now |
| --- | --- | --- | --- |
| Wi-Fi | the file `WCNSS_qcom_wlan_nv.bin` was left out on purpose. The driver `wcnss_ctrl` stops when it cannot load it, before Wi-Fi is set up | list of copied files; `wcnss_download_nv()` in the kernel source. Its error line was not logged then, so this is read in source, not measured | the file from the root backup is at the path that the device tree names |
| Modem | `mba.mbn` and `modem.*` were not copied, and nothing starts this processor by itself (`auto_boot = false`). `rmtfs` has to start it, and it was not installed | same list; `qcom_q6v5_mss.c` and `rproc.c` of rmtfs | firmware copied from the backup of `modem_a`; `rmtfs` and `tqftpserv` installed and enabled |

Two details for river:

- Debian's `rmtfs` 1.1 has no option for slots and looks for `fsg`. A udev rule adds that name for `fsg_a`. It runs with `-r`:
  read in source, it opens the partitions read-only and keeps the modem's writes in memory.
- The modem asks `tqftpserv` for files that exist only on `persist`. A service mounts `persist` read-only without journal
  replay, copies them to memory and unmounts it. It refuses if `persist` is not write-protected. They never reach the card.

`pd-mapper` is neither in the kernel nor installed. The installed system has none either, and river's modem firmware has no
`.jsn` files for it to serve.

## Firmware on the card

60 files, each equal to its source in the backups by SHA-256: `adsp`, `wcnss`, `venus`, `modem`, `mba.mbn`, `a506_zap`
(from `modem_a`), `a530_pm4.fw`, `a530_pfp.fw`, `a530v3_gpmu.fw2` and `WCNSS_qcom_wlan_nv.bin` (from the root backup). The last
one is the only calibration file; it is part of the installed root. No `modemst`, `fsg` or `persist` content is in the image.

## Guards during the trial

- **Watchdog from the initramfs:** restarts the phone when nobody has fed it for 300 s. It outlives the change of root.
- **Trial guard:** feeds the watchdog every 15 s. It restarts at the end of the time, at an estimated rest voltage below
  3.70 V or above 45 °C, and powers off below 3.60 V. `river-trial 60` gives 60 more minutes.
- **All of these start in our initramfs or later.** Before that point (Motorola's fastboot, lk2nd, a kernel that hangs early)
  there is no timer and no battery guard; only the script on the PC watches.
- **Sleep is masked**, and the phone's event sounds are off (silent feedback profile).
- The first trials ran without charging. Since 2026-12-24 the card also starts with riverX15's kernel and [charges by itself](../../devices/river/approvals/mobian-charging.md#outcome).

## Checks done on the PC

| Check | Result |
| --- | --- |
| Packages | 947 installed, `dpkg --audit` clean, no blocked package present |
| Units and udev rules | `systemd-analyze verify` shows nothing for ours; 4 of 4 rule files pass |
| Root image | 3.4 GB, `e2fsck -fn` clean; owners, modes, set-uid and file capabilities spot-checked |
| Boot image | kernel, device tree and scripts equal their sources; UUID equals the root's |
| Initramfs parts | 16 checks: card found under both `mmcblk` numbers, internal storage refused even with the same UUID, write protection of the disk and its boot areas, watchdog, guard |
| `provision.sh` | 20 checks with a stand-in for SSH: refuses an unknown card, personal files, a mounted card, a loaded charging test, and writing without a verified backup; reports a failed check or growth; writes again after a cut write |
| `start.sh` | 9 checks with stand-ins for SSH and fastboot: each failed step, a restart that stops in fastboot, a kernel that hangs |
| Growing the root | a copy of the real image grown to 118 GiB, `e2fsck -fn` clean |

The PC tests do not show that the root starts on the phone. The udev rules' effect, `rmtfs` with the added name and the
screen login are assumed until the first boot.

## Order of work

From the PC, cable and card in, riverX12 running. No hands needed until the screen checks.

```
bash build/mobian/provision.sh preflight   # reads only; prints unknown files on the card
bash build/mobian/provision.sh backup      # card to PC, every file compared
bash build/mobian/provision.sh write       # writes the card, reads it back
bash build/mobian/start.sh go              # starts Mobian from RAM, prints the report, then waits for riverX12
```

If `preflight` lists unknown files, read the list first. `--contents-seen` accepts them.

After a write that was cut, run `write` again. `card-write.log` in the kit records that a write began and did not finish; the
script then accepts the card by its UUID only, and `start.sh` refuses to boot it.

Both scripts look for a loaded charging test before the battery check, because that check reads a value that
[restarts the charger input](river-gauge-scale.md).

### Way back

The reason stored by `reboot bootloader` stays when lk2nd is started from RAM (see [device.md](../../devices/river/device.md)),
so the restart that ends the trial can stop in Motorola's fastboot. There the phone charges by itself, without the lab's
90 % limit. `start.sh go` therefore stays on the PC until riverX12 answers, and sends `fastboot reboot` when it sees the phone
in a fastboot three times in a row. **Leave it running.** If it was interrupted, `start.sh home` does the same part.

## First start, 2026-12-24

No failed units; all three remote processors run; the internal storage was read-only throughout. Checked by hand: touch, size of the
screen content, on-screen keyboard, rotation, Power and volume keys, speed "ok".

| Seen | Cause | Change on the card and in the kit |
| --- | --- | --- |
| Password at every start | default login screen | session starts by itself and the lock is off, as on the daily system: `[initial_session]` in `/etc/greetd/phrog.toml`, two settings |
| No on-screen keyboard | the automatic session had no `XDG_CURRENT_DESKTOP`, and the keyboard starts only in Phosh | the variable is set in the same command |
| Everything tiny | the panel reports no size, so phoc used scale 1 | `/etc/phosh/phoc.ini`, scale 2.5 |
| No rotation | an open SSH login while the session started: Phosh took that login for its own and was refused the sensor | start without an open SSH login; not a fault of the system |
| Playback runs but is silent | PipeWire chose 24-bit; measured at the line-in: 24-bit silent, 16-bit plays | `S16LE` in `/etc/wireplumber/wireplumber.conf.d/51-river-audio.conf`; a -20 dBFS tone then arrives at -38.5 dBFS at 82 % |
| Cameras without a picture pipeline | Debian's package `libcamera-ipa` was missing | installed; all three cameras deliver frames (8 to 30 per second, no picture looked at) |

Also seen: Wi-Fi scan (18 networks), Bluetooth scan (9 devices), the modem reports only the missing SIM, the bottom microphone records.
Not tested: loudspeaker, earpiece, joining Wi-Fi, Bluetooth pairing, vibration, sleep, camera pictures, an ordinary start with all changes in place.
The kit was rebuilt with these changes and the everyday apps ([below](#everyday-apps-2026-12-24)).

## Everyday apps, 2026-12-24

**State: on the card and started on the phone, 2026-12-24.** Both scripts now accept riverX12 or riverX15 as the installed
kernel (`build/mobian/daily-kernels`); the card keeps riverX12's kernel.

The first image had only ten visible apps: Mobian lists its everyday apps as recommendations, and the build leaves
recommendations out. `mobian-phosh-extras` cannot be used, as it needs the blocked `fwupd`. The apps are therefore named in the kit:

| Group | Apps |
| --- | --- |
| Same as on the installed system | Clapper, Dialect, Sound Recorder, Gnote, Lingot, Ptyxis with the PC's colours, tmux |
| River's adapted apps | FM Radio, WiFi Analyzer, Network Scout, Spirit Level, Sound Level, Walk Mode, Pace Beads |
| Song finder | Mousai, because Debian has no SongRec |
| Ordinary phone apps | Firefox with the mobile layout, Files, Image Viewer, Papers (PDF), Showtime (video), Lollypop (music), Clocks, Calculator, Weather, Maps, Text Editor, File Roller, Endeavour (tasks), Usage |

- The adapted apps come from the same files as on the installed system: `scripts/river-apps.sh tree`. Pace Beads is compiled again for
  Debian (`build/mobian/build-pace-beads.sh`): same source and Rust version.
- The hardware video decoders are off here too, as they [freeze playback](../guides/phone-apps.md#video-playback) with this kernel.
- 1138 packages; image 4.1 GB instead of 3.4 GB, `e2fsck -fn` clean; the kit's own checks pass.
- Each adapted app and seven of the packaged ones were started from the new root on a hidden display on the PC. All opened except
  Lingot, which stopped because there is no sound server there. This shows that they fit Debian's older GTK, not that they work
  with the phone's radio, sensors, microphone or cameras.

On the phone, from the PC over SSH; no failed units, internal storage read-only, and the phone came back to riverX15 by itself:

| Checked | Result |
| --- | --- |
| 32 apps started one by one | none crashed; Calls, Chats, Contacts, Calendar and Settings were not opened |
| WiFi Analyzer, Spirit Level, Sound Level, Lingot | live readings from Wi-Fi, motion sensor and microphone |
| FM Radio, Network Scout, Walk Mode, Pace Beads, Ptyxis | the window opens and fits; not used |
| Clapper and Showtime, 720p clip | both show the picture, at about 220 to 230 % of one core by `ps`; smoothness not measured. Clapper on the installed system: 106 % |
| Most of the ordinary apps | seen only as running programs, as the screenshots show the overview |
| Camera | asks for permission; no live picture seen |
| Radio playback, song finder, translator | not tried |
| Modem | "No modems were found" in the report about 20 s after the start: too early. In later starts the modem was listed |

A second run the same day, on riverX15, used the apps one by one: [pictures and results](../guides/mobian-apps.md). The Camera app needed
`libspa-0.2-libcamera`, now installed on the card and in the kit; the image file was not rebuilt. The modem is found, without a SIM.

Build order: `build-root.sh packages`, `apps`, `files`, `configure`, `image`.

## First-boot check list

`start.sh go` prints most of this; `start.sh check` repeats it.

**From the PC:**

- [ ] kernel is riverX12's; root is the card, label `RIVERMOBIAN`
- [ ] the disk of type `MMC` shows `ro=1`, and so do its two boot areas, which are listed with type `?`; no mount of it is left
- [ ] watchdog alive, trial minutes counting down
- [ ] failed units: none, or each explained
- [ ] `wcnss` and `adsp` running; then the modem running
- [ ] `wlan0` present and a scan finds networks (do not join one yet)
- [ ] a Bluetooth controller is present
- [ ] `mmcli -L` lists the modem (a missing SIM is normal)
- [ ] touch, vibration, sensors, sound card, GPU and cameras are listed
- [ ] no firmware or "read-only block" errors in the messages
- [ ] battery readings are plausible

**At the phone, about 5 minutes:**

- [ ] the login screen shows, and touch hits the right place
- [ ] the password from `build/mobian/screen-password.txt` opens Phosh
- [ ] the on-screen keyboard appears; the screen turns when the phone is turned
- [ ] the screen goes dark and wakes with Power

**Way back:**

- [ ] `river-trial 1` restarts the phone, and `start.sh` reports riverX12
- [ ] riverX12's own checks pass afterwards: `scripts/river-apply-fixes.sh --check`

If SSH does not come up, leave `start.sh` running. The watchdog restarts the phone within about 6 minutes, or the trial time
ends it. Then read `/sys/fs/pstore` on riverX12. If the script ends with `NOT BACK` and no fastboot, the kernel hung before
our initramfs: hold Power until the phone restarts. This case needs a person.

## Changes after the first starts, 2026-12-24

- **Automatic charging** with riverX15's kernel ([record](../../devices/river/approvals/mobian-charging.md)). The older kernel's modules stay beside it.
- **The PC sometimes got no address over USB.** The card's DHCP server has one address and kept its leases on disk; the PC's end has a new
  hardware address at each start, and the clock stands still while the card is off, so the old lease never ran out. `PersistLeases=no` in
  `10-usb0.network`, on the card and in the kit, cures it.
- **The clock is wrong after a start** until something sets it.

## Open points

- Phosh is 0.46 here and 0.59 on the installed system, so its settings and behaviour can differ.
- The gauge shows no charging, and UPower's action at a very low percentage is sleep, which is masked. The trial guard acts on voltage instead.
- Calls and suspend are not part of this trial. FM radio is installed but was only tried with Nura's PulseAudio; Mobian uses PipeWire.
- Mousai asks an online service, which may limit how many songs it finds without an account.
- Moving to Mobian is decided later, by the rule in the [feature roadmap](../feature-roadmap.md).
