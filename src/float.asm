; SPDX-License-Identifier: MIT
; Copyright (c) 2026 Andrew Christison
;
; SYNTON+ floating point (bank 1, assembled at $0800).
;
; A float is four bytes, stock-compatible:
;
;       [exponent+sign] [BCD d1d2] [BCD d3d4] [BCD d5d6]
;
; value = 0.d1d2d3d4d5d6 * 10^(exp&$7F-$40), negative when bit 7 is set.
; Zero is four zero bytes.
;
; The package runs entirely in bank 1.  Bank-0 wrappers load the entry
; address into HL and jump to the RAM trampoline at $2704:
;
;       $2704: LD A,1 / OUT ($1F),A / JP (HL)
;       $2709: XOR A / OUT ($1F),A / JP NEXT
;
; so a word entry ends with JP FPTRET.  The routines touch RAM only (data
; stack at SPARE, screen pointer at SCRPOS); no bank-0 code is called.

        INCLUDE "../build/float_env.asm"

        ORG $0800

SPARE   EQU $3C3B
SCRPOS  EQU $3C1C
FPTRET  EQU $02FD           ; bank-1 stub: XOR A / OUT / JP NEXT

; --- scratch ---------------------------------------------------------------
FA      EQU $2720           ; operand a (E,M0,M1,M2)
FB      EQU $2724           ; operand b
FD      EQU $2728           ; result
DA      EQU $272C           ; a mantissa, 6 digits MSB first
DB      EQU $2732           ; b mantissa
DP      EQU $2738           ; 12-digit product / quotient / dividend
DR      EQU $2744           ; 12-digit result or 7-digit remainder
FK      EQU $270E           ; biased exponent
FK2     EQU $270F           ; sign byte / print flag
FKD     EQU $270D           ; scratch digit / count

; ---------------------------------------------------------------------------
; entry points
; ---------------------------------------------------------------------------
F_ADD:
        LD HL,FB
        CALL POPF
        LD HL,FA
        CALL POPF
        CALL FADD
        CALL PUSHF
        JP FPTRET

F_SUB:
        LD HL,FB
        CALL POPF
        CALL NEGB
        LD HL,FA
        CALL POPF
        CALL FADD
        CALL PUSHF
        JP FPTRET

F_MUL:
        LD HL,FB
        CALL POPF
        LD HL,FA
        CALL POPF
        CALL FMUL
        CALL PUSHF
        JP FPTRET

F_DIV:
        LD HL,FB
        CALL POPF
        LD HL,FA
        CALL POPF
        CALL FDIV
        CALL PUSHF
        JP FPTRET

F_NEG:
        LD HL,FA
        CALL POPF
        CALL NEGA
        LD HL,FA
        LD DE,FD
        LD BC,4
        LDIR
        CALL PUSHF
        JP FPTRET

F_INT:
        LD HL,FA
        CALL POPF
        CALL FINT
        LD D,H
        LD E,L
        CALL PUSHDE
        JP FPTRET

F_UFLOAT:
        CALL POPDE
        CALL FUFOAT
        CALL PUSHF
        JP FPTRET

F_DOT:
        LD HL,FA
        CALL POPF
        CALL FDOT
        JP FPTRET

; ---------------------------------------------------------------------------
; data-stack helpers (mirror the bank-0 restarts)
; ---------------------------------------------------------------------------
POPDE:
        LD HL,(SPARE)
        DEC HL
        LD D,(HL)
        DEC HL
        LD E,(HL)
        LD (SPARE),HL
        RET

PUSHDE:
        LD HL,(SPARE)
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        LD (SPARE),HL
        RET

; HL = float base.  Stock stack order is [M2][M1][M0][E]: the top cell
; holds M0 in its low byte and the exponent in its high byte.
POPF:
        PUSH HL
        CALL POPDE              ; top cell: M0 | E<<8
        POP HL
        LD A,D
        LD (HL),A               ; E
        INC HL
        LD A,E
        LD (HL),A               ; M0
        PUSH HL
        CALL POPDE              ; next cell: M2 | M1<<8
        POP HL
        INC HL
        LD A,D
        LD (HL),A               ; M1
        INC HL
        LD A,E
        LD (HL),A               ; M2
        RET

PUSHF:
        LD A,(FD+3)             ; M2
        LD E,A
        LD A,(FD+2)             ; M1
        LD D,A
        CALL PUSHDE
        LD A,(FD+1)             ; M0
        LD E,A
        LD A,(FD+0)             ; E
        LD D,A
        CALL PUSHDE
        RET

; ---------------------------------------------------------------------------
; small helpers
; ---------------------------------------------------------------------------
; HL -> three bytes; Z if all zero
ISZERO3:
        LD A,(HL)
        INC HL
        OR (HL)
        INC HL
        OR (HL)
        RET

ZEROFD:
        XOR A
        LD (FD+0),A
        LD (FD+1),A
        LD (FD+2),A
        LD (FD+3),A
        RET

; negate FA in place when its mantissa is non-zero
NEGA:
        PUSH HL
        LD HL,FA+1
        CALL ISZERO3
        POP HL
        RET Z
        LD A,(FA+0)
        XOR $80
        LD (FA+0),A
        RET

; negate FB in place
NEGB:
        PUSH HL
        LD HL,FB+1
        CALL ISZERO3
        POP HL
        RET Z
        LD A,(FB+0)
        XOR $80
        LD (FB+0),A
        RET

