# Calling aMARS from other programs

Use the interface your application already uses. The macOS, Windows and Linux builds
reuse the [exMARS](https://github.com/Bjoern/exMARS/tree/e3c7ced4ef480bdf0ff3da992f62a877c34cd079)
assembler, match loop and binding sources. The x86-64 builds include both
the specialized duel and runtime-sized assembly. Add the same optional
`--core` and `--processes` arguments as for the CLI to choose a specialization.

## C, C++ and foreign function interfaces

On Apple Silicon, use native arm64 Python and the Xcode Command Line Tools.
The library uses the Apple arm64 calling convention and runtime hill sizes.

~~~sh
python3 build.py --library
clang examples/contexts.c -L. -lamars -Wl,-rpath,@loader_path -o contexts-test
./contexts-test
~~~

On Windows, run these commands.

~~~powershell
py -3 build.py --library
gcc examples/contexts.c -L. -lamars -o contexts.exe
.\contexts.exe
~~~

This builds `amars.dll` and `libamars.dll.a`. Python is only needed to
build the DLL. The [public header](amars.h) supports C and C++.

On Linux, build and run the same example with GCC and Python 3.

~~~sh
python3 build.py --library
gcc examples/contexts.c -L. -lamars -Wl,-rpath,'$ORIGIN' -o contexts
./contexts
~~~

`libamars.so` exports the public functions in [amars.h](amars.h).
Clients use the native Linux calling convention. Internally, GCC uses
`ms_abi` only at the boundary with the shared x86-64 assembly code.

## Independent contexts

Create one `amars_context *` per worker. The [context example](examples/contexts.c)
keeps an 8,000-cell hill and an 80-cell hill loaded together. The
[threaded test](tests/contexts.c) runs eight workers alongside legacy calls.

* `amars_create(coreSize, cycles, processes, maxLength, minDistance)`
  returns an opaque pointer or NULL on invalid settings or allocation
  failure. Keep the pointer as a native pointer in foreign bindings.
* `amars_load_source(ctx, text, rounds)` assembles and copies one warrior.
  Pass the intended round count for Redcode expressions using ROUNDS.
  A nonnegative return value is a handle, including zero. For preassembled
  tuples use `amars_load`. To inspect assembly metadata separately, call
  `amars_assemble` followed by `amars_result`, `amars_name` or `amars_author`.
  Those borrowed values last until the next assembly on that context or
  its destruction.
* `amars_fight`, `amars_fight_exact` and `amars_fight_many` take the context
  first, then the same arguments and output arrays as the legacy functions
  below. P-space persists between rounds of one match. Each new match
  starts fresh. `amars_set_early_exit` and `amars_set_icws88` apply only to
  the selected context.
* `amars_solo_trace(ctx, handle, cycles, &trace)` fills a caller-owned
  `amars_trace` with all 15 metrics. Each field is a 32-bit unsigned integer.
* A negative status indicates failure. Read `amars_error(ctx)` before the
  next operation on that context. Release individual handles with
  `amars_unload` or free everything with `amars_destroy(ctx)`.

Calls on **different contexts can run simultaneously**. Serialize calls on
the same context, including access to borrowed results. A warrior handle
only has meaning in its own context. The same number can identify another
warrior elsewhere. Never use a handle after unloading it or a context after
destroying it. Wait for the worker to finish before destroying its context.

## Legacy exMARS interface

~~~powershell
gcc examples/native.c -L. -lamars -o native.exe
.\native.exe
~~~

The [legacy example](examples/native.c) assembles two warriors in memory,
loads them once and prints `10 wins, 0 ties, 0 losses`.

[amars.h](amars.h) declares the native versions of the exMARS assembler
and persistent fighter functions. Existing native callers using these
signatures can load `amars.dll` or deploy a copy under the DLL name
their application imports. Use a separate test directory for the swap.
The same [client](tests/native.c) was linked against a DLL built from the
exMARS C adapters and run unchanged with aMARS supplying those imports.
Browser applications still need their WebAssembly modules and loaders.

1. Call `ex_configure(coreSize, cycles, processes, maxLength, minDistance)`.
   Configuring again discards all loaded warriors. Use valid settings for
   the whole hill, with enough separation for every warrior.
2. Call `ex_assemble` with Redcode text, the same settings and the round
   count. Check for zero before reading `ex_result()`. Its first six
   32-bit integers are count, start, PIN flag, PIN, errors and warnings.
   The remaining integers are six per instruction in exMARS order.
   Assembly buffers and strings are borrowed until the next assembly
   or shutdown. See `ex_message()` for diagnostics.
3. Pass the tuples and metadata to `ex_load`. It copies the code. Keep
   the returned nonnegative handle for repeated matches. Negative fighter
   return codes indicate errors. Read `ex_error()` before the next call.
4. `ex_fight` and `ex_fight_exact` write three 32-bit integers giving
   the first warrior's wins, ties and losses. The placement seed (`fixedPosition`
   in C, `fixed_position` in Python and Ruby, `position` in JavaScript) accepts
   zero for random placement or any integer from the minimum separation
   through 1,073,741,824 inclusive. Pass the full seed even when it exceeds
   the core size. The exact variant plays every legal position
   in both starting orders, like `-P`. To disable early ties use
   `ex_set_early_exit(0)`.
