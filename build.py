from pathlib import Path
import argparse
import os
import subprocess
from handlers import generate

os.chdir(Path(__file__).resolve().parent)
src = Path("vendor/exmars")

def settings():
    parser = argparse.ArgumentParser(description="Choose the assembly fast path. CLI defaults stay unchanged.")
    parser.add_argument("--core", type=int, default=8000)
    parser.add_argument("--processes", type=int, help="Defaults to core size")
    args = parser.parse_args()
    core = args.core
    processes = core if args.processes is None else args.processes
    if not 16 <= core <= 65535 or not 1 <= processes <= 65535:
        parser.error("Use core 16..65535 and processes 1..65535")
    return core, processes

def executable(core, processes):
    return "aMARS" if (core, processes) == (8000, 8000) else f"aMARS-c{core}-p{processes}"

def build(output, main, asm, core=8000, processes=8000):
    sources = ["sim.c", "duel.S"] if asm else [src/"sim.c"]
    subprocess.run(["gcc", "-std=gnu17", "-O3", "-fomit-frame-pointer", "-I", src,
                    f"-DDUEL_CORE={core}", f"-DDUEL_PROCS={processes}",
                    *(['-DPROGRAM_NAME="aMARS"'] if asm else []), main, src/"pspace.c", *sources, "-o", output+".exe"], check=True)

def prepare():
    generate()
    loop = (src/"sim_loop.inc").read_text()
    marker = "    w = &(warTab[nwar-1]);"
    if loop.count(marker) != 1:
        raise RuntimeError("exMARS queue initialization changed")
    Path("sim_loop.inc").write_text(loop.replace(marker, Path("bridge.inc").read_text()+marker))
    Path("sim.c").write_bytes((src/"sim.c").read_bytes())

if __name__ == "__main__":
    core, processes = settings()
    prepare()
    name = executable(core, processes)
    build(name, src/"pmars.c", True, core, processes)
    if (core, processes) == (8000, 8000):
        build("exMARS", src/"pmars.c", False)
