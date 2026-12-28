/* Native Apple arm64 leaf frame. Stack arguments begin at sp + 80. */
.macro restore_frame
    ldp x27, x28, [sp, #64]
    ldp x25, x26, [sp, #48]
    ldp x23, x24, [sp, #32]
    ldp x21, x22, [sp, #16]
    ldp x19, x20, [sp], #80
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
.private_extern ENTRY
.globl ENTRY
ENTRY:
    .cfi_startproc
    stp x19, x20, [sp, #-80]!
    .cfi_def_cfa_offset 80
    stp x21, x22, [sp, #16]
    stp x23, x24, [sp, #32]
    stp x25, x26, [sp, #48]
    stp x27, x28, [sp, #64]
    .cfi_offset x19, -80
    .cfi_offset x20, -72
    .cfi_offset x21, -64
    .cfi_offset x22, -56
    .cfi_offset x23, -48
    .cfi_offset x24, -40
    .cfi_offset x25, -32
    .cfi_offset x26, -24
    .cfi_offset x27, -16
    .cfi_offset x28, -8
