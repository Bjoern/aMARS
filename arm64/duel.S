#ifdef AMARS_ARM_BASELINE
#define DUEL
#include "engine.S"
#else
/* Each player owns a fixed pair of queue registers for the entire duel.
   x2 and x22 point to the respective warriors. See engine.S for the rest
   of the register allocation. */
#define ENTRY _arm_duel
#include "frame.h"
#ifndef AMARS_SHIFT_ADD
    // The ninth argument is the warrior count, always two for a duel.
    // Reuse its stack slot for the P-space array and keep the stride in x4.
    str x4, [sp, #80]
    mov x4, #6
#endif
    mov w20, #6
    mul w20, w20, w5
    ldr x22, [x2, #24]
    ldp x27, x26, [x2]
    ldp x21, x28, [x22]
    ldr x24, [sp, #104]
    sub x25, x0, #6
    ldr x23, [x26]

.macro cell_address dst, base, field
#ifdef AMARS_SHIFT_ADD
    add w15, w\field, w\field, lsl #1
    add \dst, \base, x15, lsl #1
#else
    madd \dst, x\field, x4, \base
#endif
.endm

.macro load_space
#ifdef AMARS_SHIFT_ADD
    ldr x15, [x4, x15, lsl #3]
#else
    ldr x16, [sp, #80]
    ldr x15, [x16, x15, lsl #3]
#endif
.endm

.macro enqueue tail
    str x8, [\tail], #8
    cmp \tail, x1
    csel \tail, x7, \tail, eq
.endm

.macro player side, other, warrior, opponent, head, tail, next_head
Lturn\side:
    adr x19, Ldispatch\side
    // The other queue is nonempty and cannot be overwritten by SPL.
    // Only read its PC now. Core contents may change before its turn.
    mov x8, x23
    ldr x23, [\next_head]
    add x14, \head, #8
    cmp x14, x1
    b.eq Lwrap\side
Lcommit\side:
    mov \head, x14
    ldrh w13, [x8, #4]
    ldrh w10, [x8, #2]
    ldrsw x15, [x19, w13, uxtw #2]
    add x15, x19, x15
    br x15

Lskip\side:
    step_pc
Lnext\side:
    step_pc
Lenqueue\side:
    enqueue \tail
Lrotate\side:
    subs w3, w3, #1
    b.ne Lturn\other
    b Lcomplete
Ljump\side:
    mov x8, x9
    b Lenqueue\side
Lsplit\side:
    step_pc
    enqueue \tail
    ldr w15, [\warrior, #16]
    cmp w15, w6
    b.hs Lfull\side
    add w15, w15, #1
    str w15, [\warrior, #16]
    mov x8, x9
    enqueue \tail
Lfull\side:
    cbz x24, Lrotate\side
    lsr w16, w3, #1
    cmp w15, w16
    b.ls Lrotate\side
    ldr w15, [\opponent, #16]
    cmp w15, w16
    b.hi Lcomplete
    b Lrotate\side

Ldie\side:
    ldr w14, [\warrior, #16]
    subs w14, w14, #1
    str w14, [\warrior, #16]
    b.ne Lrotate\side
    ldr x14, [sp, #88]
    ldr w15, [\warrior, #40]
    str w15, [x14]
    stp \opponent, \opponent, [\opponent, #24]
    mov w0, #1
    b Lsave

Lwrap\side:
    mov x14, x7
    cbz x24, Lcommit\side
    add w15, w5, #1
    cmp w6, w15, lsr #1
    b.lo Lcommit\side
    // Recheck the last blocker before scanning for possible deaths.
    ldrh w15, [x25, #4]
    sub w15, w15, #512
    lsr w15, w15, #9
    cmp w15, #13
    b.hs Lcommit\side
    sub x25, x0, x20
Lscan\side:
    ldrh w15, [x25, #4]
    sub w15, w15, #512
    lsr w15, w15, #9
    cmp w15, #13
    b.hs Lcommit\side
    add x25, x25, #6
    cmp x25, x0
    b.lo Lscan\side
    b Lcomplete

#include "duel.inc"
.endm

    player A, B, x2, x22, x26, x27, x28
    player B, A, x22, x2, x28, x21, x26
Lcomplete:
    mov w0, #2
Lsave:
    stp x27, x26, [x2]
    stp x21, x28, [x22]
    restore_frame
    .cfi_endproc
#endif
