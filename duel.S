/* x86-64, GNU as. Uses the Windows x64 calling convention everywhere
   (C callers declare these functions with ms_abi). Two independent fetch/dispatch sites so the
   branch predictor sees each warrior's stream separately.
   rcx = core end, rdx = queue end, r8 = warrior table, r9d = cycles (negative permits early ties).
   Returns -1 on tie or the id of the eliminated warrior. */
/* Allow the hill benchmark to vary the two dimensions independently. */
#ifdef RUNTIME_SIZE
#define VARIABLE_CORE
#define VARIABLE_PROCS
#endif
.intel_syntax noprefix
/* Object format differences: PE unwinds with SEH, ELF with CFI. */
#ifndef DUEL_PLATFORM
#define DUEL_PLATFORM
.macro tables
#ifdef _WIN32
    .section .rdata,"dr"
#else
    /* Absolute jump tables need relocating in PIE and shared objects. */
    .section .data.rel.ro,"aw"
#endif
.endm
.macro func_begin name
    .global \name
#ifdef _WIN32
    .seh_proc \name
#else
    .hidden \name
    .type \name,@function
    .cfi_startproc
#endif
\name:
.endm
.macro save reg
    push \reg
#ifdef _WIN32
    .seh_pushreg \reg
#else
    .cfi_adjust_cfa_offset 8
    .cfi_rel_offset \reg,0
#endif
.endm
/* All cold branches run with the full frame. Keep one ELF unwind
   record for those fragments and a separate one for the main body. */
.macro cold
#ifdef _WIN32
    .text 1
#else
    .section .text.unlikely,"ax",@progbits
#endif
.endm
.macro begin_cold name
#ifndef _WIN32
    cold
    .type \name\().cold,@function
\name\().cold:
    .cfi_startproc
    .cfi_def_cfa rsp,72
    .set saved_slot,-16
    .irp r,rbx,rbp,rdi,rsi,r12,r13,r14,r15
        .cfi_offset \r,saved_slot
        .set saved_slot,saved_slot-8
    .endr
    .text
#endif
.endm
.macro func_end name
#ifdef _WIN32
    cold
    .seh_endproc
#else
    .cfi_endproc
    .size \name,.-\name
    cold
    .cfi_endproc
    .size \name\().cold,.-\name\().cold
#endif
    .text
.endm
#ifndef _WIN32
.section .note.GNU-stack,"",@progbits
.text
#endif
#endif
/* After eight pushes, the stack arguments start at rsp+104.
   The caller supplies sizes per round. No writable global settings. */
.equ spaces,104
.equ cells,112
.equ limit,120
.equ queue_start,128
.equ alive,136
.equ deaths,144
.equ slots,152
.equ core_bytes,160

.macro load_core
#ifdef VARIABLE_CORE
    mov ecx,[rsp+cells]
#else
    mov ecx,DUEL_CORE
#endif
.endm
.macro reduce_sum
#ifdef VARIABLE_CORE
    mov edx,eax
    sub edx,[rsp+cells]
#else
    lea edx,[rax-DUEL_CORE]
    cmp eax,DUEL_CORE
#endif
.endm
.macro restore_difference
#ifdef VARIABLE_CORE
    load_core
    lea edx,[rax+rcx]
#else
    lea edx,[rax+DUEL_CORE]
#endif
.endm
.macro wrap_ip
#ifdef VARIABLE_CORE
    sub rbx,[rsp+core_bytes]
#else
    sub rbx,(6*DUEL_CORE)
#endif
.endm
.macro check_increment
#ifdef VARIABLE_CORE
    load_core
    cmp word ptr [rdx],cx
#else
    cmp word ptr [rdx],DUEL_CORE
#endif
.endm

/* Slot zero is private even when warriors share the same PIN. */
.macro pspace n,op,dest
    mov rcx,[rsp+spaces]
#ifdef MULTI
    mov eax,[r14+40]
    mov rcx,[rcx+rax*8]
#else
    mov rcx,[rcx+8*\n]
#endif
    .ifc \op,ldp
        movzx eax,r10w
    .else
        movzx eax,r11w
    .endif
    xor edx,edx
    div dword ptr [rsp+slots]
    lea rax,[rcx+20]
    test edx,edx
    jz .Lslot\@
    mov rax,[rcx]
    lea rax,[rax+rdx*2]
