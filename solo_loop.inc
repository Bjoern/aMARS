/* r14d counts writes including repeat accesses. r15 biases a core
   pointer to its corresponding trace record. */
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
.macro mark_read ptr
    or byte ptr [r15+\ptr+1],1
.endm
.macro mark_update ptr
    or word ptr [r15+\ptr+2],0x101
    inc r14d
.endm
.macro trace_write mask=0
    .if \mask
        test r10d,\mask
        jz .Lno_write\@
    .endif
    or byte ptr [r15+r9+2],1
    inc r14d
.Lno_write\@:
.endm

.p2align 5
turn:
    mov rbx,[rdi]
    advance rdi
    movzx eax,word ptr [rbx+4]
    movzx ecx,word ptr [rbx+2]
    or byte ptr [r15+rbx],1
    address r9,rbx
    lea rdx,[rip+trace_table]
    jmp [rdx+rax*8]

copy0:
    trace_write
    mov [r9],r10
    jmp next0
skip0:
    add rbx,8
    cmp rbx,r12
    jb next0
    wrap_ip
next0:
    add rbx,8
    cmp rbx,r12
    jb enqueue
    wrap_ip
    jmp enqueue
split0:
    add rbx,8
    cmp rbx,r12
    jb 1f
    wrap_ip
1:
    mov eax,[rsp+solo_nprocs]
    cmp eax,[rsp+limit]
    jae enqueue
    inc eax
    mov [rsp+solo_nprocs],eax
    mov rcx,[rsp+trace_ptr]
    inc dword ptr [rcx+16]
    cmp eax,[rcx+12]
    jbe 2f
    mov [rcx+12],eax
2:
    mov [rsi],rbx
    advance rsi
jump0:
    mov rbx,r8
enqueue:
    mov [rsi],rbx
    advance rsi
    dec ebp
    jnz turn
    jmp complete
die0:
    dec dword ptr [rsp+solo_nprocs]
    jnz 1f
    dec ebp
    jmp complete
1:
    dec ebp
    jnz turn
    jmp complete

.include "trace.inc"
    handlers 0

complete:
    mov rcx,[rsp+war_tab]
    mov [rcx],rsi
    mov [rcx+8],rdi
    mov eax,[rsp+solo_nprocs]
    mov [rcx+16],eax
    mov r8,[rsp+trace_ptr]
    mov [r8+8],eax
    test eax,eax
    setnz byte ptr [r8+4]
    mov eax,[rsp+solo_cycles]
    sub eax,ebp
    mov [r8],eax
    mov [r8+40],r14d

    /* Sum four lanes of two cells at once with baseline SSE2. Sector k ends at
       ceil((k+1)*cells/64). Empty sectors are possible for tiny cores. */
    mov rsi,[rsp+flags_ptr]
    mov rdi,rsi
    mov r9d,[rsp+cells]
    mov r10d,63
    mov r11d,64
    xor ebx,ebx
    pxor xmm5,xmm5
    pxor xmm4,xmm4
    pxor xmm3,xmm3
    pcmpeqw xmm2,xmm2
    psrlw xmm2,15
sector:
    add r10d,r9d
    mov eax,r10d
    shr eax,6
    lea rdx,[rdi+rax*8]
    pxor xmm1,xmm1
    lea rax,[rdx-8]
    cmp rsi,rax
    jae last_cell
cell_pair:
    movdqu xmm0,[rsi]
    add rsi,16
    pshufd xmm0,xmm0,0x08
    punpcklbw xmm0,xmm5
    paddw xmm1,xmm0
    cmp rsi,rax
    jb cell_pair
    pshufd xmm0,xmm1,0xee
    paddw xmm1,xmm0
last_cell:
    cmp rsi,rdx
    jae sector_done
    movd xmm0,[rsi]
    add rsi,8
    punpcklbw xmm0,xmm5
    paddw xmm1,xmm0
sector_done:
    paddw xmm4,xmm1
    pcmpeqw xmm1,xmm5
    pandn xmm1,xmm2
    paddw xmm3,xmm1
    movq rax,xmm1
    test rax,rax
    setnz al
    movzx eax,al
    add ebx,eax
    dec r11d
    jnz sector
    mov [r8+56],ebx
    punpcklwd xmm4,xmm5
    movdqu [r8+20],xmm4
    punpcklwd xmm3,xmm5
    pshufd xmm3,xmm3,0xc6
    movq [r8+44],xmm3
    psrldq xmm3,8
    movd [r8+52],xmm3
    /* External writes exclude distinct destinations in the loaded prefix. */
    mov ecx,[rsp+loaded_len]
    mov eax,[r8+28]
prefix:
    movzx edx,byte ptr [rdi+2]
    add rdi,8
    sub eax,edx
    dec ecx
    jnz prefix
    mov [r8+36],eax
