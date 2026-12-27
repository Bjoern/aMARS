/* General round-robin scheduler. r14 is the current w_t, rsi its tail.
   The queue ring keeps its original size even after eliminations.
   ebp counts remaining instructions across all surviving warriors. */
turn:
    mov rdi,[r14+8]
    mov rsi,[r14]
    mov rbx,[rdi]
    advance rdi
    mov [r14+8],rdi
    movzx eax,word ptr [rbx+4]
    movzx ecx,word ptr [rbx+2]
    address r9,rbx
    decode_operands 0

copy0:
    movzx ecx,word ptr [r8+4]
    mov [r9],r10d
    mov [r9+4],cx
    jmp next0
skip0:
    add rbx,6
    cmp rbx,r12
    jb next0
    wrap_ip
next0:
    add rbx,6
    cmp rbx,r12
    jb enqueue
    wrap_ip
    jmp enqueue
split0:
    add rbx,6
    cmp rbx,r12
    jb 1f
    wrap_ip
1:
    mov eax,[rsp+limit]
    cmp [r14+16],eax
    jae enqueue
    inc dword ptr [r14+16]
    mov [rsi],rbx
    advance rsi
jump0:
    mov rbx,r8
enqueue:
    mov [rsi],rbx
    advance rsi
    mov [r14],rsi
rotate:
    mov r14,[r14+24]
    dec ebp
    jnz turn
complete:
    mov eax,[rsp+alive]
    jmp restore
die0:
    dec dword ptr [r14+16]
    jnz rotate
    mov rcx,[r14+24]
    mov rdx,[r14+32]
    mov [rdx+24],rcx
    mov [rcx+32],rdx
    mov rax,[rsp+deaths]
    mov ecx,[r14+40]
    mov [rax],ecx
    add qword ptr [rsp+deaths],4
    /* Remove this warrior's future turns before consuming this turn. */
    mov eax,ebp
    xor edx,edx
    div dword ptr [rsp+alive]
    sub ebp,eax
    dec dword ptr [rsp+alive]
    cmp dword ptr [rsp+alive],1
    ja rotate
    jmp complete

    handlers 0
restore:
