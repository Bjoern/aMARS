import { readFile } from "node:fs/promises";
import { argv } from "node:process";
import assert from "node:assert/strict";
import { assemble, createFighter, validateHill } from "./fighter-client.mjs";

const nano = { coreSize: 80, cycles: 800, processes: 80, maxLength: 5, minDistance: 5 };
const std = { coreSize: 8000, cycles: 80000, processes: 8000, maxLength: 100, minDistance: 100 };
const [mars, standard] = await Promise.all([createFighter(nano), createFighter(std)]);
assert.ok(Object.isFrozen(mars.hill));
assert.deepEqual(mars.hill, validateHill(nano));
const warrior = (code) =>
  ";redcode-94\n;name Loop\n;author Test\n;assert CORESIZE==80\n" + code + "\nend\n";
const [bad, loop, warning, standardWarrior] = await Promise.all([
  assemble(warrior("oops 0"), nano),
  assemble(warrior("jmp 0"), nano),
  assemble("jmp 0", nano),
  assemble(";redcode-94\n;assert CORESIZE==8000\nmov.i 0,1\nend\n", std),
]);
assert.equal(bad.ok, false);
assert.match(bad.errors, /Error/);
assert.throws(() => mars.load(bad), /failed to assemble/);
assert.equal(loop.ok, true);
assert.deepEqual(loop.warnings, []);
assert.match(warning.warnings[0], /assert/);
const loadNano = async (code) => mars.load(await assemble(warrior(code), nano));
assert.equal(loop.name, "Loop");
assert.equal(loop.author, "Test");
assert.equal(loop.instructions[0].length, 6);
const a = mars.load(loop);
const b = await loadNano("dat 0,0");
const imp = await loadNano("mov.i 0,1");
const standardImp = standard.load(standardWarrior);
assert.equal(standard.soloTrace(standardImp, 90).unique_exec, 90);
standard.dispose();
assert.deepEqual(mars.fight(a, b, { rounds: 5, position: 20 }), { wins: 5, ties: 0, losses: 0 });
assert.deepEqual(mars.exact(b, a, { position: 20 }), { wins: 0, ties: 0, losses: 142, rounds: 142 });
assert.deepEqual(mars.fightMany([a, b, a], { rounds: 5, position: 20 }).results, [[0, 0, 5, 0], [
  5,
  0,
  0,
  0,
], [0, 0, 5, 0]]);
const trace = mars.soloTrace(imp, 90);
assert.equal(trace.unique_exec, 80);
assert.equal(trace.external_writes, 79);
// Exercise the two survivors in different starting orders, including P-space
// writes after a death. PIN 7 shares cell 1 between the writer and reader.
const writer = await loadNano("pin 7\nstp.ab #7,#1\njmp 0");
const reader = await loadNano("pin 7\nnop 0\nldp.ab #1,2\nseq.ab #7,1\ndat 0\njmp 0");
for (const early of [false, true]) {
  mars.setEarlyExit(early);
  for (const ids of [[b, reader, writer], [reader, b, writer], [reader, writer, b]]) {
    const scores = mars.fightMany(ids, { rounds: 9, position: 20 }).results;
    assert.deepEqual(scores, ids.map((id) => id === b ? [9, 0, 0, 0] : [0, 0, 9, 0]));
  }
}
mars.unload(a);
assert.throws(() => mars.fight(a, b), /handle/);
mars.configure(std);
assert.throws(() => mars.soloTrace(imp, 90), /handle/);
mars.dispose();
mars.dispose();
assert.throws(() => mars.load(loop), /disposed/);

const binary = await WebAssembly.compile(await readFile(new URL("./amars.wasm", import.meta.url)));
const fixture = (name) =>
  readFile(new URL("../tests/pmars_compat/" + name + ".red", import.meta.url), "utf8");

