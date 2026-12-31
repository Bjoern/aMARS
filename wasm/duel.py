"""Emit LLVM WebAssembly assembly for duels, melee and solo tracing.

Handlers use postfix i32 expressions. A bare name reads a local, =name
writes it, and :name tees it. Block labels become relative branch depths.
"""
from pathlib import Path

PARAMS = {
    "duel": "stop first second spaces plen early",
    "melee": "w alive spaces plen deaths early dat state",
    "solo": "first w spaces plen flags trace",
}
LOCALS = "span end qend head tail n ip next in a b aa ab ba bb ptr val tmp off ps".split()
EXTRA = {
    "duel": "head2 tail2 other next_ip",
    "melee": "candidate succ upcoming",
    "solo": "writes splits peak mark cycles",
}
OPS = "dat spl mov djn add jmz sub seq sne slt jmn jmp nop mul mod div ldp stp".split()
MODS = "f a b ab ba x i".split()
MODES = "$#@<>*{}"

PAIRS = {
    "a": ["aa"], "b": ["bb"], "ab": ["ab"], "ba": ["ba"],
    "f": ["aa", "bb"], "i": ["aa", "bb"], "x": ["ab", "ba"],
}


def canonical_key(key, modes=None):
    """Merge modifiers (and for DAT/SPL, non-side-effect B modes) that have identical
    semantics across duel, melee, and solo."""
    op, mod = key.split(".")
    if op == "dat":
        ckey = "dat.f"
    elif op in ("spl", "jmp"):
        ckey = op + ".b"
    elif op == "nop":
        ckey = "nop.f"
    elif op in ("djn", "jmz", "jmn") and mod in ("x", "i"):
        ckey = op + ".f"
    elif op in ("add", "sub", "mul", "div", "mod", "slt") and mod == "i":
        ckey = op + ".f"
    else:
        ckey = key
    if modes is None:
        return ckey
    a, b = modes[0], modes[1]
    if op in ("dat", "spl") and b not in "<>{}":
        b = "$"
    return (ckey, a + b)


