; SYNTON+ (16 KB bank 0) additions.  These use the space freed by moving the
; font to bank 1.  The 8 KB image does not include this file.

; 0> ( n -- flag )
P_0GT:
        RST $18
        LD A,D
        OR A
        JR NZ, p0gt_false
        LD A,E
        OR A
        JR Z, p0gt_false
        LD DE,1
        RST $10
        JP NEXT
p0gt_false:
        LD DE,0
        RST $10
        JP NEXT

; VIS: clear the invisible-mode flag.
P_VIS:
        LD HL,FLAGS
        RES 4,(HL)
        JP NEXT

; ASCII / RETYPE: no-ops (output is already ASCII; RETYPE is cosmetic).
P_ASCII:
        JP NEXT
P_RETYPE:
        JP NEXT

; IN ( port -- byte )
P_IN:
        RST $18
        LD C,E
        LD B,D
        IN A,(C)
        LD E,A
        LD D,0
        RST $10
        JP NEXT

; OUT ( byte port -- )
P_OUT:
        RST $18
        LD C,E
        LD B,D
        RST $18
        LD A,E
        OUT (C),A
        JP NEXT

; DNEGATE ( d -- -d )
P_DNEGATE:
        RST $18
        LD (T2),DE              ; high
        CALL pophl              ; low
        LD A,H
        CPL
        LD H,A
        LD A,L
        CPL
        LD L,A
        INC HL
        LD (T0),HL              ; negated low
        LD A,H
        OR L
        JR NZ, dneg_hi
        LD HL,(T2)
        INC HL
        LD (T2),HL
dneg_hi:
        LD HL,(T2)
        LD A,H
        CPL
        LD H,A
        LD A,L
        CPL
        LD L,A
        LD (T2),HL
        LD HL,(T0)
        CALL pushhl
        LD HL,(T2)
        CALL pushhl
        JP NEXT

; MON: enter the bank-1 monitor.  $0030 is patched in the 16 KB build to
; switch banks and continue at $0034 in bank 1.
P_MON:
        JP $0030
