"""Generate fMARS 0.0.207 in a private build directory for Apple Clang."""
import os
from pathlib import Path
import re
import shutil
import subprocess as sp

here = Path(__file__).resolve().parent


def build_fmars(source, out, suite, guile):
    work = out / ("fmars-" + suite)
    work.mkdir(parents=True, exist_ok=True)
    for path in [*source.glob("*.scm"), *source.glob("*.h"),
                 source/"fmars.cfg", source/"fmars.c", source/"fm_asm.c"]:
        shutil.copyfile(path, work/path.name)
    sp.run(["patch", "-p1", "-i", here/"fmars-divmod.patch"], cwd=work, check=True)
    srfi = work / "srfi-26.scm"
    srfi.write_bytes(srfi.read_bytes().replace(b"(use-modules (ice-9 syncase))", b""))
    # Darwin already declares stack_t in the system headers.
    asm = work / "fm_asm.c"
    asm.write_bytes(re.sub(rb"\bstack_t\b", b"fm_stack_t", asm.read_bytes()))

    def scheme(*args, data=b""):
        return sp.check_output([guile, *args], input=data, cwd=work,
                               env=dict(os.environ, GUILE_AUTO_COMPILE="0"))

    (work/"fm_types.h").write_bytes(scheme("-s", "header.scm"))
    corpus = (here / (suite + ".set")).read_bytes()
    (work/"fm_sim_tmp.c").write_bytes(scheme("-s", "code.scm", data=corpus))
    includes = scheme("-l", "skel.scm", "-c", "(display includes/defines)")
    code = includes + sp.check_output(["gcc", "-E", "-P", "fm_sim_tmp.c"], cwd=work)
    # fMARS compares label addresses in SEQ.I and SNE.I. Clang can fold
    # identical blocks even if they represent different Redcode. A distinct
    # assembler comment at each label preserves identity without a runtime op.
    labels = set(re.findall(rb"=\s*&&(\w+)", code)) - {b"panic"}
    pattern = rb"\b(" + b"|".join(sorted(labels)) + rb"):"
    code, count = re.subn(pattern, rb'\1: __asm__ volatile ("// \1");', code)
    if not labels or count != len(labels):
        raise ValueError("Unexpected fMARS dispatch table")
    (work/"fm_sim.c").write_bytes(code)
    sp.run(["gcc", "-std=gnu17", "-O3", "-fomit-frame-pointer", "-fno-strict-aliasing",
            "-Wno-parentheses", "-I.", "-DCHECK_LABELS", here/"fmars_adapter.c",
            "fmars.c", "fm_sim.c", "fm_asm.c", "-o", "fmars"], cwd=work, check=True)
    return work / "fmars"
