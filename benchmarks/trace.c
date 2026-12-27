/* Time complete sim_solo_trace calls, including setup and spatial metrics.
   Each input is parsed once. Check every field before timing. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sim.h"
extern mars_t *init(int,char **);
extern int assemble_warrior(mars_t*,char*,warrior_struct*);
extern void pmars2exhaust(mars_t*,warrior_struct**,int);
#define REQUIRE(x) do { if (!(x)) {fprintf(stderr,"failed at line %d: %s\n",__LINE__,#x); exit(2);} } while(0)
enum { N=59, PASSES=6 };
static warrior_t pool[N];
typedef int (*engine)(mars_t*,const warrior_t*,u32_t,sim_trace_t*);
static engine engines[2];
int main(int argc,char **argv) {
    REQUIRE(argc==N+2);
    HMODULE dll=LoadLibraryA("./amars.dll");
    REQUIRE(dll);
    engines[0]=sim_solo_trace;
    engines[1]=(engine)GetProcAddress(dll,"sim_solo_trace");
    REQUIRE(engines[1]);
    unsigned budget=atoi(argv[N+1]);
    REQUIRE(budget>0);
    int reps=budget<8000 ? 192 : 24;
    DWORD_PTR mask,system;
    REQUIRE(GetProcessAffinityMask(GetCurrentProcess(),&mask,&system));
    REQUIRE(SetThreadAffinityMask(GetCurrentThread(), (mask&64)?64:(mask&-mask)));
    LARGE_INTEGER freq;
    REQUIRE(QueryPerformanceFrequency(&freq));
    char *args[]={"bench","-r","100","-F","4000",argv[1],argv[2],NULL};
    mars_t *m=init(7,args);
    REQUIRE(m && m->cycles==80000 && m->coresize==8000 && m->processes==8000);
    sim_trace_t ref[N],t;
    unsigned long long cycles=0;
    for(int i=0;i<N;i++){
        warrior_struct *w=calloc(1,sizeof *w);
        REQUIRE(w && !assemble_warrior(m,argv[i+1],w));
        pmars2exhaust(m,&w,1);
        pool[i]=m->warriors[0];
        size_t bytes=pool[i].len*sizeof(insn_t);
        pool[i].code=malloc(bytes);
        REQUIRE(pool[i].code);
        memcpy(pool[i].code,m->warriors[0].code,bytes);
        REQUIRE(!engines[0](m,pool+i,budget,ref+i));
        REQUIRE(!engines[1](m,pool+i,budget,&t));
        if(memcmp(&t,ref+i,sizeof t)) fprintf(stderr,"mismatch %s\n",argv[i+1]);
        REQUIRE(!memcmp(&t,ref+i,sizeof t));
        cycles+=t.cycles_run;
    }
    printf("CPU %lu, %llu executed cycles per sweep, %d traces per engine\n",
           GetCurrentProcessorNumber(),cycles,N*PASSES*reps);
    char filename[64];
    snprintf(filename,sizeof filename,"traces-%u.csv",budget);
    FILE *f=fopen(filename,"w");
    REQUIRE(f);
    fprintf(f,"pass,warrior,cycles,asm_first,c_s,asm_s\n");
    double total[2]={0};
    for(int p=0;p<PASSES;p++) {
        double seconds[2]={0};
        for(int j=0;j<N;j++) {
            int i=(j*17+13*p)%N;
            double elapsed[2];
            for(int order=0;order<2;order++) {
                int side=order^((i+p)&1);
                LARGE_INTEGER start,end;
                QueryPerformanceCounter(&start);
                int status=0;
                for(int r=0;r<reps;r++)
                    status|=engines[side](m,pool+i,budget,&t);
                QueryPerformanceCounter(&end);
                REQUIRE(!status && !memcmp(&t,ref+i,sizeof t));
                elapsed[side]=(end.QuadPart-start.QuadPart)/(double)freq.QuadPart;
                seconds[side]+=elapsed[side];
            }
            fprintf(f,"%d,%d,%lu,%d,%.9f,%.9f\n",p,i,t.cycles_run,(i+p)&1,elapsed[0],elapsed[1]);
        }
        printf("Pass %d C %.6f assembly %.6f ratio %.4f\n",p+1,seconds[0],seconds[1],seconds[0]/seconds[1]);
        for(int k=0;k<2;k++) total[k]+=seconds[k];
    }
    fclose(f);
    printf("Pooled C %.6f assembly %.6f ratio %.4f\n",total[0],total[1],total[0]/total[1]);
}
