# Credits and source history

* [pMARS](https://corewar.co.uk/pmars.htm), the Portable Core War Simulator,
  by Albert Ma, Nándor Sieben, Stefan Strack and Mintardjo Wangsaw.
  The Redcode assembler in [pmars.c](vendor/exmars/pmars.c) comes via
  exMARS. [pMARS source releases](https://sourceforge.net/projects/corewar/files/pMARS/)
  are available separately.
* Exhaust by M. Joonas Pihlaja. The simulator and instruction layout descend
  from Exhaust. Files bearing its public-domain dedication retain that notice.
* [Martin Ankerl's exMARS](https://github.com/martinus/exMARS) combined
  the pMARS parser and Exhaust simulator, with ideas from
  [qMARS](https://github.com/martinus/qmars). See also the
  [maintained exMARS fork](https://github.com/Bjoern/exMARS).
* The bundled parser, match code, bindings, WebAssembly C adapters and
  C reference engine are based on [exMARS e3c7ced](https://github.com/Bjoern/exMARS/commit/e3c7ced4ef480bdf0ff3da992f62a877c34cd079).
  The [optimization log](EXPERIMENTS.md) identifies the builds used in
  the historical benchmarks. The native adapters include allocation and
  range checks for library use.

## aMARS changes

The Windows x64 assembly interpreter, dispatch generator, lookahead and
queue-wrap checks are part of aMARS. The build generates a local copy of
the C interpreter with [bridge.inc](bridge.inc) inserted after queue setup.
The match loop and simulator headers carry a per-match opcode bound for
freshly loaded rounds. The bundled pmars.c usage banner was adapted to show the selected executable.
The differential tests extend the exMARS regression harness. The compatibility
fixtures and their expected pMARS results are included under tests/pmars_compat.

The combined program is distributed under GPL-2.0-or-later, as permitted
by the license notice in pmars.c. See [LICENSE](LICENSE) for the full text.
The benchmark warriors belong to their respective authors. Their source
files are not included. The two examples in this repository are small
demonstrations of Redcode instructions.
