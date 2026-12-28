"""Generate Apple arm64 Redcode handlers and PC-relative dispatch tables."""
import json
import re
from pathlib import Path
from handlers import ops, fields, simple


def mark(ptr, mask):
    # Trace bytes use the same stride as core. Preserve the other marks.
    lines = [f"add x16, {ptr}, x26", "ldrb w17, [x16]",
             f"orr w17, w17, #{mask}", "strb w17, [x16]"]
    if mask & 4:
        lines.append("add w27, w27, #1")
    return lines


def address(ptr, base, duel, offset=14):
    # All field loads and predecrements zero-extend to 64 bits.
    if duel:
        lines = [f"cell_address {ptr}, {base}, {offset}"]
    else:
        lines = [f"add w15, w{offset}, w{offset}, lsl #1", f"add {ptr}, {base}, x15, lsl #1"]
    return lines + [f"sub x15, {ptr}, x20", f"cmp {ptr}, x0", f"csel {ptr}, x15, {ptr}, hs"]


def decrement(ptr, off):
    return [f"ldrh w14, [{ptr}, #{off}]", "subs w14, w14, #1",
            "add w15, w14, w5", "csel w14, w15, w14, lo",
            f"strh w14, [{ptr}, #{off}]"]


def operand(mode, first, op, trace, duel):
    ptr, val = ("x9", "w11") if first else ("x10", "w12")
    short = op in ("dat", "spl")
    read = first or not (short or op == "copy")
    need = not short or (first and (trace or op == "spl"))
    side = mode in (3, 4, 6, 7)
    if not need and not side:
        return []
    lines = []
    if mode == 1:
        lines.append(f"mov {ptr}, x8")
    elif first:
        lines.append("ldrh w14, [x8]")
        lines += address(ptr, "x8", duel)
    else:
        lines += address(ptr, "x8", duel, 10)
    post = mode in (4, 7)
    off = 2 if mode < 5 else 0
    if mode >= 2:
        if trace:
            lines += mark(ptr, 12 if side else 2)
        if mode in (3, 6):
            lines += decrement(ptr, off)
        else:
            lines.append(f"ldrh w14, [{ptr}, #{off}]")
        if post:
            lines.append(f"add x17, {ptr}, #{off}")
        if need:
            lines += address(ptr, ptr, duel)
    # Save the value before postincrement even when the pointer aliases it.
    if not short and op not in (("jmp", "nop", "jmz", "jmn", "djn") if first
                                else ("jmp", "nop", "mov", "copy")):
        lines.append(f"ldr {val}, [{ptr}]")
    if post:
        lines += ["add w14, w14, #1", "cmp w14, w5", "csel w14, wzr, w14, eq",
                  f"strh w14, [x17]"]
    if trace and read and mode != 1:
        lines += mark(ptr, 2)
    return lines


def extract(reg, src, field):
    return f"uxth {reg}, {src}" if field == "a" else f"lsr {reg}, {src}, #16"


