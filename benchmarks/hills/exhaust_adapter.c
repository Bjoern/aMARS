#include "common.h"
#include "exhaust.h"
#include "insn.h"
#include "sim.h"
#ifdef COMPARE_HANDLERS
int use_expanded;
#endif
static insn_t code[64][100];
int main(int argc, char **argv) {
  read_input(argc, argv);
  for (unsigned i = 0; i < bn; i++)
    for (unsigned j = 0; j < input[i].len; j++) {
      bench_cell *c = &input[i].cells[j];
      code[i][j].a = c->a;
      code[i][j].b = c->b;
      code[i][j].in = OP(c->op, c->mod, c->am, c->bm);
    }
  mars_t *m = calloc(1, sizeof(*m));
  m->nWarriors = 2;
  m->coresize = bc;
  m->processes = bp;
  m->cycles = bt;
  m->maxWarriorLength = 100;
  m->minsep = bd;
#ifdef EARLY
  m->earlyExit = EARLY;
#endif
  if (!sim_alloc_bufs(m))
    return 8;
#ifdef HILL_PSPACE
  pspace_t *owner[2] = {m->pspacesOrigin[0], m->pspacesOrigin[1]};
#endif
  unsigned pair = 0;
#ifdef HILL_PAIRED
  double elapsed[2] = {0};
  unsigned reverse = getenv("REVERSE_ORDER") != NULL;
  unsigned char outcomes[2][400];
  if (br > 400)
    return 12;
#ifdef HILL_PSPACE
  field_t saved[2][500];
#endif
#else
  double start = now();
#endif
  for (unsigned i = 0; i < bn; i++)
    for (unsigned j = i + 1; j < bn; j++, pair++) {
#ifdef HILL_PAIRED
      for (unsigned side = 0; side < 2; ++side) {
        unsigned prepared = (pair ^ reverse ^ side) & 1;
        memset(scores[pair], 0, sizeof scores[pair]);
        double start = now();
#elif defined(AMARS_PREPARED)
      const unsigned prepared = 1;
#endif
#ifdef AMARS_PREPARED
        unsigned limit = 0;
#ifdef COMPARE_HANDLERS
        use_expanded = prepared;
#else
        if (prepared)
#endif
        {
          limit = sim_opcode_limit(1, code[i], input[i].len, bc);
          limit = sim_opcode_limit(limit, code[j], input[j].len, bc);
        }
#endif
        for (unsigned r = 0; r < br; r++) {
          unsigned pos = bench_position(r), order = r % 2, death[2];
#ifdef HILL_PSPACE
          m->pspacesOrigin[order] = owner[0];
          m->pspacesOrigin[1 - order] = owner[1];
          if (!r) {
            sim_reset_pspaces(m);
            if (pinned[i] && pinned[j] && pin[i] == pin[j])
              pspace_share(owner[0], owner[1]);
          }
#endif
          field_t starts[2];
          starts[order] = input[i].start;
          starts[1 - order] = (pos + input[j].start) % bc;
          u32_t deaths[2];
          sim_clear_core(m);
          sim_load_warrior(m, 0, code[i], input[i].len);
          sim_load_warrior(m, pos, code[j], input[j].len);
#ifdef AMARS_PREPARED
          int alive = sim_loaded_round(m, starts, deaths, limit);
#else
        int alive = sim_mw(m, starts, deaths);
#endif
          if (alive != 1 && alive != 2)
            return 9;
          if (alive == 1)
            death[0] = (unsigned)deaths[0];
#ifdef HILL_PAIRED
          outcomes[side][r] = alive == 2 ? 1 : death[0] == order ? 2 : 0;
#endif
          if (alive == 2)
            scores[pair][1]++;
          else
            scores[pair][death[0] == order ? 2 : 0]++;
        }
#ifdef HILL_PAIRED
        elapsed[prepared] += now() - start;
#ifdef HILL_PSPACE
        for (unsigned w = 0; w < 2; ++w)
          for (unsigned k = 0; k < m->pspaceSize; ++k) {
            field_t v = pspace_get(owner[w], k);
            if (side && saved[w][k] != v)
              return 13;
            saved[w][k] = v;
          }
#endif
      }
      if (memcmp(outcomes[0], outcomes[1], br))
        return 14;
#endif
    }
#ifdef HILL_PAIRED
  output(elapsed[0], pair);
  output(elapsed[1], pair);
#else
  output(now() - start, pair);
#endif
  sim_free_bufs(m);
  return 0;
}
