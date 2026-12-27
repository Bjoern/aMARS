/* gcc examples/contexts.c -L. -lamars -o contexts.exe */
#include <stdio.h>
#include "../amars.h"

static int run(amars_context *ctx, int position)
{
    int32_t scores[3];
    amars_trace trace;
    int a = amars_load_source(ctx, ";redcode-94\n;assert 1\njmp 0\nend\n", 10);
    if (a < 0) return 1;
    int b = amars_load_source(ctx, ";redcode-94\n;assert 1\ndat 0,0\nend\n", 10);
    if (b < 0 || amars_fight(ctx, a, b, 10, position, scores) ||
        amars_solo_trace(ctx, a, 500, &trace)) return 1;
    printf("%d wins, %d ties, %d losses. Solo executed %u distinct cells.\n",
           scores[0], scores[1], scores[2], trace.unique_exec);
    return 0;
}

int main(void)
{
    amars_context *standard = amars_create(8000, 80000, 8000, 100, 100);
    amars_context *nano = amars_create(80, 800, 80, 5, 5);
    int failed = 0;
    if (!standard || !nano) {
        fputs("Could not create simulators\n", stderr);
        failed = 1;
    } else if (run(standard, 4000)) {
        fprintf(stderr, "%s\n", amars_error(standard));
        failed = 1;
    } else if (run(nano, 40)) {
        fprintf(stderr, "%s\n", amars_error(nano));
        failed = 1;
    }
    amars_destroy(nano);
    amars_destroy(standard);
    return failed;
}