; ---------------------------------------------------------------------------
; packed BCD mantissa shifts (HL -> three bytes)
; SHL1: multiply by ten, returns the leading digit in A
; SHR1: divide by ten (drops the last digit)
; Both preserve BC, DE and HL.
; ---------------------------------------------------------------------------
SHL1:
        PUSH BC
        PUSH DE
        LD A,(HL)
        LD B,A
        INC HL
        LD A,(HL)
        LD C,A
        INC HL
        LD A,(HL)
        LD E,A
        AND $0F
        RLCA
        RLCA
        RLCA
        RLCA
        LD (HL),A
        DEC HL
        LD A,C
        AND $0F
        RLCA
        RLCA
        RLCA
        RLCA
        LD D,A
        LD A,E
        SRL A
        SRL A
        SRL A
        SRL A
        OR D
        LD (HL),A
        DEC HL
        LD A,B
        AND $0F
        RLCA
        RLCA
        RLCA
        RLCA
        LD D,A
        LD A,C
        SRL A
        SRL A
        SRL A
        SRL A
        OR D
        LD (HL),A
        LD A,B
        SRL A
        SRL A
        SRL A
        SRL A
        POP DE
        POP BC
        RET

SHR1:
        PUSH BC
        PUSH DE
        LD A,(HL)
        LD B,A
        INC HL
        LD A,(HL)
        LD C,A
        INC HL
        LD A,(HL)
        LD E,A
        LD A,C
        AND $0F
        RLCA
        RLCA
        RLCA
        RLCA
        LD D,A
        LD A,E
        SRL A
        SRL A
        SRL A
        SRL A
        OR D
        LD (HL),A
        DEC HL
        LD A,B
        AND $0F
        RLCA
        RLCA
        RLCA
        RLCA
        LD D,A
        LD A,C
        SRL A
        SRL A
        SRL A
        SRL A
        OR D
        LD (HL),A
        DEC HL
        LD A,B
        SRL A
        SRL A
        SRL A
        SRL A
        LD (HL),A
        POP DE
        POP BC
        RET

; ---------------------------------------------------------------------------
; packed mantissa <-> six digits (MSB first) at DE
; ---------------------------------------------------------------------------
UNPACK:
        LD B,6
UN_L:
        CALL SHL1
        LD (DE),A
        INC DE
        DJNZ UN_L
        RET

; HL = digits (MSB first), DE = packed destination
PACK:
        XOR A
        LD (DE),A
        INC DE
        LD (DE),A
        INC DE
        LD (DE),A
        DEC DE
        DEC DE
        LD B,6
PK_L:
        PUSH BC
        PUSH DE
        PUSH HL
        LD H,D
        LD L,E
        CALL SHL1
        POP HL
        POP DE
        POP BC
        LD A,(HL)
        PUSH HL
        LD H,D
        LD L,E
        INC HL
        INC HL
        ADD A,(HL)
        LD (HL),A
        POP HL
        INC HL
        DJNZ PK_L
        RET

; ---------------------------------------------------------------------------
; exponent alignment (shifts the packed mantissas in FA/FB)
; ---------------------------------------------------------------------------
ALIGN:
        LD A,(FA+0)
        AND $7F
        LD C,A
        LD A,(FB+0)
        AND $7F
        LD B,A
        LD A,C
        CP B
        RET Z
        JR C, AL_BGT
        SUB B
        LD B,A
        CP 6
        JR NC, AL_FBZ
        LD HL,FB+1
AL_FBL:
        CALL SHR1
        LD A,(FB+0)
        AND $7F
        INC A
        LD C,A
        LD A,(FB+0)
        AND $80
        OR C
        LD (FB+0),A
        DJNZ AL_FBL
        RET
AL_FBZ:
        XOR A
        LD (FB+1),A
        LD (FB+2),A
        LD (FB+3),A
        LD A,(FA+0)
        LD (FB+0),A
        RET
AL_BGT:
        LD A,B
        SUB C
        LD B,A
        CP 6
        JR NC, AL_FAZ
        LD HL,FA+1
AL_FAL:
        CALL SHR1
        LD A,(FA+0)
        AND $7F
        INC A
        LD C,A
        LD A,(FA+0)
        AND $80
        OR C
        LD (FA+0),A
        DJNZ AL_FAL
        RET
AL_FAZ:
        XOR A
        LD (FA+1),A
        LD (FA+2),A
        LD (FA+3),A
        LD A,(FB+0)
        LD (FA+0),A
        RET

; ---------------------------------------------------------------------------
; F+ core: FA, FB -> FD
; ---------------------------------------------------------------------------
FADD:
        LD HL,FA+1
        CALL ISZERO3
        JR Z, FADD_B
        LD HL,FB+1
        CALL ISZERO3
        JR Z, FADD_A
        CALL ALIGN
        LD HL,FA+1
        CALL ISZERO3
        JR Z, FADD_B
        LD HL,FB+1
        CALL ISZERO3
        JR Z, FADD_A
        LD HL,FA+1
        LD DE,DA
        CALL UNPACK
        LD HL,FB+1
        LD DE,DB
        CALL UNPACK
        LD A,(FA+0)
        AND $7F
        LD (FK),A
        LD A,(FA+0)
        AND $80
        LD (FK2),A
        LD A,(FB+0)
        LD C,A
        LD A,(FA+0)
        XOR C
        AND $80
        JR NZ, FADD_SB
        CALL ADDAB
        JP NORM_DR
FADD_SB:
        CALL CMPAB
        JR C, FADD_BM
        CALL SUBAB
        JP NORM_DR
FADD_BM:
        LD A,(FB+0)
        AND $80
        LD (FK2),A
        CALL SUBBA
        JP NORM_DR
FADD_A:
        LD HL,FA
        LD DE,FD
        LD BC,4
        LDIR
        RET
FADD_B:
        LD HL,FB
        LD DE,FD
        LD BC,4
        LDIR
        RET

; carry set when DA < DB
CMPAB:
        LD HL,DA
        LD DE,DB
        LD B,6
