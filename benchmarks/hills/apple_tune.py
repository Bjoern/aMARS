"""Generate benchmark-only variants of the two Apple duel loops.

Work on the preprocessed assembly so the experimental instructions do not
affect the production generator. Each binary is private to one hill.
"""
from pathlib import Path
import re
import subprocess as sp

here = Path(__file__).resolve().parent
variants = ("fixed", "half", "madd", "flat", "ahead", "dual", "dualfixed", "dualahead")


def specialize(code, cells, processes):
    # The standard 8,000-cell hill needs a register operand. Smaller hills
    # can use 12-bit immediates directly in compare/add/sub instructions.
    if cells * 6 > 65535:
        raise ValueError("This experiment only covers the benchmark hills")
    code = code.replace("mov w20, #6\n    mul w20, w20, w5",
                        f"mov w5, #{cells}\n    mov w6, #{processes}\n    mov w20, #{cells*6}")
    code = re.sub(r"add w15, w5, #1\n    cmp w6, w15, lsr #1\n    b.lo (Lcommit\S*)",
                  r"b \1" if 2*processes < cells else "", code)
    if processes <= 4095:
        code = code.replace("cmp w15, w6", f"cmp w15, #{processes}")
    if cells <= 4095:
        code = re.sub(r"((?:add|subs|cmp) w\d+, (?:w\d+, )?)w5$", rf"\g<1>#{cells}",
                      code, flags=re.MULTILINE)
    if cells * 6 <= 4095:
        code = re.sub(r"(sub x\d+, x\d+, )x20", rf"\g<1>#{6*cells}", code)
    return code


def variant(name, cells, processes):
    dual = name in ("dual", "dualfixed")
    options = ["-DAMARS_SHIFT_ADD"] if name.startswith("dual") else ["-DAMARS_ARM_BASELINE"]
    original = sp.check_output(["gcc", "-E", "-P", *options, "arm64/duel.S"], text=True)
    s = original
    if dual:
        # Isolate duplicated loops from the lookahead used in production.
        s = s.replace("    ldr x23, [x26]", "    ldr x23, [sp, #96]")
        s = s.replace(r"mov x8, x23" + "\n" + r"    ldr x23, [\next_head]", r"ldr x8, [\head]")
        s = s.replace("    ldr w17, [sp, #96]\n", "")
        s = s.replace("udiv w15, w14, w17", "udiv w15, w14, w23")
        s = s.replace("msub w14, w15, w17", "msub w14, w15, w23")
    if name in ("fixed", "dualfixed"):
        s = specialize(s, cells, processes)
    if name == "half":
        s = s.replace(".long ", ".short (").replace(" - Ldispatch", " - Ldispatch) / 4")
        s = s.replace("ldrsw x15, [x19, w13, uxtw #2]", "ldrsh x15, [x19, w13, uxtw #1]")
        s = s.replace("ldrsw x15, [x14, x13, lsl #2]", "ldrsh x15, [x14, x13, lsl #1]")
        s = s.replace("add x15, x19, x15", "add x15, x19, x15, lsl #2")
    if name in ("madd", "ahead"):
        s = s.replace("ldr x23, [sp, #96]", "mov x23, #6" if name == "madd" else "")
        s = s.replace("udiv w15, w14, w23", "ldr w17, [sp, #96]\n    udiv w15, w14, w17")
        s = s.replace("msub w14, w15, w23", "msub w14, w15, w17")
    if name == "madd":
        s = re.sub(r"add w15, w(\d+), w\d+, lsl #1\n    add (x\d+), (x\d+), x15, lsl #1",
                   r"madd \2, x\1, x23, \3", s)
    if name == "ahead":
        s = s.replace("Lturn:\n    ldr x8, [x26]",
                      "    ldr x23, [x26]\nLturn:\n    mov x8, x23\n    ldr x23, [x28]")
    if name == "flat":
        s = s.replace("    tbnz w3, #0, Lsecond\n    br x15\nLsecond:\n", "")
    # Fail before running if edits to the production loop invalidated a
    # transformation (particularly a partial register reassignment).
    expected = {
        "madd": ("mov x23, #6", "madd x9,", "madd x10,", "ldr w17, [sp, #96]"),
        "half": ("ldrsh x15, [x19", "ldrsh x15, [x14", ".short ("),
        "flat": ("br x15",),
        "ahead": ("ldr x23, [x26]", "mov x8, x23", "ldr x23, [x28]", "ldr w17, [sp, #96]"),
        "dualahead": (r"ldr x23, [\next_head]", r"add w15, w\field"),
    }
    checks = list(expected.get(name, ()))
    if dual:
        checks.extend([r"ldr x8, [\head]", "ldr x23, [sp, #96]", "udiv w15, w14, w23"])
    if name.endswith("fixed"):
        checks.extend([f"mov w5, #{cells}", f"mov w6, #{processes}", f"mov w20, #{cells*6}"])
    if not checks or any(token not in s for token in checks) or (name == "flat" and "Lsecond" in s):
        raise ValueError(f"{name} transformation no longer matches arm64/duel.S")
    return s


def build_variants(out, hill, cells, processes):
    paths = {}
    for name in variants:
        binary = out / (hill + "-" + name)
        asm = binary.with_suffix(".s")
        asm.write_text(variant(name, cells, processes))
        extra = ["-DHILL_PSPACE"] if hill == "pspace" else []
        sp.run(["gcc", "-std=gnu17", "-O3", "-fomit-frame-pointer", "-fno-strict-aliasing",
                "-Ivendor/exmars", "-I.", "-DEARLY=1", "-DAMARS_ASSEMBLY", "-DAMARS_ARM64",
                "-DAMARS_PREPARED", *extra, here/"exhaust_adapter.c", "vendor/exmars/pspace.c",
                "vendor/exmars/sim.c", "arm64/engine.S", "arm64/solo.S", asm, "-o", binary],
               check=True)
        paths[name] = binary
    return paths
