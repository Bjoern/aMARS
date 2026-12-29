"""Emit GNU as handlers in exMARS encoding order. Low word A, high word B."""
from pathlib import Path

ops = "dat spl mov djn add jmz sub seq sne slt jmn jmp nop mul mod div ldp stp".split()
fields = ["aa bb", "aa", "bb", "ab", "ba", "ba ab", "aa bb"]
simple = dict(dat="die", spl="split", jmp="jump", nop="next")
suffix = r"\n"

def handler(op, mod):
    lines = []
    emit = lines.append
    pairs = fields[mod].split()
    if op in ("mov","djn","add","sub","mul","ldp"):
        emit("trace_write")
    elif op in ("div","mod"):
        # A partial two-field operation still commits one write.
        mask = "0xffffffff" if len(pairs)==2 else ("0xffff" if pairs[0][0]=="a" else "0xffff0000")
        emit("trace_write "+mask)
    if op in ("ldp", "stp"):
        # F, X and I use B like .B. Operand registers predate postincrement.
        if mod not in (1, 3):
            emit("shr r10d,16")
        dest = 0 if mod in (1, 4) else 2
        if op == "stp" and dest:
            emit("shr r11d,16")
        emit(f"pspace {suffix},{op},{dest}")
    elif op in ("djn", "jmz", "jmn"):
        for _, b in pairs:
            if op == "djn":
                emit(f"decrement r9,{2*(b=='b')}")
        if len(pairs) == 2:
            emit("cmp r11d," + ("65537" if op == "djn" else "0"))
        else:
            if pairs[0][1] == "b":
                emit("shr r11d,16")
            emit("cmp r11w," + str(int(op == "djn")))
        emit(("je" if op == "jmz" else "jne") + " jump" + suffix)
    elif op in ("seq", "sne", "slt"):
        fail, success = ("skip", "next") if op == "sne" else ("next", "skip")
        if mod == 6 and op != "slt":
            emit("mov ax,[r8+4]")
            emit("cmp ax,[r9+4]")
            emit("jne " + fail + suffix)
        if pairs[0][0] == "b":
            emit("ror r10d,16")
        if pairs[0][1] == "b":
            emit("shr r11d,16")
        if len(pairs) == 2 and op != "slt":
            emit("cmp r10d,r11d")
            emit("jne " + fail + suffix)
        else:
            for i in range(len(pairs)):
                if i:
                    emit("shr r10d,16")
                    emit("shr r11d,16")
                emit("cmp r10w,r11w")
                emit(("jae " if op == "slt" else "jne ") + fail + suffix)
        emit("jmp " + success + suffix)
        return tuple(lines)
    elif op == "mov":
        if pairs[0][0] == "b":
            emit("ror r10d,16")
        if len(pairs) == 2:
            emit("mov [r9],r10d")
        else:
            emit("mov [r9+%d],r10w" % (2*(pairs[0][1]=="b")))
    else:
        # Use cached operands for arithmetic. A zero divisor kills the
        # process after committing the other field if that one is valid.
        divide = op in ("mod", "div")
        for a,b in pairs:
            emit("movzx ecx,r10w" if a == "a" else "mov ecx,r10d")
            if a == "b":
                emit("shr ecx,16")
            emit("movzx eax,r11w" if b == "a" else "mov eax,r11d")
            if b == "b":
                emit("shr eax,16")
            result = "ax"
            if divide:
                emit("test ecx,ecx")
                emit("jz 2f")
                emit("xor edx,edx")
                emit("div ecx")
                if op == "mod":
                    result = "dx"
            elif op == "mul":
                emit("imul eax,ecx")
                emit("xor edx,edx")
                emit("load_core")
                emit("div ecx")
                result = "dx"
            elif op == "add":
                emit("add eax,ecx")
                emit("reduce_sum")
                emit("cmovae eax,edx")
            else:
                emit("sub eax,ecx")
                emit("restore_difference")
                emit("cmovb eax,edx")
            emit(f"mov [r9+{2*(b=='b')}],{result}")
            if divide:
                emit("2:")
        if divide:
            for a,b in pairs:
                emit("test r10d," + ("65535" if a == "a" else "0xffff0000"))
                emit("jz die" + suffix)
    emit("jmp next" + suffix)
    return tuple(lines)

def generate():
    labels = {}
    out = [r".macro handlers n", 'tables', ".balign 8", r"ops\n:"]
    for op in ops:
        row = []
        for mod in range(7):
            if op in simple:
                name = simple[op]
            elif op == "mov" and mod == 6:
                name = "copy"
            else:
                name = labels.setdefault(handler(op,mod),op+str(mod)+"_")
            row.append(name + suffix)
        out.append("  .quad " + ",".join(row + ["die"+suffix]))
    out.append(".text")
    for body,name in labels.items():
        out.append(name+suffix+":")
        out.extend("    "+s for s in body)
    out.append(".endm")
    Path("ops.inc").write_text("\n".join(out)+"\n")

    specialize(labels)

