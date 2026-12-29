/* Adapted from the exMARS engine regression test, 2026-12-27. Compare exact state
   for all legal encodings including P-space, then test long-lived queues. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "exhaust.h"
#include "sim.h"
#include "insn.h"

static uint32_t state = 123456789;
static uint32_t random32(void) {
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}
static uint64_t hash = UINT64_C(14695981039346656037);
#ifdef WASM_CHECK
static uint64_t results[16130];
const uint64_t *digests(void) { return results; }
#endif
static void digest(uint32_t value) {
    hash = (hash ^ value) * UINT64_C(1099511628211);
}
int main(void) {
    unsigned test, round, i, j;
    for (test = 0; test < 8064 + 2 + 8064; ++test) {
        mars_t *m = calloc(1, sizeof(*m));
        unsigned n = test < 8066 ? test : test - 8066;
        unsigned am = n % 8; n /= 8;
        unsigned bm = n % 8; n /= 8;
        unsigned mod = n % 7; n /= 7;
        unsigned op = n;
        m->nWarriors = 2;
        m->coresize = DUEL_CORE;
        m->processes = DUEL_PROCS;
        m->cycles = 20 + test % 200;
        m->maxWarriorLength = 16;
        if (!sim_alloc_bufs(m)) return 2;
#ifdef AMARS_PAD_RING
        const unsigned queue_slots = m->queueSlots;
#else
        const unsigned queue_slots = 2*DUEL_PROCS+1;
#endif
        for (round = 0; round < 2; ++round) {
            for (i = 0; i < m->coresize; ++i) {
                insn_t *p = &m->coreMem[i];
                p->in = (random32() % 18 << 9) | (random32() % 7 << 6)
                        | (random32() % 8 << 3) | (random32() % 8);
                p->a = random32() % m->coresize;
                p->b = random32() % m->coresize;
            }
            for (i = 0; i < m->nWarriors; ++i) {
                unsigned pos = i * m->coresize / m->nWarriors;
                m->positions[i] = pos;
                m->coreMem[pos].in = (op << 9) | (mod << 6) | (bm << 3) | am;
                /* Frequent zero offsets stress operand self-aliasing. */
                m->coreMem[pos].a = test % 3 ? 0 : m->coresize - 1;
                m->coreMem[pos].b = test % 2 ? 0 : 1;
            }

            if (test >= 8066) {
                /* Repeat all encodings at the last core cell and its
                   opposite. Force indirect pointer wrap and aliasing.
                   Exercise both A/B postincrement from (DUEL_CORE-1) and
                   predecrement from zero, including B aliasing A. */
                for (i = 0; i < 2; ++i) {
                    unsigned pos = i ? (DUEL_CORE/2-1) : (DUEL_CORE-1);
                    m->positions[i] = pos;
                    m->coreMem[pos].in = OP(op,mod,am,bm);
                    m->coreMem[pos].a = round ? 0 : 1;
                    m->coreMem[pos].b = 1;
                    insn_t *target = &m->coreMem[(pos + 1) % DUEL_CORE];
                    target->a = target->b = round ? 0 : (DUEL_CORE-1);
                }
            } else if (test >= 8064) {
                /* Long runs force queue wrap and SPL saturation. */
                m->cycles = 80000 + 4 * (DUEL_PROCS > 8000 ? DUEL_PROCS : 0);
                for (i = 0; i < DUEL_CORE; ++i) {
                    m->coreMem[i].in = test & 1 ? 641 : 1409;
                    m->coreMem[i].b = 1;
                }
            }
            int alive = sim_mw(m, m->positions, m->deaths);
            if (alive < 0) return 12;
            digest(alive);
            for (i = 0; i < m->nWarriors - alive; ++i) digest(m->deaths[i]);
            for (i = 0; i < m->coresize; ++i) {
                digest(m->coreMem[i].in);
                digest(m->coreMem[i].a);
                digest(m->coreMem[i].b);
            }
            for (i = 0; i < m->nWarriors; ++i) {

                w_t *w = &m->warTab[i];
                digest(w->nprocs);
                digest(w->head - m->queueMem);
                digest(w->tail - m->queueMem);
                digest(w->succ - m->warTab);
                digest(w->pred - m->warTab);
                insn_t **q = w->head;
                for (j = 0; j < w->nprocs; ++j) {
                    /* The ARM64 duel can queue the end of core for cell zero. */
                    digest((*q - m->coreMem) % m->coresize);
                    if (++q == m->queueMem + queue_slots) q = m->queueMem;
                }
                if (q != w->tail) return 7;
                digest(m->pspacesOrigin[i]->lastresult);
                for (j = 1; j < m->pspaceSize; ++j)
                    digest(pspace_get(m->pspacesOrigin[i], j));
            }
        }

#ifdef WASM_CHECK
        results[test] = hash;
#else
        printf("%u %016llx\n",test,(unsigned long long)hash);
#endif
        if (test == 8064) {
            /* The first warrior overwrites the next scheduled DAT with
               MOV.I #0,$distance. A stale opcode would kill player two. */
            m->cycles = 1;
            m->positions[0] = DUEL_CORE-1;
            m->positions[1] = 0;
            m->coreMem[0].in = 0;
            m->coreMem[DUEL_CORE-1] = (insn_t){0,1,1409};
            if (sim_mw(m, m->positions, m->deaths) != 2 ||
                m->coreMem[1].in != 1409) return 10;
            /* On the reverse transition the second player turns
               player one's queued MOV into DAT before the next cycle. */
            m->cycles = 2;
            m->positions[0] = 0;
            m->positions[1] = 3;
            m->coreMem[0] = (insn_t){0,1,1409};
            m->coreMem[2] = (insn_t){0,0,0};
            m->coreMem[3] = (insn_t){DUEL_CORE-1,DUEL_CORE-2,1408};
            if (sim_mw(m, m->positions, m->deaths) != 1 ||
                m->deaths[0] != 0) return 11;
        }
        if (test == 8065) {
            /* Force a short SPL tie while DAT remains present. */
            m->earlyExit = 1;
            m->cycles = 2;
            m->coreMem[DUEL_CORE/4].in = 0;
            if (sim_mw(m, m->positions, m->deaths) != 2) return 8;
            for (i = 0; i < 2; ++i) {
                w_t *w = &m->warTab[i];
                if ((w->tail - w->head + queue_slots) % queue_slots != w->nprocs) return 9;
            }
        }
        sim_free_bufs(m);
    }
#ifndef WASM_CHECK
    printf("16130 cases, 32260 rounds: %016llx\n", (unsigned long long)hash);
#endif
    return 0;
}
