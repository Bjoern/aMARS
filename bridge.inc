#if SIM_TWO
    /* Specialize only validated no-P-space rounds. Whole instruction
       copies are the only way to change opcode during a round. */
    if (coresize == DUEL_CORE && processes == DUEL_PROCS && mars->cycles > 0) {
        #include <stddef.h>
        _Static_assert(sizeof(insn_t)==6 && offsetof(insn_t,in)==4 &&
                       offsetof(insn_t,a)==0 && offsetof(insn_t,b)==2 &&
                       sizeof(w_t)==48 && offsetof(w_t,tail)==0 &&
                       offsetof(w_t,head)==8 && offsetof(w_t,nprocs)==16,
                       "duel.S requires the Windows x64 exMARS layout");
        extern int duel(insn_t*, insn_t**, w_t*, int);
        unsigned i = 0;
        while (i < coresize && core[i].in < 8192) ++i;
        if (i == coresize) {
            int loser = duel(CoreEnd, queue_end, warTab, SIM_EARLY ? -mars->cycles : mars->cycles);
            if (loser < 0) return 2;
            *death_tab = loser;
            w_t *winner = warTab + loser;
            winner->succ = winner->pred = winner;
            return 1;
        }
    }
#endif
