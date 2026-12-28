from pathlib import Path
import argparse
import os
import platform
import json
import shutil
import sys
import sysconfig
import subprocess

ARM64 = sys.platform == "darwin" and platform.machine() == "arm64"
if ARM64:
    from arm64.generate import generate
else:
    from handlers import generate

os.chdir(Path(__file__).resolve().parent)
src = Path("vendor/exmars")
WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""
LIBRARY = "amars.dll" if WINDOWS else "libamars.dylib" if ARM64 else "libamars.so"

def settings(targets=False):
    parser = argparse.ArgumentParser(description="Choose the assembly fast path. CLI defaults stay unchanged.")
    parser.add_argument("--core", type=int, default=8000)
    parser.add_argument("--processes", type=int, help="Defaults to core size")
    if targets:
        group = parser.add_mutually_exclusive_group()
        for option in ("reference", "library", "python-extension", "ruby-extension"):
            group.add_argument("--"+option, action="store_const", const=option, dest="target")
    args = parser.parse_args()
    core = args.core
    processes = core if args.processes is None else args.processes
    if not 16 <= core <= 65535 or not 1 <= processes <= 65535:
        parser.error("Use core 16..65535 and processes 1..65535")
    return (core, processes, args.target) if targets else (core, processes)

def executable(core, processes):
    return "aMARS" if (core, processes) == (8000, 8000) else f"aMARS-c{core}-p{processes}"

def build(output, main, asm, core=8000, processes=8000, *, shared=False, flags=(), libs=()):
    sources = [src/"sim.c"]
    defines = []
    if asm:
        defines = ["-DAMARS_ARM64" if ARM64 else "-DAMARS_AUTO_HANDLERS",
                   "-DAMARS_PREPARED", "-DAMARS_ASSEMBLY", "-I.", '-DPROGRAM_NAME="aMARS"']
        sources.extend(["arm64/engine.S", "arm64/duel.S", "arm64/solo.S"] if ARM64 else
                       ["duel.S", "runtime.S", "expanded.S", "expanded_runtime.S", "melee.S", "solo.S"])
    if shared or main == src/"pmars.c":
        sources.append(src/"match.c")
    if shared:
        sources.append(src/"pmars.c")
    subprocess.run(["gcc", "-std=gnu17", "-O3", "-fomit-frame-pointer", "-I", src,
                    f"-DDUEL_CORE={core}", f"-DDUEL_PROCS={processes}",
                    *defines, *flags,
                    main, src/"pspace.c", *sources, *libs, "-o",
                    output if shared else output+EXE], check=True)

def binding(target, core, processes):
    flags = ["-shared", "-Dmain=amars_cli_main"]
    libs = []
    if ARM64:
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
        include = headers if ARM64 and (headers/"Python.h").exists() else sysconfig.get_path("include")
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

if __name__ == "__main__":
    core, processes, target = settings(targets=True)
    if target == "reference":
        build("exMARS", src/"pmars.c", False)
        raise SystemExit
    prepare()
    if target:
        binding(target, core, processes)
        raise SystemExit
    name = executable(core, processes)
    build(name, src/"pmars.c", True, core, processes)