5. For 2 to 36 warriors use `ex_fight_many`. Allocate `n * (n + 1)`
   32-bit integers. Row i starts at `i * (n + 1)`. Column zero counts
   eliminations. Column k counts rounds survived with k total survivors.
6. Call `ex_unload` to release a handle. The extra `ex_shutdown` function
   releases the default instance and resets its configuration.

**Serialize the legacy calls**, including reads of borrowed buffers.
All `ex_*` functions share one default instance. `ex_configure` and
`ex_shutdown` affect only that instance. Independent `amars_*` contexts
can keep running during either operation. Python callers can create
separate `Mars` objects. Avoid simultaneous calls on one object.

On Windows, low-level C clients can also link the symbols in [exmars.def](exmars.def),
including `mars_match` and `sim_mw`. Use matching headers from
[vendor/exmars](vendor/exmars). The layout of `mars_t` can change with
upstream revisions. Recompile clients using a different layout.

## Python and Ruby

Use CPython or Ruby with matching development headers. On Linux,
use `python3` in place of `py -3` and install the development packages
for the selected interpreter. On Windows, CPython also needs an import
library and RubyInstaller needs the development kit. Build the module for
the interpreter you run. Put the output directory first on `PYTHONPATH`
or the Ruby load path, together with the generated Warrior helper file.
Use only one implementation of the module named `Mars` per process.

~~~powershell
py -3.14 build.py --python-extension
py -3.14 -c "import Mars; print(Mars.__file__)"
ruby --version
py -3 build.py --ruby-extension
ruby -I. -rMars -e "p Mars.standard(2)"
~~~

For example, existing Python clients can continue to use the exMARS API.

~~~python
import Mars
m = Mars.standard(2)
a = m.parse_file("examples/copy.red")
b = m.parse_file("examples/split.red")
m.rounds = 100
m.fixed_position = 4000
print(m.fight(a, b).results_str())
~~~

The [Python solo tracing API](README.md#solo-tracing) and the DLL export
`sim_solo_trace` use a dedicated assembly loop. The upstream Python and Ruby binding tests were also
run with the 94top50 and psptop50 corpora against the C reference.

## Checking a build

The default `test.py` run builds the library and runs both C tests on
Windows, macOS and Linux. Both macOS and Linux check the public exports.
Linux also checks unwind ranges, stack permissions and text relocations with GNU binutils. To run the C
tests manually on Windows, build the DLL and use these commands.

~~~powershell
gcc tests/native.c -L. -lamars -o native-test.exe
.\native-test.exe
gcc tests/contexts.c -L. -lamars -o context-test.exe
.\context-test.exe
~~~

With an adjacent exMARS checkout, run the original binding tests against
the modules built here. Build the C reference first to provide `exMARS.exe`.

~~~powershell
py -3.14 build.py --reference
py -3.14 ../../exMARS/tests/python_bindings/run.py . --exmars ./exMARS.exe
ruby -I. ../../exMARS/tests/ruby_bindings/run.rb ./exMARS.exe
~~~
