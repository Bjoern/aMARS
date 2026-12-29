/* Compare full round state with sim_general. Include every encoding as
   player zero's first instruction, then force queue wrap and eliminations. */
#include <stdint.h>
#include <stdlib.h>
#include "sim.h"
#include "insn.h"

static uint32_t seed = 127;
static unsigned rnd(unsigned bound) {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    return seed % bound;
}

static uint64_t hash = UINT64_C(14695981039346656037);
static void digest(unsigned x) { hash = (hash ^ x) * UINT64_C(1099511628211); }

const uint64_t *melee_check(void) {
    static uint64_t results[8064];
    for (unsigned k = 0; k < 8064; ++k) {
        mars_t *m = calloc(1, sizeof *m);
        unsigned count = 3 + rnd(34), size = 193, limit = 1 + rnd(16);
        m->nWarriors = count;
        m->coresize = size;
        m->processes = limit;
        m->cycles = 10 + rnd(300);
        m->maxWarriorLength = 5;
        if (!sim_alloc_bufs(m)) abort();
        for (unsigned i = 0; i < size; i++) {
            unsigned op = rnd(18), mod = rnd(7), a = rnd(8), b = rnd(8);
            m->coreMem[i] = (insn_t){rnd(size), rnd(size), OP(op,mod,a,b)};
        }
        for (unsigned i = 0; i < count; i++) {
            unsigned p = m->positions[i] = 5*i;
            if (i && i % 4 == 1) {
                m->coreMem[p] = (insn_t){0,0,OP(EX_SPL,EX_mB,0,0)};
                m->coreMem[p+1] = (insn_t){size-1,0,OP(EX_JMP,EX_mB,0,0)};
            }
        }
        m->coreMem[0] = (insn_t){k%2, k%3, OP(k/448,k/64%7,k%8,k/8%8)};
        int alive = sim_mw(m, m->positions, m->deaths);
        digest(alive);
        for (unsigned i = 0; i < count - alive; i++) digest(m->deaths[i]);
        for (unsigned i = 0; i < size; i++) {
            digest(m->coreMem[i].in);
            digest(m->coreMem[i].a);
            digest(m->coreMem[i].b);
        }
        for (unsigned i = 0; i < count; i++) {
            w_t *w = m->warTab + i;
            digest(w->id);
            digest(w->head - m->queueMem);
            digest(w->tail - m->queueMem);
            digest(w->pred - m->warTab);
            digest(w->succ - m->warTab);
            digest(w->nprocs);
            insn_t **q = w->head;
            for (unsigned j = 0; j < w->nprocs; j++) {
                digest(*q - m->coreMem);
                if (++q == m->queueMem + m->queueSlots) q = m->queueMem;
            }
            if (q != w->tail) abort();
            for (unsigned j = 0; j < m->pspaceSize; ++j) digest(pspace_get(m->pspacesOrigin[i],j));
        }
        sim_free_bufs(m);
        results[k] = hash;
    }
    return results;
}
