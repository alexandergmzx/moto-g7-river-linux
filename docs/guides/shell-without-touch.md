# A shell on river without touch

Official Nura images boot with `sshd` disabled, and on river the touchscreen did not work
until fix 4, so the phone's own terminal was out of reach. The way in that worked on
2026-12-09: edit a copy of the official rootfs image on the PC with `debugfs -w` so that
`sshd` starts at boot, accepts this PC's key and refuses passwords, then flash that copy to
`userdata` from lk2nd. Nothing needs root on the PC, and the downloaded image file is kept as it is.
This guide covers the SSH part only; set your own user and sudo credentials as usual.

## Prerequisites

- `debugfs` and `e2fsck` (package `e2fsprogs`), `fdisk`.
- An SSH key on the PC (`~/.ssh/id_ed25519.pub` was used).
- The official image `images/river/20261207-1652-nura-v26.12-phosh-qcom-msm8953.img`,
  checked against `images/SHA256SUMS`.
- lk2nd already on `boot_a` ([flashing-river.md](flashing-river.md)).

## Steps

1. Find the root partition. The image holds two partitions; the second is the root
   filesystem:

       fdisk -l images/river/20261207-1652-nura-v26.12-phosh-qcom-msm8953.img

   For this image it starts at sector 999424, so the byte offset is
   999424 × 512 = 511705088. (The first partition, at 1048576, is `/boot`.)

2. Copy the image and prepare the two files to add:

       cd images/river
       SRC=20261207-1652-nura-v26.12-phosh-qcom-msm8953.img
       NEW=20261207-1652-nura-v26.12-phosh-qcom-msm8953-sshd.img
       TMP=$NEW.building
       (cd .. && grep -F "  river/$SRC" SHA256SUMS | sha256sum -c --quiet) && echo "source verified"
       S=$(mktemp -d)
       cp ~/.ssh/id_ed25519.pub "$S/authorized_keys"
       printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' > "$S/10-local.conf"
       cp --sparse=never "$SRC" "$TMP"; chmod u+w "$TMP"

3. Edit the copy. User `user` is uid/gid 10000 on Nura images:

       FS="$TMP?offset=511705088"
       debugfs -w -f - "$FS" <<EOF
       rm /usr/lib/systemd/system-preset/80-pmbootstrap-install-disable-sshd.preset
       symlink /etc/systemd/system/multi-user.target.wants/sshd.service /usr/lib/systemd/system/sshd.service
       mkdir /home/user/.ssh
       sif /home/user/.ssh mode 040700
       sif /home/user/.ssh uid 10000
       sif /home/user/.ssh gid 10000
       write $S/authorized_keys /home/user/.ssh/authorized_keys
       sif /home/user/.ssh/authorized_keys mode 0100600
       sif /home/user/.ssh/authorized_keys uid 10000
       sif /home/user/.ssh/authorized_keys gid 10000
       write $S/10-local.conf /etc/ssh/sshd_config.d/10-local.conf
       sif /etc/ssh/sshd_config.d/10-local.conf mode 0100644
       EOF

   Removing the preset matters as well as the symlink: the preset is what disables `sshd`.

4. Read the changes back and check the filesystem:

       D() { debugfs -R "$1" "$FS" 2>/dev/null; }
       D 'stat /etc/systemd/system/multi-user.target.wants/sshd.service' | grep -E 'Type|Fast link'
       D 'stat /home/user/.ssh' | grep -E '^Inode|User:'
       D 'stat /home/user/.ssh/authorized_keys' | grep -E '^Inode|User:'
       D 'cat /home/user/.ssh/authorized_keys' | cmp - "$S/authorized_keys" && echo 'key content matches'
       D 'cat /etc/ssh/sshd_config.d/10-local.conf'
       e2fsck -fn "$FS"; echo "e2fsck exit $?"

   Expected: a symlink to `/usr/lib/systemd/system/sshd.service`; `.ssh` mode 0700 and
   `authorized_keys` mode 0600, both `User: 10000 Group: 10000`; `key content matches`;
   `e2fsck exit 0`.

5. Make it final, read-only, and record its checksum:

       mv -n "$TMP" "$NEW" && chmod a-w "$NEW"
       (cd .. && sha256sum "river/$NEW" >> SHA256SUMS && sha256sum -c SHA256SUMS)
       cd ../..

   The image built on 2026-12-09 is `d627a7ed…23831` in `images/SHA256SUMS`. It holds this
   PC's public key, so it is not the same file on another PC.

6. Flash it to `userdata` from lk2nd fastboot (steps 4 to 8 of
   [flashing-river.md](flashing-river.md)).

## Verify

    ssh -o UserKnownHostsFile=devices/river/.known_hosts user@172.16.42.1 'systemctl is-active sshd'

prints `active`. A password login must fail:

    ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
        -o UserKnownHostsFile=devices/river/.known_hosts user@172.16.42.1 true

prints `user@172.16.42.1: Permission denied (publickey).`

`sudo` asks for the PIN, written `<PIN>` here; the value is in `devices/river/private.md`
(git-ignored). `devices/river/.known_hosts` is the
phone's host key, kept apart from `~/.ssh/known_hosts` because every re-flash creates a new
host key.

## The initramfs debug shell: not usable on this image

Nura's initramfs has a debug shell: hold Volume Down at the Nura boot splash, then
`telnet 172.16.42.1 23` from the PC. `scripts/debugshell-run.py` and
`scripts/debugshell-backup.py` were written for it. On 2026-12-09 it was not entered, and the
v26.12 image could not have served it anyway: its ramdisk's busybox has no `telnetd`.
Checked on the PC with:

    IMG=images/river/20261207-1652-nura-v26.12-phosh-qcom-msm8953.img
    debugfs -R 'cat /initramfs' "$IMG?offset=1048576" 2>/dev/null | zstd -dc \
      | cpio -i --quiet --to-stdout usr/bin/busybox | strings | grep -cx telnetd    # 0

Keep the scripts for images whose ramdisk does have `telnetd`.

## What can go wrong

| What you see | Cause | What to do |
| --- | --- | --- |
| `Permission denied (publickey)` with your key | Wrong key in the image, or `.ssh` / `authorized_keys` not owned by 10000 or too open | Re-check step 4 on the image; rebuild |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` | The phone was re-flashed and made a new host key | Delete the old line from `devices/river/.known_hosts` |
| Port 22 closed after boot | Preset still present, or the symlink is missing | Re-check step 4 |
| `e2fsck` reports errors | The edit went wrong | Delete the copy and start again from the official image |
| The official image's checksum no longer matches | It was edited in place (happened once, on 2026-12-09; that file is now `…-edited-20261209.img`) | Re-download the `.img.xz`, check it with `sha256sum -c` against the published `.img.xz.sha256`, `xz -dk`, `chmod a-w`. Always edit a copy |
