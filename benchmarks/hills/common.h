#ifndef BENCH_COMMON_H
#define BENCH_COMMON_H
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif
typedef struct {
  unsigned op, mod, am, a, bm, b;
} bench_cell;
typedef struct {
  unsigned len, start;
  bench_cell cells[100];
} bench_war;
static bench_war input[64];
#ifdef HILL_PSPACE
static unsigned pinned[64], pin[64];
#define OPCODES 18
#else
#define OPCODES 16
#endif
static unsigned bc, bt, bp, bd, bn, br;
static unsigned long scores[2016][3];
static unsigned bench_position(unsigned round) {
  unsigned k = round / 2;
  static const unsigned standard[] = {4000, 5461, 582, 2531};
  if (bc == 800)
    return 20 + (380 + 97 * k) % 761;
  return bc == 80 ? bd + k % 71 : standard[k % 4];
}
static void read_input(int argc, char **argv) {
#ifdef _WIN32
  if (!SetThreadAffinityMask(GetCurrentThread(), 64))
    exit(11);
#endif
  if (argc != 3)
    exit(2);
  FILE *f = fopen(argv[1], "r");
  if (!f)
    exit(3);
  if (fscanf(f, "%u%u%u%u%u", &bc, &bt, &bp, &bd, &bn) != 5 || bn > 64)
    exit(4);
  br = (bc == 80 ? 142 : bc == 800 ? 400 : 8) * atoi(argv[2]);
  if (!br || (bc != 80 && bc != 800 && bc != 8000))
    exit(5);
  for (unsigned i = 0; i < bn; i++) {
    bench_war *w = &input[i];
    if (fscanf(f, "%u%u", &w->len, &w->start) != 2 || w->len > 100 ||
        w->start >= w->len)
      exit(6);
#ifdef HILL_PSPACE
    if (fscanf(f, "%u%u", &pinned[i], &pin[i]) != 2)
      exit(6);
#endif
    for (unsigned j = 0; j < w->len; j++) {
      bench_cell *c = &w->cells[j];
      if (fscanf(f, "%u%u%u%u%u%u", &c->op, &c->mod, &c->am, &c->a, &c->bm,
                 &c->b) != 6 ||
          c->op >= OPCODES || c->mod >= 7 || c->am >= 8 || c->bm >= 8 ||
          c->a >= bc || c->b >= bc)
        exit(7);
    }
  }
  fclose(f);
}
static double now(void) {
#ifdef _WIN32
  LARGE_INTEGER t, f;
  QueryPerformanceFrequency(&f);
  QueryPerformanceCounter(&t);
  return (double)t.QuadPart / f.QuadPart;
#else
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t)) exit(11);
  return t.tv_sec + 1e-9 * t.tv_nsec;
#endif
}
static void output(double elapsed, unsigned pairs) {
  printf("{\"seconds\":%.9f,\"rounds\":%u,\"scores\":[", elapsed, pairs * br);
  for (unsigned i = 0; i < pairs; i++)
    printf("%s[%lu,%lu,%lu]", i ? "," : "", scores[i][0], scores[i][1],
           scores[i][2]);
  puts("]}");
}
#endif
