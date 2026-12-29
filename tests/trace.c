/* Compare all trace metrics, final core, P-space and the live queue with
   the C trace. test.py compares one cumulative digest per case. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "sim.h"
#include "insn.h"

static uint32_t seed=874356;
static uint32_t rnd(unsigned n) {
    seed ^= seed<<13;
    seed ^= seed>>17;
    seed ^= seed<<5;
    return seed%n;
}

static uint64_t hash=14695981039346656037ULL;
#ifdef WASM_CHECK
static uint64_t *results;
#endif
static void digest(unsigned x) { hash=(hash^x)*1099511628211ULL; }

static void check(unsigned size,unsigned procs,unsigned count) {
    mars_t *m=calloc(1,sizeof *m);
    m->nWarriors=2;
    m->coresize=size;
    m->cycles=80000;
    m->processes=procs;
    m->maxWarriorLength=size;
    if (!sim_alloc_bufs(m)) exit(2);
    warrior_t *w=m->warriors;
    for (unsigned k=0;k<count;k++) {
        w->len=size==1 || k%3==0 ? size : size/2;
        w->start=w->len-1;
        for (unsigned i=0;i<w->len;i++) {
            insn_t *p=w->code+i;
            unsigned op=rnd(18), mod=rnd(7), a=rnd(8), b=rnd(8);
            p->in=OP(op,mod,a,b);
            p->a=rnd(size);
            p->b=rnd(size);
        }
        unsigned cycles=1+rnd(130);
        if(k<4) {
            /* Full-core sweeps, queue saturation and the zero-cycle API. */
            cycles=k==0 ? 0 : 2*size+131;
            w->len=size;
            for(unsigned i=0;i<size;i++)
                w->code[i]=(insn_t){0,1%size,k==1?OP(EX_SPL,EX_mB,0,0):
                    k==2?OP(EX_MOV,EX_mI,0,0):OP(EX_NOP,EX_mF,4,7)};
        } else {
            unsigned n=(k-4)%8064;
            insn_t *p=w->code+w->start;
            p->in=OP(n/448,n/64%7,n%8,n/8%8);
            if(k<8068) p->a=p->b=0;
            else if(k<16132) { p->a=size-1; p->b=1; }
        }
        sim_trace_t t;
        if(sim_solo_trace(m,w,cycles,&t)) exit(3);
        const unsigned char *bytes=(const unsigned char*)&t;
        for(unsigned j=0;j<sizeof t;j++) digest(bytes[j]);
        if(cycles) {
            for(unsigned i=0;i<size;i++){
                digest(m->coreMem[i].in);
                digest(m->coreMem[i].a);
                digest(m->coreMem[i].b);
            }
            w_t *one=m->warTab;
            digest(one->nprocs);
            digest(one->head-m->queueMem);
            digest(one->tail-m->queueMem);
            insn_t **q=one->head;
            for(unsigned j=0;j<one->nprocs;j++) {
                digest(*q-m->coreMem);
                if(++q==m->queueMem+procs+1) q=m->queueMem;
            }
            if(q!=one->tail) exit(4);
            for(unsigned i=0;i<m->pspaceSize;i++) digest(pspace_get(m->pspacesOrigin[0],i));
        }
#ifdef WASM_CHECK
        *results++ = hash;
#else
        printf("%u %u %u %016llx\n",size,procs,k,(unsigned long long)hash);
#endif
    }
    sim_free_bufs(m);
}

#ifdef WASM_CHECK
const uint64_t *trace_check(void) {
    static uint64_t output[8068+100+4+3*8064+3*40];
    results = output;
#else
int main(void) {
#endif
    check(1,1,8068);
    check(13,1,100);
    check(97,7,4+3*8064);
    check(8000,8000,40);
    check(8193,8,40);
    check(65535,65535,40);
#ifdef WASM_CHECK
    return output;
#else
    puts("Solo trace checks passed");
#endif
}
