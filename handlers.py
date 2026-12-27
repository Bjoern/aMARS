"""Emit GNU as handlers in exMARS encoding order. Low word A, high word B."""
from pathlib import Path

ops = "dat spl mov djn add jmz sub seq sne slt jmn jmp nop mul mod div".split()
fields = ["aa bb", "aa", "bb", "ab", "ba", "ba ab", "aa bb"]
simple = dict(dat="die", spl="split", jmp="jump", nop="next")
suffix = r"\n"

def handler(op, mod):
    lines = []
    emit = lines.append
    pairs = fields[mod].split()
    if op in ("djn", "jmz", "jmn"):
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
                emit("mov ecx,core_cells")
                emit("div ecx")
                result = "dx"
            elif op == "add":
                emit("add eax,ecx")
                emit("lea edx,[rax-core_cells]")
                emit("cmp eax,core_cells")
                emit("cmovae eax,edx")
            else:
                emit("sub eax,ecx")
                emit("lea edx,[rax+core_cells]")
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
    out = [r".macro handlers n", '.section .rdata,"dr"', ".balign 8", r"ops\n:"]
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
    args = r" \n,\other,\otherhead,\tail"
    out = [r".macro fast n,other,otherhead,tail", '.section .rdata,"dr"', ".balign 64",r"fasttable\n:"]
    for i in range(8192):
        name = f"hot{i}_" if i in hot else "decode"
        out.append("  .quad "+name+suffix)
    out.append(".text")
    for i in sorted(hot):
        op = i>>9
        mod = (i>>6)&7
        name = ops[op]
        out.append(f"hot{i}_"+suffix+":")
        for a,mode in [(True,i&7),(False,(i>>3)&7)]:
            ptr = "r8" if a else "r9"
            val = "r10d" if a else "r11d"
            need_ptr = (op != 0 if a else op >= 2)
            unused = ("djn","jmn","jmz") if a else ("mov",)
            need_value = name not in simple and name not in unused
            if not need_ptr and mode not in (3,4,6,7):
                continue
            if mode == 1:
                out.append(f"mov {ptr},rbx")
            elif a:
                out.extend(["movzx ecx,word ptr [rbx]","address r8,rbx"])
            off = 2 if mode < 5 else 0
            if mode in (3,6):
                out.append(f"decrement {ptr},{off}")
            post = mode in (4,7)
            if post:
                out.append(f"lea rdx,[{ptr}+{off}]")
            if mode >= 2 and need_ptr:
                out.extend([f"movzx ecx,word ptr [{ptr}+{off}]",f"address {ptr},{ptr}"])
            if need_value:
                out.append(f"mov {val},[{ptr}]")
            if post:
                out.append("postincrement")
        if name == "spl":
            out.append("fast_split"+args)
        elif name == "dat":
            out.extend([r"dec dword ptr [rsp+80+4*\n]", r"jz lost\n",
                        r"dispatch \n,\other,\otherhead"])
        elif name == "mov" and mod == 6:
            out.append("fast_copy"+args)
        elif name == "djn":
            # Decrement live memory, branch on the saved operand.
            for pair in fields[mod].split():
                out.append(f"decrement r9,{2*(pair[1]=='b')}")
            if len(fields[mod]) > 2:
                out.append("cmp r11d,65537")
            else:
                if fields[mod][1] == "b":
                    out.append("shr r11d,16")
                out.append("cmp r11w,1")
            out.extend([r"je next\n","mov rbx,r8","queue_dispatch"+args])
        else:
            target = simple[name] if name in simple else labels[handler(name,mod)]
            out.append("jmp "+target+suffix)
    out.append(".endm")
    Path("fast.inc").write_text("\n".join(out)+"\n")