CMPL:
        LD A,(DE)
        LD C,A
        LD A,(HL)
        CP C
        JR NZ, CMPD
        INC HL
        INC DE
        DJNZ CMPL
        RET
CMPD:
        RET

; DR = DA + DB (7 digits: DR[0] carry, DR[1..6] sum)
ADDAB:
        LD HL,DB
        LD DE,DR+1
        LD BC,6
        LDIR
        XOR A
        LD (DR),A
        LD HL,DA+5
        LD DE,DR+6
        LD B,6
        OR A
AD_L:
        LD A,(DE)
        ADC A,(HL)
        CP 10
        JR C, AD_S
        SUB 10
        SCF
        LD (DE),A
        JR AD_N
AD_S:
        OR A
        LD (DE),A
AD_N:
        DEC HL
        DEC DE
        DJNZ AD_L
        LD A,0
        ADC A,0
        LD (DR),A
        RET

; DR = DA - DB (assumes DA >= DB)
SUBAB:
        LD HL,DA
        LD DE,DR+1
        LD BC,6
        LDIR
        XOR A
        LD (DR),A
        LD HL,DB+5
        LD DE,DR+6
        LD B,6
        OR A
SB_L:
        LD A,(DE)
        SBC A,(HL)
        JR NC, SB_S
        ADD A,10
        SCF
SB_S:
        LD (DE),A
        DEC HL
        DEC DE
        DJNZ SB_L
        RET

; DR = DB - DA
SUBBA:
        LD HL,DB
        LD DE,DR+1
        LD BC,6
        LDIR
        XOR A
        LD (DR),A
        LD HL,DA+5
        LD DE,DR+6
        LD B,6
        OR A
SBB_L:
        LD A,(DE)
        SBC A,(HL)
        JR NC, SBB_S
        ADD A,10
        SCF
SBB_S:
        LD (DE),A
        DEC HL
        DEC DE
        DJNZ SBB_L
        RET

; ---------------------------------------------------------------------------
; normalise DR -> FD (base exponent FK, sign FK2)
; ---------------------------------------------------------------------------
NORM_DR:
        LD A,(DR)
        OR A
        JR Z, NR_NC
        LD A,(FK)
        INC A
        LD (FK),A
        LD HL,DR
        JR NR_COPY
NR_NC:
        LD HL,DR+1
        LD C,0
NR_SC:
        LD A,(HL)
        OR A
        JR NZ, NR_FND
        INC HL
        INC C
        LD A,C
        CP 6
        JR NZ, NR_SC
        JP NR_ZERO
NR_FND:
        LD A,(FK)
        SUB C
        JR C, NR_ZERO
        JR Z, NR_ZERO
        LD (FK),A
NR_COPY:
        LD B,6
        LD DE,DA
NR_CPL:
        LD A,(HL)
        LD (DE),A
        INC HL
        INC DE
        DJNZ NR_CPL
        LD HL,DA
        LD DE,FD+1
        CALL PACK
        LD A,(FK)
        LD B,A
        LD A,(FK2)
        OR B
        LD (FD+0),A
        RET
NR_ZERO:
        CALL ZEROFD
        RET

; normalise DP (12 digits) -> FD
NORM_DP:
        LD HL,DP
        LD C,0
        LD B,12
ND_SC:
        LD A,(HL)
        OR A
        JR NZ, ND_FND
        INC HL
        INC C
        DJNZ ND_SC
        JR NR_ZERO
ND_FND:
        LD A,(FK)
        SUB C
        JR C, NR_ZERO
        JR Z, NR_ZERO
        LD (FK),A
        ; copy six digits, padding past DP+11 with zero
        LD A,(DP+12) & $FF
        SUB L
        LD (FKD),A
        LD B,A
        LD DE,DA
ND_CP:
        LD A,(HL)
        LD (DE),A
        INC HL
        INC DE
        DJNZ ND_CP
        LD A,6
        LD B,A
        LD A,(FKD)
        LD C,A
        LD A,6
        SUB C
        JR Z, ND_PK
        JR C, ND_PK
        LD B,A
        XOR A
ND_CZ:
        LD (DE),A
        INC DE
        DJNZ ND_CZ
ND_PK:
        LD HL,DA
        LD DE,FD+1
        CALL PACK
        LD A,(FK)
        LD B,A
        LD A,(FK2)
        OR B
        LD (FD+0),A
        RET

; ---------------------------------------------------------------------------
; F* core
; ---------------------------------------------------------------------------
FMUL:
        LD HL,FA+1
        CALL ISZERO3
        JP Z, NR_ZERO
        LD HL,FB+1
        CALL ISZERO3
        JP Z, NR_ZERO
        LD HL,FA+1
        LD DE,DA
        CALL UNPACK
        LD HL,FB+1
        LD DE,DB
        CALL UNPACK
        ; DP = 0
        LD HL,DP
        LD B,12
        XOR A
FM_ZL:
        LD (HL),A
        INC HL
        DJNZ FM_ZL
        ; exponent and sign
        LD A,(FB+0)
        LD C,A
        LD A,(FA+0)
        XOR C
        AND $80
        LD (FK2),A
        LD A,(FA+0)
        AND $7F
        LD B,A
        LD A,(FB+0)
        AND $7F
        ADD A,B
        SUB $40
        JR C, FM_ECLAMP
        OR A
        JR Z, FM_ECLAMP
        CP $80
        JR C, FM_E1
        LD A,$7F
        JR FM_E1
FM_ECLAMP:
        LD A,1
FM_E1:
        LD (FK),A
        ; i = 0..5
        LD C,0
FM_OUT:
        LD H,0
        LD L,C
        LD DE,DB
        ADD HL,DE
        LD A,(HL)
        LD (FKD),A
        ; T = 0 (DR[0..6])
        LD HL,DR
        LD B,7
        XOR A
