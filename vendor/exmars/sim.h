/* sim.h: prototype
 * $Id: sim.h,v 1.1 2003/08/02 07:40:37 martinus Exp $
 */
#ifndef SIM_H
#define SIM_H

#include "exhaust.h"
#include "hill_config.h"
#include "pspace.h"

/*gable
  void print_counts(void);
  void clear_counts(void);
*/

int sim_alloc_bufs(mars_t* mars);
void sim_free_bufs(void* mars);

void sim_clear_core(mars_t* mars);

/*
  pspace_t **sim_get_pspaces(void);
  pspace_t *sim_get_pspace(unsigned int war_id);
*/

void sim_clear_pspaces(mars_t* mars);

void sim_reset_pspaces(mars_t* mars);

int sim_load_warrior(mars_t* mars, unsigned int pos, const insn_t* const code, unsigned int len);

#ifdef AMARS_WASM
void sim_prepare_wasm_warrior(insn_t *code, u32_t len, u32_t *ops, u32_t *non_dat);
void sim_load_prepared_warrior(mars_t *mars, unsigned int pos, const insn_t *code, unsigned int len);
#endif


/* int sim(mars_t* mars, field_t w1_start, field_t w2_start,
   unsigned int cycles, void **ptr_result );
*/

/* Returns -1 and sets errmsg if a fixed build receives conflicting settings. */
int sim_mw(mars_t* mars, const field_t * const war_pos_tab, u32_t *death_tab );

#if defined(AMARS_PREPARED) || defined(AMARS_ASSEMBLY)
#include "insn.h"

#ifndef SIM_STRIP_FLAGS
#define SIM_STRIP_FLAGS 1
#endif

/* A cleared core contains DAT. Only MOV.I copies an instruction encoding,
 * so the greatest loaded opcode bounds the whole match, even after copying
 * dormant STPs. Match sim_load_warrior's flag stripping so fl_START on the
 * starting instruction does not defeat the per-match proof. */
static inline unsigned sim_opcode_limit(unsigned limit, const insn_t *code, unsigned len, unsigned size)
{
    for (unsigned i = 0; i < len; ++i) {
        unsigned in = SIM_STRIP_FLAGS ? (code[i].in & iMASK) : code[i].in;
        unsigned next = (in >> opPOS) + 1u;
        if (code[i].a >= size || code[i].b >= size || ((in >> moPOS) & moMASK) == 7)
            return EX_STP + 2u; /* outside the dispatch table */
        if (next > limit) limit = next;
    }
    return limit;
}

#ifdef AMARS_ARM64
/* Handler offsets by encoding, then the one for the cell after core. */
#define SIM_ENCODINGS ((EX_STP + 1u) << opPOS)
extern const s32_t *arm_dispatch(int player);
static inline u16_t sim_handler(unsigned in)
{
    return in <= SIM_ENCODINGS ? (u16_t)(arm_dispatch(0)[in] >> 2) : 0;
}
/* Call after writing opcodes to coreMem directly, before a prepared round.
 * sim_load_warrior does this for the cells it loads, sim_mw for all core. */
void sim_index_core(mars_t *mars);
#elif defined(AMARS_ASSEMBLY)
/* Duel handler numbers by encoding. */
#define SIM_ENCODINGS ((EX_STP + 1u) << opPOS)
extern const u16_t sim_handler_numbers[SIM_ENCODINGS];
static inline u16_t sim_handler(unsigned in)
{
    return in < SIM_ENCODINGS ? sim_handler_numbers[in] : 0;
}
/* Call after writing opcodes to coreMem directly, before a prepared round.
 * sim_load_warrior does this for the cells it loads, sim_mw for all core. */
void sim_index_core(mars_t *mars);
#endif

#endif

#ifdef AMARS_PREPARED
/* Only for fresh cores populated exclusively from the classified code
 * by sim_load_warrior.
 * Scope the proof to one call. Raw sim_mw callers may freely edit core. */
static inline int sim_loaded_round(mars_t *mars, const field_t *starts,
                                   u32_t *deaths, unsigned limit)
{
    mars->loadedOpcodeLimit = limit;
    int alive = sim_mw(mars, starts, deaths);
    mars->loadedOpcodeLimit = 0;
    return alive;
}
#endif

/* Solo execution trace: run one warrior alone for up to max_cycles and summarise
 * its survival, process spawning, and core read/write/incdec spread. */
typedef struct {
    u32_t cycles_run;       /* cycles executed (<= max_cycles; < max_cycles if warrior died) */
    u32_t alive;            /* 1 if still alive at end, 0 if died */
    u32_t end_procs;        /* process count at end (0 if died) */
    u32_t max_procs;        /* peak process count */
    u32_t splits;           /* SPL executions that spawned a process */
    u32_t unique_exec;      /* distinct core cells executed */
    u32_t unique_reads;     /* distinct core cells read (operand / pointer deref) */
    u32_t unique_writes;    /* distinct core cells written (incl. predec/postinc) */
    u32_t unique_incdec;    /* distinct core cells modified by < > { } */
    u32_t external_writes;  /* distinct core cells written outside [0..w->len-1] */
    u32_t total_writes;     /* total write operations */
    u32_t write_span;       /* distinct 1/64-core sectors touched by writes (0..64) */
    u32_t read_span;        /* distinct 1/64-core sectors touched by reads (0..64) */
    u32_t exec_span;        /* distinct 1/64-core sectors executed (0..64) */
    u32_t active_span;      /* distinct 1/64-core sectors touched by exec/read/write (0..64) */
} sim_trace_t;

int sim_solo_trace(mars_t *mars, const warrior_t *w, u32_t max_cycles, sim_trace_t *out);

#endif /* SIM_H */
