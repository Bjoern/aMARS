/* Shared core, warrior and P-space layouts for both assembly engines. */
#include <stddef.h>
_Static_assert(sizeof(insn_t)==8 && offsetof(insn_t,handler)==6, "assembly layout mismatch");
_Static_assert(offsetof(insn_t,in)==4 &&
               offsetof(insn_t,a)==0 && offsetof(insn_t,b)==2 &&
               sizeof(w_t)==48 && offsetof(w_t,tail)==0 &&
               offsetof(w_t,head)==8 && offsetof(w_t,nprocs)==16 &&
               offsetof(w_t,succ)==24 && offsetof(w_t,pred)==32 &&
               offsetof(w_t,id)==40 && offsetof(pspace_t,mem)==0 &&
               offsetof(pspace_t,lastresult)==20, "assembly layout mismatch");
#ifdef AMARS_ARM64
typedef int arm_engine(insn_t*, insn_t**, w_t*, u32_t, pspace_t**, u32_t, u32_t,
                     insn_t**, size_t, u32_t*, size_t, size_t);
extern arm_engine arm_round, arm_duel;
#else
typedef __attribute__((ms_abi)) int engine(insn_t*, insn_t**, w_t*, u32_t, pspace_t**,
                   u32_t, u32_t, insn_t**, u32_t, u32_t*, u32_t, size_t);
extern engine duel, runtime_duel, melee;
#endif

/* Move the live entries of a repeated duel queue to their ordinary slots. */
static void fold_queue(mars_t *mars, unsigned slots, unsigned size)
{
    insn_t **queue = mars->queueMem, *live[DUEL_QUEUE];
    unsigned n = 0;
    for (w_t *w = mars->warTab; w < mars->warTab + 2; ++w)
        for (unsigned k = 0, q = w->head - queue; k < w->nprocs; ++k) {
            live[n++] = queue[q];
            if (++q == size) q = 0;
        }
    n = 0;
    for (w_t *w = mars->warTab; w < mars->warTab + 2; ++w) {
        unsigned q = (w->head - queue) % slots;
        w->head = queue + q;
        w->tail = queue + (w->tail - queue) % slots;
        for (unsigned k = 0; k < w->nprocs; ++k) {
            queue[q] = live[n++];
            if (++q == slots) q = 0;
        }
    }
}

static int sim_proper(mars_t *mars, const field_t *starts, u32_t *death_tab)
{
    const unsigned coresize = mars->coresize, processes = mars->processes;
    const unsigned nwar = mars->nWarriors, pspaceSize = mars->pspaceSize;
    insn_t *core = mars->coreMem;
    w_t *warTab = mars->warTab;
    pspace_t **pspacesOrigin = mars->pspacesOrigin;
    if (!nwar || !coresize || coresize > 65535 || !processes || !pspaceSize ||
        !starts || !death_tab || mars->cycles <= 0 ||
        processes > 0xfffffffeu/nwar || (unsigned)mars->cycles > 0xffffffffu/nwar) {
        snprintf(mars->errmsg, sizeof mars->errmsg, "invalid round settings");
        return -1;
    }

    /* A prepared match validates the loaded warriors once. Direct sim_mw
       callers can edit core, so inspect their actual image each round. */
    unsigned limit = 0;
#ifdef AMARS_PREPARED
    limit = mars->loadedOpcodeLimit;
#endif
    const int scan = !limit;
    if (scan) {
        limit = 1;
        for (unsigned i = 0; i < coresize; ++i) {
            core[i].in &= iMASK;
            limit = sim_opcode_limit(limit, core+i, 1, coresize);
        }
    }
    if (limit > EX_STP + 1u) {
        snprintf(mars->errmsg, sizeof mars->errmsg, "invalid Redcode instruction");
        return -1;
    }

    if (scan && nwar == 2) sim_index_core(mars);

    /* Reverse queue slices, one spare slot, circular list of survivors. */
    insn_t *CoreEnd = core + coresize;
    insn_t **queue_end = mars->queueMem + nwar * processes + 1;
    insn_t **pofs = queue_end - 1;
    for (unsigned id = 0; id < nwar; ++id) {
        if (starts[id] >= coresize) {
            snprintf(mars->errmsg, sizeof mars->errmsg, "invalid start address");
            return -1;
        }
        w_t *w = warTab + (nwar - 1 - id);
        w->succ = id+1 < nwar ? w-1 : warTab+nwar-1;
        w->pred = id ? w+1 : warTab;
        pofs -= processes;
        *pofs = core + starts[id];
        w->head = pofs;
        w->tail = pofs+1;
        w->nprocs = 1;
        w->id = id;
    }

    /* LDP must produce a valid field even if the previous survivor count
       equals or exceeds the core size. sim_mw restores the result on exit. */
    if (nwar >= coresize)
        for (unsigned id = 0; id < nwar; ++id)
            pspacesOrigin[id]->lastresult %= coresize;

    /* The caller may have changed the limits since the allocation. */
    const unsigned slots = nwar*processes + 1;
    unsigned copies = nwar == 2 ? duel_queue_copies(processes, coresize) : 1;
    if (copies > mars->queueSlots/slots) copies = mars->queueSlots/slots;
    if (copies > 1) queue_end = mars->queueMem + copies*slots;

#ifdef AMARS_ARM64
    arm_engine *run = nwar == 2 ? arm_duel : arm_round;
    int alive = run(CoreEnd, queue_end, &warTab[nwar-1], nwar * mars->cycles,
                     pspacesOrigin, coresize, processes, mars->queueMem, nwar,
                     death_tab, pspaceSize, nwar == 2 && mars->earlyExit && limit <= EX_STP);
    if (copies > 1) fold_queue(mars, slots, copies*slots);
    return alive;
#else
    if (nwar == 2) {
        int early = mars->earlyExit && limit <= EX_STP;
#ifdef AMARS_AUTO_HANDLERS
        int expanded = coresize <= 800 || limit > EX_LDP;
#endif
        engine *run = runtime_duel;
#ifndef RUNTIME_ONLY
        if (coresize == DUEL_CORE && processes == DUEL_PROCS) run = duel;
#endif
#ifdef AMARS_AUTO_HANDLERS
        extern engine expanded_duel, expanded_runtime_duel;
        if (expanded)
            run = run == duel ? expanded_duel : expanded_runtime_duel;
#elif defined(COMPARE_HANDLERS)
        extern engine expanded_duel;
        extern int use_expanded;
        if (use_expanded) run = expanded_duel;
#endif
        int loser = run(CoreEnd, queue_end, warTab,
            early ? 0u - mars->cycles : mars->cycles, pspacesOrigin,
            coresize, processes, mars->queueMem, nwar, death_tab, pspaceSize, sizeof(insn_t)*coresize);
        if (copies > 1) fold_queue(mars, slots, copies*slots);
        if (loser < 0) return 2;
        *death_tab = loser;
        w_t *winner = warTab + loser;
        winner->succ = winner->pred = winner;
        return 1;
    }
    return melee(CoreEnd, queue_end, &warTab[nwar-1], nwar * mars->cycles, pspacesOrigin,
                 coresize, processes, mars->queueMem, nwar, death_tab, pspaceSize, sizeof(insn_t)*coresize);
#endif
}
