/* Explicit SIMD128 vs the normal bulk clear and scalar trace reduction. */
#include <wasm_simd128.h>

static void clear_simd(insn_t *core, unsigned size) {
    unsigned i = 0;
    for (; i+1 < size; i += 2)
        wasm_v128_store(core+i, wasm_i32x4_splat(0));
    if (i < size) core[i] = (insn_t){0};
}

static void aggregate_simd(const unsigned char *flags, unsigned size, unsigned length,
                           sim_trace_t *out) {
    unsigned i = 0;
    /* ceil(bin * size / 64) is the first cell of a span bin. Vector
       chunks never cross a bin edge. Keep scalar tails for arbitrary hills. */
    for (unsigned bin = 1; bin <= 64; ++bin) {
        unsigned end = (size * bin + 63) / 64;
        unsigned ex = 0, rd = 0, wr = 0;
        for (; i+16 <= end; i += 16) {
            v128_t v = wasm_v128_load(flags+i);
            if (!wasm_v128_any_true(v)) continue;
            unsigned e = wasm_i8x16_bitmask(wasm_i8x16_shl(v, 7));
            unsigned r = wasm_i8x16_bitmask(wasm_i8x16_shl(v, 6));
            unsigned w = wasm_i8x16_bitmask(wasm_i8x16_shl(v, 5));
            unsigned d = wasm_i8x16_bitmask(wasm_i8x16_shl(v, 4));
            ex += __builtin_popcount(e);
            rd += __builtin_popcount(r);
            wr += __builtin_popcount(w);
            out->unique_incdec += __builtin_popcount(d);
            if (i+16 > length)
                out->external_writes += __builtin_popcount(w >> (i < length ? length-i : 0));
        }
        for (; i < end; i++) {
            unsigned f = flags[i];
            ex += f & 1;
            rd += (f >> 1) & 1;
            wr += (f >> 2) & 1;
            out->unique_incdec += (f >> 3) & 1;
            out->external_writes += (i >= length) && (f & 4);
        }
        out->unique_exec += ex;
        out->unique_reads += rd;
        out->unique_writes += wr;
        out->exec_span += !!ex;
        out->read_span += !!rd;
        out->write_span += !!wr;
        out->active_span += !!(ex | rd | wr);
    }
}
