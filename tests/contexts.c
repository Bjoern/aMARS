/* Exercise the public library, including simultaneous parsing on different hills. */
#ifdef _WIN32
#include <windows.h>
#include <process.h>
#else
#include <pthread.h>
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../amars.h"

#define CHECK(x) do { if (!(x)) { fprintf(stderr,"line %d: %s\n",__LINE__,#x); exit(1); } } while (0)
static const char jump[] = ";redcode-94\n;name Loop\n;author Test\n;assert 1\njmp 0\nend\n";
static const char dead[] = ";redcode-94\n;assert 1\ndat 0,0\nend\n";
enum { N=8 };
#ifdef _WIN32
static HANDLE go;
#define THREAD_RESULT unsigned __stdcall
#define WAIT_FOR_GO() CHECK(WaitForSingleObject(go,10000)==WAIT_OBJECT_0)
#else
#define THREAD_RESULT void *
/* One-shot barrier, including platforms without pthread_barrier_t. */
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t go = PTHREAD_COND_INITIALIZER;
static int ready;
static void wait_for_go(void) {
    CHECK(!pthread_mutex_lock(&lock));
    if (++ready == N+1) CHECK(!pthread_cond_broadcast(&go));
    while (ready < N+1) CHECK(!pthread_cond_wait(&go, &lock));
    CHECK(!pthread_mutex_unlock(&lock));
}
#define WAIT_FOR_GO() wait_for_go()
#endif
typedef struct { int size, id; } job;

static THREAD_RESULT worker(void *arg)
{
    job j = *(job *)arg;
    int32_t scores[12];
    char source[256];
    snprintf(source,sizeof source,
             ";redcode-94\n;name Worker%d\n;assert CORESIZE==%d\nmov.i 0,1\nend\n",j.id,j.size);
    WAIT_FOR_GO();
    for (int k=0;k<32;k++) {
        amars_context *ctx=amars_create(j.size,800,j.size,5,5);
        CHECK(ctx);
        CHECK(!amars_set_early_exit(ctx,k%2));
        int a=amars_load_source(ctx,j.id%2 ? dead : jump,5);
        int b=amars_load_source(ctx,j.id%2 ? jump : dead,5);
        CHECK(a==0 && b==1);
        int imp=amars_load_source(ctx,source,5);
        CHECK(imp==2);
        char expected[32];
        snprintf(expected,sizeof expected,"Worker%d",j.id);
        CHECK(!strcmp(amars_name(ctx),expected));
        CHECK(!amars_fight(ctx,a,b,5,20,scores));
        CHECK(scores[0]==(j.id%2 ? 0 : 5) && scores[1]==0 && scores[2]==5-scores[0]);
        amars_trace t;
        CHECK(!amars_solo_trace(ctx,imp,j.size+10,&t));
        CHECK(t.cycles_run==j.size+10 && t.unique_exec==j.size && t.unique_writes==j.size);
        CHECK(t.write_span==64 && t.external_writes==j.size-1);
        int handles[]={a,b,j.id%2 ? b : a};
        CHECK(!amars_fight_many(ctx,handles,3,5,20,scores));
        CHECK(scores[10]==5 && scores[j.id%2 ? 0 : 4]==5);
        CHECK(!amars_unload(ctx,a));
        CHECK(amars_fight(ctx,a,b,5,20,scores)<0 && strlen(amars_error(ctx)));
        amars_destroy(ctx);
    }
    return 0;
}

int main(void)
{
    CHECK(!amars_create(0,800,80,5,5));
    amars_destroy(NULL);
    amars_context *x=amars_create(80,800,80,5,5);
    amars_context *y=amars_create(97,1000,7,10,10);
    CHECK(x && y);
    CHECK(!amars_assemble(x,jump,3));
    const int32_t *r=amars_result(x);
    CHECK(r && r[0]==1);
    CHECK(amars_load_source(y,NULL,3)<0 && strlen(amars_error(y)));
    CHECK(!strlen(amars_error(x)) && !strcmp(amars_author(x),"Test"));
    CHECK(!amars_set_icws88(y,1));
    CHECK(amars_load_source(x,";redcode-94\n;assert 1\nmov.i 0,1\nend\n",1)==0);
    CHECK(!amars_set_icws88(y,0));
    CHECK(!amars_assemble(y,jump,1));
    r=amars_result(y);
    CHECK(!ex_configure(80,800,80,5,5));
    CHECK(!ex_assemble(dead,80,800,80,5,5,1));
    ex_shutdown();
    CHECK(r==amars_result(y) && !strcmp(amars_name(y),"Loop"));
    CHECK(amars_load(y,r+6,r[0],r[1],r[2],r[3])==0);
    CHECK(amars_load_source(y,dead,1)==1);
    int32_t scores[3];
    CHECK(!amars_fight_exact(y,0,1,40,scores) && scores[0]==156);
    amars_destroy(x);
    CHECK(!amars_fight(y,0,1,3,40,scores) && scores[0]==3);
    amars_destroy(y);

#ifdef _WIN32
    HANDLE threads[N];
#else
    pthread_t threads[N];
#endif
    job jobs[N];
#ifdef _WIN32
    go=CreateEvent(NULL,TRUE,FALSE,NULL);
    CHECK(go);
#endif
    for(int i=0;i<N;i++) {
        jobs[i]=(job){ i==0 ? 8000 : 80+i, i };
#ifdef _WIN32
        threads[i]=(HANDLE)_beginthreadex(NULL,0,worker,&jobs[i],0,NULL);
        CHECK(threads[i]);
#else
        CHECK(!pthread_create(&threads[i],NULL,worker,&jobs[i]));
#endif
    }
#ifdef _WIN32
    CHECK(SetEvent(go));
#else
    WAIT_FOR_GO();
#endif
    for(int i=0;i<32;i++) {
        CHECK(!ex_configure(80,800,80,5,5));
        CHECK(!ex_assemble(jump,80,800,80,5,5,1));
        CHECK(!strcmp(ex_name(),"Loop"));
        ex_shutdown();
    }
#ifdef _WIN32
    CHECK(WaitForMultipleObjects(N,threads,TRUE,60000)==WAIT_OBJECT_0);
    for(int i=0;i<N;i++) CloseHandle(threads[i]);
    CloseHandle(go);
#else
    for(int i=0;i<N;i++) CHECK(!pthread_join(threads[i],NULL));
    CHECK(!pthread_cond_destroy(&go));
    CHECK(!pthread_mutex_destroy(&lock));
#endif
    puts("Context isolation passed (8 threads, 256 contexts plus legacy calls)");
}
