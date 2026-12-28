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


def address(ptr, base, offset=14):
    # All field loads and predecrements zero-extend to 64 bits.
    return [f"add {ptr}, {base}, x{offset}, lsl #3", f"sub x15, {ptr}, x20",
            f"cmp {ptr}, x0", f"csel {ptr}, x15, {ptr}, hs"]


def decrement(ptr, off, duel):
    # Duels keep the largest field value in w4.
    last = "w4" if duel else "w15"
    lines = [] if duel else ["sub w15, w5, #1"]
    return lines + [f"ldrh w14, [{ptr}, #{off}]", "subs w14, w14, #1",
                    f"csel w14, {last}, w14, lo", f"strh w14, [{ptr}, #{off}]"]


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
        if not first or trace or op not in ("dat", "copy", "mov", "add", "sub", "mul", "div", "mod", "ldp", "stp", "nop", "slt"):
            lines.append(f"mov {ptr}, x8")
    elif first:
        lines.append("ldrh w14, [x8]")
        lines += address(ptr, "x8")
    else:
        lines += address(ptr, "x8", 10)
    post = mode in (4, 7)
    off = 2 if mode < 5 else 0
    if mode >= 2:
        if trace:
            lines += mark(ptr, 12 if side else 2)
        if mode in (3, 6):
            lines += decrement(ptr, off, duel)
        else:
            lines.append(f"ldrh w14, [{ptr}, #{off}]")
        if post and need:
            lines.append(f"add x17, {ptr}, #{off}")
        if need:
            lines += address(ptr, ptr)
    # Save the value before postincrement even when the pointer aliases it.
    if not short and op not in (("jmp", "nop", "jmz", "jmn", "djn") if first
                                else ("jmp", "nop", "mov", "copy", "ldp")):
        src = "x8" if (mode == 1 and first and not trace and op in ("copy", "mov", "add", "sub", "mul", "div", "mod", "ldp", "stp", "slt")) else ptr
        # MOV.I copies the whole cell.
        reg = "x11" if op == "copy" and not trace else val
        lines.append(f"ldr {reg}, [{src}]")
    if post:
        dst = "[x17]" if need else f"[{ptr}, #{off}]"
        lines += ["add w14, w14, #1", "cmp w14, w5", "csel w14, wzr, w14, eq",
                  f"strh w14, {dst}"]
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
        slots = "w17" if duel else "w23"
        if duel:
            lines.append("ldr w17, [sp, #ARG_SLOT(2)]")
        lines += [extract("w14", "w11", a) if op == "ldp" else extract("w14", "w12", b),
                  f"udiv w15, w14, {slots}", f"msub w14, w15, {slots}, w14"]
        if duel:
            lines.append(r"load_space \pspace_off")
        else:
            lines += ["ldr w15, [x2, #40]", "ldr x15, [x4, x15, lsl #3]"]
        lines += ["ldr x16, [x15]", "add x15, x15, #20",  # private slot zero
                  "add x16, x16, x14, lsl #1", "cmp w14, #0", "csel x15, x15, x16, eq"]
        if op == "ldp":
            lines += ["ldrh w14, [x15]", f"strh w14, [x10, #{dest}]"]
        else:
            lines += [extract("w14", "w11", a), "strh w14, [x15]"]
    elif op in ("djn", "jmz", "jmn"):
        if op == "djn":
            for _, b in pairs:
                lines += decrement("x10", 2 if b == "b" else 0, duel)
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
        if len(pairs) == 2 and op != "slt":
            if pairs[0][0] == "b":
                lines.append("ror w11, w11, #16")
            lines += ["cmp w11, w12", f"b.ne {fail}"]
        else:
            for a, b in pairs:
                lines += [extract("w14", "w11", a), extract("w15", "w12", b),
                          "cmp w14, w15", f"b.{'hs' if op == 'slt' else 'ne'} {fail}"]
        return lines + [f"b {success}"]
    else:
        divide = op in ("div", "mod")
        for a, b in pairs:
            lines += [extract("w14", "w11", a), extract("w15", "w12", b)]
            if op == "div":
                # A zero divisor kills the process after the other field commits.
                lines += ["cbz w14, 1f", "udiv w15, w15, w14"]
            elif op == "mod":
                lines += ["cbz w14, 1f", "udiv w16, w15, w14", "msub w15, w16, w14, w15"]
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


