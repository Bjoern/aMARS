import subprocess
import sys
from build import prepare, build, settings, executable, binding, src

core, processes = settings()
prepare()

def check(asm, source):
    build("check", source, asm, core, processes, flags=["-DREQUIRE_ASM"])
    return subprocess.check_output(["./check.exe"]).splitlines()

for source in ["tests/check.c", "tests/schedules.c", "tests/trace.c"]:
    c = check(False, source)
    a = check(True, source)
    if c != a:
        raise RuntimeError(next(((x,y) for x,y in zip(c,a) if x!=y), "missing output"))
    print(core, processes, a[-1].decode())
build("survival", "tests/survival.c", True, core, processes, flags=[src/"match.c"])
subprocess.run(["./survival.exe"], check=True)
subprocess.run([sys.executable,"tests/pmars_compat/run.py","./"+executable(core,processes)+".exe"],check=True)

if (core, processes) == (8000, 8000):
    binding("library", core, processes)
    for client in ("native", "contexts"):
        output = f"{client}-test.exe"
        subprocess.run(["gcc", f"tests/{client}.c", "-L.", "-lamars", "-o", output], check=True)
        subprocess.run(["./"+output], check=True)
