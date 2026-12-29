"""Emit LLVM WebAssembly assembly for duels, melee and solo tracing.

Handlers use postfix i32 expressions. A bare name reads a local, =name
writes it, and :name tees it. Block labels become relative branch depths.
"""
from pathlib import Path

PARAMS = {
    "duel": "first second spaces plen dat early state ring_end",
    "melee": "w alive spaces plen deaths early dat state",
    "solo": "first w spaces plen flags trace",
}
LOCALS = "span end qend head tail n ip next in a b aa ab ba bb ptr val tmp off ps".split()
EXTRA = {"duel": "head2 tail2 other", "melee": "candidate", "solo": "writes splits peak mark cycles"}
OPS = "dat spl mov djn add jmz sub seq sne slt jmn jmp nop mul mod div ldp stp".split()
MODS = "f a b ab ba x i".split()
MODES = "$#@<>*{}"


class Asm:
    scale = "3 shl"
    cell_bytes = 8
    dispatch_index = "ip load16_u/6"
    marker = "load16_u/4 512 lt_u"

    def __init__(self, mode, hill):
        self.lines = []
        self.labels = []
        self.mode = mode
        self.solo = mode == "solo"
        self.params = "core size queue limit ticks".split() + PARAMS[mode].split()
        self.locals = LOCALS + EXTRA[mode].split()
        self.reg = {name: i for i, name in enumerate(self.params + self.locals)}
        self.constants = dict(zip(("size", "limit"), hill or ()))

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

    def switch(self, index, entries, handler):
        # Deduplicate identical destinations, e.g. ADD.F and ADD.I.
        cases = list(dict.fromkeys(entries))
        self.begin("done")
        for case in reversed(cases):
            self.begin(case)
        self.expr(index)
        depths = [str(self.labels.index(c)) for c in entries]
        self.emit("br_table {" + ", ".join(depths + [depths[0]]) + "}")
        for case in cases:
            self.end()
            handler(case)
            if case != cases[-1]:
                self.jump("done")
        self.end()

    def flag(self, cell, bits, condition=None):
        if not self.solo:
            return
        if condition:
            self.expr(condition)
            self.begin("mark_if", "if")
        offset = f"{cell} 3 shr_u" if self.cell_bytes == 8 else f"{cell} core sub 6 div_u"
        self.expr(f"flags {offset} add :mark mark load8_u/0 {bits} or store8/0")
        if bits & 4:
            self.expr("writes 1 add =writes")
        if condition:
            self.end("if")

    def address(self, side, mode, read=True, key=None):
        # Capture both instruction offsets before A can mutate IP. Capture
        # each operand's fields before its own postincrement.
        offset = "off" if side == "b" else "ip load16_u/0"
        if mode == "#":
            self.expr(f"ip ={side}")
        else:
            self.expr(f"ip {offset} {self.scale} add :tmp span sub tmp tmp end ge_u select ={side}")
        if mode in "@<>*{}":
            if mode in "<>{}":
                self.flag(side, 12)
            elif side == "a" or key is None or not key.startswith(("dat.", "spl.")):
                self.flag(side, 2, "in 1024 ge_u" if side == "b" and key is None else None)
            field = 2 if mode in "@<>" else 0
            self.expr(f"{side} {field} add :ptr load16_u/0 =val")
            if mode in "<{":
                self.expr("ptr val 1 sub size 1 sub val select :val store16/0")
            self.expr(f"{side} val {self.scale} add :tmp span sub tmp tmp end ge_u select ={side}")
        if mode != "#":
            # DAT/SPL and MOV.I do not read the B destination. An indirect
            # MOV.I still reads its pointer. Immediate operands are unmarked.
            if side == "a":
                self.flag(side, 2)
            elif key is None:
                self.flag(side, 2, "in 1024 ge_u in 6 shr_u 22 ne and")
            elif key != "mov.i" and not key.startswith(("dat.", "spl.")):
                self.flag(side, 2)
        if read == "cell" and self.cell_bytes == 8:
            # Specialized MOV.I snapshots the complete 8-byte cell. The
            # sole i64 local follows all i32 parameters and locals.
            self.expr(side)
            self.emit("i64.load 0")
            self.emit(f"local.set {len(self.reg)}")
        elif read:
            self.expr(f"{side} load16_u/0 ={side}a {side} load16_u/2 ={side}b")
        if mode in ">}":
            self.expr("ptr 0 val 1 add :tmp tmp size eq select store16/0")

    def opcode(self, key, packed=False):
        op, mod = key.split(".")
        pairs = {"a": ["aa"], "b": ["bb"], "ab": ["ab"], "ba": ["ba"],
                 "f": ["aa", "bb"], "i": ["aa", "bb"], "x": ["ab", "ba"]}[mod]
        if op in ("ldp", "stp") and len(pairs) > 1:
            pairs = ["bb"]
        if op in ("mov", "djn", "add", "sub", "mul", "ldp"):
            self.flag("b", 4)
        elif op in ("div", "mod"):
            self.flag("b", 4, "aa ab or" if len(pairs) == 2 else "a" + pairs[0][0])
        tests = []
        if op == "dat":
            self.jump("die")
        elif op == "spl":
            self.jump("split")
        elif op == "jmp":
            self.expr("a =next")
        elif key == "mov.i":
            # The high word includes the cached handler. Neither addressing
            # mode can change that word, even if it aliases the source.
            if not self.solo:
                self.expr(f"dat a {self.marker} add b {self.marker} sub =dat")
            if self.cell_bytes == 6:
                self.expr("b aa ab 16 shl or store/0 b a load16_u/4 store16/4")
            elif packed:
                self.expr("b")
                self.emit(f"local.get {len(self.reg)}")
                self.emit("i64.store 0")
            else:
                self.expr("b aa ab 16 shl or store/0 b a load/4 store/4")
            if not self.solo:
                self.expr("dat eqz")
                self.begin("last_dat", "if")
                self.enqueue("next")
                if self.mode == "melee":
                    self.save_queue()
                self.jump("tied")
                self.end("if")
        else:
            for src, dst in pairs:
                x, y = "a" + src, "b" + dst
                d = 0 if dst == "a" else 2
                store = f"store16/{d}"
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
                    # Decrement live memory, but branch on the cached value.
                    self.expr(f"b b load16_u/{d} :tmp 1 sub size 1 sub tmp select {store}")
                    tests.append(f"{y} 1 ne")
                elif op in ("jmn", "jmz"):
                    tests.append(y)
                elif op in ("seq", "sne", "slt"):
                    tests.append(f"{x} {y} " + ("lt_u" if op == "slt" else "eq"))
                elif op in ("ldp", "stp"):
                    index = x if op == "ldp" else y
                    player = {"solo": "0", "duel": "ticks 1 and", "melee": "w load/20"}[self.mode]
                    self.expr(f"spaces {player} 2 shl add load/0 =ps")
                    self.expr(f"ps load/0 {index} plen rem_u :tmp 1 shl add ps 12 add tmp select =ptr")
                    if op == "ldp":
                        self.expr(f"b ptr load16_u/0 {store}")
                    else:
                        self.expr(f"ptr {x} store16/0")
            if op in ("seq", "sne", "slt"):
                if mod == "i" and op != "slt":
                    tests.append("a load16_u/4 b load16_u/4 eq")
                cond = " ".join(tests + ["and"] * (len(tests) - 1))
                if op == "sne":
                    cond += " eqz"
                self.expr(f"next {cond} {self.scale} add :tmp span sub tmp tmp end ge_u select =next")
            elif tests:
                cond = " ".join(tests + ["or"] * (len(tests) - 1))
                if op in ("div", "mod"):
                    self.jump("die", cond)
                else:
                    if op == "jmz":
                        cond += " eqz"
                    self.expr(f"a next {cond} select =next")

    def handler(self, case):
        if case == "generic":
            self.switch("in 7 and", MODES, lambda mode: self.address("a", mode))
            self.switch("in 3 shr_u 7 and", MODES, lambda mode: self.address("b", mode))
            entries = []
            for op in OPS:
                for mod in MODS + ["f"]:
                    if op in ("dat", "spl", "jmp", "nop") or (mod == "i" and op not in ("mov", "seq", "sne")):
                        mod = "f"
                    entries.append(op + "." + mod)
            self.switch("in 6 shr_u", entries, self.opcode)
        else:
            key, modes = case
            op = key.split(".")[0]
            if self.solo or op != "dat" or modes[0] in "<>{}":
                read = op not in ("dat", "spl", "jmp", "djn", "jmz", "jmn", "nop")
                self.address("a", modes[0], "cell" if key == "mov.i" else read, key)
            if self.solo or op not in ("dat", "spl", "jmp") or modes[1] in "<>{}":
                self.address("b", modes[1], op not in ("dat", "spl", "jmp", "mov", "nop"), key)
            self.opcode(key, packed=True)

    def generate(self, handlers):
        name = "wasm_" + self.mode
        result = "()" if self.solo else "(i32)"
        self.emit(".text")
        self.emit(f".globl {name}")
        self.emit(f".type {name},@function")
        self.emit(name + ":")
        self.emit(f".functype {name} (" + ", ".join(["i32"] * len(self.params)) + ") -> " + result)
        self.emit(".local " + ", ".join(["i32"] * len(self.locals) + ["i64"]))
        self.expr(f"size {self.scale} :span core add =end")
        if self.solo:
            self.trace_loop(handlers)
        elif self.mode == "melee":
            self.melee(handlers)
        else:
            self.duel(handlers)
        assert not self.labels
        self.emit("end_function")
        return self.lines

    def load_pair(self):
        # A melee handoff retains the original ring and both live queues.
        self.expr("ring_end =qend first load/4 =head first load/0 =tail first load/8 =n")
        self.expr("second load/4 =head2 second load/0 =tail2 second load/8 =other")

    def duel(self, handlers):
        self.load_pair()
        self.begin("finish")
        self.begin("tied")
        self.begin("turn", "loop")
        # Separate dispatch sites keep the two instruction streams apart.
        # The bridge always supplies an even number of execution slots.
        for player in range(2):
            self.turn(handlers)
            self.expr("n other =n =other head head2 =head =head2 tail tail2 =tail =tail2")
            if player == 0:
                self.expr("ticks 1 sub =ticks")
        self.jump("turn", "ticks 1 sub :ticks")
        self.end("loop")
        # Normal completion already swapped n/other. Restore the last turn.
        self.expr("n other =n =other 1 =ticks")
        self.end()
        self.end()
        self.expr("state ticks store/0 state n store/4 state other store/8")
        self.expr("-1 ticks 1 and n select")

    def save_queue(self):
        self.expr("w tail store/0 w head store/4 w n store/8")

    def load_solo(self):
        # Bias the flag base so that cell addresses index one byte per cell.
        if self.cell_bytes == 8:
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
        self.melee_ring()
        self.begin("tied")
        self.begin("turn", "loop")
        self.expr("w load/0 =tail w load/4 =head w load/8 =n")
        self.turn(handlers)
        self.rotate()
        self.jump("turn", "ticks 1 sub :ticks")
        self.end("loop")
        self.end()
        self.expr("alive")

    def melee_ring(self):
        self.expr("queue alive limit mul 2 shl add 4 add =qend")

    def rotate(self):
        self.save_queue()
        self.expr("w load/12 =w")
        self.handoff()

    def handoff(self):
        # Only enter the unrolled duel at a pair boundary. If the remaining
        # turn count is odd, the melee loop executes one more instruction.
        self.expr("alive 2 eq ticks 1 and and ticks 1 gt_u and")
        self.begin("handoff", "if")
        self.expr("state ticks 1 sub store/0 state dat store/4 state w load/20 store/8 -1 return")
        self.end("if")

    def melee_death(self):
        # Unlink in place. The eliminated warrior's successor still identifies
        # the next turn. Keep the fractional cycle exactly as in sim_mw.
        self.expr("w load/16 w load/12 store/12 w load/12 w load/16 store/16")
        self.expr("deaths w load/20 store/0 deaths 4 add =deaths")
        self.expr("ticks ticks alive div_u sub =ticks alive 1 sub =alive")
        self.save_queue()
        self.jump("tied", "alive 1 le_u")

    def melee_survival(self):
        # Strictly more processes than remaining turns guarantees survival.
        self.jump("advance", "early eqz n alive mul ticks le_u or")
        self.expr("w load/12 =candidate")
        self.begin("scan", "loop")
        self.jump("advance", "candidate load/8 alive mul ticks le_u")
        self.jump("scan", "candidate load/12 :candidate w ne")
        self.end("loop")
        self.save_queue()
        self.jump("tied")

    def enqueue(self, value):
        self.expr(f"tail {value} store/0")
        self.increment("tail")

    def increment(self, cursor):
        self.expr(f"queue {cursor} 4 add :tmp tmp qend eq select ={cursor}")

    def drop_process(self):
        self.jump("advance", "n 1 sub :n")

    def fetch(self):
        self.expr("head load/0 :ip load16_u/4 =in ip load16_u/2 =off")

    def turn(self, handlers):
        self.fetch()
        self.flag("ip", 1)
        self.expr(f"core ip {self.cell_bytes} add :tmp tmp end eq select =next")
        self.increment("head")
        self.begin("advance")
        self.begin("die")
        self.begin("split")
        self.switch(self.dispatch_index, handlers, self.handler)
        self.enqueue("next")
        self.jump("advance")
        self.end()
        self.enqueue("next")
        self.jump("advance", "n limit eq")
        self.enqueue("a")
        self.expr("n 1 add =n")
        if self.solo:
            self.expr("splits 1 add =splits n peak n peak gt_u select =peak")
        elif self.mode == "melee":
            self.melee_survival()
        else:
            self.jump("tied", "early n 1 shl ticks gt_u and other 1 shl ticks gt_u and")
        self.jump("advance")
        self.end()
        self.drop_process()
        if self.mode == "melee":
            self.melee_death()
        else:
            self.jump("finish")
        self.end()