class Asm:
    scale = "3 shl"
    cell_bytes = 8

    def __init__(self, mode, hill):
        self.lines = []
        self.labels = []
        self.mode = mode
        self.solo = mode == "solo"
        # Duel and melee address the static .bss wasm_core directly (0-based offsets, freeing
        # core/end registers). Solo keeps dynamic core/end pointers, which was 27-38% faster in
        # Chrome and Firefox due to avoiding 4K-aliasing and large memarg offsets in solo.
        self.static_core = not self.solo
        self.dispatch_index = "ip cload16_u/6" if self.static_core else "ip load16_u/6"
        self.marker = "cload16_u/4 512 lt_u" if self.static_core else "load16_u/4 512 lt_u"
        self.params = ("size limit ticks" if mode == "duel" else "size queue limit ticks" if self.static_core else "core size queue limit ticks").split() + PARAMS[mode].split()
        self.locals = ([v for v in LOCALS if v != "end" and not (mode == "duel" and v == "qend")] if self.static_core else LOCALS) + EXTRA[mode].split()
        self.reg = {name: i for i, name in enumerate(self.params + self.locals)}
        self.i64_a = len(self.reg)
        self.i64_b = len(self.reg) + 1
        self.constants = {}
        if hill:
            self.constants = {"size": hill[0], "limit": hill[1], "span": hill[0] * 8}
        self.q_head = "head"
        self.q_tail = "tail"
        self.q_n = "n"
        self.q_other = "other"
        self.player = 0

    def emit(self, line):
        self.lines.append("  " + line)

    def expr(self, code):
        for word in code.split():
            if word in self.constants:
                self.emit(f"i32.const {self.constants[word]}")
            elif word.lstrip("-").isdigit():
                self.emit("i32.const " + word)
            elif word in self.reg:
                self.emit(f"local.get {self.reg[word]}")
            elif word[0] in "=:":
                op = "set" if word[0] == "=" else "tee"
                self.emit(f"local.{op} {self.reg[word[1:]]}")
            elif word in ("return", "drop"):
                self.emit(word)
            elif word == "select":
                self.emit("i32.select")
            elif word.startswith(("cload", "cstore")):
                op, off = word[1:].split("/")
                if self.static_core:
                    disp = "wasm_core" if off == "0" else f"wasm_core+{off}"
                    self.emit(f"i32.{op} {disp}")
                else:
                    self.emit(f"i32.{op} {off}")
            else:
                self.emit("i32." + word.replace("/", " "))

    def begin(self, name, kind="block"):
        self.emit(kind)
        self.labels.insert(0, name)

    def end(self, kind="block"):
        self.labels.pop(0)
        self.emit("end_" + kind)

    def jump(self, name, condition=None):
        if condition:
            self.expr(condition)
        self.emit(("br_if " if condition else "br ") + str(self.labels.index(name)))

    def switch(self, index, entries, handler, wrap_done=True):
        cases = list(dict.fromkeys(entries))
        if wrap_done:
            self.begin("done")
        for case in reversed(cases):
            self.begin(case)
        self.expr(index)
        depths = [str(self.labels.index(c)) for c in entries]
        self.emit("br_table {" + ", ".join(depths + [depths[0]]) + "}")
        for case in cases:
            self.end()
            handler(case)
            if wrap_done and case != cases[-1]:
                self.jump("done")
        if wrap_done:
            self.end()

    def flag(self, cell, bits, condition=None):
        if not self.solo:
            return
        if condition:
            self.expr(condition)
            self.begin("mark_if", "if")
        self.expr(f"flags {cell} 3 shr_u add :mark mark load8_u/0 {bits} or store8/0")
        if bits & 4:
            self.expr("writes 1 add =writes")
        if condition:
            self.end("if")

    def address(self, side, mode, read=None, key=None, use_off=False, side_effect_only=False):
        bound = "span" if self.static_core else "end"
        offset = ("off" if use_off else "ip cload16_u/2") if side == "b" else "ip cload16_u/0"
        if side_effect_only:
            self.expr(f"ip {offset} 3 shl add :tmp span sub tmp tmp {bound} ge_u select")
            if mode in "<>":
                self.expr("2 add")
            self.expr(":ptr ptr cload16_u/0 =val")
            if mode in "<{":
                self.expr("val 1 sub size 1 sub val select cstore16/0")
            else:
                self.expr("0 val 1 add :tmp tmp size eq select cstore16/0")
            return
        if mode == "#":
            self.expr(f"ip ={side}")
        else:
            self.expr(f"ip {offset} 3 shl add :tmp span sub tmp tmp {bound} ge_u select ={side}")
        if mode in "@<>*{}":
            if mode in "<>{}":
                self.flag(side, 12)
            elif side == "a" or key is None or not key.startswith(("dat.", "spl.")):
                self.flag(side, 2, "in 1024 ge_u" if side == "b" and key is None else None)
            field = 2 if mode in "@<>" else 0
            self.expr(f"{side} {field} add :ptr cload16_u/0 =val")
            if mode in "<{":
                self.expr("ptr val 1 sub size 1 sub val select :val cstore16/0")
            self.expr(f"{side} val 3 shl add :tmp span sub tmp tmp {bound} ge_u select ={side}")
        if mode != "#":
            if side == "a":
                self.flag(side, 2)
            elif key is None:
                self.flag(side, 2, "in 1024 ge_u in 6 shr_u 22 ne and")
            elif key != "mov.i" and not key.startswith(("dat.", "spl.")):
                self.flag(side, 2)
        if read == "cell":
            self.expr(side)
            self.emit("i64.load wasm_core" if self.static_core else "i64.load 0")
            self.emit(f"local.set {self.i64_a if side == 'a' else self.i64_b}")
        elif read == "word":
            self.expr(f"{side} cload/0 ={side}a")
        elif read == "a":
            self.expr(f"{side} cload16_u/0 ={side}a")
        elif read == "b":
            self.expr(f"{side} cload16_u/2 ={side}b")
        elif read == "ab" or read is True:
            self.expr(f"{side} cload16_u/0 ={side}a {side} cload16_u/2 ={side}b")
        if mode in ">}":
            self.expr("ptr 0 val 1 add :tmp tmp size eq select cstore16/0")

    def read_spec(self, op, mod, side):
        if side == "a":
            if op in ("dat", "spl", "jmp", "djn", "jmz", "jmn", "nop"):
                return None
            if op == "mov" and mod == "i":
                return "cell"
            if op in ("seq", "sne") and mod == "i":
                return "cell"
            if op in ("mov", "seq", "sne") and mod in ("f", "x"):
                return "word"
            fields = {p[0] for p in PAIRS[mod]}
            return "ab" if len(fields) == 2 else next(iter(fields))
        else:
            if op in ("dat", "spl", "jmp", "mov", "nop", "ldp"):
                return None
            if op in ("seq", "sne") and mod == "i":
                return "cell"
            if op in ("seq", "sne") and mod in ("f", "x"):
                return "word"
            if op in ("djn", "jmz", "jmn"):
                if mod in ("f", "x", "i"):
                    return "word"
                return "a" if mod in ("a", "ba") else "b"
            fields = {p[1] for p in PAIRS[mod]}
            return "ab" if len(fields) == 2 else next(iter(fields))

    def emit_dec(self, src_expr, dst_offset):
        self.expr(f"b {src_expr} :tmp 1 sub size 1 sub tmp select cstore16/{dst_offset}")

    def emit_step(self):
        if self.static_core:
            self.expr("0 ip 8 add :tmp tmp span eq select")
        else:
            self.expr("core ip 8 add :tmp tmp end eq select")

    def emit_skip(self, generic=False):
        bound = "span" if self.static_core else "end"
        if generic:
            self.expr(f"3 shl next add :tmp span sub tmp tmp {bound} ge_u select =next")
        else:
            # Step ip first so size == 1 wraps twice cleanly.
            self.expr("=val")
            self.emit_step()
            self.expr(f"val 3 shl add :tmp span sub tmp tmp {bound} ge_u select =next")
            self.jump("enqueue")

    def emit_branch(self, cond):
        self.expr("a")
        self.emit_step()
        self.expr(f"{cond} select =next")
        self.jump("enqueue")

    def opcode(self, key, packed=False, a_mode=None, b_mode=None):
        op, mod = key.split(".")
        pairs = PAIRS[mod]
        if op in ("ldp", "stp") and len(pairs) > 1:
            pairs = ["bb"]
        if op in ("mov", "djn", "add", "sub", "mul", "ldp"):
            self.flag("b", 4)
        elif op in ("div", "mod"):
            self.flag("b", 4, "aa ab or" if len(pairs) == 2 else "a" + pairs[0][0])

        if op == "dat":
            self.jump("die")
            return
        if op == "spl":
            self.jump("split")
            return
        if op == "jmp":
            self.expr("a =next")
            if packed:
                self.jump("enqueue")
            return
        if op == "nop":
            if packed:
                self.jump("done")
            return
        if key == "mov.i":
            if self.mode == "melee":
                if packed and a_mode == "#":
                    self.expr(f"dat b {self.marker} sub =dat")
                elif packed:
                    self.expr("dat")
                    self.emit(f"local.get {self.i64_a}")
                    self.emit("i64.const 32")
                    self.emit("i64.shr_u")
                    self.emit("i32.wrap_i64")
                    self.expr(f"65535 and 512 lt_u add b {self.marker} sub =dat")
                else:
                    self.expr(f"dat a {self.marker} add b {self.marker} sub =dat")
            if packed:
                self.expr("b")
                self.emit(f"local.get {self.i64_a}")
                self.emit("i64.store wasm_core" if self.static_core else "i64.store 0")
                if self.mode == "melee":
                    self.jump("last_dat", "dat eqz")
                self.jump("done")
            else:
                self.expr("b aa ab 16 shl or cstore/0 b a cload/4 cstore/4")
                if self.mode == "melee":
                    self.jump("last_dat", "dat eqz")
            return

        if packed and op == "mov" and mod in ("f", "x"):
            if mod == "f":
                self.expr("b aa cstore/0")
            else:
                self.expr("b aa 16 rotl cstore/0")
            self.jump("done")
            return

        if packed and op in ("seq", "sne") and mod in ("i", "f", "x"):
            if mod == "i":
                self.emit(f"local.get {self.i64_a}")
                self.emit("i64.const 16")
                self.emit("i64.shl")
                self.emit(f"local.get {self.i64_b}")
                self.emit("i64.const 16")
                self.emit("i64.shl")
                self.emit("i64.ne" if op == "sne" else "i64.eq")
            elif mod == "f":
                self.expr("aa ba " + ("ne" if op == "sne" else "eq"))
            else:
                self.expr("aa 16 rotl ba " + ("ne" if op == "sne" else "eq"))
            self.emit_skip()
            return

        if packed and op in ("jmz", "jmn") and mod in ("f", "x", "i"):
            self.emit_branch("ba eqz" if op == "jmz" else "ba")
            return

        if packed and op == "djn":
            if mod in ("f", "x", "i"):
                if b_mode == ">":
                    self.emit_dec("ba 65535 and", 0)
                    self.emit_dec("b cload16_u/2", 2)
                elif b_mode == "}":
                    self.emit_dec("b cload16_u/0", 0)
                    self.emit_dec("ba 16 shr_u", 2)
                else:
                    self.expr("b ba 65535 and :tmp 1 sub size 1 sub tmp select")
                    self.expr("ba 16 shr_u :tmp 1 sub size 1 sub tmp select 16 shl or cstore/0")
                self.emit_branch("ba 65537 ne")
            elif mod in ("a", "ba"):
                src = "b cload16_u/0" if b_mode == "}" else "ba"
                self.emit_dec(src, 0)
                self.emit_branch("ba 1 ne")
            else:
                src = "b cload16_u/2" if b_mode == ">" else "bb"
                self.emit_dec(src, 2)
                self.emit_branch("bb 1 ne")
            return

        tests = []
        for src, dst in pairs:
            x, y = "a" + src, "b" + dst
            d = 0 if dst == "a" else 2
            store = f"cstore16/{d}"
            if op == "mov":
                self.expr(f"b {x} {store}")
            elif op in ("add", "sub"):
                fix = "sub" if op == "add" else "add"
                self.expr(f"b {y} {x} {op} :tmp size {fix} tmp tmp size ge_u select {store}")
            elif op == "mul":
                self.expr(f"b {y} {x} mul size rem_u {store}")
            elif op in ("div", "mod"):
                self.expr(x)
                self.begin("nonzero", "if")
                calc = "div_u" if op == "div" else "rem_u"
                self.expr(f"b {y} {x} {calc} {store}")
                self.end("if")
                tests.append(f"{x} eqz")
            elif op == "djn":
                self.expr(f"b b cload16_u/{d} :tmp 1 sub size 1 sub tmp select {store}")
                tests.append(f"{y} 1 ne")
            elif op in ("jmn", "jmz"):
                tests.append(y)
            elif op in ("seq", "sne", "slt"):
                tests.append(f"{x} {y} " + ("lt_u" if op == "slt" else "eq"))
            elif op in ("ldp", "stp"):
                index = x if op == "ldp" else y
                player = "0" if self.solo else (str(self.player) if self.mode == "duel" else "w load/20")
                self.expr(f"spaces {player} 2 shl add load/0 =ps")
                self.expr(f"ps load/0 {index} plen rem_u :tmp 1 shl add ps 12 add tmp select =ptr")
                if op == "ldp":
                    self.expr(f"b ptr load16_u/0 {store}")
                else:
                    self.expr(f"ptr {x} store16/0")

        if op in ("seq", "sne", "slt"):
            if mod == "i" and op != "slt":
                tests.append("a cload16_u/4 b cload16_u/4 eq")
            cond = " ".join(tests + ["and"] * (len(tests) - 1))
            if op == "sne":
                cond += " eqz"
            self.expr(cond)
            self.emit_skip(generic=(not packed))
        elif tests:
            cond = " ".join(tests + ["or"] * (len(tests) - 1))
            if op in ("div", "mod"):
                self.jump("die", cond)
                if packed:
                    self.jump("done")
            else:
                if op == "jmz":
                    cond += " eqz"
                if packed:
                    self.emit_branch(cond)
                else:
                    self.expr(f"a next {cond} select =next")
        elif packed:
            self.jump("done")

    def handler(self, case):
        if case == "generic":
            self.expr("ip cload16_u/4 =in ip cload16_u/2 =off")
            self.emit_step()
            self.expr("=next")
            self.switch("in 7 and", MODES, lambda mode: self.address("a", mode, True))
            self.switch("in 3 shr_u 7 and", MODES, lambda mode: self.address("b", mode, True, use_off=True))
            entries = []
            for op in OPS:
                for mod in MODS + ["f"]:
                    if op in ("dat", "spl", "jmp", "nop") or (mod == "i" and op not in ("mov", "seq", "sne")):
                        mod = "f"
                    entries.append(op + "." + mod)
            self.switch("in 6 shr_u", entries, self.opcode)
            self.jump("enqueue")
            return

        key, modes = case
        op, mod = key.split(".")
        need_a = self.solo or op != "dat" or modes[0] in "<>{}"
        need_b = self.solo or op not in ("dat", "spl", "jmp") or modes[1] in "<>{}"
        a_side_only = (not self.solo) and (op in ("dat", "nop")) and (modes[0] in "<>{}")
        b_side_only = (not self.solo) and (op in ("dat", "spl", "jmp", "nop")) and (modes[1] in "<>{}")
        save_off = need_a and need_b and (modes[0] in "<>{}") and (modes[1] != "#")
        if save_off:
            self.expr("ip cload16_u/2 =off")
        if need_a:
            read_a = None if a_side_only else self.read_spec(op, mod, "a")
            self.address("a", modes[0], read_a, key, side_effect_only=a_side_only)
        if need_b:
            read_b = None if b_side_only else self.read_spec(op, mod, "b")
            self.address("b", modes[1], read_b, key, use_off=save_off, side_effect_only=b_side_only)
        self.opcode(key, packed=True, a_mode=modes[0], b_mode=modes[1])

    def generate(self, handlers):
        name = "wasm_" + self.mode
        result = "()" if self.solo else "(i32)"
        self.emit(".text")
        self.emit(f".globl {name}")
        self.emit(f".type {name},@function")
        self.emit(name + ":")
        self.emit(f".functype {name} (" + ", ".join(["i32"] * len(self.params)) + ") -> " + result)
        self.emit(".local " + ", ".join(["i32"] * len(self.locals) + ["i64", "i64"]))
        if self.static_core:
            if "span" not in self.constants:
                self.expr("size 3 shl =span")
        else:
            self.expr("size 3 shl :span core add =end")
        if self.solo:
            self.trace_loop(handlers)
        elif self.mode == "melee":
            self.melee(handlers)
        else:
            self.duel(handlers)
        assert not self.labels
        self.emit("end_function")
        return self.lines

    def canonical_entries(self, handlers):
        if self.solo:
            return handlers
        out = []
        for h in handlers:
            if isinstance(h, str):
                out.append(h)
                continue
            key, modes = h
            op = key.split(".")[0]
            a, b = modes[0], modes[1]
            if op == "dat":
                a = a if a in "<>{}" else "$"
                b = b if b in "<>{}" else "$"
            elif op in ("spl", "jmp"):
                b = b if b in "<>{}" else "$"
            out.append((key, a + b))
        return out

    def increment(self, cursor):
        if self.mode == "duel":  # linear, compacted by sim_proper between chunks
            self.expr(f"{cursor} 4 add ={cursor}")
            return
        self.expr(f"queue {cursor} 4 add :tmp tmp qend eq select ={cursor}")

    def enqueue(self, value, cursor=None):
        cursor = cursor or self.q_tail
        self.expr(f"{cursor} {value} store/0")
        self.increment(cursor)

    def load_pair(self):
        self.expr("first load/4 =head first load/0 =tail first load/8 =n")
        self.expr("second load/4 =head2 second load/0 =tail2 second load/8 =other")
        self.expr("head load/0 =next_ip")

    def save_pair(self):
        self.expr("first tail store/0 first head store/4 first n store/8")
        self.expr("second tail2 store/0 second head2 store/4 second other store/8")

    def duel(self, handlers):
        self.load_pair()
        self.begin("die1")
        self.begin("die0")
        self.begin("tied")
        self.begin("turn", "loop")
        for player in range(2):
            self.player = player
            if player == 0:
                self.q_head, self.q_tail, self.q_n, self.q_other = "head", "tail", "n", "other"
            else:
                self.q_head, self.q_tail, self.q_n, self.q_other = "head2", "tail2", "other", "n"
            self.turn(handlers)
        # Leave after a chunk of cycles, with ticks == stop. The caller compacts the queues,
        # looks for a proven tie, and calls again. An outer loop here slows down V8.
        self.jump("turn", "ticks 1 sub :ticks stop ne")
        self.end("loop")
        self.save_pair()
        self.expr("2 return")
        self.end()  # tied
        self.save_pair()
        self.expr("-1 return")
        self.end()  # die0
        self.save_pair()
        self.expr("0 return")
        self.end()  # die1
        self.save_pair()
        self.expr("1")

    def save_queue(self):
        self.expr("w tail store/0 w head store/4 w n store/8")

    def load_solo(self):
        self.expr("flags core 3 shr_u sub =flags")
        self.expr("ticks =cycles 1 =peak 1 =n")
        self.expr("queue first store/0 queue =head queue 4 add =tail tail limit 2 shl add =qend")

    def trace_loop(self, handlers):
        self.load_solo()
        self.begin("finish")
        self.begin("turn", "loop")
        self.turn(handlers)
        self.jump("turn", "ticks 1 sub :ticks")
        self.end("loop")
        self.end()
        self.trace_result()

    def trace_result(self):
        self.save_queue()
        self.expr("w w store/12 w w store/16 w 0 store/20")
        self.expr("trace cycles ticks sub n eqz add store/0 trace n 0 ne store/4")
        self.expr("trace n store/8 trace peak store/12 trace splits store/16 trace writes store/40")

    def melee(self, handlers):
        self.expr("queue alive limit mul 2 shl add 4 add =qend")
        self.expr("w load/4 =head")
        self.begin("tied")
        self.begin("turn", "loop")
        self.expr("w load/0 =tail")
        self.turn(handlers)
        self.expr("w tail store/0 w head store/4 succ =w upcoming =head")
        self.expr("alive 2 eq")
        self.begin("pair", "if")
        self.expr("ticks 1 and ticks 1 gt_u and")
        self.begin("handoff", "if")
        self.expr("state ticks 1 sub 1 shr_u store/0 state dat store/4 state w load/20 store/8 -1 return")
        self.end("if")
        self.end("if")
        self.jump("turn", "ticks 1 sub :ticks")
        self.end("loop")
        self.end()
        self.expr("alive")

    def melee_death(self):
        self.expr("w load/16 w load/12 store/12 w load/12 w load/16 store/16")
        self.expr("deaths w load/20 store/0 deaths 4 add =deaths")
        self.expr("ticks ticks alive div_u sub =ticks alive 1 sub =alive")
        self.save_queue()
        self.jump("tied", "alive 1 le_u")

    def melee_survival(self):
        self.expr("w n store/8")
        self.jump("advance", "early eqz n alive mul ticks le_u or")
        # ticks counts the current turn. The others share the ticks - 1 turns after it, so none
        # gets more than ceil((ticks - 1) / alive). Each needs more processes than that.
        self.expr("w load/12 =candidate")
        self.begin("scan", "loop")
        self.jump("advance", "candidate load/8 1 sub alive mul 1 add ticks lt_u")
        self.jump("scan", "candidate load/12 :candidate w ne")
        self.end("loop")
        self.save_queue()
        self.jump("tied")

    def turn(self, handlers):
        head, tail, n, other = self.q_head, self.q_tail, self.q_n, self.q_other
        if self.mode == "duel":
            other_head = "head2" if self.player == 0 else "head"
            self.expr(f"next_ip =ip {other_head} load/0 =next_ip")
        elif self.mode == "melee":
            self.expr("w load/12 :succ load/4 =upcoming")
            self.expr(f"{head} load/0 =ip")
        else:
            self.expr(f"{head} load/0 =ip")
            self.flag("ip", 1)
        self.increment(head)

        entries = self.canonical_entries(handlers)
        self.begin("advance")
        self.begin("enqueue")
        self.begin("done")
        if not self.solo:
            self.begin("last_dat")
        self.begin("die")
        self.begin("split")
        self.switch(self.dispatch_index, entries, self.handler, wrap_done=False)
        self.end()  # split
        self.emit_step()
        self.expr("=next")
        self.enqueue("next", tail)
        if self.mode == "melee":
            self.expr("w load/8 =n")
        self.jump("advance", f"{n} limit eq")
        self.enqueue("a", tail)
        self.expr(f"{n} 1 add ={n}")
        if self.solo:
            self.expr("splits 1 add =splits n peak n peak gt_u select =peak")
        elif self.mode == "melee":
            self.melee_survival()
        else:
            other_cmp = "gt_u" if self.player == 0 else "ge_u"
            self.jump("tied", f"early {n} ticks ge_u and {other} ticks {other_cmp} and")
        self.jump("advance")
        self.end()  # die
        if self.mode == "melee":
            self.expr("w w load/8 1 sub :n store/8")
            self.jump("advance", "n")
            self.melee_death()
            self.jump("advance")
        elif self.mode == "solo":
            self.jump("advance", "n 1 sub :n")
            self.jump("finish")
        else:
            self.jump("advance", f"{n} 1 sub :{n}")
            self.jump("die0" if self.player == 0 else "die1")
        if not self.solo:
            self.end()  # last_dat
            self.emit_step()
            self.expr("=next")
            self.enqueue("next", tail)
            if self.mode == "melee":
                self.expr("w tail store/0 w head store/4")
            self.jump("tied")
        self.end()  # done
        self.emit_step()
        self.expr("=next")
        self.end()  # enqueue
        self.enqueue("next", tail)
        self.end()  # advance


