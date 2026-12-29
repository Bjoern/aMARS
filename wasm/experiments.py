"""Build and differentially test optional Wasm interpreters without replacing amars.wasm."""
from pathlib import Path
import argparse
import subprocess
import sys
import tempfile
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build import build_wasm
from wasm.duel import Asm, Schedule


class Tail(Asm):
    """Threaded dispatch. Each handler ends with return_call_indirect to its successor."""

    def enter(self, handlers):
        if self.solo:
            self.load_solo()
        elif self.mode == "duel":
            self.load_pair()
        else:
            self.expr("queue alive limit mul 2 shl add 4 add =qend")
        self.dispatch()

    duel = melee = trace_loop = enter

    def dispatch(self):
        # Fetch after the preceding store, including self-modifying instructions.
        if self.mode == "melee":
            self.expr("w load/0 =tail w load/4 =head w load/8 =n")
        self.expr("head load/0 =ip")
        self.expr(" ".join(self.live))
        self.emit(f"i32.const {self.mode}_table")
        self.expr("ip load16_u/6 2 shl add load/0")
        self.emit("return_call_indirect __indirect_function_table, " + self.signature)

    def fetch(self):
        self.expr("ip load16_u/4 =in ip load16_u/2 =off")

    def switch(self, index, entries, handler):
        if index == "ip load16_u/6":
            handler(self.case)
        else:
            super().switch(index, entries, handler)

    def step(self):
        self.expr("size 3 shl :span core add =end")
        if self.mode != "melee":
            self.begin("finish")
        if not self.solo:
            self.begin("tied")
        self.turn(None)
        if self.mode == "melee":
            self.rotate()
        if self.mode == "duel":
            self.jump("tied", "ticks 1 eq")
            self.expr("ticks 1 sub =ticks n other =n =other head head2 =head =head2 tail tail2 =tail =tail2")
        else:
            self.jump("finish" if self.solo else "tied", "ticks 1 sub :ticks eqz")
        self.dispatch()
        if not self.solo:
            self.end()
        if self.mode != "melee":
            self.end()
        if self.solo:
            self.trace_result()
        elif self.mode == "melee":
            self.expr("alive")
        else:
            self.expr("state ticks store/0 state n store/4 state other store/8 -1 ticks 1 and n select")

    def arguments(self):
        self.live = "core size queue limit ticks spaces plen qend head tail n ip".split()
        self.live += {
            "duel": "dat early state head2 tail2 other",
            "solo": "flags trace w writes splits peak cycles",
            "melee": "w alive dat early state deaths"
        }[self.mode].split()

    def generate(self, handlers):
        self.arguments()
        self.signature = "(" + ", ".join(["i32"] * len(self.live)) + ") -> " + ("()" if self.solo else "(i32)")
        if self.mode == "duel":
            self.emit(".tabletype __indirect_function_table, funcref")
        self.emit(f' .section .text.wasm_{self.mode},"",@')
        super().generate(handlers)
        scratch = [v for v in self.locals if v not in self.live]
        self.reg = {name: i for i, name in enumerate(self.live + scratch)}
        names = []
        for i, case in enumerate(handlers):
            self.case = case
            name = f"{self.mode}_step_{i}"
            names.append(name)
            self.emit(f'.section .text.{name},"",@')
            self.emit(f".type {name},@function")
            self.emit(name + ":")
            self.emit(f".functype {name} {self.signature}")
            self.emit(".local " + ", ".join(["i32"] * len(scratch) + ["i64"]))
            self.step()
            assert not self.labels
            self.emit("end_function")
        table = self.mode + "_table"
        self.emit(f'.section .rodata.{table},"",@')
        self.emit(".p2align 2")
        self.emit(f".type {table},@object")
        self.emit(table + ":")
        for name in names:
            self.emit(".int32 " + name)
        self.emit(f".size {table}, {4*len(names)}")
        return self.lines


class LeanTail(Tail):
    """Keep round constants in module memory. Only mutable state travels
    through the tail call. The entry and handlers run synchronously."""
    def arguments(self):
        super().arguments()
        self.frame = self.mode + "_constants"
        self.inside = False
        self.saved = {}
        self.live = {
            "duel": "ticks head tail n head2 tail2 other dat ip",
            "solo": "ticks head tail n ip writes splits peak",
            "melee": "ticks w alive deaths dat ip",
        }[self.mode].split()
        fields = "core size queue limit spaces plen qend " + {
            "duel": "early state", "melee": "early state", "solo": "flags trace w cycles",
        }[self.mode]
        self.saved = {v: i*4 for i, v in enumerate(fields.split())}

    def expr(self, code):
        if not self.inside:
            return super().expr(code)
        for word in code.split():
            if word in self.saved:
                self.emit("i32.const " + self.frame)
                self.emit(f"i32.load {self.saved[word]}")
            else:
                super().expr(word)

    def dispatch(self):
        if not self.inside:
            for name, offset in self.saved.items():
                self.emit("i32.const " + self.frame)
                self.expr(f"{name} store/{offset}")
        if self.mode == "melee":
            self.expr("w load/4 =head")
        self.expr("head load/0 =ip")
        self.expr(" ".join(self.live))
        self.emit(f"i32.const {self.mode}_table")
        self.expr("ip load16_u/6 2 shl add load/0")
        self.emit("return_call_indirect __indirect_function_table, " + self.signature)

    def step(self):
        self.inside = True
        if self.mode == "melee":
            self.expr("w load/0 =tail w load/4 =head w load/8 =n")
        super().step()

    def generate(self, handlers):
        super().generate(handlers)
        self.emit(f'.section .bss.{self.frame},"",@')
        self.emit(".p2align 2")
        self.emit(f".type {self.frame},@object")
        self.emit(self.frame + ":")
        self.emit(f".skip {len(self.saved)*4}")
        self.emit(f".size {self.frame}, {len(self.saved)*4}")
        return self.lines


