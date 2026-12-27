/* Windows native API. The adapters share private type definitions within
   this translation unit. Only the ex_* wrappers use the default instance. */
#define AMARS_BUILD
#include "amars.h"
#include "vendor/exmars/assembler.c"
#include "vendor/exmars/fighter.c"

static void release(amars_context *ctx)
{
    free_slots(ctx);
    free_mars(ctx);
    clear_assembly(&ctx->parser);
}

amars_context *amars_create(int core, int cycles, int processes, int length, int distance)
{
    amars_context *ctx = calloc(1, sizeof *ctx);
    if (!ctx) return NULL;
    ctx->early_exit = 1;
    if (configure(ctx, core, cycles, processes, length, distance) != EX_OK) {
        amars_destroy(ctx);
        return NULL;
    }
    return ctx;
}

void amars_destroy(amars_context *ctx)
{
    if (!ctx) return;
    release(ctx);
    free(ctx);
}

const char *amars_error(const amars_context *ctx)
{
    return ctx ? ctx->err : "missing context";
}

int amars_set_icws88(amars_context *ctx, int on)
{
    if (!ctx) return EX_E_STATE;
    ctx->parser.icws88 = !!on;
    ctx->err[0] = 0;
    return EX_OK;
}

const int32_t *amars_result(const amars_context *ctx)
{
    return ctx ? ctx->parser.result : NULL;
}

const char *amars_name(const amars_context *ctx)
{
    return ctx && ctx->parser.name ? ctx->parser.name : "";
}

const char *amars_author(const amars_context *ctx)
{
    return ctx && ctx->parser.author ? ctx->parser.author : "";
}

int amars_assemble(amars_context *ctx, const char *source, int rounds)
{
    if (!ctx) return EX_E_STATE;
    const hill_t *h = &ctx->hill;
    int status = assemble(&ctx->parser, source, h->coreSize, h->cycles,
                          h->processes, h->maxLength, h->minDistance, rounds);
    if (status)
        return fail(ctx, status == -2 ? EX_E_MEMORY : EX_E_ARG, ctx->parser.message);
    ctx->err[0] = 0;
    return EX_OK;
}

int amars_load_source(amars_context *ctx, const char *source, int rounds)
{
    int status = amars_assemble(ctx, source, rounds);
    if (status) return status;
    const int32_t *r = amars_result(ctx);
    return amars_load(ctx, r+6, r[0], r[1], r[2], r[3]);
}

int amars_solo_trace(amars_context *ctx, int handle, uint32_t cycles, amars_trace *out)
{
    if (!ctx) return EX_E_STATE;
    if (!out) return fail(ctx, EX_E_ARG, "missing trace buffer");
    if (!check_handle(ctx, handle)) return fail(ctx, EX_E_HANDLE, "unknown handle");
    mars_t *m = ctx->mars_n[2];
    copy_in(m, 0, &ctx->slots[handle]);
    sim_trace_t trace;
    int status = sim_solo_trace(m, m->warriors, cycles, &trace);
    if (status == -2) return fail(ctx, EX_E_MEMORY, "trace allocation failed");
    if (status) return fail(ctx, EX_E_SIM, m->errmsg);
    _Static_assert(sizeof trace == sizeof *out, "trace layout mismatch");
    memcpy(out, &trace, sizeof trace);
    ctx->err[0] = 0;
    return EX_OK;
}

/* Legacy assembler settings are independent of ex_configure. Its positive
   parser error code and separate diagnostic buffer are part of the ABI. */
static amars_context legacy = { .early_exit = 1 };

int ex_assemble(const char *source, int core, int cycles, int processes,
                int length, int distance, int rounds)
{
    return assemble(&legacy.parser, source, core, cycles, processes, length, distance, rounds);
}

int32_t *ex_result(void) { return legacy.parser.result; }
const char *ex_name(void) { return amars_name(&legacy); }
const char *ex_author(void) { return amars_author(&legacy); }
const char *ex_message(void) { return legacy.parser.message; }
const char *ex_error(void) { return legacy.err; }
int ex_set_icws88(int on) { legacy.parser.icws88 = !!on; return EX_OK; }
int ex_set_early_exit(int on) { return amars_set_early_exit(&legacy, on); }
int ex_unload(int handle) { return amars_unload(&legacy, handle); }

int ex_configure(int core, int cycles, int processes, int length, int distance)
{
    return configure(&legacy, core, cycles, processes, length, distance);
}

int ex_load(const int32_t *code, int count, int start, int hasPin, int pin)
{
    return amars_load(&legacy, code, count, start, hasPin, pin);
}

int ex_fight(int a, int b, int rounds, int position, int32_t *out)
{
    return amars_fight(&legacy, a, b, rounds, position, out);
}

int ex_fight_exact(int a, int b, int position, int32_t *out)
{
    return amars_fight_exact(&legacy, a, b, position, out);
}

int ex_fight_many(const int *ids, int n, int rounds, int position, int32_t *out)
{
    return amars_fight_many(&legacy, ids, n, rounds, position, out);
}

void ex_shutdown(void)
{
    release(&legacy);
    legacy = (amars_context){ .early_exit = 1 };
}