FM_TZ:
        LD (HL),A
        INC HL
        DJNZ FM_TZ
        ; T += DA, d times
        LD A,(FKD)
        OR A
        JR Z, FM_ADDP
FM_DL:
        PUSH AF
        LD HL,DA+5
        LD DE,DR+6
        LD B,6
        OR A
FM_DL2:
        LD A,(DE)
        ADC A,(HL)
        CP 10
        JR C, FM_DL3
        SUB 10
        SCF
        LD (DE),A
        JR FM_DL4
FM_DL3:
        OR A
        LD (DE),A
FM_DL4:
        DEC HL
        DEC DE
        DJNZ FM_DL2
        LD A,(DR)
        ADC A,0
        LD (DR),A
        POP AF
        DEC A
        JR NZ, FM_DL
FM_ADDP:
        ; DP[i..i+6] += T[0..6]
        LD A,C
        ADD A,6
        LD L,A
        LD H,0
        LD DE,DP
        ADD HL,DE
        LD DE,DR+6
        LD B,7
        OR A
FM_AP:
        LD A,(DE)
        ADC A,(HL)
        CP 10
        JR C, FM_AP2
        SUB 10
        SCF
        LD (HL),A
        JR FM_AP3
FM_AP2:
        OR A
        LD (HL),A
FM_AP3:
        DEC HL
        DEC DE
        DJNZ FM_AP
        JR NC, FM_NOPROP
        LD B,C
        LD A,C
        OR A
        JR Z, FM_NOPROP
FM_PRL:
        LD A,(HL)
        INC A
        CP 10
        JR C, FM_PRS
        SUB 10
        LD (HL),A
        DEC HL
        DJNZ FM_PRL
        JR FM_NOPROP
FM_PRS:
        LD (HL),A
FM_NOPROP:
        INC C
        LD A,C
        CP 6
        JP NZ, FM_OUT
        JP NORM_DP

; ---------------------------------------------------------------------------
; F/ core
; ---------------------------------------------------------------------------
FDIV:
        LD HL,FA+1
        CALL ISZERO3
        JP Z, NR_ZERO
        LD HL,FB+1
        CALL ISZERO3
        JP Z, FDIV_ERR
        LD HL,FA+1
        LD DE,DA
        CALL UNPACK
        LD HL,FB+1
        LD DE,DB
        CALL UNPACK
        ; DP[0..5] = DA, DP[6..11] = 0
        LD HL,DA
        LD DE,DP
        LD BC,6
        LDIR
        LD HL,DP+6
        LD B,6
        XOR A
FD_ZL:
        LD (HL),A
        INC HL
        DJNZ FD_ZL
        ; R = 0
        LD HL,DR
        LD B,7
        XOR A
FD_RZ:
        LD (HL),A
        INC HL
        DJNZ FD_RZ
        XOR A
        LD (FK),A           ; p (CMP_RDB clobbers C)
FD_OUT:
        ; R = R*10 + DP[p]
        LD HL,DR
        LD DE,DR+1
        LD B,6
FD_SH:
        LD A,(DE)
        LD (HL),A
        INC HL
        INC DE
        DJNZ FD_SH
        LD A,(FK)
        LD E,A
        LD D,0
        LD HL,DP
        ADD HL,DE
        LD A,(HL)
        LD (DR+6),A
        XOR A
        LD (FK2),A          ; q
FD_SL:
        CALL CMP_RDB
        JR C, FD_QD
        CALL SUB_RDB
        LD A,(FK2)
        INC A
        LD (FK2),A
        JR FD_SL
FD_QD:
        LD A,(FK)
        LD E,A
        LD D,0
        LD HL,DP
        ADD HL,DE
        LD A,(FK2)
        LD (HL),A
        LD A,(FK)
        INC A
        LD (FK),A
        CP 12
        JR NZ, FD_OUT
        ; exponent and sign
        LD A,(FB+0)
        LD C,A
        LD A,(FA+0)
        XOR C
        AND $80
        LD (FK2),A
        LD A,(FA+0)
        AND $7F
        LD B,A
        LD A,(FB+0)
        AND $7F
        LD C,A
        LD A,B
        SUB C
        JR C, FD_ENEG
        ADD A,$46
        CP $80
        JR C, FD_E1
        LD A,$7F
        JR FD_E1
FD_ENEG:
        LD A,C
        SUB B                  ; eb - ea
        CP $46
        JR NC, FD_ECLAMP
        LD C,A
        LD A,$46
        SUB C
        OR A
        JR Z, FD_ECLAMP
        JR FD_E1
FD_ECLAMP:
        LD A,1
FD_E1:
        LD (FK),A
        JP NORM_DP

FDIV_ERR:
        ; switch to bank 0 (RAM trampoline) and raise ERROR 10
        LD HL,FDIV_TRAMP
        LD DE,$2710
        LD BC,16
        LDIR
        LD HL,FPDIV0
        LD ($2717),HL
        JP $2710
FDIV_TRAMP:
        DB $F5,$3E,$00,$D3,$1F,$F1,$CD,$00,$00
        DB $F5,$3E,$01,$D3,$1F,$F1,$C9

; carry set when R < DB
CMP_RDB:
        LD A,(DR)
        OR A
        JR NZ, CRDB_GE
        LD HL,DR+1
        LD DE,DB
        LD B,6
CRDB_L:
        LD A,(DE)
        LD C,A
        LD A,(HL)
        CP C
        JR NZ, CRDB_D
        INC HL
        INC DE
        DJNZ CRDB_L
        RET
CRDB_D:
        RET
CRDB_GE:
        OR A
        RET

; R[1..6] -= DB[0..5]
SUB_RDB:
        LD HL,DB+5
        LD DE,DR+6
        LD B,6
        OR A
