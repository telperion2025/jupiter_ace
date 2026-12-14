; ---------------------------------------------------------------------------
; ENGVARS - the engine's RAM (engine.asm), past the tape image; START clears
; it.  Original work (MIT).
        ALIGN 256
USQL:   DS 1024                 ; USQL, USQH = USQL+512
SQL:    DS 1024                 ; SQL, SQH, NSQL, NSQH pages
VPG:    DS 256                  ; VIS +0, VF +32, VXS +64, VYS +96,
VF      EQU VPG+32              ;   VXH +192, VYH +224
TICKS:  DS 2
MAXG:   DS 1                    ; per second: MAXG, LOSTM, TORNM;
LOSTM:  DS 1                    ; per scene, 3 bytes on: MAXGA, LOSTA,
TORNM:  DS 1                    ; TORNA (see MAX2)
MAXGA:  DS 1
LOSTA:  DS 1
TORNA:  DS 1
RFL:    DS 1
NU:     DS 2
MAT7T:  DS 9
ROWP:   DS 2
NV:     DS 1
NE:     DS 1
NF:     DS 1
VERTS:  DS 2
FACES:  DS 2
EDGES:  DS 2
SSH:    DS 1
TSH:    DS 1
KSH:    DS 1
KSHB:   DS 1
CURSL:  DS 1
PRED:   DS 3
C7:     DS 3
CS0:    DS 2
CS1:    DS 2
CS2:    DS 2
DOTV:   DS 2
EV1:    DS 1
EV2:    DS 1
CV:     DS 1
CXW:    DS 2                    ; CXW, CYW, CZW and CXW2, CYW2, CZW2
CYW:    DS 2                    ; must stay in this order
CZW:    DS 2
CXW2:   DS 2
CYW2:   DS 2
CZW2:   DS 2
XSUM:   DS 2
CM:     DS 1
MIRR:   DS 2
SGN:    DS 1
SXW:    DS 2
PQH:    DS 1
PQT:    DS 1
CLX0:   DS 2                    ; CLX0, CLY0, CLX1, CLY1: in this order
CLY0:   DS 2
CLX1:   DS 2
CLY1:   DS 2
LX0:    DS 1                    ; LX0, LY0 and LX1, LY1 are word pairs
LY0:    DS 1
LX1:    DS 1
LY1:    DS 1
ADX:    DS 1
ADY:    DS 1
DYS:    DS 1
BBX0:   DS 1
BBY0:   DS 1
BBX1:   DS 1
BBY1:   DS 1
CX0:    DS 1
CWID:   DS 1
CY:     DS 1
CY1:    DS 1
NEWCNT: DS 1
OLDCNT: DS 1
LOSTF:  DS 1
POOLPTR: DS 2
VZB:    DS 1
ZE:     DS 1
RTV:    DS 1
NEWLP:  DS 2
OLDLP:  DS 2
LISTA:  DS 64*3
LISTB:  DS 64*3
        ALIGN 256
BUF:    DS WINW*WINH*8
