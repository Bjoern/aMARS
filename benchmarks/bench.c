#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "exhaust.h"
#include "sim.h"
#include "insn.h"

extern mars_t *init(int,char **);
extern int assemble_warrior(mars_t*,char*,warrior_struct*);
extern void pmars2exhaust(mars_t*,warrior_struct**,int);
extern s32_t compute_positions(s32_t,mars_t*);
extern int asm_sim_mw(mars_t*,const field_t*,u32_t*);
/* Also stores the handler numbers, which the C engine ignores. */
extern int asm_sim_load_warrior(mars_t*,u32_t,const insn_t*,u32_t);
extern int asm_sim_alloc_bufs(mars_t*);
#define REQUIRE(x) do { if (!(x)) {fprintf(stderr,"failed at line %d: %s\n",__LINE__,#x); exit(2);} } while(0)
enum { N=59, R=100, BLOCK=10 };
static warrior_t pool[N];
static field_t pos[R];
static int (*const engines[])(mars_t*,const field_t*,u32_t*)={sim_mw,asm_sim_mw};

static void match(mars_t *m,int a,int b,int first,int blocks,FILE *out,int pass) {
    warrior_t *w[]={pool+a,pool+b};
    unsigned limit=sim_opcode_limit(1,w[0]->code,w[0]->len, m->coresize);
    limit=sim_opcode_limit(limit,w[1]->code,w[1]->len, m->coresize);
    char results[R+1]={0};
    for(int k=0;k<blocks;k++){
        long long ticks[2]={0};
        for(int side=0;side<2;side++){
            int engine=side^first^(k&1);
            for(int r=k*BLOCK;r<(k+1)*BLOCK;r++){
                sim_clear_core(m);
                field_t start[2];
                for(int i=0;i<2;i++){
                    int p=i?pos[r]:0;
                    REQUIRE(asm_sim_load_warrior(m,p,w[i]->code,w[i]->len)==0);
                    start[i^(r&1)]=(p+w[i]->start)%8000;
                }
                LARGE_INTEGER t0,t1;
                /* Both engines see the same fresh image. Only the assembly
                   bridge uses the bound. The C reference ignores it. */
                m->loadedOpcodeLimit=limit;
                QueryPerformanceCounter(&t0);
                int alive=engines[engine](m,start,m->deaths);
                QueryPerformanceCounter(&t1);
                m->loadedOpcodeLimit=0;
                ticks[engine]+=t1.QuadPart-t0.QuadPart;
                REQUIRE(alive==2 || (alive==1 && m->deaths[0]<2));
                char winner=alive==2?'T':'A'+(1^m->deaths[0]^(r&1));
                if(!side) results[r]=winner;
                else if(results[r]!=winner){
                    fprintf(stderr,"Mismatch %d %d round %d\n",a,b,r);
                    exit(3);
                }
            }
        }
        if(out) fprintf(out,"%d,%d,%d,%d,%d,%lld,%lld,%.10s\n",pass,a,b,k,first^(k&1),ticks[0],ticks[1],results+k*BLOCK);
    }
}
int main(int argc,char **argv){
    REQUIRE(argc==N+1);
    DWORD_PTR mask,system;
    REQUIRE(GetProcessAffinityMask(GetCurrentProcess(),&mask,&system));
    DWORD_PTR chosen=(mask & (1ULL<<6))?(1ULL<<6):(mask & -mask);
    REQUIRE(SetThreadAffinityMask(GetCurrentThread(),chosen));
    LARGE_INTEGER freq;
    REQUIRE(QueryPerformanceFrequency(&freq));
    char *args[]={"bench","-r","100","-F","4000",argv[1],argv[2],NULL};
    mars_t *m=init(7,args);
    REQUIRE(m && m->nWarriors==2 && m->cycles==80000 && m->earlyExit &&
        m->processes==8000 && m->coresize==8000 && m->minsep==100 && m->fixedPosition==4000);
    /* The assembly needs its sentinel cells after core. The C engine
       allocates none, so let the assembly's own allocator supply the core. */
    mars_t own=*m;
    REQUIRE(asm_sim_alloc_bufs(&own));
    free(m->coreMem);
    m->coreMem=own.coreMem;
    for(int i=0;i<N;i++){
        warrior_struct *w=calloc(1,sizeof *w);
        REQUIRE(w && !assemble_warrior(m,argv[i+1],w));
        REQUIRE(w->instLen>0 && w->instLen<=100);
        pmars2exhaust(m,&w,1);
        pool[i]=m->warriors[0];
        pool[i].code=malloc(pool[i].len*sizeof(insn_t));
        REQUIRE(pool[i].code);
        memcpy(pool[i].code,m->warriors[0].code,pool[i].len*sizeof(insn_t));
        for(unsigned j=0;j<pool[i].len;j++)
            REQUIRE(((pool[i].code[j].in & iMASK)>>opPOS)<EX_LDP);
    }
    s32_t seed=3900;
    for(int r=0;r<R;r++){
        seed=compute_positions(seed,m);
        pos[r]=m->positions[1];
    }
    FILE *meta=fopen("run.txt","w");
    REQUIRE(meta);
    fprintf(meta,"%lld %lu\n",freq.QuadPart,GetCurrentProcessorNumber());
    for(int r=0;r<R;r++) fprintf(meta,"%u ",pos[r]);
    fclose(meta);
    printf("CPU %lu, QPC %lld Hz, all 59 warriors verified no P-space\n",GetCurrentProcessorNumber(),freq.QuadPart);
    fflush(stdout);
    for(int i=0;i<N;i++) match(m,i,(i+7)%N,i&1,2,NULL,0);
    FILE *out=fopen("blocks.csv","w");
    REQUIRE(out);
    fprintf(out,"pass,a,b,block,asm_first,ex_ticks,asm_ticks,outcomes\n");
    int pass,a,b,first,count=0;
    while(scanf("%d%d%d%d",&pass,&a,&b,&first)==4){
        REQUIRE(a>=0 && a<b && b<N && (first==0 || first==1));
        match(m,a,b,first,R/BLOCK,out,pass);
        if(++count%250==0 || count%1711==0){
            printf("Completed %d pair passes\n",count);
            fflush(stdout); fflush(out);
        }
    }
    REQUIRE(!fclose(out));
    return 0;
}
