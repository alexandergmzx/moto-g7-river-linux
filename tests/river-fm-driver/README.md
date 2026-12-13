# Archived WCNSS KUnit tests

[The receiver patch](../../patches/fm/README.md) carries the adapted source and configuration.
The X03 baseline logs reported 53 passes on each architecture, including an
intentional warning from the refused-command test. Those results predate
the split. The current suite has only been compiled. The historical runner
can hide a failed build or read a stale log. Keep it archived and out of
routine tests. Full firmware simulation is a separate future project whose
budget will be decided before it starts.

Run `tests/fm-radio/test_cli.py` for portable offline checks and `tests/run.sh`
for the repository suite. No QEMU, attached receiver or audio server required.

## Historical X02 coverage

The 37 original cases covered the following.
- frame parsing, RDS in both raw layouts, PS/RT text, and the fifo and receive ring;
- the command whitelist (never-send list, AF-jump refusal);
- a random-frame fuzz loop;
- a scripted fake firmware behind the transport, which checks the exact bytes of a power
  on, timeouts and late replies, error statuses, tune and seek with cancel and restore,
  remove during a command, lazy power-on per file handle, RDS start and retry,
  de-emphasis, and the test hooks.

The baseline run on the riverX01 logic had 7 of 31 failing; each fix in riverX02 came with
the test that failed before it. Frames used as fixtures are copied from the riverX01 logs.

The test hooks (`CONFIG_RADIO_WCNSS_FM_TEST_HOOKS`, debugfs) inject frames on the phone
and drop or delay one reply; they are for the riverX02 desk run only.

## Separate River disconnect test

[disconnect.py](disconnect.py) is a hardware test restricted to the named River test builds.
It requires root and an explicit `--unbind` argument. It is never run by
the repository suite. Use it only in the [test procedure](../../devices/river/approvals/riverX04-unbind.md)
after the owner approves that specific run. Use the matching kernel release. No audio playback is involved.

The test locates the V4L2 device by its APPS_FM parent and checks the
character device number. A blocked RDS read must return ENODEV during
unbind. The old descriptor must report both HUP and ERR and reject a
tuner query. After closing it, the test waits before rebinding and then
discovers the device again. The node number may change. A new descriptor
must tune 97.7 MHz, report the station and release the receiver on close.

If a real RDS group arrives before unbind, the read can finish normally.
That is an inconclusive run. Stop and preserve the result. This test does
not restart the wireless chip or exercise a firmware crash.
