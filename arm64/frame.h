/* Native arm64 leaf frame. Local spill slots occupy [sp, #80..#FRAME_SIZE).
   Incoming stack arguments begin at sp + FRAME_SIZE. */
#ifndef FRAME_EXTRA
#define FRAME_EXTRA 0
#endif
#define FRAME_SIZE (80 + FRAME_EXTRA)
#define ARG_SLOT(n) (FRAME_SIZE + 8 * (n))
#ifdef __APPLE__
#define CAT_(a, b) a##b
#define SYM(name) CAT_(_, name)
#define HIDDEN_SYM(name) .private_extern SYM(name)
#define END_SYM(name)
#else
#define SYM(name) name
#define HIDDEN_SYM(name) .globl SYM(name); .hidden SYM(name); .type SYM(name), %function
#define END_SYM(name) .size SYM(name), . - SYM(name)
.section .note.GNU-stack,"",%progbits
#endif
.macro restore_frame
    ldp x27, x28, [sp, #64]
    ldp x25, x26, [sp, #48]
    ldp x23, x24, [sp, #32]
    ldp x21, x22, [sp, #16]
    ldp x19, x20, [sp], #FRAME_SIZE
    ret
.endm
.macro step_pc
    add x8, x8, #6
    sub x14, x8, x20
    cmp x8, x0
    csel x8, x14, x8, eq
.endm
.text
.p2align 4
HIDDEN_SYM(ENTRY)
SYM(ENTRY):
    .cfi_startproc
    stp x19, x20, [sp, #-FRAME_SIZE]!
    .cfi_def_cfa_offset FRAME_SIZE
    stp x21, x22, [sp, #16]
    stp x23, x24, [sp, #32]
    stp x25, x26, [sp, #48]
    stp x27, x28, [sp, #64]
    .cfi_offset x19, -(FRAME_SIZE)
    .cfi_offset x20, -(FRAME_SIZE - 8)
    .cfi_offset x21, -(FRAME_SIZE - 16)
    .cfi_offset x22, -(FRAME_SIZE - 24)
    .cfi_offset x23, -(FRAME_SIZE - 32)
    .cfi_offset x24, -(FRAME_SIZE - 40)
    .cfi_offset x25, -(FRAME_SIZE - 48)
    .cfi_offset x26, -(FRAME_SIZE - 56)
    .cfi_offset x27, -(FRAME_SIZE - 64)
    .cfi_offset x28, -(FRAME_SIZE - 72)
