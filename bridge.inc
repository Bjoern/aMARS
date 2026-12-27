#if !SIM_TRACE
    /* Windows x64. Keep the stack argument order in sync with duel.S. */
    #include <stddef.h>
    _Static_assert(sizeof(insn_t)==6 && offsetof(insn_t,in)==4 &&
                   offsetof(insn_t,a)==0 && offsetof(insn_t,b)==2 &&
                   sizeof(w_t)==48 && offsetof(w_t,tail)==0 &&
                   offsetof(w_t,head)==8 && offsetof(w_t,nprocs)==16 &&
                   offsetof(w_t,succ)==24 && offsetof(w_t,pred)==32 &&
                   offsetof(w_t,id)==40 && offsetof(pspace_t,mem)==0 &&
                   offsetof(pspace_t,lastresult)==20, "assembly layout mismatch");
    typedef int engine(insn_t*, insn_t**, w_t*, u32_t, pspace_t**,
                       u32_t, u32_t, insn_t**, u32_t, u32_t*, u32_t, size_t);
    extern engine duel, runtime_duel, melee;
    if (coresize >= 2 && coresize <= 65535 && processes && mars->cycles > 0) {
        int early = SIM_EARLY;
        unsigned i = 0;
#ifdef AMARS_PREPARED
        unsigned limit = mars->loadedOpcodeLimit;
        if (limit && limit <= EX_STP + 1u) {
            if (limit > EX_STP) early = 0;
            i = coresize;
        }
#endif
        /* Raw core edits and unknown encodings still require inspection. */
        while (i < coresize && core[i].in < 8192) ++i;
        for (; i < coresize; ++i) {
            if (core[i].in >= 18*512) break;
            if (core[i].in >= 17*512) early = 0;
        }
        if (i == coresize) {
#if SIM_TWO
            engine *run = runtime_duel;
#ifndef RUNTIME_ONLY
            if (coresize == DUEL_CORE && processes == DUEL_PROCS) run = duel;
#endif
            int loser = run(CoreEnd, queue_end, warTab,
                early ? 0u - mars->cycles : mars->cycles, pspacesOrigin,
                coresize, processes, mars->queueMem, nwar, death_tab, pspaceSize, 6*coresize);
            if (loser < 0) return 2;
            *death_tab = loser;
            w_t *winner = warTab + loser;
            winner->succ = winner->pred = winner;
            return 1;
#else
            (void)early;
            if (nwar && cycles)
                return melee(CoreEnd, queue_end, &warTab[nwar-1], cycles, pspacesOrigin,
                    coresize, processes, mars->queueMem, nwar, death_tab, pspaceSize, 6*coresize);
#endif
        }
    }
#ifdef REQUIRE_ASM
    /* Differential tests must fail if a round falls back to C. */
    return -1;
#endif
#endif
