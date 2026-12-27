/* Adapted from exMARS wasm/fighter.c. All match state is per context.
 * Native entry points and the legacy default instance live in amars.c. */
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "exhaust.h"
#include "sim.h"
#include "insn.h"
#include "insn_help.h"
#include "match.h"

/* Largest -F value pMARS accepts (MAXCORESIZE), as in python_mars.c. */
#define MAX_FIXED_POSITION ((INT_MAX >> 1) + 1)
/* Limits for 16-bit cells and the persistent handle table. */
#define MAX_CORESIZE 65535
#define MAX_HANDLES 1000000
/* pMARS's MAXWARRIOR in its default (non-DOS) builds. */
#define MAX_WARRIORS 36

enum {
    EX_OK = 0,
    EX_E_STATE = -1,     /* not configured */
    EX_E_ARG = -2,       /* invalid argument */
    EX_E_MEMORY = -3,    /* allocation failed */
    EX_E_HANDLE = -4,    /* unknown or unloaded handle */
    EX_E_SIM = -5        /* simulator returned an error */
};

typedef struct {
    int32_t *insns;      /* count * 6 ints, as loaded (values reduced mod coresize) */
    int count;
    int start;
    int have_pin;
    u32_t pin;
} slot_t;

typedef struct {
    int coreSize, cycles, processes, maxLength, minDistance;
} hill_t;

struct amars_context {
    assembler_t parser;
    /* Lazy simulator per warrior count. The two-player one always exists
       after configuration. Slots store normalized instruction tuples. */
    mars_t *mars_n[MAX_WARRIORS + 1];
    hill_t hill;
    int configured, early_exit;
    slot_t *slots;
    int slot_cap, free_hint;
    char err[MAXALLCHAR];
};

static int fail(amars_context *ctx, int code, const char *msg)
{
    snprintf(ctx->err, sizeof(ctx->err), "%s", msg);
    return code;
}

static void free_slots(amars_context *ctx)
{
    int i;
    for (i = 0; i < ctx->slot_cap; i++) free(ctx->slots[i].insns);
    free(ctx->slots);
    ctx->slots = NULL;
    ctx->slot_cap = 0;
    ctx->free_hint = 0;
}

static void free_mars(amars_context *ctx)
{
    int n;
    for (n = 0; n <= MAX_WARRIORS; n++) {
        if (ctx->mars_n[n]) sim_free_bufs(ctx->mars_n[n]);   /* also frees the mars_t */
        ctx->mars_n[n] = NULL;
    }
    ctx->configured = 0;
}

/* Allocates the simulator for n warriors, as Mars_init(n, ...). */
static mars_t *new_mars(amars_context *ctx, int n)
{
    const char *fixed_error;
    mars_t *m = (mars_t *)calloc(1, sizeof(mars_t));
    if (!m) { fail(ctx, EX_E_MEMORY, "failed to allocate mars_t"); return NULL; }
    m->earlyExit = ctx->early_exit;
    m->seed = rng((s32_t)((u32_t)time(0) * 0x1d872b41u));
    m->rounds = 1;
    m->cycles = ctx->hill.cycles;
    m->coresize = ctx->hill.coreSize;
    m->processes = ctx->hill.processes;
    m->maxWarriorLength = ctx->hill.maxLength;
    m->minsep = ctx->hill.minDistance;
    m->nWarriors = n;
    m->errorcode = SUCCESS;
    m->errorlevel = WARNING;
    fixed_error = sim_fixed_settings_error(m);
    if (fixed_error) {
        free(m);
        fail(ctx, EX_E_ARG, fixed_error);
        return NULL;
    }
    if (!sim_alloc_bufs(m)) {
        sim_free_bufs(m);
        fail(ctx, EX_E_MEMORY, "sim_alloc_bufs failed (settings too large?)");
        return NULL;
    }
    m->errmsg[0] = '\0';
    return m;
}

static mars_t *get_mars(amars_context *ctx, int n)
{
    if (!ctx->mars_n[n]) ctx->mars_n[n] = new_mars(ctx, n);
    return ctx->mars_n[n];
}

int amars_set_early_exit(amars_context *ctx, int on)
{
    if (!ctx) return EX_E_STATE;
    int n;
    ctx->early_exit = on ? 1 : 0;
    for (n = 0; n <= MAX_WARRIORS; n++)
        if (ctx->mars_n[n]) ctx->mars_n[n]->earlyExit = ctx->early_exit;
    ctx->err[0] = '\0';
    return EX_OK;
}

static int configure(amars_context *ctx, int coreSize, int cycles, int processes, int maxLength, int minDistance)
{
    free_mars(ctx);
    free_slots(ctx);
    ctx->err[0] = '\0';
    if (coreSize < 1 || coreSize > MAX_CORESIZE || cycles < 1 || processes < 1 ||
        maxLength < 1 || minDistance < 1 || maxLength > minDistance ||
        minDistance > coreSize / 2)
        return fail(ctx, EX_E_ARG, "invalid hill settings");
    /* The queue holds nWarriors * processes + 1 pointers. */
    if ((unsigned long)processes > (0x7fffffffUL / sizeof(insn_t *) - 1) / MAX_WARRIORS)
        return fail(ctx, EX_E_ARG, "too many processes");
    ctx->hill.coreSize = coreSize;
    ctx->hill.cycles = cycles;
    ctx->hill.processes = processes;
    ctx->hill.maxLength = maxLength;
    ctx->hill.minDistance = minDistance;
    if (!get_mars(ctx, 2)) return ctx->err[0] == '\0' ? fail(ctx, EX_E_MEMORY, "allocation failed") : EX_E_MEMORY;
    ctx->configured = 1;
    return EX_OK;
}

