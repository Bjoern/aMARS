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
    .irp reg,r14,r15,rdi,rsi
        sub \reg,r13
    .endr
    mov dword ptr [rsp+80],1
    mov dword ptr [rsp+84],1
    jmp begin
#endif

/* fetch keeps the handler in rdx here, so use r8 and r10.
   Check only at a queue head wrap, before committing the dequeue.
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
    mov r10d,[rsp+cells]
    inc r10d
    shr r10d,1
    cmp [rsp+limit],r10d
    jb .Lcontinue\@
#endif
    mov r8,[rsp+96]
    movzx r10d,word ptr [r8+4]
    sub r10d,512
    cmp r10d,13*512
    jae .Lcontinue\@
#ifdef VARIABLE_CORE
    mov r8,r12
    sub r8,[rsp+core_bytes]
#else
    lea r8,[r12-6*DUEL_CORE]
#endif
.Lscan\@:
    /* Only MOV.I copies opcodes. If every cell is SPL through MUL,
       DAT and MOD/DIV cannot appear again. The bridge excludes STP. */
    movzx r10d,word ptr [r8+4]
    sub r10d,512
    cmp r10d,13*512
    jae .Lremember\@
    add r8,6
    cmp r8,r12
    jb .Lscan\@
    sub \head,8
    jmp tie
.Lremember\@:
    mov [rsp+96],r8
.Lcontinue\@:
#endif
.endm

/* Duel queue registers are negative offsets from the queue end in r13,
   so the addition itself detects the wrap. */
.macro advance ptr
    add \ptr,8
#if defined(MULTI) || defined(SOLO)
    cmp \ptr,r13
#endif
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
#if !defined(MULTI) && !defined(SOLO)
    sub \ptr,r13
#endif
#else
    mov \ptr,-(8*(2*DUEL_PROCS+1))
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
    jc .Ldecwrap\@
.Ldecafter\@:
    cold
.Ldecwrap\@:
#ifdef VARIABLE_CORE
    load_core
    dec ecx
    mov word ptr [\ptr+\offset],cx
#else
    mov word ptr [\ptr+\offset],(DUEL_CORE-1)
#endif
    jmp .Ldecafter\@
    .text 0
.endm

/* Decrement and test one field with a single load. ZF is set if it reached 0. */
.macro djn_field offset
    movzx eax,word ptr [r9+\offset]
    sub eax,1
    jc .Ldjnwrap\@
    mov word ptr [r9+\offset],ax
.Ldjnafter\@:
    cold
.Ldjnwrap\@:
#ifdef VARIABLE_CORE
    mov eax,[rsp+cells]
    dec eax
#else
    mov eax,(DUEL_CORE-1)
#endif
    mov word ptr [r9+\offset],ax
    jmp .Ldjnafter\@
    .text 0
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

/* The small build stores 32-bit offsets from the start of the table. They
   need half the space and no relocations, for one more addition. */
.macro handler_entry handler,table
#ifdef AMARS_SMALL
    .long \handler-\table
#else
    .quad \handler
#endif
.endm

/* r11 = handler for the instruction at the head of owner's queue. */
.macro load_target owner,head,scratch=rdx
    mov rax,[r13+\head]
    movzx eax,word ptr [rax+4]
    lea \scratch,[rip+fasttable\owner]
#ifdef AMARS_SMALL
    movsxd r11,dword ptr [\scratch+rax*4]
    add r11,\scratch
#else
    mov r11,[\scratch+rax*8]
#endif
.endm

/* Start a turn. r11 already holds this turn's handler, looked up at the
   start of the previous turn. Look up the handler for the turn after this
   one now. That warrior has a nonempty queue and its head is independent of
   our writes, even at process saturation. Only the opcode can go stale, and
   only MOV.I writes opcodes (see copied_next). Handlers that use r11 for
   operand B repeat the lookup instead. A mispredicted jump then waits for
   no queue, core or table load. */
.macro fetch n,head
    mov rbx,[r13+\head]
    mov rdx,r11
    .if \n
        load_target 0,r14,r8
    .else
        load_target 1,rdi,r8
    .endif
    advance \head
    movzx ecx,word ptr [rbx+2]
    address r9,rbx             /* freeze B displacement before A side effects */
    jmp rdx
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

.macro dispatch n,other,head
    .if \n
        dec ebp
        jz tie
    .endif
    fetch \other,\head
.endm

.macro queue_dispatch n,other,head,tail,cached=0
    .if \cached == 0
        load_target \other,\head
    .endif
    mov [r13+\tail],rbx
    advance \tail
    dispatch \n,\other,\head
.endm

.macro align_hot
#ifndef AMARS_SMALL
    .p2align 6
#endif
.endm

/* Private tails for the hot handlers. A taken branch costs about two
   cycles on Zen 3, so do not jump to the shared next, skip and jump code.
   Set cached if the handler left r11 alone. */
.macro finish_next n,other,head,tail,cached=0
    add rbx,6
    cmp rbx,r12
    je wrapip\n
    queue_dispatch \n,\other,\head,\tail,\cached
.endm
.macro finish_skip n,other,head,tail,cached=0
    add rbx,12
    cmp rbx,r12
    jae wrapskip\n
    queue_dispatch \n,\other,\head,\tail,\cached
.endm
.macro finish_jump n,other,head,tail,cached=0
    mov rbx,r8
    queue_dispatch \n,\other,\head,\tail,\cached
.endm

/* Look up the next handler again if MOV.I replaced its instruction. */
.macro copied_next other,head
    cmp r9,[r13+\head]
    je .Lstale\@
.Lfresh\@:
    cold
.Lstale\@:
    load_target \other,\head
    jmp .Lfresh\@
    .text 0
.endm

.macro fast_copy n,other,head,tail
    movzx ecx,word ptr [r8+4]
    mov [r9],r10d
    mov [r9+4],cx
    copied_next \other,\head
    add rbx,6
    cmp rbx,r12
    je wrapip\n
    queue_dispatch \n,\other,\head,\tail,1
.endm

/* For MOV.I with immediate A, [rbx+4] is the known dispatch encoding. */
.macro fast_copy_imm n,other,head,tail,opc
    mov [r9],r10d
    mov word ptr [r9+4],\opc
    copied_next \other,\head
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
    mov [r13+\tail],rbx
    advance \tail
    mov [r13+\tail],r8
    advance \tail
    dispatch \n,\other,\head
4:
    sub rbx,6
    jmp split\n
5:
    queue_dispatch \n,\other,\head,\tail,1
.endm

.macro decode_operands n
decode\n:
    movzx eax,word ptr [rbx+4]  /* fetch only kept the handler address */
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
    queue_dispatch \n,\other,\otherhead,\tail
done\n:
    load_target \other,\otherhead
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
    mov [r13+\tail],rbx
    advance \tail
#ifdef VARIABLE_PROCS
    mov ecx,[rsp+limit]
    cmp [rsp+80+4*\n],ecx
#else
    cmp dword ptr [rsp+80+4*\n],DUEL_PROCS
#endif
    jae 2f
    inc dword ptr [rsp+80+4*\n]
    mov [r13+\tail],r8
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
wrapskip\n:
    sub rbx,12          /* the core may hold a single cell */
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
begin:
    load_target 0,r14
    jmp fetch0
warrior 0,1,rdi,r15
warrior 1,0,r14,rsi
tie:
    mov eax,-1
finish:
    .irp reg,r14,r15,rdi,rsi
        add \reg,r13
    .endr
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