.Lslot\@:
    .ifc \op,ldp
        mov ax,[rax]
        mov [r9+\dest],ax
    .else
        mov [rax],r10w
    .endif
.endm
.text
begin_cold duel
func_begin duel
.irp reg,rbx,rbp,rdi,rsi,r12,r13,r14,r15
    save \reg
.endr
#ifdef _WIN32
    .seh_endprologue
#endif
    mov r12,rcx
    mov r13,rdx
    mov ebp,r9d
#ifdef SOLO
    solo_init
#elif defined(MULTI)
    mov r14,r8
    jmp turn
#else
    mov dword ptr [rsp+88],0
    test ebp,ebp
    jns 1f
    neg ebp
#if defined(VARIABLE_CORE) || defined(VARIABLE_PROCS) || 2 * DUEL_PROCS >= DUEL_CORE
    /* First try the last cell, usually outside the loaded warriors. */
    lea rax,[r12-6]
    mov [rsp+96],rax
#endif
    mov dword ptr [rsp+88],1
1:
    mov [rsp+72],r8
    mov r14,[r8+56]
    mov r15,[r8+48]
    mov rdi,[r8+8]
    mov rsi,[r8]
    mov dword ptr [rsp+80],1
    mov dword ptr [rsp+84],1
    jmp fetch0
#endif

/* Check only at a queue head wrap, before committing the dequeue.
   This adds no instructions to the ordinary non-wrapping path. In
   small-process hills a wrap can happen every few turns, so skip
   the scan unless its interval scales with the size of the core. */
.macro check_survival head
#if defined(VARIABLE_CORE) || defined(VARIABLE_PROCS) || 2 * DUEL_PROCS >= DUEL_CORE
    cmp dword ptr [rsp+88],0
    je .Lcontinue\@
    /* Recheck the last DAT, DIV or MOD. MOV.I may have replaced it,
       so only a fresh full scan can prove a tie. */
#if defined(VARIABLE_CORE) || defined(VARIABLE_PROCS)
    mov eax,[rsp+cells]
    inc eax
    shr eax,1
    cmp [rsp+limit],eax
    jb .Lcontinue\@
#endif
    mov rdx,[rsp+96]
    movzx eax,word ptr [rdx+4]
    sub eax,512
    cmp eax,13*512
    jae .Lcontinue\@
#ifdef VARIABLE_CORE
    mov rdx,r12
    sub rdx,[rsp+core_bytes]
#else
    lea rdx,[r12-6*DUEL_CORE]
#endif
.Lscan\@:
    /* Only MOV.I copies opcodes. If every cell is SPL through MUL,
       DAT and MOD/DIV cannot appear again. The bridge excludes STP. */
    movzx eax,word ptr [rdx+4]
    sub eax,512
    cmp eax,13*512
    jae .Lremember\@
    add rdx,6
    cmp rdx,r12
    jb .Lscan\@
    sub \head,8
    jmp tie
.Lremember\@:
    mov [rsp+96],rdx
.Lcontinue\@:
#endif
.endm

.macro advance ptr
    add \ptr,8
    cmp \ptr,r13
    je .Lwrap\@
.Lresume\@:
    cold
.Lwrap\@:
#if !defined(MULTI) && !defined(SOLO)
    .ifc \ptr,r14
        check_survival \ptr
    .endif
    .ifc \ptr,rdi
        check_survival \ptr
    .endif
#endif
#ifdef VARIABLE_PROCS
    mov \ptr,[rsp+queue_start]
#else
    sub \ptr,(8*(2*DUEL_PROCS+1))
#endif
    jmp .Lresume\@
    .text 0
.endm

/* ecx holds a cell offset. Core cells occupy six bytes. */
.macro address dst,base
    lea ecx,[rcx+rcx*2]
    lea \dst,[\base+rcx*2]
#ifdef VARIABLE_CORE
    mov rcx,\dst
    sub rcx,[rsp+core_bytes]
#else
    lea rcx,[\dst-(6*DUEL_CORE)]
#endif
    cmp \dst,r12
    cmovae \dst,rcx
.endm

.macro decrement ptr,offset
    sub word ptr [\ptr+\offset],1
    jnc 1f
#ifdef VARIABLE_CORE
    load_core
    dec ecx
    mov word ptr [\ptr+\offset],cx
#else
    mov word ptr [\ptr+\offset],(DUEL_CORE-1)
#endif
1:
.endm