SRD_L:
        LD A,(DE)
        SBC A,(HL)
        JR NC, SRD_S
        ADD A,10
        SCF
SRD_S:
        LD (DE),A
        DEC HL
        DEC DE
        DJNZ SRD_L
        JR NC, SRD_D
        LD HL,DR
        DEC (HL)
SRD_D:
        RET

; ---------------------------------------------------------------------------
; INT  ( f -- n )
; ---------------------------------------------------------------------------
FINT:
        LD A,(FA+0)
        AND $7F
        SUB $40
        JR C, FINT_Z
        JR Z, FINT_Z
        CP 7
        JR NC, FINT_BIG
        LD (FK2),A          ; k = 1..6
        LD HL,FA+1
        LD DE,DA
        CALL UNPACK
        ; keep the first k digits, zero the rest
        LD A,(FK2)
        LD HL,DA
        LD B,A
FI_SK:
        INC HL
        DJNZ FI_SK
        LD A,(FK2)
        LD C,A
        LD A,6
        SUB C
        LD B,A
        JR Z, FI_CONV
        XOR A
FI_ZL:
        LD (HL),A
        INC HL
        DJNZ FI_ZL
FI_CONV:
        LD A,(FK2)
        CALL DIG2BIN
        JR FINT_SIGN
FINT_BIG:
        LD (FK2),A
        LD HL,FA+1
        LD DE,DA
        CALL UNPACK
        LD A,6
        CALL DIG2BIN
        LD A,(FK2)
        SUB 6
        LD B,A
FINT_ML:
        PUSH BC
        ADD HL,HL
        LD B,H
        LD C,L
        ADD HL,HL
        ADD HL,HL
        ADD HL,BC
        POP BC
        DJNZ FINT_ML
FINT_SIGN:
        LD A,(FA+0)
        BIT 7,A
        JR Z, FINT_DONE
        LD A,H
        CPL
        LD H,A
        LD A,L
        CPL
        LD L,A
        INC HL
FINT_DONE:
        RET
FINT_Z:
        LD HL,0
        RET

; DA (six MSB-first digits) -> HL
DIG2BIN:
        LD (FKD),A
        LD HL,0
        LD DE,DA
D2B_L:
        LD A,(DE)
        LD C,A
        LD B,0
        PUSH BC
        ADD HL,HL
        LD B,H
        LD C,L
        ADD HL,HL
        ADD HL,HL
        ADD HL,BC
        POP BC
        ADD HL,BC
        INC DE
        LD A,(FKD)
        DEC A
        LD (FKD),A
        JR NZ, D2B_L
        RET

; ---------------------------------------------------------------------------
; UFLOAT  ( un -- f )
; ---------------------------------------------------------------------------
FUFOAT:
        LD A,D
        OR E
        JR NZ, UF_NZ
        CALL ZEROFD
        RET
UF_NZ:
        EX DE,HL                ; HL = value
        LD A,5
        LD (FNCNT),A            ; digit write offset from DA
        XOR A
        LD (FKD),A              ; digit count
UF_LOOP:
        LD DE,10
        LD BC,0
UF_D:
        OR A
        SBC HL,DE
        JR C, UF_DD
        INC BC
        JR UF_D
UF_DD:
        ADD HL,DE               ; HL = remainder
        LD A,L
        LD (FNE),A
        LD A,(FNCNT)
        LD L,A
        LD H,0
        LD DE,DA
        ADD HL,DE
        LD A,(FNE)
        LD (HL),A
        LD A,(FNCNT)
        DEC A
        LD (FNCNT),A
        LD A,(FKD)
        INC A
        LD (FKD),A
        LD H,B
        LD L,C                  ; quotient
        LD A,H
        OR L
        JR NZ, UF_LOOP
        ; digits occupy DA[6-C .. 5]; left-align and pad with zeros
        LD A,(FKD)
        LD (FNE),A              ; count survives LDIR here
        LD C,A
        LD A,6
        SUB C
        LD E,A
        LD D,0
        LD HL,DA
        ADD HL,DE
        PUSH HL
        LD DE,DA
        LD B,0
        LDIR
        POP HL
        LD A,(FNE)
        LD B,A
        LD A,6
        SUB B
        JR Z, UF_PACK
        LD B,A
        XOR A
UF_ZL:
        LD (DE),A
        INC DE
        DJNZ UF_ZL
UF_PACK:
        LD HL,DA
        LD DE,FD+1
        CALL PACK
        LD A,(FNE)
        ADD A,$40
        LD (FD+0),A
        RET

; ---------------------------------------------------------------------------
; F.  ( f -- )
; ---------------------------------------------------------------------------
FDOT:
        ; sign
        LD A,(FA+0)
        BIT 7,A
        JR Z, FDOT_POS
        PUSH HL
        LD HL,FA+1
        CALL ISZERO3
        POP HL
        JR Z, FDOT_POS
        LD A,'-'
        CALL FEMIT
        LD A,(FA+0)
        AND $7F
        LD (FA+0),A
FDOT_POS:
        ; zero
        PUSH HL
        LD HL,FA+1
        CALL ISZERO3
        POP HL
        JR NZ, FDOT_NZ
        LD A,'0'
        CALL FEMIT
        LD A,'.'
        CALL FEMIT
        LD A,' '
        CALL FEMIT
        RET
FDOT_NZ:
        LD A,(FA+0)
        AND $7F
        LD (FK),A
        CP $3D
        JP C, FDOT_E
        CP $4A
        JP NC, FDOT_E
        ; normal notation
        LD HL,FA+1
        LD DE,DA
        CALL UNPACK
        LD A,(FK)
        SUB $40
        LD (FK2),A          ; k (signed)
        LD C,0              ; point printed
        OR A
        JR Z, FD_N_PT0
        BIT 7,A
        JR Z, FD_N_POSK
        ; negative k: point, then -k zeros
        LD A,'.'
        CALL FEMIT
        LD A,(FK2)
        NEG
        LD B,A
