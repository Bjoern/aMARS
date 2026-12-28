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

/* Hash the queues, survivor list, P-space and core after a round. */
static void state(mars_t *m) {
    unsigned n=m->nWarriors, size=m->coresize, limit=m->processes;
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
}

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
        sim_index_core(m);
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
        state(m);
        printf("%u %u %u round %u %016llx\n",size,limit,n,r,(unsigned long long)hash);
    }
    sim_free_bufs(m);
}

/* MOV.I replaces the instruction the opponent executes next. An engine
   that decodes it ahead of time must notice. Cover every addressing mode,
   both starting orders, and a live or lethal replacement. An STP elsewhere
   in core selects the other handler set. */
static void overwrite(unsigned size, unsigned limit) {
    mars_t *m = calloc(1,sizeof *m);
    m->nWarriors=2;
    m->coresize=size;
    m->processes=limit;
    m->maxWarriorLength=1;
    if (!sim_alloc_bufs(m)) exit(2);
    for (unsigned k=0; k<512; ++k) {
        unsigned am=k%8, bm=k/8%8, lethal=k/64&1, second=k/128&1, stp=k/256;
        unsigned writer=size-2, victim=size/2, src=5, ptr=9;
        unsigned decrement = bm==EX_BPREDEC || bm==EX_APREDEC;
        sim_clear_core(m);
        insn_t replacement={0,1,lethal ? 0 : OP(EX_MOV,EX_mI,0,0)};
        m->coreMem[victim]=(insn_t){0,1,lethal ? OP(EX_MOV,EX_mI,0,0) : 0};
        /* A points directly at the source or through a zero offset. */
        m->coreMem[src]=replacement;
        if (am==EX_BPREDEC) m->coreMem[src].b=1;
        if (am==EX_APREDEC) m->coreMem[src].a=1;
        if (am==EX_BINDIRECT || am==EX_BPOSTINC) m->coreMem[src].b=0;
        unsigned direct = bm==EX_DIRECT || bm==EX_IMMEDIATE;
        unsigned distance=(victim+size-ptr)%size+decrement;
        m->coreMem[ptr].a=m->coreMem[ptr].b=distance;
        m->coreMem[writer]=(insn_t){(src+size-writer)%size,
            ((direct ? victim : ptr)+size-writer)%size, OP(EX_MOV,EX_mI,am,bm)};
        if (stp) m->coreMem[20].in=OP(EX_STP,EX_mAB,0,0);
        m->positions[second]=writer;
        m->positions[!second]=victim;
        for (m->cycles=1; m->cycles<=3; ++m->cycles) {
            int alive=sim_mw(m,m->positions,m->deaths);
            if (alive<0) exit(3);
            mix(alive);
            if (alive==1) mix(m->deaths[0]);
            /* The writer moves first here, so only the replacement can run.
               Immediate A copies the writer and immediate B hits itself. */
            if (!second && m->cycles==1 && am!=EX_IMMEDIATE && bm!=EX_IMMEDIATE &&
                alive != (lethal ? 1 : 2)) exit(7);
            for (unsigned j=0;j<size;++j) {
                mix(m->coreMem[j].in);
                mix(m->coreMem[j].a);
                mix(m->coreMem[j].b);
            }
        }
        printf("overwrite %u %u case %u %016llx\n",size,limit,k,(unsigned long long)hash);
    }
    sim_free_bufs(m);
}

/* Long duels with small process limits, so that every queue wraps often.
   Lowering the limit after the allocation must not outgrow the buffer. */
static void queues(unsigned size, unsigned allocated, unsigned count) {
    mars_t *m = calloc(1,sizeof *m);
    m->nWarriors=2;
    m->coresize=size;
    m->processes=allocated;
    m->maxWarriorLength=1;
    if (!sim_alloc_bufs(m)) exit(2);
    for (unsigned r=0; r<count; ++r) {
        m->processes = r&1 ? 1+rnd(allocated) : allocated;
        m->cycles=1+rnd(20000);
        m->earlyExit=r>>1&1;
        for (unsigned j=0; j<size; ++j) {
            static const unsigned char ops[]={EX_SPL,EX_JMP,EX_ADD,EX_DJN,EX_SEQ,EX_SLT};
            /* A few DATs end some of the rounds. */
            unsigned op = rnd(size) < r%4 ? EX_DAT : ops[rnd(sizeof ops)];
            m->coreMem[j]=(insn_t){rnd(size),rnd(size),OP(op,rnd(7),rnd(8),rnd(8))};
        }
        m->positions[0]=rnd(size);
        m->positions[1]=rnd(size);
        int alive=sim_mw(m,m->positions,m->deaths);
        if (alive<0) exit(3);
        mix(alive);
        if (alive==1) mix(m->deaths[0]);
        /* An early tie may stop at a different turn than the C reference. */
        if (!m->earlyExit) state(m);
        printf("queues %u %u round %u %016llx\n",size,m->processes,r,(unsigned long long)hash);
    }
    sim_free_bufs(m);
}

int main(void) {
    overwrite(97,7);
    overwrite(8000,8);
    overwrite(DUEL_CORE,DUEL_PROCS);
    queues(97,8,200);
    queues(8000,1,20);
    queues(8000,8,200);
    queues(8000,64,100);
    queues(8000,1023,40);
    queues(8000,1024,20);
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
