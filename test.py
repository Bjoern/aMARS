from pathlib import Path
import re
import subprocess
import sys
from build import prepare, build, settings, executable, binding, src, EXE, WINDOWS, LIBRARY, ARM64, DARWIN

core, processes = settings()
prepare()

def check_engines(path):
    nm = ["nm", "-U"] if DARWIN else ["nm", "--defined-only"]
    symbols = {line.split()[-1].split(".")[0].lstrip("_") for line in
               subprocess.check_output([*nm, path], text=True).splitlines()
               if line.split()}
    required = ({"arm_round", "arm_duel", "arm_solo"} if ARM64 else
                {"duel", "runtime_duel", "expanded_duel", "expanded_runtime_duel", "melee", "solo"})
    missing = required - symbols
    forbidden = {"sim_general", "sim_two", "sim_two_early", "sim_trace_loop"} & symbols
    if missing or forbidden:
        raise RuntimeError(f"{path} missing assembly {missing}, C interpreters present {forbidden}")

cli = "./"+executable(core, processes)+EXE
check_engines(cli)
removed = subprocess.run([cli, "-E"], capture_output=True, text=True)
if not removed.returncode or "unknown option 'E'" not in removed.stdout + removed.stderr:
    raise RuntimeError("The CLI should reject the retired -E option")

for position, accepted in (("0", True), ("99", False), ("100", True), ("7901", True),
                           ("1073741824", True), ("1073741825", False), ("4294967396", False),
                           ("999999999999999999999999999", False), ("100oops", False)):
    run = subprocess.run([cli, "-F", position, "examples/copy.red", "examples/split.red"],
                         capture_output=True, text=True)
    if (run.returncode == 0) != accepted:
        raise RuntimeError(f"-F {position} with the default separation: exit {run.returncode}")
    if not accepted and position.isdigit() and "1073741824" not in run.stderr:
        raise RuntimeError(f"-F range missing from error: {run.stderr}")

def check(asm, source, *, small=False):
    build("check", source, asm, core, processes, small=small)
    return subprocess.check_output(["./check"+EXE]).splitlines()

for source in ["tests/check.c", "tests/schedules.c", "tests/trace.c"]:
    c = check(False, source)
    a = check(True, source)
    if c != a:
        raise RuntimeError(next(((x,y) for x,y in zip(c,a) if x!=y), "missing output"))
    if WINDOWS and (core, processes) == (8000, 8000) and source != "tests/trace.c":
        if check(True, source, small=True) != c:
            raise RuntimeError(f"Small Windows engine disagrees with C in {source}")
    print(core, processes, a[-1].decode())
build("survival", "tests/survival.c", True, core, processes, flags=[src/"match.c"])
subprocess.run(["./survival"+EXE], check=True)
build("early", "tests/early.c", True, core, processes)
subprocess.run(["./early"+EXE], check=True)
subprocess.run([sys.executable,"tests/pmars_compat/run.py",cli],check=True)

if (core, processes) == (8000, 8000):
    if WINDOWS:
        build("aMARS-small", src/"pmars.c", True, small=True)
        small_cli = "./aMARS-small.exe"
        if Path(small_cli).stat().st_size >= Path(cli).stat().st_size:
            raise RuntimeError("Small Windows build did not reduce executable size")
        subprocess.run([sys.executable, "tests/pmars_compat/run.py", small_cli], check=True)
    binding("library", core, processes)
    check_engines(LIBRARY)
    if DARWIN:
        declared = set(re.findall(r"\b((?:amars|ex)_\w+)\(", Path("amars.h").read_text()))
        exports = subprocess.check_output(["nm", "-gU", LIBRARY], text=True)
        exported = {line.split()[-1][1:] for line in exports.splitlines() if line.split()}
        if declared != exported:
            raise RuntimeError(f"Unexpected or missing exports: {exported ^ declared}")
        print(f"Mach-O checks passed ({len(exported)} exports)")
    elif not WINDOWS:
        subprocess.run([sys.executable, "tests/elf.py", LIBRARY], check=True)
    for client in ("native", "contexts"):
        output = f"{client}-test"+EXE
        # Look up the library next to the test executable.
        link = [] if WINDOWS else ["-pthread", "-Wl,-rpath,@loader_path" if DARWIN else "-Wl,-rpath,$ORIGIN"]
        subprocess.run(["gcc", f"tests/{client}.c", "-L.", "-lamars", *link, "-o", output], check=True)
        # Invalid parser inputs deliberately produce diagnostics on stderr.
        result = subprocess.run(["./"+output], stderr=subprocess.PIPE)
        if result.returncode:
            sys.stderr.buffer.write(result.stderr)
            result.check_returncode()
