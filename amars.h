/* Native ABI for the exMARS assembler and persistent fighter. */
#ifndef AMARS_H
#define AMARS_H
#include <stdint.h>
#ifndef _WIN32
#define AMARS_API __attribute__((visibility("default")))
#elif defined(AMARS_BUILD)
#define AMARS_API __declspec(dllexport)
#else
#define AMARS_API __declspec(dllimport)
#endif
#ifdef __cplusplus
extern "C" {
#endif

/* Assembly results are borrowed until the next ex_assemble or ex_shutdown.
   Header: count, start, hasPin, pin, errors, warnings. Then count tuples
   (opcode, modifier, aMode, aValue, bMode, bValue) in exMARS order. */
AMARS_API int ex_assemble(const char *source, int coreSize, int cycles,
                          int processes, int maxLength, int minDistance, int rounds);
AMARS_API int32_t *ex_result(void);
AMARS_API const char *ex_name(void);
AMARS_API const char *ex_author(void);
AMARS_API const char *ex_message(void);
AMARS_API int ex_set_icws88(int on);

/* Reconfiguration clears handles. ex_load copies the tuples and returns a
   nonnegative handle. Negative fighter results are errors (see ex_error). */
AMARS_API int ex_configure(int coreSize, int cycles, int processes,
                           int maxLength, int minDistance);
AMARS_API int ex_load(const int32_t *insns, int count, int start, int hasPin, int pin);
AMARS_API int ex_unload(int handle);
AMARS_API int ex_set_early_exit(int on);
AMARS_API const char *ex_error(void);
/* All fixedPosition arguments (including amars_* below) are placement seeds:
   0 for random, otherwise minDistance through 1073741824 inclusive.
   Pair output is three int32 values: wins, ties, losses for a. */
AMARS_API int ex_fight(int a, int b, int rounds, int fixedPosition, int32_t *out);
AMARS_API int ex_fight_exact(int a, int b, int fixedPosition, int32_t *out);
/* n*(n+1) output values. Per warrior: deaths, then rounds alive with
   k survivors for k from 1 through n. */
AMARS_API int ex_fight_many(const int *handles, int n, int rounds, int fixedPosition,
                            int32_t *out);
/* Release the legacy default instance. Serialize all ex_* calls. */
AMARS_API void ex_shutdown(void);

/* Independent native contexts. Calls on distinct contexts can overlap.
   Serialize access to each context, including destruction. Handles are
   local to the context that returned them. NULL signals creation failure. */
typedef struct amars_context amars_context;
AMARS_API amars_context *amars_create(int coreSize, int cycles, int processes,
                                       int maxLength, int minDistance);
AMARS_API void amars_destroy(amars_context *ctx);
AMARS_API int amars_set_early_exit(amars_context *ctx, int on);
AMARS_API int amars_set_icws88(amars_context *ctx, int on);
AMARS_API const char *amars_error(const amars_context *ctx);

/* Assembly uses the context's hill. Borrowed data and metadata last until
   the next assembly or destruction of this context. Tuple layout, flags
   and match outputs are the same as for the ex_* functions above. */
AMARS_API int amars_assemble(amars_context *ctx, const char *source, int rounds);
AMARS_API const int32_t *amars_result(const amars_context *ctx);
AMARS_API const char *amars_name(const amars_context *ctx);
AMARS_API const char *amars_author(const amars_context *ctx);
AMARS_API int amars_load(amars_context *ctx, const int32_t *insns,
                         int count, int start, int hasPin, int pin);
/* Assemble and load in one call. Returns a handle or a negative error. */
AMARS_API int amars_load_source(amars_context *ctx, const char *source, int rounds);
AMARS_API int amars_unload(amars_context *ctx, int handle);
AMARS_API int amars_fight(amars_context *ctx, int a, int b, int rounds,
                          int fixedPosition, int32_t *out);
AMARS_API int amars_fight_exact(amars_context *ctx, int a, int b,
                                int fixedPosition, int32_t *out);
AMARS_API int amars_fight_many(amars_context *ctx, const int *handles, int n,
                               int rounds, int fixedPosition, int32_t *out);

typedef struct {
    uint32_t cycles_run, alive, end_procs, max_procs, splits;
    uint32_t unique_exec, unique_reads, unique_writes, unique_incdec;
    uint32_t external_writes, total_writes;
    uint32_t write_span, read_span, exec_span, active_span;
} amars_trace;
AMARS_API int amars_solo_trace(amars_context *ctx, int handle, uint32_t cycles,
                               amars_trace *out);
#ifdef __cplusplus
}
#endif
#endif
