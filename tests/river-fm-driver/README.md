# radio-wcnss-fm tests on the PC

The FM driver (branch `river-testX02` of `src/linux-msm8953`) carries a KUnit suite in
`drivers/media/radio/radio-wcnss-fm-test.c`, run by `run-kunit.sh` under QEMU on x86_64 and
arm64 with KASAN, lockdep and UBSAN.

What it covers (37 cases):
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
