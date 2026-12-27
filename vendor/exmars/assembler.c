/* Adapted from exMARS wasm/assembler.c. State belongs to the calling
 * simulator. The native entry points are defined in amars.c. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "exhaust.h"
#include "sim.h"
#include "insn.h"
#include "insn_help.h"

#define PIN_APPEARED -2   /* pmars.c's tag for a warrior that declared PIN */

extern int assemble_warrior_from_string(mars_t *mars, const char *redcode_string, warrior_struct *w);
extern enum ex_op p2eOp[];
extern enum ex_modifier p2eModifier[];
extern enum ex_addr_mode p2eAddr[];
extern s32_t rng(s32_t seed);

typedef struct {
    int32_t *result;
    char *name, *author;
    char message[MAXALLCHAR];
    int icws88;
} assembler_t;

static void clear_assembly(assembler_t *a)
{
    free(a->result);
    free(a->name);
    free(a->author);
    a->result = NULL;
    a->name = a->author = NULL;
    a->message[0] = 0;
}

static char *copy_string(const char *s)
{
    size_t n = strlen(s ? s : "");
    char *c = (char *)malloc(n + 1);
    if (c) memcpy(c, s ? s : "", n + 1);
    return c;
}

/* Frees a call's simulator and warrior. (Both used to be kept, so an instance's
 * memory grew with every warrior.) */
static void free_call(mars_t *mars, warrior_struct *w)
{
    if (w) {
        free(w->name);
        free(w->version);
        free(w->date);
        free(w->authorName);
        free(w->instBank);
        free(w);
    }
    if (mars) {
        if (mars->warriors) sim_free_bufs(mars);   /* also frees mars and its error table */
        else { free(mars->errkeep); free(mars); }
    }
}

static int assemble_call(assembler_t *a, mars_t *mars, warrior_struct *w, const char *source, int coreSize,
                         int cycles, int processes, int maxLength, int minDistance, int rounds);

static int assemble(assembler_t *a, const char *source, int coreSize, int cycles, int processes,
                          int maxLength, int minDistance, int rounds)
{
    mars_t *mars;
    warrior_struct *w;
    int status;

    clear_assembly(a);
    mars = (mars_t *)calloc(1, sizeof(mars_t));
    w = (warrior_struct *)calloc(1, sizeof(warrior_struct));
    status = assemble_call(a, mars, w, source, coreSize, cycles, processes, maxLength, minDistance, rounds);
    free_call(mars, w);
    return status;
}

static int assemble_call(assembler_t *a, mars_t *mars, warrior_struct *w, const char *source, int coreSize,
                         int cycles, int processes, int maxLength, int minDistance, int rounds)
{
    int i, status = 0;

    if (!source || coreSize < 1 || coreSize > 65535 || cycles < 1 || processes < 1 ||
        maxLength < 1 || minDistance < 1 || maxLength > minDistance ||
        minDistance > coreSize / 2 || rounds < 1) {
        snprintf(a->message, sizeof(a->message), "invalid hill settings");
        return -1;
    }
    /* Configured as python_mars.c Mars_init(2, ...), so CORESIZE, MAXLENGTH,
     * PSPACESIZE, ... and ;assert evaluate as they do for the hill. */
    if (!mars || !w) {
        snprintf(a->message, sizeof(a->message), "out of memory");
        return -2;
    }
    mars->earlyExit = 1;
    mars->seed = rng(1);
    mars->rounds = rounds;
    mars->cycles = cycles;
    mars->coresize = coreSize;
    mars->processes = processes;
    mars->maxWarriorLength = maxLength;
    mars->minsep = minDistance;
    mars->nWarriors = 2;
    mars->errorcode = SUCCESS;
    mars->errorlevel = WARNING;
    mars->SWITCH_8 = a->icws88;
    if (!sim_alloc_bufs(mars)) {
        snprintf(a->message, sizeof(a->message), "sim_alloc_bufs failed");
        return -2;
    }

    if (assemble_warrior_from_string(mars, source, w)) {
        snprintf(a->message, sizeof(a->message), "%s", mars->errmsg);
        status = 1;
    } else if (w->instLen < 1) {
        snprintf(a->message, sizeof(a->message), "No instructions");
        status = 1;
    } else if (w->instLen > maxLength) {
        snprintf(a->message, sizeof(a->message), "Too many instructions");
        status = 1;
    } else if (w->offset < 0 || w->offset >= w->instLen) {
        snprintf(a->message, sizeof(a->message), "Execution starts from outside of the program");
        status = 1;
    }

    a->result = (int32_t *)calloc(6 + 6 * (size_t)(w->instLen > 0 ? w->instLen : 0), sizeof(int32_t));
    if (!a->result) {
        snprintf(a->message, sizeof(a->message), "out of memory");
        return -2;
    }
    a->result[0] = w->instBank ? w->instLen : 0;
    a->result[1] = w->offset;
    a->result[2] = w->pSpaceIndex == PIN_APPEARED;
    a->result[3] = a->result[2] ? (int32_t)w->pSpaceIDNumber : 0;
    a->result[4] = mars->errnum;
    a->result[5] = mars->warnum;
    for (i = 0; i < a->result[0]; i++) {
        /* As pmars2exhaust() and the Python binding (CMP becomes SEQ). */
        mem_struct *cell = w->instBank + i;
        FIELD_T opcode = ((FIELD_T)(cell->opcode & 0xf8)) >> 3;
        FIELD_T modifier = (cell->opcode & 0x07);
        int32_t *t = a->result + 6 + 6 * i;
        t[0] = p2eOp[opcode];
        t[1] = p2eModifier[modifier];
        t[2] = PM_INDIR_A(cell->A_mode) ? p2eAddr[INDIR_A_TO_SYM(cell->A_mode)] : p2eAddr[cell->A_mode];
        t[3] = cell->A_value;
        t[4] = PM_INDIR_A(cell->B_mode) ? p2eAddr[INDIR_A_TO_SYM(cell->B_mode)] : p2eAddr[cell->B_mode];
        t[5] = cell->B_value;
    }
    a->name = copy_string(w->name);
    a->author = copy_string(w->authorName);
    return status;
}
