/* Uses only exMARS calls, so the same client can test both engines. */
#include "../amars.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static int load(const char *text) {
    assert(!ex_assemble(text,97,1000,7,10,10,5));
    const int32_t *r=ex_result();
    assert(r && r[0]>0 && !r[4]);
    int id=ex_load(r+6,r[0],r[1],r[2],r[3]);
    assert(id>=0);
    return id;
}
static void check_expression_width(void) {
    const char *valid = ";redcode-94\n;assert 1\ndat 2147483647, -2147483648\nend\n";
    assert(!ex_assemble(valid, 8000, 1000, 8, 10, 10, 1));
    const int32_t *r = ex_result();
    assert(r && r[9] == 3647 && r[11] == 4352);
    const char *invalid[] = {"2147483648", "-2147483649", "2147483647+1",
                             "-2147483648-1", "65536*65536", "(-2147483648)/(-1)"};
    for (unsigned i=0; i<sizeof invalid/sizeof *invalid; ++i) {
        char source[128];
        snprintf(source,sizeof source,";redcode-94\n;assert 1\nmov.i 0, %s\nend\n",invalid[i]);
        assert(ex_assemble(source,8000,1000,8,10,10,1)>0);
    }
}

int main(void) {
    check_expression_width();
    int32_t result[12]={0};
    assert(ex_configure(0,0,0,0,0)<0 && strlen(ex_error()));
    assert(ex_configure(65536,1000,7,10,10)<0);
    assert(!ex_configure(97,1000,7,10,10));
    assert(!ex_set_icws88(0));
    int a=load(";redcode-94\n;name Immortal\n;author Test\n;assert 1\njmp 0\nend\n");
    assert(!strcmp(ex_name(),"Immortal") && !strcmp(ex_author(),"Test"));
    int b=load(";redcode-94\n;assert 1\ndat 0,0\nend\n");
    assert(!ex_fight(a,b,5,40,result));
    assert(result[0]==5 && !result[1] && !result[2]);
    assert(!ex_set_early_exit(0));
    assert(!ex_fight_exact(a,b,40,result) && result[0]==156);
    int h[]={a,b,a};
    assert(!ex_fight(a,b,5,1073741824,result) && result[0]==5);
    assert(!ex_fight_exact(a,b,1073741824,result) && result[0]==156);
    assert(!ex_fight_many(h,3,5,1073741824,result) && result[4]==5);
    assert(ex_fight(a,b,5,1073741825,result)<0 && strstr(ex_error(),"1073741824"));
    assert(ex_fight_exact(a,b,1073741825,result)<0);
    assert(ex_fight_many(h,3,5,1073741825,result)<0);
    assert(!ex_fight_many(h,3,5,40,result));
    assert(result[2]==5 && result[4]==5 && result[10]==5);
    assert(!ex_unload(a) && ex_fight(a,b,5,40,result)<0);
    assert(!ex_configure(80,800,80,5,5));
    assert(ex_unload(b)<0);
    assert(ex_assemble(NULL,80,800,80,5,5,1)<0 && strlen(ex_message()));
    puts("Native exMARS API checks passed");
}