// These same rows are checked against the pMARS CLI by tests/pmars_compat/run.py.
const placements = JSON.parse(
  await readFile(
    new URL("../tests/pmars_compat/placements.json", import.meta.url),
    "utf8",
  ),
);
const hill = { ...nano, cycles: 1000 };
const probe = await createFighter(hill);
const ids = [];
for (
  const source of [
    await fixture("idle"),
    await fixture("seed_probe"),
    await readFile(new URL("../examples/copy.red", import.meta.url), "utf8"),
  ]
) {
  ids.push(probe.load(await assemble(source, hill)));
}
const [idle, attacker] = ids;
for (const { position, rounds, exact, rows } of placements) {
  for (const early of [true, false]) {
    probe.setEarlyExit(early);
    if (rows.length === 2) {
      const expected = { wins: rows[0][0], ties: rows[0][1], losses: rows[1][0] };
      if (exact) {
        assert.deepEqual(probe.exact(idle, attacker, { position }), { ...expected, rounds: 142 });
        continue;
      }
      assert.deepEqual(probe.fight(idle, attacker, { rounds, position }), expected);
    }
    // The CLI prints deaths last. The fighter returns them first.
    const results = rows.map((row, i) =>
      rows.length === 2 ? [rows[1 - i][0], ...row] : [row.at(-1), ...row.slice(0, -1)]
    );
    assert.deepEqual(probe.fightMany(ids.slice(0, rows.length), { rounds, position }), { results });
  }
}
for (const position of [4, 2 ** 30 + 1, 2 ** 32 + 5, 5.5]) {
  const options = { rounds: 1, position };
  const range = /5\.\.1073741824/;
  assert.throws(() => probe.fight(idle, attacker, options), range);
  assert.throws(() => probe.exact(idle, attacker, { position }), range);
  assert.throws(() => probe.fightMany(ids.slice(0, 2), options), range);
  assert.throws(() => probe.fightMany(ids, options), range);
}
probe.dispose();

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
  const hill = { ...std, coreSize: core, processes: core, cycles: 1000 };
  const sim = await createFighter(hill, { binary });
  const seedZero = right === "seed_zero";
  const rounds = seedZero ? 20 : 10;
  const x = sim.load(await assemble(await fixture(left), hill, { rounds }));
  const y = sim.load(await assemble(await fixture(right), hill, { rounds }));
  for (const early of [true, false]) {
    sim.setEarlyExit(early);
    assert.deepEqual(
      sim.fight(x, y, { rounds, position: seedZero ? 100 : 4000 }),
      seedZero ? { wins: 0, ties: 19, losses: 1 } : { wins: 0, ties: 10, losses: 0 },
      left,
    );
  }
  sim.dispose();
}
// nWarriors == coreSize: round 1 leaves lastresult == coreSize, which must wrap
// mod coreSize before round 2 LDP reads it into a cell field.
{
  const tiny4 = { coreSize: 4, cycles: 20, processes: 4, maxLength: 1, minDistance: 1 };
  const sim = await createFighter(tiny4, { binary });
  const ldp = sim.load(await assemble(";redcode-94\n;assert 1\nldp.ab #0, >0\nend\n", tiny4, { rounds: 3 }));
  const { results } = sim.fightMany([ldp, ldp, ldp, ldp], { rounds: 3, position: 1 });
  assert.deepEqual(results, [[0, 0, 0, 0, 3], [0, 0, 0, 0, 3], [0, 0, 0, 0, 3], [0, 0, 0, 0, 3]]);
  sim.dispose();
}
// Matches look up repeated placements. Rebuild each score from one-round matches, which never do.
// B starts the odd rounds, so swap the warriors there and mirror the offset.
{
  const rng = (seed) => (seed || 1) * 16807 % 2147483647; // pMARS, exact in a double
  const codes = [
    "add.ab #7, 3\nmov.i 2, @2\njmp -2\ndat 0, 9", // bomber
    "spl 0\nmov.i 2, <-1\njmp -1\ndat 0, -4", // core clear
    "mov.i 0, 1", // imp
    "spl 0\nadd.ab #3, 2\ndjn.b -1, <5", // replicating decrementer
  ];
  const sizes = [
    { coreSize: 80, cycles: 800, processes: 80, maxLength: 5, minDistance: 5, rounds: 300 },
    { coreSize: 200, cycles: 5000, processes: 8, maxLength: 5, minDistance: 10, rounds: 60 },
  ];
  const seen = new Set();
  for (const { rounds, ...hill } of sizes) {
    const sim = await createFighter(hill, { binary });
    const ids = [];
    for (const code of codes) {
      ids.push(sim.load(await assemble(";redcode-94\n;assert 1\n" + code + "\nend\n", hill, { rounds })));
    }
    const offsets = hill.coreSize + 1 - 2 * hill.minDistance;
    for (const [x, y] of ids.flatMap((x) => ids.map((y) => [x, y]))) {
      const expected = { wins: 0, ties: 0, losses: 0 };
      const byStarter = [{}, {}];
      let seed = 1234 - hill.minDistance;
      for (let i = 0; i < rounds; i++, seed = rng(seed)) {
        const offset = seed % offsets;
        const position = hill.minDistance + (i % 2 ? offsets - 1 - offset : offset);
        const r = i % 2
          ? sim.fight(y, x, { rounds: 1, position })
          : sim.fight(x, y, { rounds: 1, position });
        const result = r.ties ? "ties" : (r.wins === 1) === (i % 2 === 0) ? "wins" : "losses";
        expected[result]++;
        byStarter[i % 2][offset] = result;
        if (byStarter[1 - i % 2][offset] && byStarter[1 - i % 2][offset] !== result) seen.add("starter");
        seen.add(result);
      }
      assert.deepEqual(sim.fight(x, y, { rounds, position: 1234 }), expected);
    }
    sim.dispose();
  }
  // The sample must be able to expose a lookup that ignores the starting order.
  assert.deepEqual([...seen].sort(), ["losses", "starter", "ties", "wins"]);
}
// P-space carries state between rounds, so repeated placements must not be looked up.
{
  const hill = { coreSize: 80, cycles: 800, processes: 80, maxLength: 8, minDistance: 8 };
  const sim = await createFighter(hill, { binary });
  const load = async (code) =>
    sim.load(await assemble(";redcode-94\n;assert 1\n" + code + "\nend\n", hill, { rounds: 300 }));
  // Counts rounds and dies in every third one.
  const counter = await load(
    "ldp.ab #1, 6\nadd.ab #1, 5\nmod.ab #3, 4\nstp.b 3, #1\njmz.b 2, 2\njmp 0\ndat 0, 0",
  );
  const loop = await load("jmp 0");
  assert.deepEqual(sim.fight(counter, loop, { rounds: 300, position: 1234 }), {
    wins: 0,
    ties: 200,
    losses: 100,
  });
  sim.dispose();
}
// Duels end early once a tie is certain. Compare with full rounds around the chunk
// boundaries, at process limits, and with DAT, DIV or no killer in core. With 349 and
// 448 cycles some warriors die just before the end, which exposes a premature tie.
for (const cycles of [1, 2, 63, 64, 65, 255, 256, 257, 349, 448, 512, 513, 9000]) {
  for (const processes of [1, 8, 300]) {
    const hill = { coreSize: 200, cycles, processes, maxLength: 8, minDistance: 8 };
    const sim = await createFighter(hill, { binary });
    const ids = [];
    for (
      const code of [
        "spl 0\njmp -1", // fills its queue
        "spl 0\nmov.i 2, <-1\njmp -1\ndat 0, -4", // clears with DAT
        "spl 0\nmov.i 2, <-1\njmp -1\njmp 0, -4", // removes every DAT
        "spl 0\nmov.i 2, <-1\njmp -1\ndiv.ab #0, #1", // clears with a zero division
        "spl 1\nspl 1\nspl 1\njmp >7", // loses its processes again
      ]
    ) ids.push(sim.load(await assemble(";redcode-94\n;assert 1\n" + code + "\nend\n", hill)));
    for (const [x, y] of ids.flatMap((x) => ids.map((y) => [x, y]))) {
      const [early, full] = [true, false].map((on) => {
        sim.setEarlyExit(on);
        return sim.fight(x, y, { rounds: 12, position: 77 });
      });
      assert.deepEqual(early, full, `early tie: ${cycles} cycles, ${processes} processes`);
    }
    sim.dispose();
  }
}
// Melee may only tie early if every warrior outlives its remaining turns. After a split in
// the last cycle, a warrior with one process can still execute its DAT. Compare with full rounds.
for (let cycles = 1; cycles <= 24; cycles++) {
  const hill = { coreSize: 200, cycles, processes: 8, maxLength: 8, minDistance: 8 };
  const sim = await createFighter(hill, { binary });
  const load = async (code) =>
    sim.load(await assemble(";redcode-94\n;assert 1\n" + code + "\nend\n", hill));
  const split = await load("spl 0\njmp -1");
  const dead = await load("dat 0");
  const late = await load("nop 0\nnop 0\nnop 0\ndat 0"); // dies in cycle 4
  const pair = await load("spl 1\nnop 0\nnop 0\ndat 0"); // loses two processes in cycles 6 and 7
  const many = await load("spl 1\nspl 1\nnop 0\ndat 0"); // loses four processes
  for (
    const ids of [
      [dead, split, split],
      [dead, split, split, split],
      [late, split, split, split],
      [split, pair, split, late],
      [many, split, pair, split, split],
    ]
  ) {
    const [early, full] = [true, false].map((on) => {
      sim.setEarlyExit(on);
      return sim.fightMany(ids, { rounds: 10, position: 77 }).results;
    });
    assert.deepEqual(early, full, `early melee tie: ${cycles} cycles, ${ids.length} warriors`);
    if (ids[0] === dead) assert.equal(early[0][0], 10);
  }
  sim.dispose();
}
// Optional fixed build, e.g. test.mjs wasm/amars-c800-p8.wasm 800 8.
if (argv[2]) {
  const core = Number(argv[3]), processes = Number(argv[4]);
  const fixed = await WebAssembly.compile(await readFile(argv[2]));
  const settings = { coreSize: core, processes, cycles: 4000, maxLength: 4, minDistance: 4 };
  await assert.rejects(createFighter({ ...settings, processes: processes + 1 }, { binary: fixed }));
  await assert.rejects(createFighter({ ...settings, coreSize: core - 1 }, { binary: fixed }));
  const exercise = async (module) => {
    const sim = await createFighter(settings, { binary: module });
    const load = async (code) =>
      sim.load(await assemble(";redcode-94\n;assert 1\n" + code + "\nend\n", settings, { rounds: 11 }));
    const split = await load("spl 0\njmp -1"),
      copy = await load("mov.i 0,1"),
      dead = await load("dat 0");
    const results = [
      sim.fight(copy, split, { rounds: 11, position: 4 }),
      sim.fightMany([dead, copy, split], { rounds: 11, position: 4 }),
      sim.soloTrace(split, 4000),
      sim.soloTrace(copy, 4000),
    ];
    sim.dispose();
    return results;
  };
  assert.deepEqual(await exercise(fixed), await exercise(binary));
}
console.log("WebAssembly tests passed");
