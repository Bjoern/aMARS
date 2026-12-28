/* Differential tests with runtime settings, P-space and elimination order. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "sim.h"
#include "insn.h"

static uint32_t seed = 75813;
static unsigned rnd(unsigned n) {
    seed ^= seed<<13;
    seed ^= seed>>17;
    seed ^= seed<<5;
    return seed%n;
}

static uint64_t hash = 14695981039346656037ULL;
static void mix(uint32_t x) { hash = (hash ^ x) * 1099511628211ULL; }

static void run(unsigned size, unsigned limit, unsigned n, unsigned count) {
    mars_t *m = calloc(1,sizeof *m);
    m->nWarriors=n;
    m->coresize=size;
    m->processes=limit;
    m->maxWarriorLength=1;
    m->cycles=100;
    if (!sim_alloc_bufs(m)) exit(2);
    pspace_share(m->pspacesOrigin[0],m->pspacesOrigin[n-1]);
    for (unsigned r=0; r<count; ++r) {
        /* Independent one-cell battles start with P-space zero. The
           survivor count from a previous round would not fit a field. */
        if (size == 1) sim_reset_pspaces(m);
        m->cycles=1+rnd(200);
        for (unsigned j=0; j<size; ++j) {
            insn_t *p=m->coreMem+j;
            p->a=rnd(size);
            p->b=rnd(size);
            unsigned op=rnd(18), mod=rnd(7), a=rnd(8), b=rnd(8);
            p->in=OP(op,mod,a,b);
            if (r==0) *p=(insn_t){0,0,OP(EX_SPL,EX_mB,0,0)};
        }
        for (unsigned i=0; i<n; ++i) {
            unsigned pos=m->positions[i]=(size-1)-(i*size/n);
            if (r==1) m->coreMem[pos]=(insn_t){0,0,0};
            if (r==2) m->coreMem[pos]=(insn_t){0,0,OP(EX_JMP,EX_mB,0,0)};
            if (r>=3 && r<3+18*7*64) {
                unsigned k=r-3;
                m->coreMem[pos].in=OP(k/448,k/64%7,k%8,k/8%8);
            }
        }
        /* An early SPL tie would skip a later persistent write. */
        if (r==3 && limit>=4) {
            m->earlyExit=1;
            m->cycles=4;
            for (unsigned j=0;j<size;++j)
                m->coreMem[j]=(insn_t){0,0,OP(EX_SPL,EX_mB,0,0)};
            for (unsigned i=0;i<n;++i)
                m->coreMem[(m->positions[i]+2)%size]=(insn_t){7,1,OP(EX_STP,EX_mAB,1,1)};
        } else m->earlyExit=0;
#ifdef AMARS_PREPARED
        /* The generated image is the entire initial warrior set here.
           Exercise the prepared path with shared PINs and pending STP. */
#ifdef AMARS_ARM64
        sim_index_core(m);
#endif
        unsigned bound=sim_opcode_limit(1,m->coreMem,size, size);
        int alive=sim_loaded_round(m,m->positions,m->deaths,bound);
        if (m->loadedOpcodeLimit) exit(6);
#else
        int alive=sim_mw(m,m->positions,m->deaths);
#endif
        if (alive<0) exit(3);
        if (m->earlyExit && pspace_get(m->pspacesOrigin[0],1)!=7) exit(5);
        mix(alive);
        for (unsigned i=0;i<n-alive;++i) mix(m->deaths[i]);
        for (unsigned i=0;i<n;++i) {
            w_t *w=&m->warTab[i];
            mix(w->head-m->queueMem);
            mix(w->tail-m->queueMem);
            mix(w->succ-m->warTab);
            mix(w->pred-m->warTab);
            mix(w->nprocs);
            insn_t **q=w->head;
            for (unsigned j=0;j<w->nprocs;++j) {
                mix((*q-m->coreMem)%size);
                if (++q==m->queueMem+n*limit+1) q=m->queueMem;
            }
            if (q!=w->tail) exit(4);
            for (unsigned j=0;j<m->pspaceSize;++j)
                mix(pspace_get(m->pspacesOrigin[i],j));
        }
        for (unsigned j=0;j<size;++j) {
            mix(m->coreMem[j].in);
            mix(m->coreMem[j].a);
            mix(m->coreMem[j].b);
        }
        printf("%u %u %u round %u %016llx\n",size,limit,n,r,(unsigned long long)hash);
    }
    sim_free_bufs(m);
}

int main(void) {
    run(1,1,1,8067);
    run(13,2,2,200);
    run(16,1,2,200);
    run(97,7,2,8067);
    run(113,5,3,8067);
    run(800,8,7,500);
    run(8000,8000,36,32);
    run(65535,65535,2,20);
    run(65535,13,4,20);
    puts("Runtime sizing and scheduling checks passed");
}