FD_N_Z:
        LD A,'0'
        CALL FEMIT
        DJNZ FD_N_Z
        LD C,1
        JR FD_N_POSK
FD_N_PT0:
        LD A,'.'
        CALL FEMIT
        LD C,1
FD_N_POSK:
        ; k > 6: print all six digits, then (k-6) zeros and the point
        LD A,(FK2)
        OR A
        JP M, FD_N_LOOP
        CP 7
        JR C, FD_N_LOOP
        LD HL,DA
        LD B,6
FD_N_ALL:
        LD A,(HL)
        ADD A,'0'
        CALL FEMIT
        INC HL
        DJNZ FD_N_ALL
        LD A,(FK2)
        SUB 6
        LD B,A
FD_N_PZ:
        LD A,'0'
        CALL FEMIT
        DJNZ FD_N_PZ
        LD A,'.'
        CALL FEMIT
        JR FD_N_SP
FD_N_LOOP:
        LD HL,DA
        LD B,6
FD_NL:
        LD A,(FK2)
        OR A
        JR Z, FD_N_CHK
        JP P, FD_N_PR
FD_N_CHK:
        CALL REMAINZ
        JR Z, FD_N_DONE
FD_N_PR:
        LD A,(HL)
        ADD A,'0'
        CALL FEMIT
        INC HL
        LD A,(FK2)
        DEC A
        LD (FK2),A
        OR A
        JR NZ, FD_N_NP
        LD A,C
        OR A
        JR NZ, FD_N_NP
        PUSH HL
        LD A,'.'
        CALL FEMIT
        POP HL
        LD C,1
FD_N_NP:
        DJNZ FD_NL
FD_N_DONE:
        LD A,C
        OR A
        JR NZ, FD_N_SP
        LD A,'.'
        CALL FEMIT
FD_N_SP:
        LD A,' '
        CALL FEMIT
        RET

; Z if DB digits at HL..DA+5 are all zero
REMAINZ:
        PUSH HL
        PUSH BC
        LD A,(DA+6) & $FF
        SUB L
        LD B,A
REM_L:
        LD A,(HL)
        OR A
        JR NZ, REM_NZ
        INC HL
        DJNZ REM_L
        POP BC
        POP HL
        XOR A
        RET
REM_NZ:
        POP BC
        POP HL
        OR A
        RET

FDOT_E:
        LD HL,FA+1
        LD DE,DA
        CALL UNPACK
        LD A,(DA+0)
        ADD A,'0'
        CALL FEMIT
        LD A,'.'
        CALL FEMIT
        LD B,5
        LD HL,DA+1
FD_E_L:
        LD A,(HL)
        ADD A,'0'
        CALL FEMIT
        INC HL
        DJNZ FD_E_L
        LD A,'E'
        CALL FEMIT
        LD A,(FK)
        SUB $41
        CALL PINT
        LD A,' '
        CALL FEMIT
        RET

; ---------------------------------------------------------------------------
; small signed decimal print (A), used for the E exponent
; ---------------------------------------------------------------------------
PINT:
        BIT 7,A
        JR Z, PINT_P
        PUSH AF
        LD A,'-'
        CALL FEMIT
        POP AF
        NEG
PINT_P:
        LD C,A
        PUSH AF
        XOR A
        LD (FKD),A
        POP AF
        LD B,0
PINT_H:
        LD A,C
        SUB 100
        JR C, PINT_H2
        LD C,A
        INC B
        JR PINT_H
PINT_H2:
        LD A,B
        OR A
        JR Z, PINT_T
        ADD A,'0'
        CALL FEMIT
        LD A,1
        LD (FKD),A
PINT_T:
        LD B,0
PINT_TL:
        LD A,C
        SUB 10
        JR C, PINT_T2
        LD C,A
        INC B
        JR PINT_TL
PINT_T2:
        LD A,B
        OR A
        JR NZ, PINT_T3
        LD A,(FKD)
        OR A
        JR Z, PINT_U
PINT_T3:
        LD A,B
        ADD A,'0'
        CALL FEMIT
PINT_U:
        LD A,C
        ADD A,'0'
        CALL FEMIT
        RET

; ---------------------------------------------------------------------------
; character output to the screen pointer (RAM only)
; preserves AF, BC, DE, HL
; ---------------------------------------------------------------------------
FEMIT:
        PUSH AF
        PUSH BC
        PUSH DE
        PUSH HL
        LD HL,(SCRPOS)
        LD (HL),A
        INC HL
        LD A,H
        CP $27
        JR NZ, FEM_OK
        LD HL,$2400
FEM_OK:
        LD (SCRPOS),HL
        POP HL
        POP DE
        POP BC
        POP AF
        RET


; ---- float literal parser (called from bank 0 through $2740) --------------
BASE    EQU $3C3F
NUMF    EQU $2734
FNUM    EQU $2735
FNSIGN  EQU $2739
FNFRAC  EQU $273A
FNDIG   EQU $273B
FNK     EQU $273C
FNM     EQU $273D
FNCNT   EQU $2743
FNE     EQU $2744
FNE2    EQU $2745
; DE = token -> A=1 with FNUM set, or A=0
F_PARSE:
        ; only tokens with '.' (or E/e in base ten) are floats
        PUSH DE
        LD A,(DE)
        LD B,A
        INC DE
        XOR A
fp_scan:
        LD A,(DE)
        CP '.'
        JR Z, fp_go
        LD C,A
        LD A,(BASE)
        CP 10
        JR NZ, fp_sn
        LD A,C
        CP 'E'
        JR Z, fp_go
        CP 'e'
        JR Z, fp_go
