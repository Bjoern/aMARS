const encoder = new TextEncoder();
const decoder = new TextDecoder();
const fields = [
  "cycles_run",
  "alive",
  "end_procs",
  "max_procs",
  "splits",
  "unique_exec",
  "unique_reads",
  "unique_writes",
  "unique_incdec",
  "external_writes",
  "total_writes",
  "write_span",
  "read_span",
  "exec_span",
  "active_span",
];

function integer(x) {
  if (!Number.isInteger(x) || x < 0 || x > 0x7fffffff) {
    throw new RangeError("Expected a nonnegative 32-bit signed integer");
  }
  return x;
}

// Share the compiled code within this worker. Each context gets its own
// instance and memory. A failed network request can be retried.
let defaultModule;
async function loadDefault() {
  const url = new URL("./amars.wasm", import.meta.url);
  if (url.protocol === "file:") {
    const { readFile } = await import("node:fs/promises");
    return WebAssembly.compile(await readFile(url));
  }
  const response = await fetch(url);
  if (!response.ok) throw new Error("Cannot fetch amars.wasm: " + response.status);
  return WebAssembly.compile(await response.arrayBuffer());
}

export default async function createMars({
  core = 8000,
  cycles = 80000,
  processes = core,
  length = 100,
  distance = length,
  binary,
} = {}) {
  const hill = [core, cycles, processes, length, distance].map(integer);
  if (!binary) {
    defaultModule ??= loadDefault().catch((error) => {
      defaultModule = undefined;
      throw error;
    });
    binary = await defaultModule;
  }

  // The string assembler needs no filesystem. WASI errno 8 is EBADF.
  const badFd = () => 8;
  const wasi = {
    fd_read: badFd,
    fd_write: badFd,
    fd_seek: badFd,
    fd_close: badFd,
    proc_exit(code) {
      throw new Error("aMARS exited with code " + code);
    },
    clock_time_get(_id, _precision, address) {
      new DataView(w.memory.buffer).setBigUint64(address, BigInt(Date.now()) * 1000000n, true);
      return 0;
    },
  };
  const module = binary instanceof WebAssembly.Module ? binary : await WebAssembly.compile(binary);
  const { exports: w } = await WebAssembly.instantiate(module, { wasi_snapshot_preview1: wasi });
  w._initialize();
  let ctx = w.amars_create(...hill);
  if (!ctx) throw new Error("Invalid hill settings or insufficient memory");

  // A simulator call can grow memory and detach earlier views.
  function string(ptr) {
    const heap = new Uint8Array(w.memory.buffer);
    return decoder.decode(heap.subarray(ptr, heap.indexOf(0, ptr)));
  }
  function call(fn, ...args) {
    if (!ctx) throw new Error("aMARS context closed");
    const result = fn(ctx, ...args.map(integer));
    if (result < 0) throw new Error(string(w.amars_error(ctx)));
    return result;
  }
  function buffer(size, use) {
    const ptr = w.malloc(size);
    if (!ptr) throw new Error("Out of WebAssembly memory");
    try {
      return use(ptr);
    } finally {
      w.free(ptr);
    }
  }
  function sourceCall(fn, source, rounds) {
    if (typeof source !== "string" || source.includes("\0")) {
      throw new TypeError("Expected Redcode text without NUL");
    }
    const bytes = encoder.encode(source + "\0");
    return buffer(bytes.length, (ptr) => {
      new Uint8Array(w.memory.buffer, ptr, bytes.length).set(bytes);
      return call(fn, ptr, rounds);
    });
  }
  function output(count, fn, ...args) {
    return buffer(count * 4, (ptr) => {
      call(fn, ...args, ptr);
      return Array.from(new Uint32Array(w.memory.buffer, ptr, count));
    });
  }
  return {
    load(source, rounds = 1) {
      return sourceCall(w.amars_load_source, source, rounds);
    },
    assemble(source, rounds = 1) {
      sourceCall(w.amars_assemble, source, rounds);
      const ptr = w.amars_result(ctx);
      const [count, start, hasPin, pin, errors, warnings] = new Int32Array(w.memory.buffer, ptr, 6);
      return {
        name: string(w.amars_name(ctx)),
        author: string(w.amars_author(ctx)),
        count,
        start,
        hasPin: !!hasPin,
        pin,
        errors,
        warnings,
        instructions: new Int32Array(w.memory.buffer, ptr + 24, count * 6).slice(),
      };
    },
    unload(handle) {
      call(w.amars_unload, handle);
    },
    setEarlyExit(on) {
      call(w.amars_set_early_exit, Number(!!on));
    },
    setICWS88(on) {
      call(w.amars_set_icws88, Number(!!on));
    },
    fight(a, b, rounds = 1, position = 0) {
      return output(3, w.amars_fight, a, b, rounds, position);
    },
    fightExact(a, b, position = 0) {
      return output(3, w.amars_fight_exact, a, b, position);
    },
    fightMany(handles, rounds = 1, position = 0) {
      const n = handles.length;
      if (!Array.isArray(handles) || n < 2 || n > 36) throw new RangeError("Expected 2..36 handles");
      const ids = Array.from(handles, integer);
      return buffer(n * 4, (ptr) => {
        new Int32Array(w.memory.buffer, ptr, n).set(ids);
        const scores = output(n * (n + 1), w.amars_fight_many, ptr, n, rounds, position);
        return ids.map((_, i) => scores.slice(i * (n + 1), (i + 1) * (n + 1)));
      });
    },
    soloTrace(handle, cycles) {
      const values = output(fields.length, w.amars_solo_trace, handle, cycles);
      return Object.fromEntries(fields.map((key, i) => [key, values[i]]));
    },
    close() {
      w.amars_destroy(ctx);
      ctx = 0;
    },
  };
}
