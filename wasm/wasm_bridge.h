/* Generated duel/melee loops use 0-based byte offsets into wasm_core; solo uses dynamic core pointer. */
#include <stddef.h>
#include <stdint.h>
_Static_assert(sizeof(insn_t) == 8 && offsetof(insn_t, handler) == 6 &&
               offsetof(insn_t, in) == 4 && offsetof(insn_t, b) == 2, "cell layout");
_Static_assert(sizeof(void *) == 4 && offsetof(pspace_t, lastresult) == 12 &&
               offsetof(pspace_t, mem) == 0, "P-space layout");

extern int wasm_duel(unsigned, insn_t **, unsigned, unsigned,
                     w_t *, w_t *, pspace_t **, unsigned, unsigned, unsigned, insn_t **);
_Static_assert(offsetof(w_t, tail) == 0 && offsetof(w_t, head) == 4 &&
               offsetof(w_t, nprocs) == 8 && offsetof(w_t, succ) == 12 &&
               offsetof(w_t, pred) == 16 && offsetof(w_t, id) == 20, "scheduler layout");
_Static_assert(offsetof(sim_trace_t, cycles_run) == 0 && offsetof(sim_trace_t, alive) == 4 &&
               offsetof(sim_trace_t, end_procs) == 8 && offsetof(sim_trace_t, max_procs) == 12 &&
               offsetof(sim_trace_t, splits) == 16 && offsetof(sim_trace_t, total_writes) == 40,
               "trace layout");
extern void wasm_solo(insn_t *, unsigned, insn_t **, unsigned, unsigned,
                      insn_t *, w_t *, pspace_t **, unsigned, unsigned char *, sim_trace_t *);
extern int wasm_melee(unsigned, insn_t **, unsigned, unsigned,
                      w_t *, unsigned, pspace_t **, unsigned, unsigned *, unsigned, unsigned, unsigned *);

#ifdef WASM_CHECK
static void wasm_restore_queue_ptrs(mars_t *m, w_t *warriors, unsigned count)
{
    for (unsigned i = 0; i < count; ++i) {
        w_t *w = warriors + i;
        insn_t **q = w->head;
        for (unsigned j = 0; j < w->nprocs; ++j) {
            *q = m->coreMem + ((uintptr_t)*q >> 3);
            if (++q == m->queueMem + m->queueSlots) q = m->queueMem;
        }
    }
}
#endif

static int sim_proper(mars_t *m, const field_t *pos, u32_t *deaths)
{
#ifdef WASM_CHECK
    /* tests/check.c writes instructions directly, bypassing sim_load_warrior. */
    m->wasmOps = m->wasmDat = 0;
    for (unsigned i = 0; i < m->coresize; ++i) {
        unsigned in = m->coreMem[i].in;
        m->coreMem[i].handler = wasm_handler(in);
        m->wasmDat += WASM_BLOCKER(in);
        m->wasmOps |= 1u << (in >> opPOS);
    }
#endif
    /* Only MOV.I changes opcodes. Disable the DAT proof conservatively
       whenever another killer or P-space writer was loaded. */
    unsigned split = m->earlyExit && !(m->wasmOps & (1u << EX_STP));
    unsigned dat = split && !(m->wasmOps & ((1u << EX_DIV) | (1u << EX_MODM)))
                 ? m->wasmDat : m->coresize + 1;
    unsigned count = m->nWarriors;
    /* LDP must produce a valid field even if the previous survivor count
       equals or exceeds the core size. sim_mw restores the result on exit. */
    if (count >= m->coresize)
        for (unsigned id = 0; id < count; ++id)
            m->pspacesOrigin[id]->lastresult %= m->coresize;
    /* Ascending player IDs, descending queue slices, just like sim_mw. */
    for (unsigned id = 0; id < count; ++id) {
        unsigned i = count - 1 - id;
        w_t *w = m->warTab + i;
        w->head = m->queueMem + i * m->processes;
        *w->head = (insn_t *)(uintptr_t)(pos[id] * 8u);
        w->tail = w->head + 1;
        w->nprocs = 1;
        w->id = id;
        w->succ = m->warTab + (i ? i - 1 : count - 1);
        w->pred = m->warTab + (i + 1) % count;
    }
    unsigned state[3], cycles = m->cycles;
    w_t *first = m->warTab + count - 1;
    if (count != 2) {
        int alive = wasm_melee(m->coresize, m->queueMem, m->processes,
                               count * cycles, first, count, m->pspacesOrigin, m->pspaceSize,
                               deaths, split, dat, state);
        if (alive >= 0) {
#ifdef WASM_CHECK
            wasm_restore_queue_ptrs(m, m->warTab, count);
#endif
            return alive;
        }
        /* Resume with the two survivors in execution order. */
        cycles = state[0];
        dat = state[1];
        first = m->warTab + (count - 1 - state[2]);
        deaths += count - 2;
    }
    w_t *pair[2] = {first, first->succ};
    pspace_t *spaces[2] = {m->pspacesOrigin[first->id], m->pspacesOrigin[first->succ->id]};
    int loser = wasm_duel(m->coresize, m->queueMem, m->processes,
                          cycles, first, pair[1], spaces, m->pspaceSize, dat, split,
                          m->queueMem + m->queueSlots);
#ifdef WASM_CHECK
    wasm_restore_queue_ptrs(m, m->warTab, count);
#endif
    if (loser < 0) return 2;
    deaths[0] = pair[loser]->id;
    w_t *winner = pair[1 - loser];
    winner->pred = winner->succ = winner;
    return 1;
}
