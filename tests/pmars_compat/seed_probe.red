;redcode-94
;name Placement probe
;assert CORESIZE == 80
; Bomb the idle opponent at offset 5. After a win, die on the next
; round so the order of the placements matters even in exact mode.
        ldp.ab #0, flag
        sne.b  flag, #1
flag    dat    0, 0
        mov.i  flag, -8
        jmp    0
end
