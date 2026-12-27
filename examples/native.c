/* gcc examples/native.c -L. -lamars -o native.exe */
#include <stdio.h>
#include "../amars.h"

static int load(const char *text) {
    if (ex_assemble(text, 80, 800, 80, 5, 5, 10)) {
        fprintf(stderr,"%s\n",ex_message());
        return -1;
    }
    const int32_t *r=ex_result();
    return ex_load(r+6,r[0],r[1],r[2],r[3]);
}

int main(void) {
    int32_t scores[3];
    if (ex_configure(80,800,80,5,5)) return 1;
    int a=load(";redcode-94\n;assert 1\njmp 0\nend\n");
    int b=load(";redcode-94\n;assert 1\ndat 0,0\nend\n");
    if (a<0 || b<0 || ex_fight(a,b,10,40,scores)) {
        fprintf(stderr,"%s\n",ex_error());
        ex_shutdown();
        return 1;
    }
    printf("%d wins, %d ties, %d losses\n",scores[0],scores[1],scores[2]);
    ex_shutdown();
    return 0;
}