def specialize(labels):
    # Rank by the frozen execution counts from tuning/profile.json.
    # Only hot encodings get custom code. The table covers the complete
    # range admitted by bridge.inc, so fetch needs no range branch.
    import json
    counts = json.loads(Path("tuning/profile.json").read_text())
    hot = {int(i) for i in sorted(counts, key=counts.get, reverse=True)[:128]}
    trace_dispatch(labels,hot)
    compact = set(hot)
    # Cover every MOV.I mode pair. DAT and SPL ignore
    # their modifier. Preserve both pre/post side effects, but coalesce
    # modes for operands whose values and addresses are discarded.
    def key(i):
        op, mod, a, b = i >> 9, (i >> 6) & 7, i & 7, (i >> 3) & 7
        if mod == 7:
            return i
        if op in (0, 1):
            if op == 0 and a not in (3, 4, 6, 7):
                a = 0
            if b not in (3, 4, 6, 7):
                b = 0
            return (op << 9) | (b << 3) | a
        if op == 3 and mod in (5, 6):  # DJN.X and DJN.I act like DJN.F
            return (op << 9) | (i & 63)
        return i

    hot.update(range(64))  # DAT
    hot.update(range(512, 576))  # SPL
    hot.update(range(1408, 1472))  # MOV.I
    hot.update(range(1536, 1600))  # DJN.F
    hot = {key(i) for i in hot}

    # Number the distinct (compact, expanded) handler pairs. Cells store the
    # number, so one numbering must serve every engine. Cleared cells are
    # zero, which is also the number of encoding zero.
    numbers, cells, order = {}, [], []
    for i in range(len(ops) << 9):
        pair = (i if i in compact else None, key(i) if key(i) in hot else None)
        if pair not in numbers:
            numbers[pair] = len(order)
            order.append(pair)
        cells.append(numbers[pair])
    Path("numbers.inc").write_text(",".join(map(str, cells))+"\n")
    emit_fast(compact, labels, "fast.inc", [c for c, _ in order])
    emit_fast(hot, labels, "expanded.inc", [e for _, e in order])


def inline(target, args):
    """Finish a hot handler without a jump to a shared tail. Every taken
    branch costs about two cycles on Zen 3. Conditional jumps and compares
    fall through to the outcome that keeps a loop or scan going."""
    body = [] if isinstance(target, str) else list(target[:-1])
    last = target if isinstance(target, str) else target[-1].split()[1][:-2]
    if body and body[-1].endswith("jump"+suffix):
        flip = {"je": "jne", "jne": "je"}[body.pop().split()[0]]
        body.append(flip+" next"+suffix)
        last = "jump"
    return body + ["finish_"+last+args]


