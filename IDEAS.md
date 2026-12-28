# Ideas

Experiments that have not been tried yet. Move results, including negative
ones, to [EXPERIMENTS.md](EXPERIMENTS.md) or [APPLE.md](APPLE.md).

## x86-64: sentinel cell after core

Status: untested. The [8-byte cells](EXPERIMENTS.md#eight-byte-core-cells-on-x86-64)
and handler numbers it needs are in place.

A cell after the end of core can dispatch to a handler that rewinds the PC.
This gave about 3% on the M1, where it replaced three instructions. On x86-64
it only removes a compare and a branch that is almost never taken, so expect
little.

- The cell needs its own handler number, and core one more cell.
- Skips that land beyond the sentinel still need a check.
- `sim_index_core` and loading must leave the sentinel alone.

### Checks

Run `py -3 build.py`, then `py -3 test.py`. Repeat both with
`--core 800 --processes 800` and with `--core 8000 --processes 8`. Time all [five hills](benchmarks/hills/README.md)
against the current engine in alternating order.

## ARM64: multiwarrior loop

Status: untested. arm64/engine.S uses 8-byte cells but still dispatches
through a table, checks for the end of core on each step and keeps queue
pointers in memory. The in-cell offset and sentinel from duel.S should carry
over. There is no multiwarrior benchmark yet, so add one first.