Schedule = Asm


def generate(work, hill=None, engine=Schedule):
    handlers = [("dat.f", "$$")]
    canon_to_idx = {handlers[0]: 0}
    for line in Path(__file__).with_name("freq.set").read_text().splitlines():
        key, a, b = line.split()
        norm = canonical_key(key, a + b)
        if norm not in canon_to_idx:
            canon_to_idx[norm] = len(handlers)
            handlers.append(norm)
    generic_idx = len(handlers)
    handlers.append("generic")

    with (work / "wasm_handlers.h").open("w") as out:
        print("static unsigned wasm_handler(unsigned in) { switch (in) {", file=out)
        for oi, op in enumerate(OPS):
            for mi, mod in enumerate(MODS):
                for bi, bm in enumerate(MODES):
                    for ai, am in enumerate(MODES):
                        idx = canon_to_idx.get(canonical_key(op + "." + mod, am + bm))
                        if idx is not None:
                            code = oi * 512 + mi * 64 + bi * 8 + ai
                            print(f"case {code}: return {idx};", file=out)
        print(f"default: return {generic_idx}; }} }}", file=out)

    lines = []
    for mode in ("duel", "melee", "solo"):
        lines.append(f'.section .text.wasm_{mode},"",@')
        lines.extend(engine(mode, hill).generate(handlers))
    (work / "duel.s").write_text("\n".join(lines) + "\n")