/* Cache the effective operand before postincrement, even on alias. */
/* Predecrement indirect in register to avoid store-to-load forwarding
   and keep the non-wrapping path fall-through. */
.macro predec_indir ptr,offset
    movzx ecx,word ptr [\ptr+\offset]
    sub ecx,1
    jc .Lpdwrap\@
.Lpdafter\@:
    mov word ptr [\ptr+\offset],cx
    address \ptr,\ptr
    cold
.Lpdwrap\@:
#ifdef VARIABLE_CORE
    load_core
    dec ecx
#else
    mov ecx,(DUEL_CORE-1)
#endif
    jmp .Lpdafter\@
    .text 0
.endm

.macro operand id,dst,val
    lea rdx,[rip+table\id]
    jmp [rdx+rcx*8]
tables
.balign 8
table\id:
    .quad direct\id,imm\id,bi\id,bpre\id,bpost\id,ai\id,apre\id,apost\id
.text
imm\id:
    mov \dst,rbx
direct\id:
    mov \val,[\dst]
    jmp ready\id
apre\id:
    predec_indir \dst,0
    mov \val,[\dst]
    jmp ready\id
ai\id:
    movzx ecx,word ptr [\dst]
    address \dst,\dst
    mov \val,[\dst]
    jmp ready\id
apost\id:
    mov rdx,\dst
    movzx ecx,word ptr [rdx]
    address \dst,\dst
    mov \val,[\dst]
    add word ptr [rdx],1
    check_increment
    jne ready\id
    mov word ptr [rdx],0
    jmp ready\id
bpre\id:
    predec_indir \dst,2
    mov \val,[\dst]
    jmp ready\id
bi\id:
    movzx ecx,word ptr [\dst+2]
    address \dst,\dst
    mov \val,[\dst]
    jmp ready\id
bpost\id:
    lea rdx,[\dst+2]
    movzx ecx,word ptr [rdx]
    address \dst,\dst
    mov \val,[\dst]
    add word ptr [rdx],1
    check_increment
    jne ready\id
    mov word ptr [rdx],0
    jmp ready\id

ready\id:
.endm

/* The other warrior has a nonempty queue. Its head is independent of
   our writes, even at process saturation. Look ahead only one PC. The
   instruction at that PC must be read after this turn's core writes.
   Generic decoding reuses r11 for operand B and must reload the PC. */
.macro fetch n,head,cached=0
    .if \cached
        mov rbx,r11
    .else
        mov rbx,[\head]
    .endif
    .if \n
        mov r11,[r14]
    .else
        mov r11,[rdi]
    .endif

    advance \head
    movzx eax,word ptr [rbx+4]
    movzx ecx,word ptr [rbx+2]
    address r9,rbx             /* freeze B displacement before A side effects */
    lea rdx,[rip+fasttable\n]
    jmp [rdx+rax*8]
.endm

/* Replicate dispatch after common instructions. Wrapping is rare, so
   place the correction in subsection 1, inside duel's unwind range. */
.macro postincrement
    add word ptr [rdx],1
    check_increment
    je .Lreset\@
.Lafter\@:
    cold
.Lreset\@:
    mov word ptr [rdx],0
    jmp .Lafter\@
    .text 0
.endm

/* Commit a precomputed incremented value in eax to [rdx]. */
.macro postinc_reg
#ifdef VARIABLE_CORE
    cmp eax,[rsp+cells]
#else
    cmp eax,DUEL_CORE
#endif
    je .Lpireset\@
.Lpiafter\@:
    mov word ptr [rdx],ax
    cold
.Lpireset\@:
    xor eax,eax
    jmp .Lpiafter\@
    .text 0
.endm

.macro dispatch n,other,head,cached=0
    .if \n
        dec ebp
        jz tie
    .endif
    fetch \other,\head,\cached
.endm

.macro queue_dispatch n,other,head,tail,cached=0
    mov [\tail],rbx
    advance \tail
    dispatch \n,\other,\head,\cached
.endm

.macro fast_copy n,other,head,tail
    movzx ecx,word ptr [r8+4]
    mov [r9],r10d
    mov [r9+4],cx
    add rbx,6
    cmp rbx,r12
    je wrapip\n
    queue_dispatch \n,\other,\head,\tail,1
.endm

/* For MOV.I with immediate A, [rbx+4] is the known dispatch encoding. */
.macro fast_copy_imm n,other,head,tail,opc
    mov [r9],r10d
    mov word ptr [r9+4],\opc
    add rbx,6
    cmp rbx,r12
    je wrapip\n
    queue_dispatch \n,\other,\head,\tail,1
