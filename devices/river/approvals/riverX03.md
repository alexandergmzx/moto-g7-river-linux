# River X03 FM desk test — draft, unapproved

No device actions authorized. Before requesting approval, attach the fresh
RAM image SHA-256, kernel release, module archive SHA-256, receiver patch
digest, exact test commands and recovery commands. The X02 approval expired
at its stop condition. Use the [lab rules](README.md).

## Proposed limits

USB connected, estimated voltage at least 3.80 V before writes and at least
3.75 V throughout. Earphones attached, Headphones only, 60% initial volume,
70% ceiling. Use an unused module folder, a RAM boot and temporary captures.
Leave the daily boot entry, partitions and installed files untouched.
Enable diagnostic hooks on this test build only.

## Proposed sequence

1. Check idle open and status send no frames. Run V4L2 compliance against the
   X02 baseline of 48 passes and zero warnings.
2. Tune and seek in both directions. Check RDS poll waits for data, verify both
   injected layouts and check malformed input counters. Record absent RF data
   separately. Stop if the helper exits early.
3. Drop one station reply. Expect one timeout, then successful status. Delay
   a reply and check that a later request cannot consume stale data.
4. Try two overlapping handles with bounded repeats. Verify a single power
   session, shutdown after three seconds idle and at least 500 ms before restart.
5. Check suspend refusal during active use and successful idle suspend and wake.
6. Listen briefly through the V4L2 River profile. Verify cleanup, restored
   volume and routing, closed capture device and receiver shutdown.
7. Test driver unbind with a blocked reader, then rebind and retune. Expect
   disconnect notification and no hanging handles. A WCNSS restart requires
   explicit inclusion in the final approval and goes last.

Stop on any unexpected timeout, stalled firmware, kernel warning, audio routing
fault, voltage breach, unexpected reset or failed check. End playback and
return to river29 if possible. Record the outcome in the device log.
Outdoor RDS capture needs a separate sheet and a signal check first.