class Schedule(Asm):
    """Fetch the successor's queue before dispatch. Ordinary turns only
    change head and tail. A split or process death also changes the count."""
    def __init__(self, mode, hill):
        super().__init__(mode, hill)
        if mode == "melee":
            self.locals += ["succ", "upcoming"]
            self.reg = {v: i for i, v in enumerate(self.params + self.locals)}

    def fetch(self):
        if self.mode == "melee":
            self.expr("w load/12 :succ load/4 =upcoming")
        super().fetch()

    def melee(self, handlers):
        self.melee_ring()
        self.expr("w load/4 =head")
        self.begin("tied")
        self.begin("turn", "loop")
        self.expr("w load/0 =tail w load/8 =n")
        self.turn(handlers)
        self.expr("w tail store/0 w head store/4 succ =w upcoming =head")
        self.expr("alive 2 eq")
        self.begin("pair", "if")
        self.expr("ticks 1 and ticks 1 gt_u and")
        self.begin("handoff", "if")
        self.expr("state ticks 1 sub store/0 state dat store/4 state w load/20 store/8 -1 return")
        self.end("if")
        self.end("if")
        self.jump("turn", "ticks 1 sub :ticks")
        self.end("loop")
        self.end()
        self.expr("alive")

    def melee_survival(self):
        self.expr("w n store/8")
        super().melee_survival()

    def drop_process(self):
        if self.mode == "melee":
            self.expr("w n 1 sub :n store/8")
            self.jump("advance", "n")
        else:
            super().drop_process()


