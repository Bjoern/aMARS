import { readFile } from "node:fs/promises";
import { argv } from "node:process";
import assert from "node:assert/strict";

async function check(file) {
  const { instance } = await WebAssembly.instantiate(await readFile(file), {
    wasi_snapshot_preview1: {
      fd_write: () => 8,
      fd_close: () => 8,
      fd_seek: () => 8,
      fd_read: () => 8,
      proc_exit(code) {
        throw Error(String(code));
      },
    },
  });
  const w = instance.exports;
  w._initialize();
  assert.equal(w.amars_cli_main(), 0, file);
  const view = (ptr, length) => new BigUint64Array(w.memory.buffer, ptr, length).slice();
  return {
    duel: view(w.digests(), 16130),
    solo: view(w.trace_check(), 32484),
    melee: view(w.melee_check(), 8064),
  };
}
const expected = await check(argv[2]);
const actual = await check(argv[3]);
for (const [mode, values] of Object.entries(expected)) {
  for (let i = 0; i < values.length; ++i) {
    assert.equal(actual[mode][i], values[i], mode + " state mismatch at case " + i);
  }
  console.log(mode, values.length, "cases matched:", values.at(-1).toString(16));
}
