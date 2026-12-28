/* Apple arm64 leaf function. x18 is reserved. The first eight arguments
   stay in x0..x7: core end, queue end, current warrior, turns remaining,
   P-spaces, cells, process limit and queue base. Stack arguments are all
   pointer-sized. x8 = PC, x9/x10 = A/B pointers, w11/w12 = cached fields,
   w13 = instruction, x14..17 = scratch. See arm64/generate.py. */
#ifdef SOLO
#define ENTRY arm_solo
#elif defined(DUEL)
#define ENTRY arm_duel
#else
#define ENTRY arm_round
#endif
#include "frame.h"
    adr x19, Ldispatch
    mov w20, #6
    mul w20, w20, w5
    ldr x23, [sp, #96]       // P-space length
#ifdef SOLO
    ldp x26, x25, [sp, #80]  // trace flags and counters
    sub x26, x26, x0
    add x26, x26, x20
    mov w27, #0
    mov w28, w3
    mov w14, #1
    str w14, [x25, #12]
#elif defined(DUEL)
    // Keep both queue cursors in registers. x22 toggles the warrior pointer.
    ldr x22, [x2, #24]
    ldp x27, x26, [x2]
    ldp x21, x28, [x22]
    eor x22, x22, x2
    ldr x24, [sp, #104]      // early tie enabled for STP-free duels
    sub x25, x0, #6          // last cell that prevented a survival proof
#else
    ldp x21, x22, [sp, #80]  // survivors and death cursor
#endif

Lturn:
#ifdef DUEL
    ldr x8, [x26]
    add x14, x26, #8
    cmp x14, x1
    b.eq Lwrap
Lcommit:
    mov x26, x14
#else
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
#endif
    ldrh w13, [x8, #4]
    ldrh w10, [x8, #2]       // freeze B displacement before A side effects
    ldrsw x15, [x19, w13, uxtw #2]
    add x15, x19, x15
#ifdef DUEL
    // Separate indirect branch histories for the two instruction streams.
    tbnz w3, #0, Lsecond
    br x15
Lsecond:
#endif
    br x15

.macro push_pc
#ifdef DUEL
    str x8, [x27], #8
    cmp x27, x1
    csel x27, x7, x27, eq
#else
    ldr x14, [x2]
    str x8, [x14], #8
    cmp x14, x1
    csel x14, x7, x14, eq
    str x14, [x2]
#endif
.endm

Lskip:
    step_pc
Lnext:
    step_pc
Lenqueue:
    push_pc
Lrotate:
#ifdef DUEL
    eor x2, x2, x22
    mov x14, x26
    mov x26, x28
    mov x28, x14
    mov x14, x27
    mov x27, x21
    mov x21, x14
#elif !defined(SOLO)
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
#ifdef DUEL
    // Each player can lose at most one process per remaining turn.
    cbz x24, Lrotate
    lsr w16, w3, #1
    cmp w15, w16
    b.ls Lrotate
    ldr x14, [x2, #24]
    ldr w15, [x14, #16]
    cmp w15, w16
    b.hi Lcomplete
#endif
    b Lrotate

Ldie:
    ldr w14, [x2, #16]
    subs w14, w14, #1
    str w14, [x2, #16]
    b.ne Lrotate
#ifdef SOLO
    sub w3, w3, #1
#elif defined(DUEL)
    ldr x14, [sp, #88]
    ldr w15, [x2, #40]
    str w15, [x14]
    eor x14, x2, x22
    stp x14, x14, [x14, #24]
    mov w0, #1
    b Lsave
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
#ifdef DUEL
Lwrap:
    mov x14, x7
    cbz x24, Lcommit
    add w15, w5, #1
    cmp w6, w15, lsr #1
    b.lo Lcommit
    // Only MOV.I copies opcodes. A full core of SPL through MUL
    // excludes all possible deaths. Recheck the last blocker first.
    ldrh w15, [x25, #4]
    sub w15, w15, #512
    lsr w15, w15, #9
    cmp w15, #13
    b.hs Lcommit
    sub x25, x0, x20
Lscan:
    ldrh w15, [x25, #4]
    sub w15, w15, #512
    lsr w15, w15, #9
    cmp w15, #13
    b.hs Lcommit
    add x25, x25, #6
    cmp x25, x0
    b.lo Lscan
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
#elif defined(DUEL)
    mov w0, #2
Lsave:
    eor x14, x2, x22
    stp x27, x26, [x2]
    stp x21, x28, [x14]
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