def generate(work, hill=None, engine=Schedule):
    handlers = [("dat.f", "$$")]
    codes = {handlers[0]: 0}
    # Specialize the most frequently executed forms. SPL and JMP ignore
    # the modifier, so those encodings can share handlers.
    for line in Path(__file__).with_name("freq.set").read_text().splitlines():
        key, a, b = line.split()
        normalized = (key.split(".")[0] + ".b" if key.startswith(("spl.", "jmp.")) else key, a + b)
        if normalized not in handlers:
            handlers.append(normalized)
        codes[key, a + b] = handlers.index(normalized)
    handlers.append("generic")
    # A cleared cell's zero handler must mean DAT.F $0,$0.
    with (work / "wasm_handlers.h").open("w") as out:
        print("static unsigned wasm_handler(unsigned in) { switch (in) {", file=out)
        for (key, modes), i in codes.items():
            op, mod = key.split(".")
            code = OPS.index(op)*512 + MODS.index(mod)*64 + MODES.index(modes[1])*8 + MODES.index(modes[0])
            print(f"case {code}: return {i};", file=out)
        print(f"default: return {len(handlers)-1}; }} }}", file=out)
    lines = []
    if engine.cell_bytes == 6:
        table = bytearray([len(handlers)-1]) * 16384
        for (key, modes), i in codes.items():
            op, mod = key.split(".")
            table[OPS.index(op)*512 + MODS.index(mod)*64 + MODES.index(modes[1])*8 + MODES.index(modes[0])] = i
        lines += ['.section .rodata.decode,"",@', '.type decode,@object', 'decode:']
        lines += [f".int8 {value}" for value in table]
        lines.append(".size decode, 16384")
    for mode in PARAMS:
        lines.append(f'.section .text.wasm_{mode},"",@')
        lines.extend(engine(mode, hill).generate(handlers))
    (work / "duel.s").write_text("\n".join(lines) + "\n")
