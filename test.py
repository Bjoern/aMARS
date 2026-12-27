import subprocess
import sys
from build import prepare, build, settings, executable

core, processes = settings()
prepare()

def check(asm):
    build("check", "tests/check.c", asm, core, processes)
    return subprocess.check_output(["./check.exe"]).splitlines()

c = check(False)
a = check(True)
if c != a:
    raise RuntimeError(next(((x,y) for x,y in zip(c,a) if x!=y), "missing output"))
print(core, processes, a[-1].decode())
build("survival", "tests/survival.c", True, core, processes)
subprocess.run(["./survival.exe"], check=True)
subprocess.run([sys.executable,"tests/pmars_compat/run.py","./"+executable(core,processes)+".exe"],check=True)
