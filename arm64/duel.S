/* Each player owns fixed queue and process-count registers for the entire duel.
   x2 = &warTab[1] (player A); player B is always x2 - 48 (&warTab[0]).
   x19 = LbaseA, x22 = LbaseB, w4 = core size - 1, w24 = A.nprocs, w25 = B.nprocs,
   x26/x27 = A head/tail, x28/x21 = B head/tail, x23 = preloaded next PC,
   w3 = remaining full cycles (decremented only on player B's turn).
   Local spill slots: [sp, #80] = pspacesOrigin, [sp, #88] = last blocker cell.

   Bytes 6-7 of a core cell hold its handler's offset from Lbase in words.
   Both players' handlers have the same layout, so one offset serves both.
   MOV.I copies all eight bytes and no other instruction changes the opcode.
   Offset zero is DAT.F $0,$0, which keeps cleared core valid.

   The cell after core dispatches to Lsentinel. Falling through the last
   cell can queue that address, which means cell zero. */
#define ENTRY arm_duel
#define FRAME_EXTRA 16
#include "frame.h"
    str x4, [sp, #80]
    sub w4, w5, #1
    lsr w3, w3, #1
    lsl w20, w5, #3
    adr x19, LbaseA
    adr x22, LbaseB
    ldp x27, x26, [x2]
    ldr w24, [x2, #16]
    ldp x21, x28, [x2, #-48]
    ldr w25, [x2, #-32]
    sub x14, x0, #8
    str x14, [sp, #88]
    ldr x23, [x26]

.macro load_space side_off
    ldr x16, [sp, #80]
    ldr x15, [x16, #\side_off]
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
    add x15, \other_disp, x15, lsl #2
    br x15
.if \is_b == 0
    // Match the size of player B's cycle check. Never executed.
    nop
    nop
.endif
.endm

.macro dispatch_other_\side
    ldrh w15, [x23, #6]
    ldrh w10, [x23, #2]
.if \is_b
    subs w3, w3, #1
    b.eq Lcomplete
.endif
    mov x8, x23
    ldr x23, [\head]
    add \other_head, \other_head, #8
    cmp \other_head, x1
    b.eq Lwrap\other
    add x15, \other_disp, x15, lsl #2
    br x15
.endm

.macro next_dispatch_\side
    ldrh w15, [x23, #6]
    ldrh w10, [x23, #2]
    add x14, x8, #8
    enqueue \tail, x14
    finish_dispatch_\side
.endm

.macro jump_dispatch_\side
    ldrh w15, [x23, #6]
    ldrh w10, [x23, #2]
    enqueue \tail, x9
    finish_dispatch_\side
.endm

.macro die_dispatch_\side
    ldrh w15, [x23, #6]
    ldrh w10, [x23, #2]
    subs \nprocs, \nprocs, #1
    b.eq Ldead\side
    finish_dispatch_\side
.endm

.macro split_dispatch_\side
    ldrh w15, [x23, #6]
    ldrh w10, [x23, #2]
    add x14, x8, #8
    enqueue \tail, x14
    cmp \nprocs, w6
    b.hs 9f
    add \nprocs, \nprocs, #1
    enqueue \tail, x9
9:
    cmp \nprocs, w3
    b.hs Lfull\side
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
    ldrh w15, [x8, #6]
    ldrh w10, [x8, #2]
    add x15, \disp, x15, lsl #2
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
    add x14, x14, #8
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

/* const int32_t *arm_dispatch(int player): byte offsets from Lbase by
   encoding, then the offset of Lsentinel. */
HIDDEN_SYM(arm_dispatch)
SYM(arm_dispatch):
    adr x1, LdispatchA
    adr x2, LdispatchB
    cmp w0, #0
    csel x0, x1, x2, eq
    ret
    END_SYM(arm_dispatch)
