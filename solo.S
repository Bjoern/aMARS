/* Instrumented one-warrior engine. Reuse duel.S's ABI, operand helpers,
   P-space and instruction handlers. The flags have the same stride as core:
   each mark is a single store at [cell + bias] without dividing by eight.
   Four byte lanes per cell track exec, read, write and inc/dec. */
#define RUNTIME_SIZE
#define SOLO
#define duel solo
.intel_syntax noprefix
.equ solo_cycles,80
.equ solo_nprocs,84
.equ flags_ptr,136
.equ trace_ptr,144
.equ loaded_len,168
.macro solo_init
    mov [rsp+war_tab],r8
    mov [rsp+solo_cycles],ebp
    mov dword ptr [rsp+solo_nprocs],1
    mov rdi,[r8+8]
    mov rsi,[r8]
    mov r15,[rsp+flags_ptr]
    sub r15,r12
    add r15,[rsp+core_bytes]
    xor r14d,r14d
    mov rcx,[rsp+trace_ptr]
    mov dword ptr [rcx+12],1
    jmp turn
.endm
#include "duel.S"