def generate(threaded_n=10, cluster=True):
    counts = json.loads(Path("tuning/profile.json").read_text())
    ranked = [int(i) for i in sorted(counts, key=counts.get, reverse=True)]
    hot = set(ranked[:128])
    threaded = set(ranked[:threaded_n])
    for filename in ("round.inc", "duel.inc", "trace.inc"):
        trace = filename == "trace.inc"
        duel = filename == "duel.inc"
        bodies = {}
        weights = {}
        def label(lines, weight=0):
            key = tuple(lines)
            name = bodies.setdefault(key, f"Lbody{len(bodies)}")
            weights[key] = weights.get(key, 0) + weight
            return name

        handlers = []
        table = []
        for op in ops:
            for mod in range(8):
                if mod == 7:
                    target = "Ldie"
                elif op in simple:
                    target = "L" + simple[op]
                elif op == "mov" and mod == 6 and not trace:
                    target = "Lnext"
                else:
                    target = label(handler(op, mod, trace, duel))
                handlers.append(target)
                for mode in range(64):
                    i = len(table)
                    if mod == 7:
                        table.append("Ldie")
                        continue
                    w = counts.get(str(i), 0)
                    kind = "copy" if op == "mov" and mod == 6 else op
                    # Cold encodings share a decoder for each pair of modes.
                    direct = i in hot or kind in ("dat", "spl", "copy")
                    if not direct:
                        kind = None
                    body = operand(mode & 7, True, kind, trace, duel)
                    body += operand(mode >> 3, False, kind, trace, duel)
                    if kind == "copy" and not trace:
                        body.append("str x11, [x10]")
                        body.append(r"next_dispatch_\side" if duel and i in threaded else "b Lnext")
                    elif duel and i in threaded:
                        if op == "dat":
                            body.append(r"die_dispatch_\side")
                        elif op == "spl":
                            body.append(r"split_dispatch_\side")
                        elif op == "jmp":
                            body.append(r"jump_dispatch_\side")
                        elif op == "nop":
                            body.append(r"next_dispatch_\side")
                        elif op in ("djn", "jmz", "jmn"):
                            pairs = fields[mod].split()
                            if op == "djn":
                                for _, b in pairs:
                                    body += decrement("x10", 2 if b == "b" else 0, duel)
                            body += ["ldrh w15, [x23, #6]", "ldrh w10, [x23, #2]"]
                            if len(pairs) == 1:
                                body.append(extract("w12", "w12", pairs[0][1]))
                            body.append("step_pc")
                            if op == "djn" and len(pairs) == 2:
                                body += ["mov w14, #65537", "cmp w12, w14"]
                            else:
                                body.append(f"cmp w12, #{int(op == 'djn')}")
                            cond = "eq" if op == "jmz" else "ne"
                            body += [f"csel x8, x9, x8, {cond}", r"enqueue \tail, x8",
                                     r"finish_dispatch_\side"]
                        else:
                            h = handler(op, mod, trace, duel)
                            if h[-1] == "b Lnext":
                                body += h[:-1] + [r"next_dispatch_\side"]
                            else:
                                body.append("b " + target)
                    elif direct:
                        body.append("b " + target)
                    else:
                        if duel:
                            body += ["ldrh w13, [x8, #4]", "adr x14, Lops", "lsr w13, w13, #6",
                                     "ldrsw x15, [x14, x13, lsl #2]", r"add x15, \disp, x15", "br x15"]
                        else:
                            body += ["lsr w13, w13, #6", "adr x14, Lops",
                                     "ldrsw x15, [x14, x13, lsl #2]", "add x15, x19, x15", "br x15"]
                    table.append(label(body, w))
        items = list(bodies.items())
        if cluster:
            items.sort(key=lambda kv: weights.get(kv[0], 0), reverse=True)
        base = "Ldispatch"
        if duel:
            # Core cells store handler offsets from Lbase (see duel.S).
            base = "Lbase"
            items.sort(key=lambda kv: kv[1] != table[0])
            items.insert(1, (("sub x8, x8, x20", "ldrh w15, [x8, #6]", "ldrh w10, [x8, #2]",
                              r"add x15, \disp, x15, lsl #2", "br x15"), "Lsentinel"))
            # Invalid encodings are rejected before a round.
            table = [base if target == "Ldie" else target for target in table]
            table.append("Lsentinel")
        out = []
        for name, entries in [("Lops", handlers), ("Ldispatch", table)]:
            out.append(name + ":")
            for entry in entries:
                out.append(f"    .long {entry} - {base}")
        if duel:
            out.append("Lbase:")
        for body, name in items:
            out.append(name + ":")
            out.extend("    " + line for line in body)
        source = "\n".join(out) + "\n"
        if duel:
            # Each expansion of the duel macro has private branch labels.
            source = re.sub(r"\bL\w+", lambda m: m[0] + r"\side", source)
        Path("arm64", filename).write_text(source)