def handler(op, mod, trace, duel):
    pairs = fields[mod].split()
    lines = []
    write = mark("x10", 4) if trace else []
    if op in ("mov", "djn", "ldp", "add", "sub", "mul"):
        lines += write
    if op == "mov":
        if mod == 6:
            lines += ["ldrh w14, [x9, #4]", "strh w14, [x10, #4]"]
        if pairs[0][0] == "b":
            lines.append("ror w11, w11, #16")
        lines.append("str w11, [x10]" if len(pairs) == 2 else
                     f"strh w11, [x10, #{2 if pairs[0][1]=='b' else 0}]")
    elif op in ("ldp", "stp"):
        a, b = pairs[0] if len(pairs) == 1 else "bb"
        dest = 2 if b == "b" else 0
        # In duels x23 holds the opponent's next PC, so load the slot
        # count only in P-space handlers.
        slots, warrior = ("w17", r"\warrior") if duel else ("w23", "x2")
        if duel:
            lines.append("ldr w17, [sp, #96]")
        lines += [extract("w14", "w11", a) if op == "ldp" else extract("w14", "w12", b),
                  f"udiv w15, w14, {slots}", f"msub w14, w15, {slots}, w14",
                  f"ldr w15, [{warrior}, #40]", "load_space" if duel else "ldr x15, [x4, x15, lsl #3]",
                  "ldr x16, [x15]", "add x15, x15, #20",  # private slot zero
                  "add x16, x16, x14, lsl #1", "cmp w14, #0", "csel x15, x15, x16, eq"]
        if op == "ldp":
            lines += ["ldrh w14, [x15]", f"strh w14, [x10, #{dest}]"]
        else:
            lines += [extract("w14", "w11", a), "strh w14, [x15]"]
    elif op in ("djn", "jmz", "jmn"):
        if op == "djn":
            for _, b in pairs:
                lines += decrement("x10", 2 if b == "b" else 0)
        if len(pairs) == 1:
            lines.append(extract("w12", "w12", pairs[0][1]))
        if op == "djn" and len(pairs) == 2:
            lines += ["mov w14, #65537", "cmp w12, w14"]
        else:
            lines.append(f"cmp w12, #{int(op == 'djn')}")
        lines.append("b.eq Ljump" if op == "jmz" else "b.ne Ljump")
    elif op in ("seq", "sne", "slt"):
        fail, success = ("Lskip", "Lnext") if op == "sne" else ("Lnext", "Lskip")
        if mod == 6 and op != "slt":
            lines += ["ldrh w14, [x9, #4]", "ldrh w15, [x10, #4]",
                      "cmp w14, w15", f"b.ne {fail}"]
        for a, b in pairs:
            lines += [extract("w14", "w11", a), extract("w15", "w12", b),
                      "cmp w14, w15", f"b.{'hs' if op == 'slt' else 'ne'} {fail}"]
        return lines + [f"b {success}"]
    else:
        divide = op in ("div", "mod")
        for a, b in pairs:
            lines += [extract("w14", "w11", a), extract("w15", "w12", b)]
            if divide:
                # A zero divisor kills the process after the other field commits.
                lines += ["cbz w14, 1f", "udiv w16, w15, w14",
                          "mov w15, w16" if op == "div" else "msub w15, w16, w14, w15"]
            elif op == "mul":
                lines += ["mul w15, w15, w14", "udiv w16, w15, w5", "msub w15, w16, w5, w15"]
            elif op == "add":
                lines += ["add w15, w15, w14", "subs w16, w15, w5", "csel w15, w16, w15, hs"]
            else:
                assert op == "sub"
                lines += ["subs w15, w15, w14", "add w16, w15, w5", "csel w15, w16, w15, lo"]
            lines.append(f"strh w15, [x10, #{2 if b=='b' else 0}]")
            if divide:
                lines.append("1:")
        if divide:
            if trace:
                if len(pairs) == 1:
                    lines.append(extract("w11", "w11", pairs[0][0]))
                lines += ["cbz w11, Ldie"] + write
            if len(pairs) == 2 or not trace:
                for a, _ in pairs:
                    lines += [extract("w14", "w11", a), "cbz w14, Ldie"]
    return lines + ["b Lnext"]


def generate():
    counts = json.loads(Path("tuning/profile.json").read_text())
    hot = {int(i) for i in sorted(counts, key=counts.get, reverse=True)[:128]}
    for filename in ("round.inc", "duel.inc", "trace.inc"):
        trace = filename == "trace.inc"
        duel = filename == "duel.inc"
        bodies = {}
        def label(lines):
            return bodies.setdefault(tuple(lines), f"Lbody{len(bodies)}")

        handlers = []
        table = []
        for op in ops:
            for mod in range(8):
                if mod == 7:
                    target = "Ldie"
                elif op in simple:
                    target = "L" + simple[op]
                else:
                    target = label(handler(op, mod, trace, duel))
                handlers.append(target)
                for mode in range(64):
                    i = len(table)
                    if mod == 7:
                        table.append("Ldie")
                        continue
                    kind = "copy" if op == "mov" and mod == 6 else op
                    # Cold encodings share a decoder for each pair of modes.
                    direct = i in hot or kind in ("dat", "spl", "copy")
                    if not direct:
                        kind = None
                    body = operand(mode & 7, True, kind, trace, duel)
                    body += operand(mode >> 3, False, kind, trace, duel)
                    if kind == "copy" and not trace:
                        # MOV.I with immediate A already has its opcode in w13.
                        if (mode & 7) != 1:
                            body.append("ldrh w13, [x9, #4]")
                        body += ["str w11, [x10]", "strh w13, [x10, #4]", "b Lnext"]
                    elif direct:
                        body.append("b " + target)
                    else:
                        body += ["lsr w13, w13, #6", "adr x14, Lops",
                                 "ldrsw x15, [x14, x13, lsl #2]", "add x15, x19, x15", "br x15"]
                    table.append(label(body))
        out = []
        for name, entries in [("Lops", handlers), ("Ldispatch", table)]:
            out.append(name + ":")
            for entry in entries:
                out.append(f"    .long {entry} - Ldispatch")
        for body, name in bodies.items():
            out.append(name + ":")
            out.extend("    " + line for line in body)
        source = "\n".join(out) + "\n"
        if duel:
            # Each expansion of the duel macro has private branch labels.
            source = re.sub(r"\bL\w+", lambda m: m[0] + r"\side", source)
        Path("arm64", filename).write_text(source)
