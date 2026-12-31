from pathlib import Path
import argparse
import os
import platform
import json
import shutil
import sys
import sysconfig
import subprocess
import tempfile

DARWIN = sys.platform == "darwin"
ARM64 = platform.machine().lower() in ("arm64", "aarch64")
if ARM64:
    from arm64.generate import generate
else:
    from handlers import generate

os.chdir(Path(__file__).resolve().parent)
src = Path("vendor/exmars")
WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""
LIBRARY = "amars.dll" if WINDOWS else "libamars.dylib" if DARWIN else "libamars.so"

def settings(targets=False):
    parser = argparse.ArgumentParser(description="Choose the assembly fast path. CLI defaults stay unchanged.")
    parser.add_argument("--core", type=int, help="Defaults to 8000")
    parser.add_argument("--processes", type=int, help="Defaults to core size")
    if targets:
        group = parser.add_mutually_exclusive_group()
        for option in ("reference", "library", "python-extension", "ruby-extension", "wasm", "wasm-reference"):
            group.add_argument("--"+option, action="store_const", const=option, dest="target")
        if WINDOWS:
            group.add_argument("--small", action="store_const", const="small", dest="target",
                               help="Build aMARS-small.exe with one runtime-sized duel engine")
    args = parser.parse_args()
    if targets and args.target in ("small", "wasm-reference") and (args.core is not None or args.processes is not None):
        parser.error(f"--{args.target} uses runtime settings. Omit --core and --processes.")
    if targets and args.target == "wasm" and (args.core is not None or args.processes is not None):
        args.target = "wasm-fixed"
    core = 8000 if args.core is None else args.core
    processes = core if args.processes is None else args.processes
    if not 16 <= core <= 65535 or not 1 <= processes <= 65535:
        parser.error("Use core 16..65535 and processes 1..65535")
    return (core, processes, args.target) if targets else (core, processes)

def executable(core, processes):
    return "aMARS" if (core, processes) == (8000, 8000) else f"aMARS-c{core}-p{processes}"

def build(output, main, asm, core=8000, processes=8000, *, shared=False, small=False, flags=(), libs=()):
    sources = [src/"sim.c"]
    defines = []
    if asm:
        defines = ["-DAMARS_PREPARED", "-DAMARS_ASSEMBLY", "-I.", '-DPROGRAM_NAME="aMARS"']
        if small:
            defines.extend(["-DRUNTIME_ONLY", "-DAMARS_NO_TRACE", "-DAMARS_SMALL"])
            sources.extend(["runtime.S", "melee.S"])
        elif ARM64:
            defines.append("-DAMARS_ARM64")
            sources.extend(["arm64/engine.S", "arm64/duel.S", "arm64/solo.S"])
        else:
            defines.append("-DAMARS_AUTO_HANDLERS")
            sources.extend(["duel.S", "runtime.S", "expanded.S", "expanded_runtime.S", "melee.S", "solo.S"])
    if shared or main == src/"pmars.c":
        sources.append(src/"match.c")
    if shared:
        sources.append(src/"pmars.c")
    optimization = ["-Os", "-flto", "-s"] if small else ["-O3"]
    subprocess.run(["gcc", "-std=gnu17", *optimization, "-fomit-frame-pointer", "-fno-strict-aliasing", "-I", src,
                    f"-DDUEL_CORE={core}", f"-DDUEL_PROCS={processes}",
                    *defines, *flags,
                    main, src/"pspace.c", *sources, *libs, "-o",
                    output if shared else output+EXE], check=True)

def binding(target, core, processes):
    flags = ["-shared", "-Dmain=amars_cli_main"]
    libs = []
    if DARWIN:
        flags = ["-dynamiclib" if target == "library" else "-bundle", "-Dmain=amars_cli_main"]
        if target == "library":
            flags.append("-Wl,-install_name,@rpath/" + LIBRARY)
        else:
            flags.extend(["-undefined", "dynamic_lookup"])
    if not WINDOWS:
        flags.extend(["-fPIC", "-fvisibility=hidden"])
    if target == "library":
        main, output = "amars.c", LIBRARY
        if WINDOWS:
            flags.append("-Wl,--out-implib,libamars.dll.a")
            libs.append("exmars.def")
    elif target == "python-extension":
        main = src/"python_mars.c"
        output = "Mars"+sysconfig.get_config_var("EXT_SUFFIX")
        # Apple's Command Line Tools Python reports a missing include directory.
        headers = Path(sys.base_prefix)/"Headers"
        include = headers if DARWIN and (headers/"Python.h").exists() else sysconfig.get_path("include")
        flags.extend(["-I", include])
        if WINDOWS:
            libs.append(Path(sys.base_prefix)/"libs"/f"python{sys.version_info.major}{sys.version_info.minor}.lib")
    else:
        config = json.loads(subprocess.check_output(
            ["ruby", "-rrbconfig", "-rjson", "-e", "puts JSON.generate(RbConfig::CONFIG)"]))
        def native(path):
            return path[1]+":"+path[2:] if path.startswith("/") and path[2:3]=="/" else path
        main, output = src/"rubyinterface.c", "Mars."+config["DLEXT"]
        flags.extend(["-DRUBYINTERFACE", "-I", native(config["rubyhdrdir"]),
                      "-I", native(config["rubyarchhdrdir"])])
        libs = ["-L", native(config["libdir"]), *config["LIBRUBYARG_SHARED"].split()]
    build(output, main, True, core, processes, shared=True, flags=flags, libs=libs)
    if target != "library":
        helper = "Warrior.py" if target=="python-extension" else "Warrior.rb"
        shutil.copyfile(src/helper, helper)