class Pipeline(Asm):
    """Keep the next two warriors in flight. Alternate dispatch sites."""
    sites = 2
    def __init__(self, mode, hill):
        super().__init__(mode, hill)
        if mode == "melee":
            self.locals += ["succ", "upcoming", "following", "count"]
            self.reg = {v: i for i, v in enumerate(self.params + self.locals)}

    def fetch(self):
        if self.mode == "melee":
            self.expr("w load/12 :succ load/4 =upcoming succ load/0 =following succ load/8 =count")
        super().fetch()

    def melee(self, handlers):
        self.expr("queue alive limit mul 2 shl add 4 add =qend")
        self.expr("w load/4 =head w load/0 =tail w load/8 =n")
        self.begin("tied")
        self.begin("turn", "loop")
        for i in range(self.sites):
            self.turn(handlers)
            self.save_queue()
            self.expr("succ =w upcoming =head following =tail count =n")
            self.handoff()
            if i + 1 < self.sites:
                self.jump("tied", "ticks 1 sub :ticks eqz")
        self.jump("turn", "ticks 1 sub :ticks")
        self.end("loop")
        self.end()
        self.expr("alive")


class Prefetch(Pipeline):
    sites = 1


class Mask(Asm):
    """Pad the shared ring to a power of two and wrap byte offsets."""
    def melee_ring(self):
        self.expr("4 32 alive limit mul clz sub shl 1 sub =qend")

    def load_pair(self):
        super().load_pair()
        self.expr("qend queue sub 1 sub =qend")

    def increment(self, cursor):
        if self.solo:
            super().increment(cursor)
        else:
            self.expr(f"{cursor} 4 add queue sub qend and queue add ={cursor}")


class MaskSchedule(Mask, Schedule):
    """Use masked queue increments in the default scheduler."""


class Blockers(Asm):
    # Byte 7 is zero for DAT (including cleared cells), DIV, MOD and STP.
    marker = "load8_u/7 eqz"
    dispatch_index = "ip load8_u/6"


class Compact(Asm):
    cell_bytes = 6
    scale = "6 mul"
    dispatch_index = "in add load8_u/0"

    def switch(self, index, entries, handler):
        if index == self.dispatch_index:
            self.emit("i32.const decode")
            self.expr(index + " =tmp")
            index = "tmp"
        super().switch(index, entries, handler)


class Address(Asm):
    """Skip indirect target resolution for side-effect-only DAT/SPL/JMP operands."""
    def address(self, side, mode, read=True, key=None):
        if not self.solo and key and mode in "<>{}" and (
                key.startswith("dat.") or (side == "b" and key.startswith(("spl.", "jmp.")))):
            offset = "off" if side == "b" else "ip load16_u/0"
            self.expr(f"ip {offset} 3 shl add :tmp span sub tmp tmp end ge_u select")
            if mode in "<>":
                self.expr("2 add")
            self.expr(":ptr ptr load16_u/0 =val")
            if mode in "<{":
                self.expr("val 1 sub size 1 sub val select store16/0")
            else:
                self.expr("0 val 1 add :tmp tmp size eq select store16/0")
            return
        super().address(side, mode, read, key)


class Experiment(NamedTuple):
    name: str
    engine: type
    flags: tuple = ()


SIMD = ("-msimd128", "-DAMARS_SIMD")
PAD = ("-DAMARS_PAD_RING",)
VARIANTS = {
    e.name: e for e in [
        Experiment("original", Asm),
        Experiment("tail", Tail, ("-mtail-call",)),
        Experiment("lean", LeanTail, ("-mtail-call",)),
        Experiment("schedule", Schedule),
        Experiment("pipeline", Pipeline),
        Experiment("prefetch", Prefetch),
        Experiment("mask", Mask, PAD),
        Experiment("blockers", Blockers, ("-DAMARS_BLOCKERS",)),
        Experiment("compact", Compact, ("-UAMARS_SHARED_CORE", "-DAMARS_COMPACT")),
        Experiment("address", Address),
        Experiment("simd", Asm, SIMD),
        Experiment("schedule-simd", Schedule, SIMD),
        Experiment("schedule-mask", MaskSchedule, PAD),
        Experiment("schedule-both", MaskSchedule, PAD + SIMD),
    ]
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variants", choices=VARIANTS, nargs="+")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        settings = (80, 80)
        padded = None
        for key in args.variants:
            print("Checking", key, flush=True)
            trial = VARIANTS[key]
            if padded != ("-DAMARS_PAD_RING" in trial.flags):
                padded = "-DAMARS_PAD_RING" in trial.flags
                ref = build_wasm(work, True, settings, padded=padded)
            test = build_wasm(work, False, settings, experiment=trial)
            subprocess.run(["deno", "run", "-A", "wasm/check.mjs", ref, test], check=True)
            build_wasm(work, False, experiment=trial)