fp_sn:
        INC DE
        DJNZ fp_scan
        POP DE
        XOR A
        RET
fp_go:
        POP DE
        XOR A
        LD (FNSIGN),A
        LD (FNFRAC),A
        LD (FNDIG),A
        LD (FNK),A
        LD (FNE2),A
        LD HL,FNM
        LD B,6
fn_clr:
        LD (HL),A
        INC HL
        DJNZ fn_clr
        LD A,(DE)
        LD (FNCNT),A
        OR A
        JP Z, fn_fail
        INC DE
        LD A,(DE)
        CP '-'
        JP NZ, fn_loop
        LD A,1
        LD (FNSIGN),A
        INC DE
        LD HL,FNCNT
        DEC (HL)
        JP Z, fn_fail
fn_loop:
        LD HL,FNCNT
        LD A,(HL)
        OR A
        JP Z, fn_done
        DEC (HL)
        LD A,(DE)
        INC DE
        CP '.'
        JP Z, fn_dot
        CP 'E'
        JP Z, fn_exp
        CP 'e'
        JP Z, fn_exp
        SUB '0'
        CP 10
        JP NC, fn_fail
        LD C,A
        LD A,(FNFRAC)
        OR A
        JP NZ, fn_frac
        LD A,(FNDIG)
        OR A
        JP NZ, fn_iadd
        LD A,C
        OR A
        JP Z, fn_loop
fn_iadd:
        LD A,(FNK)
        INC A
        LD (FNK),A
        JR fn_app
fn_frac:
        LD A,(FNDIG)
        OR A
        JP NZ, fn_app
        LD A,C
        OR A
        JP NZ, fn_app
        LD A,(FNK)
        DEC A
        LD (FNK),A
        JR fn_loop
fn_app:
        LD A,(FNDIG)
        CP 6
        JP NC, fn_loop
        PUSH DE
        LD E,A
        LD D,0
        LD HL,FNM
        ADD HL,DE
        LD (HL),C
        POP DE
        LD A,(FNDIG)
        INC A
        LD (FNDIG),A
        JR fn_loop
fn_dot:
        LD A,(FNFRAC)
        OR A
        JP NZ, fn_fail
        LD A,1
        LD (FNFRAC),A
        JR fn_loop
fn_exp:
        LD A,(BASE)
        CP 10
        JP NZ, fn_fail
        LD A,(FNCNT)
        OR A
        JP Z, fn_done
        LD A,(DE)
        CP '+'
        JP Z, fn_eplus
        CP '-'
        JP NZ, fn_edig
        LD A,1
        LD (FNE2),A
fn_eplus:
        INC DE
        LD HL,FNCNT
        DEC (HL)
        JP Z, fn_done
fn_edig:
        XOR A
        LD (FNE),A
fn_el:
        LD HL,FNCNT
        LD A,(HL)
        OR A
        JP Z, fn_edone
        DEC (HL)
        LD A,(DE)
        INC DE
        SUB '0'
        CP 10
        JP NC, fn_fail
        LD C,A
        LD A,(FNE)
        LD B,A
        ADD A,A
        ADD A,A
        ADD A,B
        ADD A,A
        ADD A,C
        LD (FNE),A
        JR fn_el
fn_edone:
        LD A,(FNE)
        LD B,A
        LD A,(FNE2)
        OR A
        JP Z, fn_epos
        LD A,(FNK)
        SUB B
        LD (FNK),A
        JR fn_done
fn_epos:
        LD A,(FNK)
        ADD A,B
        LD (FNK),A
fn_done:
        LD HL,FNM
        LD B,6
        XOR A
fn_zs:
        OR (HL)
        INC HL
        DJNZ fn_zs
        JP NZ, fn_pack
        XOR A
        LD (FNUM+0),A
        LD (FNUM+1),A
        LD (FNUM+2),A
        LD (FNUM+3),A
        LD (NUMF),A
        INC A
        LD (NUMF),A
        RET
fn_pack:
        LD A,(FNK)
        ADD A,$40
        JR Z, fn_under
        CP $80
        JR C, fn_eset
        LD A,(FNK)
        BIT 7,A
        JR NZ, fn_under
        LD A,$7F
        JR fn_eset
fn_under:
        XOR A
        LD (FNUM+0),A
        LD (FNUM+1),A
        LD (FNUM+2),A
        LD (FNUM+3),A
        LD A,1
        LD (NUMF),A
        RET
fn_eset:
        LD B,A
        LD A,(FNSIGN)
        OR A
        JR Z, fn_nosign
        LD A,B
        OR $80
        LD B,A
fn_nosign:
        ; store in stock order: M2, M1, M0, exponent
        LD A,B
        LD (FNUM+3),A
        LD HL,FNM
        LD A,(HL)
        ADD A,A
        ADD A,A
        ADD A,A
        ADD A,A
        INC HL
        OR (HL)
        LD (FNUM+2),A
        INC HL
        LD A,(HL)
        ADD A,A
        ADD A,A
        ADD A,A
        ADD A,A
        INC HL
        OR (HL)
        LD (FNUM+1),A
        INC HL
        LD A,(HL)
        ADD A,A
        ADD A,A
        ADD A,A
        ADD A,A
        INC HL
        OR (HL)
        LD (FNUM+0),A
        LD A,1
        LD (NUMF),A
        RET
fn_fail:
        XOR A
        RET


; ---------------------------------------------------------------------------
; SQRT / SIN / COS / TAN (bank 1).  They use the internal FA/FB/FD cores and
; the scratch below (tape state / pad tail, free while a float word runs).
; SIN/COS are 6-term Horner series; accuracy is best for |x| <= ~1.5.
; ---------------------------------------------------------------------------
SQ_X    EQU $2710
SQ_Z    EQU $2714
SQ_P    EQU $2718
SQ_PTR  EQU $271C
SQ_I    EQU $271E