def prepare():
    generate()

def build_wasm(work, reference, check=None, hill=None, experiment=None, padded=False):
    # Link a reactor directly, with no generated JavaScript runtime.
    sdk = Path(os.environ.get("EMSDK", "C:/tools/emsdk" if WINDOWS else "~/emsdk")).expanduser()
    upstream = sdk / "upstream"
    clang = upstream / "bin" / ("clang" + EXE)
    root = upstream / "emscripten/cache/sysroot"
    lib = root / "lib/wasm32-emscripten"
    if not clang.exists() or not (lib / "libcompiler_rt-wasmsjlj.a").exists():
        raise SystemExit("Set EMSDK to an installed Emscripten SDK with a populated sysroot.")
    exports = ["_initialize", "malloc", "free", "amars_create", "amars_destroy",
               "amars_set_icws88", "amars_set_early_exit", "amars_error",
               "amars_assemble", "amars_result", "amars_name", "amars_author",
               "amars_load", "amars_load_source", "amars_unload", "amars_fight",
               "amars_fight_exact", "amars_fight_many", "amars_solo_trace"]
    extra = []
    if padded:
        extra.append("-DAMARS_PAD_RING")
    output = "wasm/exmars.wasm" if reference else "wasm/amars.wasm"
    if not reference:
        from wasm.duel import generate as generate_duel
        if experiment:
            output = f"wasm/exp-{experiment.name}.wasm"
            generate_duel(work, hill, experiment.engine)
        else:
            generate_duel(work, hill)
        extra = ["-DAMARS_SHARED_CORE", "-DAMARS_WASM", "-Iwasm", "-I", work, work/"duel.s"]
        # Clang runs wasm-opt, which would inline the duel loop into its only caller.
        # V8 runs the separate function faster. See wasm/EXPERIMENTS.md.
        exports.append("wasm_duel")
        if experiment:
            extra.extend(experiment.flags)
        if hill:
            core, processes = hill
            extra.extend([f"-DEXMARS_FIXED_CORESIZE={core}", f"-DEXMARS_FIXED_PROCESSES={processes}"])
            output = f"wasm/amars-c{core}-p{processes}.wasm"
    sources = ["amars.c", src/"pmars.c", src/"match.c"]
    if check:
        core, processes = check
        extra.extend(["-DWASM_CHECK", f"-DDUEL_CORE={core}", f"-DDUEL_PROCS={processes}"])
        sources = ["tests/check.c", "tests/trace.c", "wasm/melee_check.c"]
        exports = ["_initialize", "amars_cli_main", "digests", "trace_check", "melee_check"]
        output = work / Path(output).name
    subprocess.run([clang, "--target=wasm32-unknown-emscripten", f"--sysroot={root}",
                    "-nostdlib", "-std=gnu17", "-O3", "-fno-strict-aliasing",
                    "-mexception-handling", "-mllvm", "-wasm-enable-sjlj",
                    "-Dmain=amars_cli_main", "-I", src, *extra, *sources,
                    src/"sim.c", src/"pspace.c", lib/"crt1_reactor.o",
                    "-L", lib, "-lc", "-lemmalloc", "-lstandalonewasm-memgrow-pure",
                    "-lcompiler_rt-wasmsjlj", "-Wl,--no-entry,--strip-all,-z,stack-size=2097152",
                    "-Wl,--max-memory=536870912",
                    *(f"-Wl,--export={name}" for name in exports),
                    "-o", output], check=True)
    return output

if __name__ == "__main__":
    core, processes, target = settings(targets=True)
    if target in ("wasm", "wasm-reference", "wasm-fixed"):
        with tempfile.TemporaryDirectory() as work:
            hill = (core, processes) if target == "wasm-fixed" else None
            build_wasm(Path(work), target == "wasm-reference", hill=hill)
        raise SystemExit
    if target == "reference":
        build("exMARS", src/"pmars.c", False)
        raise SystemExit
    prepare()
    if target == "small":
        build("aMARS-small", src/"pmars.c", True, small=True)
        raise SystemExit
    if target:
        binding(target, core, processes)
        raise SystemExit
    name = executable(core, processes)
    build(name, src/"pmars.c", True, core, processes)
