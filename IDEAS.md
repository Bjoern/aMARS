# Ideas

Experiments that have not been tried yet. Move results, including negative
ones, to [EXPERIMENTS.md](EXPERIMENTS.md) or [APPLE.md](APPLE.md).

## x86-64: 8-byte core cells

Status: untested. Best done on the Ryzen, where the corpora can be timed.

The ARM64 engine gained 9.5% geomean on an M1 from
[8-byte cells](APPLE.md#eight-byte-core-cells) (commit 5dda1ad). The x86-64
engines still use 6-byte cells. Expect a smaller gain, possibly none on the
8,000-cell hills. Try the steps in order and time each one separately.

### Step 1: wider cells and a single move for MOV.I

- `address` in duel.S needs one `lea` with a scale of 8 instead of two.
- MOV.I becomes one 64-bit load and store instead of two of each.
- Convert every MOV.I path together, including `fast_copy_imm`. A 64-bit
  load from a cell written with separate 4-byte and 2-byte stores cannot
  use store forwarding and would stall.

**Main risk:** a Standard core grows from 48 to 64 KB. The Ryzen 5900X has
32 KB of L1 data cache, against 128 KB on the M1 performance cores. If
Standard or Eight processes gets slower, stop here. Tiny and Nano cores fit
in L1 at either size.

Code that assumes 6-byte cells:

- `insn_t` in vendor/exmars/exhaust.h (the `handler` field is ARM64 only)
- the size assertion and both `6*coresize` arguments in bridge.inc
- duel.S: `address`, `wrap_ip`, `check_survival`, the MOV.I macros and every
  `add rbx,6`
- MOV.I in handlers.py (`shr eax,6` extracts opcode bits and must stay)
- scheduler.inc for multiwarrior rounds
- solo_loop.inc, including the trace record stride in its SSE2 reduction

### Step 2: handler offset in the cell

Dispatch jumps through a 74 KB table of 64-bit addresses per player. Storing
a 16-bit offset in the spare bytes would remove that load. The benefit is
uncertain because correct branch prediction already hides most of its latency.

- The ARM64 engine shares one offset between both players because all
  instructions are 4 bytes. x86-64 instruction lengths depend on the
  registers, so the two handler sets need padding to the same layout.
- Offsets must fit in 16 bits, scaled by the handler alignment.
- The four duel engines have different layouts. The loader must use the
  offsets of the engine that will run the round.
- A smaller alternative is a 16-bit handler number in the cell and a compact
  address table per player. This keeps the load but shrinks the table.

`sim_handler`, `sim_index_core` and the layout check in tests/survival.c show
how the ARM64 build fills in and verifies the offsets.

### Step 3: sentinel cell after core

A cell after the end of core can dispatch to a handler that rewinds the PC.
This gave about 3% on the M1, where it replaced three instructions. On x86-64
it only removes a compare and a branch that is almost never taken, so expect
little. It depends on step 2.

### Checks

Run `py -3 build.py`, then `py -3 test.py`. Repeat both with
`--core 800 --processes 800` and with `--core 8000 --processes 8`. Time all [five hills](benchmarks/hills/README.md)
against the current engine in alternating order.

## ARM64: multiwarrior loop

Status: untested. arm64/engine.S uses 8-byte cells but still dispatches
through a table, checks for the end of core on each step and keeps queue
pointers in memory. The in-cell offset and sentinel from duel.S should carry
over. There is no multiwarrior benchmark yet, so add one first.