int amars_load(amars_context *ctx, const int32_t *insns, int count, int start, int hasPin, int pin)
{
    if (!ctx) return EX_E_STATE;
    int i, h;
    int32_t *copy;

    ctx->err[0] = '\0';
    if (!ctx->configured) return fail(ctx, EX_E_STATE, "not configured");
    if (!insns || count < 1 || count > ctx->hill.maxLength)
        return fail(ctx, EX_E_ARG, "instruction count must be 1..maxLength");
    if (start < 0 || start >= count)
        return fail(ctx, EX_E_ARG, "start must be 0..count-1");
    for (i = 0; i < count; i++) {
        const int32_t *t = insns + 6 * i;
        if (t[0] < EX_DAT || t[0] > EX_STP) return fail(ctx, EX_E_ARG, "opcode out of range");
        if (t[1] < EX_mF || t[1] > EX_mI) return fail(ctx, EX_E_ARG, "modifier out of range");
        if (t[2] < EX_DIRECT || t[2] > EX_APOSTINC || t[4] < EX_DIRECT || t[4] > EX_APOSTINC)
            return fail(ctx, EX_E_ARG, "addressing mode out of range");
    }

    for (h = ctx->free_hint; h < ctx->slot_cap && ctx->slots[h].insns; h++)
        ;
    if (h == ctx->slot_cap) {
        int cap = ctx->slot_cap ? ctx->slot_cap * 2 : 64;
        slot_t *grown;
        if (cap > MAX_HANDLES) cap = MAX_HANDLES;
        if (cap <= ctx->slot_cap) return fail(ctx, EX_E_MEMORY, "too many loaded warriors");
        grown = (slot_t *)realloc(ctx->slots, sizeof(slot_t) * cap);
        if (!grown) return fail(ctx, EX_E_MEMORY, "failed to grow the warrior table");
        memset(grown + ctx->slot_cap, 0, sizeof(slot_t) * (cap - ctx->slot_cap));
        ctx->slots = grown;
        ctx->slot_cap = cap;
    }
    copy = (int32_t *)malloc(sizeof(int32_t) * 6 * count);
    if (!copy) return fail(ctx, EX_E_MEMORY, "failed to allocate warrior");
    for (i = 0; i < count; i++) {
        const int32_t *t = insns + 6 * i;
        int32_t *c = copy + 6 * i;
        c[0] = t[0]; c[1] = t[1]; c[2] = t[2];
        c[3] = MODS(t[3], ctx->hill.coreSize);
        c[4] = t[4];
        c[5] = MODS(t[5], ctx->hill.coreSize);
    }
    ctx->slots[h].insns = copy;
    ctx->slots[h].count = count;
    ctx->slots[h].start = start;
    ctx->slots[h].have_pin = hasPin ? 1 : 0;
    ctx->slots[h].pin = (u32_t)pin;
    ctx->free_hint = h + 1;
    return h;
}

int amars_unload(amars_context *ctx, int handle)
{
    if (!ctx) return EX_E_STATE;
    ctx->err[0] = '\0';
    if (handle < 0 || handle >= ctx->slot_cap || !ctx->slots[handle].insns)
        return fail(ctx, EX_E_HANDLE, "unknown handle");
    free(ctx->slots[handle].insns);
    memset(&ctx->slots[handle], 0, sizeof(slot_t));
    if (handle < ctx->free_hint) ctx->free_hint = handle;
    return EX_OK;
}

static void copy_in(mars_t *m, int index, const slot_t *s)
{
    warrior_t *w = &m->warriors[index];
    insn_t *in = w->code;
    int j;
    w->start = (u32_t)s->start;
    w->len = (u32_t)s->count;
    w->have_pin = s->have_pin;
    w->pin = s->pin;
    for (j = 0; j < s->count; j++, in++) {
        const int32_t *t = s->insns + 6 * j;
        int flags = j == s->start ? fl_START : 0;
        in->a = (field_t)t[3];
        in->b = (field_t)t[5];
        in->in = (flags << flPOS) | OP(t[0], t[1], t[2], t[4]);
    }
}

/* One match of n = len(handles) warriors (match.c, as python_mars.c
 * Mars_fight()); the histogram is left in m->results. */
