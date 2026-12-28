#ifdef AMARS_ARM_BASELINE
#define DUEL
#include "engine.S"
#else
/* Each player owns fixed queue and process-count registers for the entire duel.
   x2 = &warTab[1] (player A); player B is always x2 - 48 (&warTab[0]).
   x19 = LdispatchA, x22 = LdispatchB, w24 = A.nprocs, w25 = B.nprocs,
   x26/x27 = A head/tail, x28/x21 = B head/tail, x23 = preloaded next PC,
   w3 = remaining full cycles (decremented only on player B's turn).
   Local spill slots: [sp, #80] = pspacesOrigin, [sp, #88] = last blocker cell. */
#define ENTRY arm_duel
#define FRAME_EXTRA 16
#include "frame.h"
#ifndef AMARS_SHIFT_ADD
    str x4, [sp, #80]
    mov x4, #6
#endif
    lsr w3, w3, #1
    mov w20, #6
    mul w20, w20, w5
    adr x19, LdispatchA
    adr x22, LdispatchB
    ldp x27, x26, [x2]
    ldr w24, [x2, #16]
    ldp x21, x28, [x2, #-48]
    ldr w25, [x2, #-32]
    sub x14, x0, #6
    str x14, [sp, #88]
    ldr x23, [x26]

.macro cell_address dst, base, field
#ifdef AMARS_SHIFT_ADD
    add w15, w\field, w\field, lsl #1
    add \dst, \base, x15, lsl #1
#else
    madd \dst, x\field, x4, \base
#endif
.endm

.macro load_space side_off
#ifdef AMARS_SHIFT_ADD
    ldr x15, [x4, #\side_off]
#else
    ldr x16, [sp, #80]
    ldr x15, [x16, #\side_off]
#endif
.endm

.macro enqueue tail, reg=x8
    str \reg, [\tail], #8
    cmp \tail, x1
    csel \tail, x7, \tail, eq
.endm

.macro player side, other, disp, other_disp, nprocs, other_nprocs, head, tail, other_head, is_b, pspace_off, other_cond
.macro finish_dispatch_\side
.if \is_b
    subs w3, w3, #1
    b.eq Lcomplete
.endif
    mov x8, x23
    ldr x23, [\head]
    add \other_head, \other_head, #8
    cmp \other_head, x1
    b.eq Lwrap\other
    add x15, \other_disp, x15
    br x15
.endm

.macro dispatch_other_\side
    ldrh w13, [x23, #4]
    ldrh w10, [x23, #2]
.if \is_b
    subs w3, w3, #1
    b.eq Lcomplete
.endif
    mov x8, x23
    ldr x23, [\head]
    ldrsw x15, [\other_disp, w13, uxtw #2]
    add \other_head, \other_head, #8
    cmp \other_head, x1
    b.eq Lwrap\other
    add x15, \other_disp, x15
    br x15
.endm

.macro next_dispatch_\side
    ldrh w13, [x23, #4]
    ldrh w10, [x23, #2]
    add x14, x8, #6
    sub x16, x14, x20
    cmp x14, x0
    csel x14, x16, x14, eq
    enqueue \tail, x14
    ldrsw x15, [\other_disp, w13, uxtw #2]
    finish_dispatch_\side
.endm

.macro jump_dispatch_\side
    ldrh w13, [x23, #4]
    ldrh w10, [x23, #2]
    enqueue \tail, x9
    ldrsw x15, [\other_disp, w13, uxtw #2]
    finish_dispatch_\side
.endm

.macro die_dispatch_\side
    ldrh w13, [x23, #4]
    ldrh w10, [x23, #2]
    subs \nprocs, \nprocs, #1
    b.eq Ldead\side
    ldrsw x15, [\other_disp, w13, uxtw #2]
    finish_dispatch_\side
.endm

.macro split_dispatch_\side
    ldrh w13, [x23, #4]
    ldrh w10, [x23, #2]
    add x14, x8, #6
    sub x16, x14, x20
    cmp x14, x0
    csel x14, x16, x14, eq
    enqueue \tail, x14
    cmp \nprocs, w6
    b.hs 9f
    add \nprocs, \nprocs, #1
    enqueue \tail, x9
9:
    cmp \nprocs, w3
    b.hs Lfull\side
    ldrsw x15, [\other_disp, w13, uxtw #2]
    finish_dispatch_\side
.endm

Lturn\side:
    // The other queue is nonempty and cannot be overwritten by SPL.
    // Only read its PC now. Core contents may change before its turn.
    mov x8, x23
    ldr x23, [\other_head]
    add \head, \head, #8
    cmp \head, x1
    b.eq Lwrap\side
Lcommit\side:
    ldrh w13, [x8, #4]
    ldrh w10, [x8, #2]
    ldrsw x15, [\disp, w13, uxtw #2]
    add x15, \disp, x15
    br x15

Lskip\side:
    step_pc
Lnext\side:
    next_dispatch_\side
Lrotate\side:
    dispatch_other_\side

Ljump\side:
    jump_dispatch_\side

Lsplit\side:
    split_dispatch_\side
Lfull\side:
    cmp \other_nprocs, w3
    b.\other_cond Lrotate\side
    ldr x14, [sp, #ARG_SLOT(3)]
    cbnz x14, Lcomplete
    b Lrotate\side

Ldie\side:
    die_dispatch_\side
Ldead\side:
    ldr x14, [sp, #ARG_SLOT(1)]
.if \is_b
    mov w15, #1
    str w15, [x14]
    stp x2, x2, [x2, #24]
.else
    str wzr, [x14]
    sub x15, x2, #48
    stp x15, x15, [x15, #24]
.endif
    mov w0, #1
    b Lsave

Lwrap\side:
    ldr x14, [sp, #ARG_SLOT(3)]
    cbz x14, Lwrap_reset\side
    add w15, w5, #1
    cmp w6, w15, lsr #1
    b.lo Lwrap_reset\side
    // Recheck the last blocker before scanning for possible deaths.
    ldr x14, [sp, #88]
    ldrh w15, [x14, #4]
    sub w15, w15, #512
    lsr w15, w15, #9
    cmp w15, #13
    b.hs Lwrap_reset\side
    sub x14, x0, x20
Lscan\side:
    ldrh w15, [x14, #4]
    sub w15, w15, #512
    lsr w15, w15, #9
    cmp w15, #13
    b.hs Lwrap_save\side
    add x14, x14, #6
    cmp x14, x0
    b.lo Lscan\side
    sub \head, \head, #8
    b Lcomplete
Lwrap_save\side:
    str x14, [sp, #88]
Lwrap_reset\side:
    mov \head, x7
    b Lcommit\side

#include "duel.inc"
.endm

    player A, B, x19, x22, w24, w25, x26, x27, x28, 0, 0, ls
    player B, A, x22, x19, w25, w24, x28, x21, x26, 1, 8, lo
Lcomplete:
    mov w0, #2
Lsave:
    stp x27, x26, [x2]
    str w24, [x2, #16]
    stp x21, x28, [x2, #-48]
    str w25, [x2, #-32]
    restore_frame
    .cfi_endproc
    END_SYM(ENTRY)
#endif
