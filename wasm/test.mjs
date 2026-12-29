import { readFile } from "node:fs/promises";
import { argv } from "node:process";
import assert from "node:assert/strict";
import createMars from "./amars.mjs";

const [mars, standard] = await Promise.all([
  createMars({ core: 80, cycles: 800, length: 5 }),
  createMars(),
]);
const warrior = (code) =>
  ";redcode-94\n;name Loop\n;author Test\n;assert CORESIZE==80\n" + code + "\nend\n";
assert.throws(() => mars.load(warrior("oops 0")));
const loop = mars.assemble(warrior("jmp 0"));
assert.equal(loop.name, "Loop");
assert.equal(loop.author, "Test");
assert.equal(loop.instructions.length, 6);
const a = mars.load(warrior("jmp 0"));
const b = mars.load(warrior("dat 0,0"));
const imp = mars.load(warrior("mov.i 0,1"));
const standardImp = standard.load(";redcode-94\n;assert CORESIZE==8000\nmov.i 0,1\nend\n");
assert.equal(standard.soloTrace(standardImp, 90).unique_exec, 90);
standard.close();
assert.deepEqual(mars.fight(a, b, 5, 20), [5, 0, 0]);
assert.deepEqual(mars.fightExact(b, a, 20), [0, 0, 142]);
assert.deepEqual(mars.fightMany([a, b, a], 5, 20), [[0, 0, 5, 0], [5, 0, 0, 0], [0, 0, 5, 0]]);
const trace = mars.soloTrace(imp, 90);
assert.equal(trace.unique_exec, 80);
assert.equal(trace.external_writes, 79);
// Exercise the two survivors in different starting orders, including P-space
// writes after a death. PIN 7 shares cell 1 between the writer and reader.
const writer = mars.load(warrior("pin 7\nstp.ab #7,#1\njmp 0"));
const reader = mars.load(warrior("pin 7\nnop 0\nldp.ab #1,2\nseq.ab #7,1\ndat 0\njmp 0"));
for (const early of [false, true]) {
  mars.setEarlyExit(early);
  for (const ids of [[b, reader, writer], [reader, b, writer], [reader, writer, b]]) {
    const scores = mars.fightMany(ids, 9, 20);
    assert.deepEqual(scores, ids.map((id) => id === b ? [9, 0, 0, 0] : [0, 0, 9, 0]));
  }
}
mars.unload(a);
assert.throws(() => mars.fight(a, b), /handle/);
mars.close();
assert.throws(() => mars.load(warrior("jmp 0")), /closed/);

const binary = await WebAssembly.compile(await readFile(new URL("./amars.wasm", import.meta.url)));
const fixture = (name) =>
  readFile(new URL("../tests/pmars_compat/" + name + ".red", import.meta.url), "utf8");
for (
  const [left, right, core = 8000] of [
    ["idle", "seed_zero"],
    ["expression", "idle"],
    ["immediate_b", "idle"],
    ["immediate_b_stp", "idle"],
    ["pin_writer", "pin_reader"],
    ["wide_fields", "idle", 55440],
  ]
) {
  const sim = await createMars({ binary, core, cycles: 1000 });
  const seedZero = right === "seed_zero";
  const rounds = seedZero ? 20 : 10;
  const x = sim.load(await fixture(left), rounds);
  const y = sim.load(await fixture(right), rounds);
  for (const early of [true, false]) {
    sim.setEarlyExit(early);
    assert.deepEqual(
      sim.fight(x, y, rounds, seedZero ? 100 : 4000),
      seedZero ? [0, 19, 1] : [0, 10, 0],
      left,
    );
  }
  sim.close();
}
// Optional fixed build, e.g. test.mjs wasm/amars-c800-p8.wasm 800 8.
if (argv[2]) {
  const core = Number(argv[3]), processes = Number(argv[4]);
  const fixed = await WebAssembly.compile(await readFile(argv[2]));
  const settings = { core, processes, cycles: 4000, length: 4 };
  await assert.rejects(createMars({ ...settings, binary: fixed, processes: processes + 1 }));
  await assert.rejects(createMars({ ...settings, binary: fixed, core: core - 1 }));
  const exercise = async (module) => {
    const sim = await createMars({ ...settings, binary: module });
    const load = (code) => sim.load(";redcode-94\n;assert 1\n" + code + "\nend\n", 11);
    const split = load("spl 0\njmp -1"), copy = load("mov.i 0,1"), dead = load("dat 0");
    const results = [
      sim.fight(copy, split, 11, 4),
      sim.fightMany([dead, copy, split], 11, 4),
      sim.soloTrace(split, 4000),
      sim.soloTrace(copy, 4000),
    ];
    sim.close();
    return results;
  };
  assert.deepEqual(await exercise(fixed), await exercise(binary));
}
console.log("WebAssembly tests passed");
