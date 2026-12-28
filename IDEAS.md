# Ideas

Experiments that have not been tried yet. Move results, including negative
ones, to [EXPERIMENTS.md](EXPERIMENTS.md) or [APPLE.md](APPLE.md).

## ARM64: multiwarrior loop

Status: untested. arm64/engine.S uses 8-byte cells but still dispatches
through a table, checks for the end of core on each step and keeps queue
pointers in memory. The in-cell offset and sentinel from duel.S should carry
over. There is no multiwarrior benchmark yet, so add one first.
