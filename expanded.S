/* The paired benchmark can force both alternatives to use runtime sizes. */
#ifdef RUNTIME_ONLY
#define RUNTIME_SIZE
#endif
#define EXPANDED_HANDLERS
#define duel expanded_duel
#include "duel.S"
