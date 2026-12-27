/* Windows x64, GNU as. Two independent fetch/dispatch sites so the
   branch predictor sees each warrior's stream separately.
   rcx = core end, rdx = queue end, r8 = warrior table, r9d = cycles (negative permits early ties).
   Returns -1 on tie or the id of the eliminated warrior. */
.intel_syntax noprefix
/* Also visible in the assembler-generated arithmetic handlers. */
.equ core_cells,DUEL_CORE
.text
.global duel
.seh_proc duel
duel:
.irp reg,rbx,rbp,rdi,rsi,r12,r13,r14,r15
    push \reg
    .seh_pushreg \reg
.endr
    .seh_endprologue
    mov r12,rcx
    mov r13,rdx
    mov ebp,r9d
    mov dword ptr [rsp+88],0
    test ebp,ebp
    jns 1f
    neg ebp
#if 2 * DUEL_PROCS >= DUEL_CORE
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

/* Check only at a queue head wrap, before committing the dequeue.
   This adds no instructions to the ordinary non-wrapping path. In
   small-process hills a wrap can happen every few turns, so skip
   the scan unless its interval scales with the size of the core. */
.macro check_survival head
#if 2 * DUEL_PROCS >= DUEL_CORE
    cmp dword ptr [rsp+88],0
    je .Lcontinue\@
    /* Recheck the last DAT, DIV or MOD. MOV.I may have replaced it,
       so only a fresh full scan can prove a tie. */
    mov rdx,[rsp+96]
    movzx eax,word ptr [rdx+4]
    sub eax,512
    cmp eax,13*512
    jae .Lcontinue\@
    lea rdx,[r12-6*DUEL_CORE]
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
    .text 1
.Lwrap\@:
    .ifc \ptr,r14
        check_survival \ptr
    .endif
    .ifc \ptr,rdi
        check_survival \ptr
    .endif
    sub \ptr,(8*(2*DUEL_PROCS+1))
    jmp .Lresume\@
    .text 0
.endm

/* ecx holds a cell offset. Core cells occupy six bytes. */
.macro address dst,base
    lea ecx,[rcx+rcx*2]
    lea \dst,[\base+rcx*2]
    lea rcx,[\dst-(6*DUEL_CORE)]
    cmp \dst,r12
    cmovae \dst,rcx
.endm

.macro decrement ptr,offset
    sub word ptr [\ptr+\offset],1
    jnc 1f
    mov word ptr [\ptr+\offset],(DUEL_CORE-1)
1:
.endm

/* Cache the effective operand before postincrement, even on alias. */
.macro operand id,dst,val
    lea rdx,[rip+table\id]
    jmp [rdx+rcx*8]
.section .rdata,"dr"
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
    decrement \dst,0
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
    cmp word ptr [rdx],DUEL_CORE
    jne ready\id
    mov word ptr [rdx],0
    jmp ready\id
bpre\id:
    decrement \dst,2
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
    cmp word ptr [rdx],DUEL_CORE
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
    cmp word ptr [rdx],DUEL_CORE
    je .Lreset\@
.Lafter\@:
    .text 1
.Lreset\@:
    mov word ptr [rdx],0
    jmp .Lafter\@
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

.macro fast_split n,other,head,tail
    /* Reuse the full SPL implementation when early ties are possible. */
    add rbx,6
    cmp rbx,r12
    je 4f
    cmp ebp,DUEL_PROCS
    jb 4f
    cmp dword ptr [rsp+80+4*\n],DUEL_PROCS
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
    sub rbx,(6*DUEL_CORE)
    jmp enqueue\n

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

split\n:
    add rbx,6
    cmp rbx,r12
    jb 1f
    sub rbx,(6*DUEL_CORE)
1:
    cmp dword ptr [rsp+80+4*\n],DUEL_PROCS
    jae enqueue\n
    inc dword ptr [rsp+80+4*\n]
    mov [\tail],rbx
    advance \tail
    mov [\tail],r8
    advance \tail
    /* Both warriors have at most ebp turns left. Without STP, a
       guaranteed tie preserves all persistent state. */
    cmp ebp,DUEL_PROCS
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
    sub rbx,(6*DUEL_CORE)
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
.include "fast.inc"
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
.irp reg,r15,r14,r13,r12,rsi,rdi,rbp,rbx
    pop \reg
.endr
    ret
.text 1
.seh_endproc
.text 0
