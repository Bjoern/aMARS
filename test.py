import subprocess
import sys
from build import prepare, build, settings, executable, binding, src, EXE, WINDOWS, LIBRARY

core, processes = settings()
prepare()

def check_engines(path):
    symbols = {line.split()[-1].split(".")[0] for line in
               subprocess.check_output(["nm", "--defined-only", path], text=True).splitlines()
               if line.split()}
    missing = {"duel", "runtime_duel", "expanded_duel", "expanded_runtime_duel", "melee", "solo"} - symbols
    forbidden = {"sim_general", "sim_two", "sim_two_early", "sim_trace_loop"} & symbols
    if missing or forbidden:
        raise RuntimeError(f"{path} missing assembly {missing}, C interpreters present {forbidden}")

cli = "./"+executable(core, processes)+EXE
check_engines(cli)
removed = subprocess.run([cli, "-E"], capture_output=True, text=True)
if not removed.returncode or "unknown option 'E'" not in removed.stdout + removed.stderr:
    raise RuntimeError("The CLI should reject the retired -E option")

def check(asm, source):
    build("check", source, asm, core, processes)
    return subprocess.check_output(["./check"+EXE]).splitlines()

for source in ["tests/check.c", "tests/schedules.c", "tests/trace.c"]:
    c = check(False, source)
    a = check(True, source)
    if c != a:
        raise RuntimeError(next(((x,y) for x,y in zip(c,a) if x!=y), "missing output"))
    print(core, processes, a[-1].decode())
build("survival", "tests/survival.c", True, core, processes, flags=[src/"match.c"])
subprocess.run(["./survival"+EXE], check=True)
subprocess.run([sys.executable,"tests/pmars_compat/run.py",cli],check=True)

if (core, processes) == (8000, 8000):
    binding("library", core, processes)
    check_engines(LIBRARY)
    if not WINDOWS:
        subprocess.run([sys.executable, "tests/elf.py", LIBRARY], check=True)
    for client in ("native", "contexts"):
        output = f"{client}-test"+EXE
        # Find libamars.so next to the program, as Windows does for DLLs.
        link = [] if WINDOWS else ["-pthread", "-Wl,-rpath,$ORIGIN"]
        subprocess.run(["gcc", f"tests/{client}.c", "-L.", "-lamars", *link, "-o", output], check=True)
        # Invalid parser inputs deliberately produce diagnostics on stderr.
        result = subprocess.run(["./"+output], stderr=subprocess.PIPE)
        if result.returncode:
            sys.stderr.buffer.write(result.stderr)
            result.check_returncode()
