/* Early termination must not change survivors, deaths or P-space. Fights
   random short warriors on small hills with the exit disabled and enabled. */
#include <stdio.h>
#include <stdlib.h>
#include "exhaust.h"
#include "sim.h"
#include "pspace.h"
#include "insn.h"

enum { MATCHES=200000, ROUNDS=3, MAXLEN=4 };
static uint32_t seed = 7920;
static unsigned rnd(unsigned n) {
    seed ^= seed<<13;
    seed ^= seed>>17;
    seed ^= seed<<5;
    return seed%n;
}

static mars_t *create(unsigned size, unsigned processes, int cycles, int early) {
    mars_t *m = calloc(1,sizeof *m);
    if (!m) exit(2);
    m->nWarriors=2;
    m->coresize=size;
    m->processes=processes;
    m->cycles=cycles;
    m->maxWarriorLength=MAXLEN;
    m->earlyExit=early;
    if (!sim_alloc_bufs(m)) exit(2);
    return m;
}

/* Half the matches favor SPL and MOV, which lead to provable ties. */
static insn_t instruction(unsigned size, unsigned opcodes, int replicator) {
    unsigned op = rnd(opcodes);
    if (replicator && rnd(3)) op = rnd(2) ? EX_SPL : EX_MOV;
    unsigned mod = op==EX_MOV && rnd(3) ? EX_mI : rnd(7);
    unsigned a = rnd(8), b = rnd(8);
    insn_t in = {0,0,0};
    in.in = OP(op,mod,a,b);
    in.a = rnd(3) ? rnd(4) : rnd(size);
    in.b = rnd(3) ? rnd(4) : rnd(size);
    return in;
}

int main(void) {
    unsigned ties=0, shortened=0;
    for (unsigned t=0; t<MATCHES; ++t) {
        unsigned size=8+rnd(60), processes=1+rnd(size*2), cycles=1+rnd(size*12);
        unsigned opcodes = rnd(4) ? EX_LDP : EX_STP+1; /* most hills lack P-space */
        unsigned len=1+rnd(MAXLEN);
        int replicator=rnd(2);
        insn_t code[2][MAXLEN];
        mars_t *m[2];
        for (int k=0; k<2; ++k) m[k]=create(size,processes,cycles,k);
        for (int w=0; w<2; ++w)
            for (unsigned i=0; i<len; ++i) code[w][i]=instruction(size,opcodes,replicator);
        unsigned bound=1;
        for (int w=0; w<2; ++w) bound=sim_opcode_limit(bound,code[w],len,size);
        for (unsigned r=0; r<ROUNDS; ++r) {
            unsigned pos=len+rnd(size-2*len+1);
            field_t starts[2]={r&1 ? pos : 0, r&1 ? 0 : pos};
            u32_t deaths[2][2]={{0}};
            int alive[2];
            for (int k=0; k<2; ++k) {
                sim_clear_core(m[k]);
                sim_load_warrior(m[k],0,code[0],len);
                sim_load_warrior(m[k],pos,code[1],len);
                alive[k]=sim_loaded_round(m[k],starts,deaths[k],bound);
            }
            int bad = alive[0]<1 || alive[0]!=alive[1] || (alive[0]==1 && deaths[0][0]!=deaths[1][0]);
            for (int w=0; w<2; ++w)
                for (unsigned i=0; i<m[0]->pspaceSize; ++i)
                    bad |= pspace_get(m[0]->pspacesOrigin[w],i)!=pspace_get(m[1]->pspacesOrigin[w],i);
            if (bad) {
                printf("early exit changed match %u round %u: core %u processes %u cycles %u\n",
                       t,r,size,processes,cycles);
                return 1;
            }
            if (alive[0]==2) {
                ++ties;
                /* A round that stops early leaves its queues elsewhere. */
                for (int w=0; w<2; ++w)
                    if (m[0]->warTab[w].head-m[0]->queueMem!=m[1]->warTab[w].head-m[1]->queueMem ||
                        m[0]->warTab[w].nprocs!=m[1]->warTab[w].nprocs) { ++shortened; break; }
            }
        }
        for (int k=0; k<2; ++k) sim_free_bufs(m[k]);
    }
    printf("%u early exit matches passed (%u ties, %u shortened)\n",MATCHES,ties,shortened);
    return shortened ? 0 : 3; /* the shortcut has to run to be tested */
}
