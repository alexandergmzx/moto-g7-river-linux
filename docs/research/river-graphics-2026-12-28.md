# River: graphics chip, hangs and speed (2026-12-28)

What other people found about the same chip (Adreno 506, in msm8953 and River's sdm632), what River has, and what is ready to be tried.
The game was measured on River the same day ([results](#results-on-river-2026-12-28)); riverX19 has not been started. Notes for River only, no text for a submission.

## Found in the sources

| | What is wrong | River | Source |
| --- | --- | --- | --- |
| 1 | Mesa sets the memory bank bit of another chip in each batch; the kernel sets the right one | Mesa 26.3.1 has the fault, 26.3.2 too | [Mesa commit 4fa32942](https://gitlab.freedesktop.org/mesa/mesa/-/commit/4fa3294238ac68c1ccab58e7a94d6d83dac98ca7) |
| 2 | Mesa divides the colour cache for four cores; this chip has fewer | the same | [Mesa commit 7f1be096](https://gitlab.freedesktop.org/mesa/mesa/-/commit/7f1be0966c8807a3bfd48163b12cea7cda29f658) |
| 3 | The kernel calls a job hung when it is not finished after about half a second, also if the chip is still working on it. The driver for newer chips looks whether it moves | riverX18 does not look | [tsv-lineage, kernel patch 0055](https://github.com/salaman/tsv-lineage/tree/main/patches/kernel/mainline/msm8953-mainline) |
| 4 | Priorities within a queue are upside down since the scheduler reversed its order | riverX18 has the fault (read in its source) | [kernel patch 762800](https://patchwork.freedesktop.org/patch/762800/) |
| 5 | The processor goes into a sleep state it needs 270 µs to leave, between two interrupts of the graphics chip | River has the same state (read on River) | tsv-lineage, kernel patch 0079 |
| 6 | Display bandwidth is raised one picture too late | not checked; the refused screen updates are another message | tsv-lineage, kernel patch 0073 |
| 7 | The application's thread also builds the commands for the chip; a second thread can do it | Mesa 26.3.1 does not do it on this chip | [tsv-lineage 68](https://github.com/salaman/tsv-lineage/pull/68): 19.5 to 25.3 pictures per second on one web page |

**River's hangs:** all logged ones are on queue 2 and nearly all name SuperTuxKart as the task. That fits 3, and it fits the [queue switching](https://github.com/salaman/tsv-lineage/pull/11) suspected before. Which one it is, the test has to show.

## Ready on the PC

- **Three drivers**, Mesa 26.3.1, built alike: unchanged, with the fixes (1, 2 and 15 more patches), and with threads on top (7). Used through `LD_LIBRARY_PATH` for one app at a time; River's own driver stays as it is.
  The compression of internal pictures (tsv-lineage 26) is left out: it needs more changes and had wrong pixels before.
- **riverX19** = riverX18 with 4, and two settings: `msm.a5xx_nr_rings` (4 or 1, at the start) and `a5xx_progress_check` (3, on or off while running). Not started.
- **The hang test** `build/river-hang/play.py`: SuperTuxKart drives by itself, without sound, with a copy of the settings. Hangs, pictures per second and heat are noted. It stops at 41 °C of the battery, 43 °C of the board, or about 3.80 V at rest.

## Results on River (2026-12-28)

riverX18, cable to the PC, battery 25 to 29.4 °C. SuperTuxKart drove by itself, 60 s in each run, in turning order.

| Setup | Waiting time | Runs | Hangs | Pictures/s in the game's own count | Refused screen updates per run |
| --- | --- | --- | --- | --- | --- |
| River's driver | 500 ms | 4 | 1 in each | 105 to 106 | 6 to 20 |
| River's driver | 3000 ms | 4 | **0** | 104 to 105 | 11 to 13 |
| Rebuilt, unchanged | 500 ms | 3 | 1 in each | 105 to 106 | 9 to 13 |
| Rebuilt with fixes | 500 ms | 3 | 1 in each | 105 to 106 | 5 to 14 |
| Rebuilt with fixes and threads | 500 ms | 3 | 1, 0, 2 | 104 to 105 | 45 to 57 |
| River's driver, 5 min | 500 ms | 1 | 1 | 117 | 71 |
| River's driver, 5 min | 3000 ms | 1 | **0** | 116 | 70 |

- **This hang is a false alarm (conclusion).** The first one is always seen about 15 s after the start, and with the longer waiting time it is gone, with the same speed. In the log of one such hang the job is finished by the time the kernel prints it.
- **Not shown:** that all 17 hangs of the evening's game were of this kind. This was one track without a player, and no hang came later in the race.
- **The rebuilt drivers bring nothing in this game.** With threads there are clearly more refused screen updates. Other apps were not measured.
- Next: 3000 ms on River from the start, one small file, with its own yes; then a real game. riverX19 is not needed for this hang.

## Order of the tests

1. On riverX18, no new kernel: the game with the waiting time at 500 ms and at 3000 ms, in turn. **No hangs at 3000 ms and normal pictures: they were false alarms.** Still hangs: the chip really stops.
2. The same with the processor kept out of the slow sleep state (5).
3. The game and the lag measurement with the three drivers, in turn.
4. riverX19 only for what is left open: 4 queues against 1.