.endm

.macro fast_split n,other,head,tail
    /* Reuse the full SPL implementation when early ties are possible. */
    add rbx,6
    cmp rbx,r12
    je 4f
#ifdef VARIABLE_PROCS
    cmp ebp,[rsp+limit]
#else
    cmp ebp,DUEL_PROCS
#endif
    jb 4f
#ifdef VARIABLE_PROCS
    mov ecx,[rsp+limit]
    cmp [rsp+80+4*\n],ecx
#else
    cmp dword ptr [rsp+80+4*\n],DUEL_PROCS
#endif
    jae 5f
    inc dword ptr [rsp+80+4*\n]
    mov [\tail],rbx
    advance \tail
    mov [\tail],r8
    advance \tail
    dispatch \n,\other,\head,1
4:
    sub rbx,6
    jmp split\n
5:
    queue_dispatch \n,\other,\head,\tail,1
.endm

.macro decode_operands n
decode\n:
    movzx ecx,word ptr [rbx]
    address r8,rbx
    mov ecx,eax
    and ecx,7
    operand A\n,r8,r10d
    mov ecx,eax
    shr ecx,3
    and ecx,7
    operand B\n,r9,r11d
    shr eax,6
    lea rdx,[rip+ops\n]
    jmp [rdx+rax*8]

.endm

.macro warrior n,other,otherhead,tail
.p2align 5
next\n:
    add rbx,6
    cmp rbx,r12
    je wrapip\n
enqueue\n:
    mov [\tail],rbx
    advance \tail
done\n:
    .if \n
        dec ebp
        jz tie
    .endif
fetch\other:
    fetch \other,\otherhead
wrapip\n:
    wrap_ip
    jmp enqueue\n

    decode_operands \n

split\n:
    add rbx,6
    cmp rbx,r12
    jb 1f
    wrap_ip
1:
    mov [\tail],rbx
    advance \tail
#ifdef VARIABLE_PROCS
    mov ecx,[rsp+limit]
    cmp [rsp+80+4*\n],ecx
#else
    cmp dword ptr [rsp+80+4*\n],DUEL_PROCS
#endif
    jae 2f
    inc dword ptr [rsp+80+4*\n]
    mov [\tail],r8
    advance \tail
2:
    /* Both warriors have at most ebp turns left. Without STP, a
       guaranteed tie preserves all persistent state. */
#ifdef VARIABLE_PROCS
    cmp ebp,[rsp+limit]
#else
    cmp ebp,DUEL_PROCS
#endif
    jae done\n
    cmp ebp,[rsp+80]
    jae done\n
    cmp ebp,[rsp+84]
    jae done\n
    cmp dword ptr [rsp+88],0
    jne tie
    jmp done\n
jump\n:
    mov rbx,r8
    jmp enqueue\n
die\n:
    dec dword ptr [rsp+80+4*\n]
    jnz done\n
lost\n:
    mov eax,\n
    jmp finish
skip\n:
    add rbx,6
    cmp rbx,r12
    jb next\n
    wrap_ip
    jmp next\n
copy\n:
    movzx ecx,word ptr [r8+4]
    mov [r9],r10d
    mov [r9+4],cx
    jmp next\n
    fast \n,\other,\otherhead,\tail
    handlers \n
.endm

.include "ops.inc"
#ifdef SOLO
#include "solo_loop.inc"
#else
.macro trace_write mask=0
.endm
#ifdef MULTI
#include "scheduler.inc"
#else
#ifdef EXPANDED_HANDLERS
.include "expanded.inc"
#else
.include "fast.inc"
#endif
warrior 0,1,rdi,r15
warrior 1,0,r14,rsi
tie:
    mov eax,-1
finish:
    mov rcx,[rsp+72]
    mov [rcx+56],r14
    mov [rcx+48],r15
    mov [rcx+8],rdi
    mov [rcx],rsi
    mov edx,[rsp+80]
    mov [rcx+64],edx
    mov edx,[rsp+84]
    mov [rcx+16],edx
#endif
#endif
.irp reg,r15,r14,r13,r12,rsi,rdi,rbp,rbx
    pop \reg
#ifndef _WIN32
    .cfi_restore \reg
    .cfi_adjust_cfa_offset -8
#endif
.endr
    ret
func_end duel
