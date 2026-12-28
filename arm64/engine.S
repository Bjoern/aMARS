/* Apple arm64 leaf function for multiwarrior rounds and solo traces.
   Duels use duel.S. x18 is reserved. The first eight arguments
   stay in x0..x7: core end, queue end, current warrior, turns remaining,
   P-spaces, cells, process limit and queue base. Stack arguments are all
   pointer-sized. x8 = PC, x9/x10 = A/B pointers, w11/w12 = cached fields,
   w13 = instruction, x14..17 = scratch. See arm64/generate.py. */
#ifdef SOLO
#define ENTRY arm_solo
#else
#define ENTRY arm_round
#endif
#include "frame.h"
    adr x19, Ldispatch
    lsl w20, w5, #3
    ldr x23, [sp, #96]       // P-space length
#ifdef SOLO
    ldp x26, x25, [sp, #80]  // trace flags and counters
    sub x26, x26, x0
    add x26, x26, x20
    mov w27, #0
    mov w28, w3
    mov w14, #1
    str w14, [x25, #12]
#else
    ldp x21, x22, [sp, #80]  // survivors and death cursor
#endif

Lturn:
    ldr x14, [x2, #8]
    ldr x8, [x14], #8
    cmp x14, x1
    csel x14, x7, x14, eq
#ifdef SOLO
    add x15, x8, x26
    ldrb w16, [x15]
    orr w16, w16, #1
    strb w16, [x15]
#endif
    str x14, [x2, #8]
    ldrh w13, [x8, #4]
    ldrh w10, [x8, #2]       // freeze B displacement before A side effects
    ldrsw x15, [x19, w13, uxtw #2]
    add x15, x19, x15
    br x15

.macro push_pc
    ldr x14, [x2]
    str x8, [x14], #8
    cmp x14, x1
    csel x14, x7, x14, eq
    str x14, [x2]
.endm

Lskip:
    step_pc
Lnext:
    step_pc
Lenqueue:
    push_pc
Lrotate:
#ifndef SOLO
    ldr x2, [x2, #24]
#endif
    subs w3, w3, #1
    b.ne Lturn
    b Lcomplete

Ljump:
    mov x8, x9
    b Lenqueue

Lsplit:
    step_pc
    push_pc
    ldr w15, [x2, #16]
    cmp w15, w6
    b.hs Lfull
    add w15, w15, #1
    str w15, [x2, #16]
#ifdef SOLO
    ldp w16, w17, [x25, #12]
    cmp w15, w16
    csel w16, w15, w16, hi
    add w17, w17, #1
    stp w16, w17, [x25, #12]
#endif
    mov x8, x9
    push_pc
Lfull:
    b Lrotate

Ldie:
    ldr w14, [x2, #16]
    subs w14, w14, #1
    str w14, [x2, #16]
    b.ne Lrotate
#ifdef SOLO
    sub w3, w3, #1
#else
    ldp x14, x15, [x2, #24]
    str x14, [x15, #24]
    str x15, [x14, #32]
    ldr w16, [x2, #40]
    str w16, [x22], #4
    udiv w16, w3, w21
    sub w3, w3, w16
    sub w21, w21, #1
    cmp w21, #1
    b.hi Lrotate
    b Lcomplete

#endif

Lcomplete:
#ifdef SOLO
    sub w28, w28, w3
    ldr w14, [x2, #16]
    cmp w14, #0
    cset w15, ne
    stp w28, w15, [x25]
    str w14, [x25, #8]
    str w27, [x25, #40]
#else
    mov w0, w21
#endif
    restore_frame

#ifdef SOLO
#include "trace.inc"
#else
#include "round.inc"
#endif
    .cfi_endproc
    END_SYM(ENTRY)
