/* Specific to the assembly bridge. Verify both queue wrap sites, including
   pending DAT, DIV and MOD in the final cell. */
#include <stdio.h>
#include <stdlib.h>
#include "exhaust.h"
#include "sim.h"
#include "insn.h"

enum { C=DUEL_CORE, P=DUEL_PROCS, Q=2*P+1 };
#define REQUIRE(x) do { if (!(x)) {fprintf(stderr,"survival test line %d failed\n",__LINE__); exit(1);} } while(0)

static void check_queue(mars_t *m,int player,unsigned turns) {
    w_t *w = &m->warTab[1-player];
    unsigned h = ((player ? 0 : P)+turns)%Q;
    REQUIRE(w->nprocs==1);
    REQUIRE(w->head==m->queueMem+h && w->tail==m->queueMem+(h+1)%Q);
    REQUIRE(*w->head==m->coreMem+player);
}
int main(void) {
    mars_t *m=calloc(1,sizeof *m);
    REQUIRE(m);
    m->nWarriors=2;
    m->coresize=C;
    m->processes=P;
    m->maxWarriorLength=1;
    m->cycles=2*P+3;
    REQUIRE(sim_alloc_bufs(m));
    m->positions[0]=0;
    m->positions[1]=1;
    const int cases[]={EX_DAT,EX_MODM,EX_DIV,EX_NOP};
    for(int i=0;i<4;i++) for(int early=0;early<2;early++){
        for(unsigned j=0;j<C;j++)
            m->coreMem[j]=(insn_t){0,0,OP(EX_JMP,EX_mB,0,0)};
        m->coreMem[C-1].in=OP(cases[i],EX_mF,0,0);
        m->earlyExit=early;
        REQUIRE(sim_mw(m,m->positions,m->deaths)==2);
        unsigned turns=(early && cases[i]==EX_NOP && 2*P>=C) ? P : m->cycles;
        check_queue(m,0,turns);
        check_queue(m,1,turns);
    }
    if(C==8000 && P==8000) {
        /* Delay until after the first wrap. Move over the last DAT
           on turn 8002, then stop before player two's turn 16001. */
        for(int i=0;i<C;i++)m->coreMem[i]=(insn_t){0,0,OP(EX_NOP,0,0,0)};
        m->coreMem[0]=(insn_t){0,7999,OP(EX_DJN,EX_mB,0,1)};
        m->coreMem[3]=(insn_t){0,1,OP(EX_MOV,EX_mI,1,0)};
        m->coreMem[4]=(insn_t){0,0,0};
        m->coreMem[5]=(insn_t){0,0,OP(EX_JMP,EX_mB,0,0)};
        m->positions[1]=5;
        m->earlyExit=1;
        REQUIRE(sim_mw(m,m->positions,m->deaths)==2);
        REQUIRE(m->coreMem[4].in==OP(EX_MOV,EX_mI,1,0));
        REQUIRE(m->warTab[0].head==m->queueMem+2*P);
        REQUIRE(m->warTab[0].tail==m->queueMem);
        REQUIRE(m->warTab[1].head==m->queueMem+P);
        REQUIRE(m->warTab[1].tail==m->queueMem+P+1);
    }
    sim_free_bufs(m);
    puts("Queue-wrap survival checks passed");
}
