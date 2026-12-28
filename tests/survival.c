/* Specific to the assembly bridge. Verify both queue wrap sites, including
   pending DAT, DIV and MOD in the final cell. */
#include <stdio.h>
#include <stdlib.h>
#include "exhaust.h"
#include "sim.h"
#include "match.h"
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
/* A later match may replace the code, or a low-level client may edit
   core directly. Neither may inherit a prior proof that STP was absent. */
static void check_prepared(void) {
    mars_t *m=calloc(1,sizeof *m);
    REQUIRE(m);
    m->nWarriors=2;
    m->coresize=80;
    m->processes=80;
    m->cycles=4;
    m->earlyExit=1;
    m->maxWarriorLength=4;
    REQUIRE(sim_alloc_bufs(m));
    m->rounds=2;
    m->fixedPosition=40;
    for (unsigned i=0;i<2;++i) {
        warrior_t *w=&m->warriors[i];
        w->len=3;
        w->have_pin=1;
        w->pin=42;
        for (unsigned j=0;j<w->len;++j)
            w->code[j]=(insn_t){0,0,OP(EX_SPL,EX_mB,0,0)};
    }
    REQUIRE(mars_match(m)==MATCH_OK);
    REQUIRE(!m->loadedOpcodeLimit);
    REQUIRE(pspace_get(m->pspaces[0],1)==0);

    /* Direct caller modifies a wrapped instruction after loading. */
    field_t starts[]={79,39};
    sim_clear_core(m);
    sim_reset_pspaces(m);
    for (unsigned i=0;i<2;++i)
        REQUIRE(!sim_load_warrior(m,starts[i],m->warriors[i].code,3));
    const insn_t store={7,1,OP(EX_STP,EX_mAB,1,1)};
    m->coreMem[1]=store;
    REQUIRE(sim_mw(m,starts,m->deaths)==2);
    REQUIRE(pspace_get(m->pspacesOrigin[0],1)==7);

    /* The only STP is in the second warrior and runs on its last turn.
       Both warriors must see the write despite the early SPL tie. */
    m->warriors[1].code[2]=store;
    REQUIRE(mars_match(m)==MATCH_OK);
    REQUIRE(!m->loadedOpcodeLimit);
    for (unsigned i=0;i<2;++i)
        REQUIRE(pspace_get(m->pspaces[i],1)==7);
    sim_free_bufs(m);
}

static void check_boundaries(void) {
    mars_t *m=calloc(1,sizeof *m);
    REQUIRE(m);
    m->nWarriors=m->coresize=m->processes=m->maxWarriorLength=1;
    m->cycles=4;
    REQUIRE(sim_alloc_bufs(m));
    field_t start=0;
    insn_t *cell=m->coreMem;
    *cell=(insn_t){0,0,OP(EX_LDP,EX_mAB,1,0) | (1u<<flPOS)};
    for (int i=0;i<2;++i) {
        REQUIRE(sim_mw(m,&start,m->deaths)==1);
        REQUIRE(!cell->b && cell->in==OP(EX_LDP,EX_mAB,1,0));
        REQUIRE(pspace_get(m->pspacesOrigin[0],0)==1);
    }
    start=1;
    REQUIRE(sim_mw(m,&start,m->deaths)==-1);
    start=0;
    m->cycles=0;
    REQUIRE(sim_mw(m,&start,m->deaths)==-1);
    m->cycles=1;
    const insn_t bad[]={{0,0,18u<<opPOS},{0,0,7u<<moPOS},{1,0,0},{0,1,0}};
    for (unsigned i=0; i<sizeof bad/sizeof *bad; ++i) {
        *cell=bad[i];
        REQUIRE(sim_mw(m,&start,m->deaths)==-1);
        unsigned bound=sim_opcode_limit(1,cell,1,1);
        REQUIRE(sim_loaded_round(m,&start,m->deaths,bound)==-1);
        REQUIRE(!m->loadedOpcodeLimit && m->errmsg[0]);
        warrior_t *w=m->warriors;
        w->len=1;
        w->code[0]=bad[i];
        sim_trace_t trace;
        REQUIRE(sim_solo_trace(m,w,1,&trace)==-1);
    }
    sim_free_bufs(m);
}

#ifdef AMARS_ARM64
/* A cell stores one handler offset for both players. */
static void check_handlers(void) {
    const s32_t *a=arm_dispatch(0), *b=arm_dispatch(1);
    REQUIRE(a!=b && a[0]==0);
    for (unsigned i=0;i<=SIM_ENCODINGS;++i)
        REQUIRE(a[i]==b[i] && a[i]>=0 && a[i]%4==0 && a[i]/4<=0xffff);
    REQUIRE(a[SIM_ENCODINGS]);
}
#endif

int main(void) {
#ifdef AMARS_ARM64
    check_handlers();
#endif
    check_boundaries();
    check_prepared();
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