C_ONE:   DB $41,$10,$00,$00
C_HALF:  DB $40,$50,$00,$00
SIN_COEFF:
        DB $43,$15,$60,$00      ; 156
        DB $43,$11,$00,$00      ; 110
        DB $42,$72,$00,$00      ; 72
        DB $42,$42,$00,$00      ; 42
        DB $42,$20,$00,$00      ; 20
        DB $41,$60,$00,$00      ; 6
COS_COEFF:
        DB $43,$13,$20,$00      ; 132
        DB $42,$90,$00,$00      ; 90
        DB $42,$56,$00,$00      ; 56
        DB $42,$30,$00,$00      ; 30
        DB $42,$12,$00,$00      ; 12
        DB $41,$20,$00,$00      ; 2

; HL = source, DE = destination (four bytes)
COPY4:
        LD BC,4
        LDIR
        RET

F_SQRT:
        LD HL,FA
        CALL POPF
        CALL SQRT_CORE
        CALL PUSHF
        JP FPTRET

F_SIN:
        LD HL,FA
        CALL POPF
        CALL SIN_CORE
        CALL PUSHF
        JP FPTRET

F_COS:
        LD HL,FA
        CALL POPF
        CALL COS_CORE
        CALL PUSHF
        JP FPTRET

F_TAN:
        LD HL,FA
        CALL POPF
        CALL SIN_CORE
        ; keep sin on the return stack while cos overwrites the workspace
        LD BC,(FD+0)
        PUSH BC
        LD BC,(FD+2)
        PUSH BC
        LD HL,SQ_X
        LD DE,FA
        CALL COPY4
        CALL COS_CORE
        LD HL,FD
        LD DE,FB
        CALL COPY4
        POP BC                  ; sin M1/M2
        LD A,C
        LD (FA+2),A
        LD A,B
        LD (FA+3),A
        POP BC                  ; sin E/M0
        LD A,C
        LD (FA+0),A
        LD A,B
        LD (FA+1),A
        CALL FDIV
        CALL PUSHF
        JP FPTRET

; FA = x -> FD = sqrt(x); zero for x <= 0
SQRT_CORE:
        LD HL,FA
        LD DE,SQ_X
        CALL COPY4
        LD A,(FA+0)
        AND $80
        JR NZ, sqrt_zero
        PUSH HL
        LD HL,FA+1
        CALL ISZERO3
        POP HL
        JR Z, sqrt_zero
        LD HL,C_ONE
        LD DE,SQ_Z              ; y (SQ_Z is free here)
        CALL COPY4
        LD B,12
sqrt_loop:
        PUSH BC
        LD HL,SQ_X
        LD DE,FA
        CALL COPY4
        LD HL,SQ_Z
        LD DE,FB
        CALL COPY4
        CALL FDIV               ; t = x/y
        LD HL,FD
        LD DE,FA
        CALL COPY4
        LD HL,SQ_Z
        LD DE,FB
        CALL COPY4
        CALL FADD               ; t + y
        LD HL,FD
        LD DE,FA
        CALL COPY4
        LD HL,C_HALF
        LD DE,FB
        CALL COPY4
        CALL FMUL               ; y' = (t+y)/2
        LD HL,FD
        LD DE,SQ_Z
        CALL COPY4
        POP BC
        DJNZ sqrt_loop
        LD HL,SQ_Z
        LD DE,FD
        CALL COPY4
        RET
sqrt_zero:
        CALL ZEROFD
        RET

SIN_CORE:
        LD HL,FA
        LD DE,SQ_X
        CALL COPY4
        LD HL,SIN_COEFF
        CALL POLY_CORE
        LD HL,FD
        LD DE,FB
        CALL COPY4
        LD HL,SQ_X
        LD DE,FA
        CALL COPY4
        CALL FMUL
        RET

COS_CORE:
        LD HL,FA
        LD DE,SQ_X
        CALL COPY4
        LD HL,COS_COEFF
        CALL POLY_CORE
        RET

; HL = coefficient table; FA = x -> FD = p(z), z = x*x
POLY_CORE:
        LD (SQ_PTR),HL
        LD HL,FA
        LD DE,FB
        CALL COPY4
        CALL FMUL               ; z = x*x
        LD HL,FD
        LD DE,SQ_Z
        CALL COPY4
        LD HL,C_ONE
        LD DE,SQ_P
        CALL COPY4
        LD A,6
        LD (SQ_I),A
poly_loop:
        LD HL,(SQ_PTR)
        LD DE,FB
        CALL COPY4
        LD HL,(SQ_PTR)
        LD DE,4
        ADD HL,DE
        LD (SQ_PTR),HL
        LD HL,SQ_Z
        LD DE,FA
        CALL COPY4
        CALL FDIV               ; z / c
        LD HL,FD
        LD DE,FA
        CALL COPY4
        LD HL,SQ_P
        LD DE,FB
        CALL COPY4
        CALL FMUL               ; (z/c) * p
        LD HL,FD
        LD DE,FB
        CALL COPY4
        PUSH HL
        LD HL,FB+1
        CALL ISZERO3
        POP HL
        JR Z, poly_add
        LD A,(FB+0)
        XOR $80
        LD (FB+0),A
poly_add:
        LD HL,C_ONE
        LD DE,FA
        CALL COPY4
        CALL FADD               ; p = 1 - (z/c)*p
        LD HL,FD
        LD DE,SQ_P
        CALL COPY4
        LD A,(SQ_I)
        DEC A
        LD (SQ_I),A
        JR NZ, poly_loop
        RET