static int match(amars_context *ctx, int n, const int *handles, u32_t rounds, int fixedPosition, int permutate)
{
    mars_t *m = get_mars(ctx, n);
    int status, k;
    size_t len;

    if (!m) return EX_E_MEMORY;
    for (k = 0; k < n; k++) copy_in(m, k, &ctx->slots[handles[k]]);
    m->rounds = permutate ? mars_permutations(m) : rounds;
    m->fixedPosition = fixedPosition;
    m->earlyExit = ctx->early_exit;
    m->permutate = permutate;
    m->errmsg[0] = '\0';
    status = mars_match(m);
    if (status == MATCH_OK) return EX_OK;
    len = strlen(m->errmsg);
    while (len && m->errmsg[len - 1] == '\n') m->errmsg[--len] = '\0';
    return fail(ctx, status == MATCH_E_ARG ? EX_E_ARG : status == MATCH_E_MEMORY ? EX_E_MEMORY : EX_E_SIM,
                len ? m->errmsg : "simulator error");
}

static int check_handle(amars_context *ctx, int h)
{
    return h >= 0 && h < ctx->slot_cap && ctx->slots[h].insns;
}

static int check_pair(amars_context *ctx, int a, int b, int32_t *out)
{
    if (!ctx->configured) return fail(ctx, EX_E_STATE, "not configured");
    if (!out) return fail(ctx, EX_E_ARG, "missing result buffer");
    if (!check_handle(ctx, a) || !check_handle(ctx, b)) return fail(ctx, EX_E_HANDLE, "unknown handle");
    return EX_OK;
}

static int check_position(amars_context *ctx, int fixedPosition)
{
    if (fixedPosition != 0 && (fixedPosition < ctx->hill.minDistance || fixedPosition > MAX_FIXED_POSITION))
        return fail(ctx, EX_E_ARG, "fixedPosition must be 0 or minDistance..MAXCORESIZE, like pMARS -F");
    return EX_OK;
}

/* Adds warrior 0's wins/ties/losses of the last 2-warrior match to out. */
static void add_pair_result(amars_context *ctx, int32_t *out)
{
    const u32_t *r = ctx->mars_n[2]->results;
    out[0] += (int32_t)r[0 * 3 + 1];
    out[1] += (int32_t)r[0 * 3 + 2];
    out[2] += (int32_t)r[0 * 3 + 0];
}

int amars_fight(amars_context *ctx, int a, int b, int rounds, int fixedPosition, int32_t *out)
{
    if (!ctx) return EX_E_STATE;
    int status, pair[2];
    ctx->err[0] = '\0';
    status = check_pair(ctx, a, b, out);
    if (status) return status;
    if (rounds < 1) return fail(ctx, EX_E_ARG, "rounds must be >= 1");
    status = check_position(ctx, fixedPosition);
    if (status) return status;
    out[0] = out[1] = out[2] = 0;
    pair[0] = a; pair[1] = b;
    status = match(ctx, 2, pair, (u32_t)rounds, fixedPosition, 0);
    if (status) return status;
    add_pair_result(ctx, out);
    return EX_OK;
}

/* pMARS -P: one match of 2 * (coreSize - 2 * minDistance + 1) rounds, each
 * a not yet used (position, starting warrior) pair, so every placement in
 * both starting orders once; P-space persists between the rounds as in
 * pMARS. fixedPosition seeds the order like -F (0 = random); results differ
 * between orders only for warriors that use P-space. */
int amars_fight_exact(amars_context *ctx, int a, int b, int fixedPosition, int32_t *out)
{
    if (!ctx) return EX_E_STATE;
    int status, pair[2];
    ctx->err[0] = '\0';
    status = check_pair(ctx, a, b, out);
    if (status) return status;
    status = check_position(ctx, fixedPosition);
    if (status) return status;
    out[0] = out[1] = out[2] = 0;
    pair[0] = a; pair[1] = b;
    status = match(ctx, 2, pair, 0, fixedPosition, 1);
    if (status) return status;
    add_pair_result(ctx, out);
    return EX_OK;
}

/* One match of n warriors (2..36, repeats allowed) in input order. */
int amars_fight_many(amars_context *ctx, const int *handles, int n, int rounds, int fixedPosition, int32_t *out)
{
    if (!ctx) return EX_E_STATE;
    int status, k;
    mars_t *m;
    ctx->err[0] = '\0';
    if (!ctx->configured) return fail(ctx, EX_E_STATE, "not configured");
    if (!handles || !out) return fail(ctx, EX_E_ARG, "missing buffer");
    if (n < 2 || n > MAX_WARRIORS) return fail(ctx, EX_E_ARG, "warrior count must be 2..36");
    if ((long)n * ctx->hill.minDistance > ctx->hill.coreSize)
        return fail(ctx, EX_E_ARG, "warriors * minDistance exceeds coreSize");
    for (k = 0; k < n; k++)
        if (!check_handle(ctx, handles[k])) return fail(ctx, EX_E_HANDLE, "unknown handle");
    if (rounds < 1) return fail(ctx, EX_E_ARG, "rounds must be >= 1");
    status = check_position(ctx, fixedPosition);
    if (status) return status;
    status = match(ctx, n, handles, (u32_t)rounds, fixedPosition, 0);
    if (status) return status;
    m = ctx->mars_n[n];
    for (k = 0; k < n * (n + 1); k++) out[k] = (int32_t)m->results[k];
    return EX_OK;
}