def emit_fast(hot, labels, filename, table):
    args = r" \n,\other,\otherhead,\tail"
    out = [r".macro fast n,other,otherhead,tail", 'tables', ".balign 64",r"fasttable\n:"]
    for i in table:
        out.append("  .quad "+("decode" if i is None else f"hot{i}_")+suffix)
    out.append(".text")
    for i in sorted(hot):
        op = i>>9
        mod = (i>>6)&7
        name = ops[op]
        imm_copy = (name == "mov" and mod == 6 and (i&7) == 1)
        out.append("align_hot")
        out.append(f"hot{i}_"+suffix+":")
        unused_a = ("djn", "jmn", "jmz")
        # One load serves both the decrement and the test, unless a
        # postincrement of B may alias the field being decremented.
        single_djn = name == "djn" and len(fields[mod]) == 2 and ((i>>3)&7) not in (4,7)
        for a,mode in [(True,i&7),(False,(i>>3)&7)]:
            ptr = "r8" if a else "r9"
            # Preserve the turn-ahead handler in r11: r8 is dead once A is loaded.
            val = "r10d" if (a or name in unused_a) else "r8d"
            need_ptr = name not in ("dat", "nop") if a else name not in simple
            unused = unused_a if a else ("mov", "ldp")
            need_value = name not in simple and name not in unused and not single_djn
            if not need_ptr and mode not in (3,4,6,7):
                continue
            if imm_copy and a:
                out.append("mov r10,[rbx]")
                continue
            if mode == 1:
                out.append(f"mov {ptr},rbx")
            elif a:
                out.extend(["movzx ecx,word ptr [rbx]","address r8,rbx"])
            off = 2 if mode < 5 else 0
            if mode in (3,6):
                if need_ptr:
                    out.append(f"predec_indir {ptr},{off}")
                else:
                    out.append(f"decrement {ptr},{off}")
            post = mode in (4,7)
            if post:
                out.append(f"lea rdx,[{ptr}+{off}]")
            if mode >= 2 and need_ptr and mode not in (3,6):
                out.append(f"movzx ecx,word ptr [{ptr}+{off}]")
                if post:
                    out.append("lea eax,[rcx+1]")
                out.append(f"address {ptr},{ptr}")
            if need_value:
                # MOV.I copies the whole cell; SEQ.I/SNE.I compare all 48 low bits.
                whole = (a and name == "mov" and mod == 6) or (name in ("seq", "sne") and mod == 6)
                reg = ("r10" if a else "r8") if whole else val
                out.append(f"mov {reg},[{ptr}]")
            if post:
                if need_ptr:
                    out.append("postinc_reg")
                else:
                    out.extend(["movzx eax,word ptr [rdx]","inc eax","postinc_reg"])
        if name == "spl":
            out.append("fast_split"+args)
        elif name == "dat":
            out.extend([r"dec dword ptr [rsp+nprocs0+4*\n]", r"jz lost\n",
                        r"dispatch \n,\other,\otherhead"])
        elif name == "mov" and mod == 6:
            out.append("fast_copy"+args)
        elif name in ("seq", "sne") and mod == 6:
            # Compare a, b and in (low 48 bits), ignoring the handler number.
            out.extend(["xor r10,r8", "shl r10,16"])
            if name == "seq":
                out.extend([r"jne next\n", "finish_skip"+args+",1"])
            else:
                out.extend([r"jne skip\n", "finish_next"+args+",1"])
        elif single_djn:
            out.extend([f"djn_field {2*(fields[mod][1]=='b')}",r"jz next\n",
                        "mov rbx,r8","queue_dispatch"+args+",1"])
        elif name == "djn":
            # Decrement live memory, branch on the saved operand in r10d.
            for pair in fields[mod].split():
                out.append(f"decrement r9,{2*(pair[1]=='b')}")
            if len(fields[mod]) > 2:
                out.append("cmp r10d,65537")
            else:
                if fields[mod][1] == "b":
                    out.append("shr r10d,16")
                out.append("cmp r10w,1")
            out.extend([r"je next\n","mov rbx,r8","queue_dispatch"+args+",1"])
        else:
            target = simple[name] if name in simple else handler(name, mod)
            body = inline(target, args)
            # Every hot handler keeps r11 intact for the following turn.
            breg = "r10" if (name in simple or name in unused_a) else "r8"
            body = [s.replace("r11", breg) for s in body]
            if name == "stp":
                body = [s + ",r8w" if s.startswith("pspace ") else s for s in body]
            body[-1] += ",1"
            out.extend(body)
    out.append(".endm")
    Path(filename).write_text("\n".join(out)+"\n")


def trace_dispatch(labels,hot):
    """Emit one decoder per mode pair, sharing identical bodies. Frequently
    executed encodings jump straight to their handler after resolution."""
    bodies = {}
    out = ['tables', '.balign 64', 'trace_table:']
    for i in range(len(ops)<<9):
        op, mod = ops[i>>9], (i>>6)&7
        if mod==7:
            out.append("    .quad die0")
            continue
        copy = op=="mov" and mod==6
        short = op in ("dat","spl")
        body = []
        emit = body.append
        for a, mode in ((True,i&7),(False,(i>>3)&7)):
            ptr, val = ("r8","r10d") if a else ("r9","r11d")
            # MOV.I does not read its destination. DAT/SPL only perform
            # B-side effects. An immediate operand never counts as a read.
            read = a or not (copy or short)
            side = mode in (3,4,6,7)
            if not a and short and not side:
                continue
            if mode==1:
                emit(f"mov {ptr},rbx")
            elif a:
                emit("movzx ecx,word ptr [rbx]")
                emit("address r8,rbx")
            offset = 2 if mode<5 else 0
            if side:
                emit(f"mark_update {ptr}")
                if mode in (3,6):
                    emit(f"decrement {ptr},{offset}")
                else:
                    emit(f"lea rdx,[{ptr}+{offset}]")
            elif mode>=2:
                emit(f"mark_read {ptr}")
            if mode>=2 and (a or not short):
                emit(f"movzx ecx,word ptr [{ptr}+{offset}]")
                emit(f"address {ptr},{ptr}")
            if read:
                if mode!=1:
                    emit(f"mark_read {ptr}")
                if not short:
                    emit(f"mov {'r10' if copy and a else val},[{ptr}]")
            if mode in (4,7):
                emit("postincrement")
        if short or copy or i in hot:
            name = "copy" if copy else simple.get(op)
            if not name:
                name = labels[handler(op,mod)]
            emit("jmp "+name+"0")
        else:
            emit("shr eax,6")
            emit("lea rdx,[rip+ops0]")
            emit("jmp [rdx+rax*8]")
        label = bodies.setdefault(tuple(body),f"trace_{i}")
        out.append("    .quad "+label)
    out.append(".text")
    for body,name in bodies.items():
        out.append(name+":")
        out.extend("    "+line for line in body)
    Path("trace.inc").write_text("\n".join(out)+"\n")
