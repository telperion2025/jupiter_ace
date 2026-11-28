; SYNTON M1 self-test blob
; Assembles with tools/asm.py and executes on z80/core.py in the tests.
; Not a ROM image: build with  --size 0.

        ORG $0000
        DI
        LD SP,$9000

        LD HL,$8000
        LD BC,8
fill:   LD (HL),$AA
        INC HL
        DEC BC
        LD A,B
        OR C
        JR NZ,fill

        LD IX,$8000
        LD A,(IX+0)
        CP $AA
        JP NZ,fail

        LD B,0
sum:    ADD A,B
        DJNZ sum
        JP ok

fail:   LD A,$FF
ok:     HALT
