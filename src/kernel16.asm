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

; BSAVE/BLOAD: parse the name in bank 0, then run the bank-1 body.
        INCLUDE "../build/tape_syms.asm"
P_BSAVE16:
        CALL word
        LD A,(PAD)
        OR A
        JP Z, tape_err
        CALL TAPE_NAME_IN_HDR
        LD HL,F_BSAVE
        JP FP_GO
P_BLOAD16:
        CALL word
        LD A,(PAD)
        OR A
        JP Z, tape_err
        CALL TAPE_NAME_IN_REQ
        LD HL,F_BLOAD
        JP FP_GO

; ---------------------------------------------------------------------------
; Floating point (bank 1).  The bank-0 wrapper loads the bank-1 entry into
; HL and jumps to the RAM trampoline at $2704, which selects bank 1 and
; performs JP (HL).  The bank-1 routine returns through $2709 (bank 0 + NEXT).
; ---------------------------------------------------------------------------
        INCLUDE "../build/float_syms.asm"

FPTRAMP EQU $2704

; Copy the 5-byte bank-switch trampoline over the token pad and jump.  The
; pad has already been consumed when a word executes, so clobbering it here
; is safe; long tokens cannot leave stale bytes behind.
FP_GO:
        PUSH HL
        LD HL,FP_ENTER
        LD DE,FPTRAMP
        LD BC,5
        LDIR
        POP HL
        JP FPTRAMP

FP_ENTER:
        DB $3E,$01,$D3,$1F,$E9  ; LD A,1 / OUT ($1F),A / JP (HL)

; Divide-by-zero from the bank-1 float package: reset the return stack and
; raise ERROR 10 in bank 0.
FPDIV0:
        LD SP,(RAMTOP)
        RST $20
        DB 10

P_FADD:
        LD HL,F_ADD
        JP FP_GO
P_FSUB:
        LD HL,F_SUB
        JP FP_GO
P_FMUL:
        LD HL,F_MUL
        JP FP_GO
P_FDIV:
        LD HL,F_DIV
        JP FP_GO
P_FNEG:
        LD HL,F_NEG
        JP FP_GO
P_FINT:
        LD HL,F_INT
        JP FP_GO
P_UFLOAT:
        LD HL,F_UFLOAT
        JP FP_GO
P_FDOT:
        LD HL,F_DOT
        JP FP_GO
P_FSQRT:
        LD HL,F_SQRT
        JP FP_GO
P_FSIN:
        LD HL,F_SIN
        JP FP_GO
P_FCOS:
        LD HL,F_COS
        JP FP_GO
P_FTAN:
        LD HL,F_TAN
        JP FP_GO

; ---------------------------------------------------------------------------
; Floating point literals (SYNTON+).  Recognises 1.5, -0.001 and 1.5E3;
; builds the stock four-byte float in FNUM and lets the interpreter push or
; compile it.  The scratch lives in the tape header area, free at the prompt.
; ---------------------------------------------------------------------------
NUMF   EQU $2734
FNUM   EQU $2735
FNSIGN EQU $2739
FNFRAC EQU $273A
FNDIG  EQU $273B
FNK    EQU $273C
FNM    EQU $273D
FNCNT  EQU $2743
FNE    EQU $2744
FNE2   EQU $2745

; compile a float literal: F-LIT followed by the low and high cells
compile_fnum:
        LD DE,H_FLIT16
        CALL compile_cell
        LD DE,(FNUM+0)
        CALL compile_cell
        LD DE,(FNUM+2)
        CALL compile_cell
        RET

; Copy the bank0->bank1 call trampoline into the dead float workspace and
; call the bank-1 token parser.  DE = token; returns A=1 on success.
fp_parse:
        PUSH DE
        LD HL,FP_CALL_TRAMP
        LD DE,$2740
        LD BC,FP_CALL_TRAMP_END-FP_CALL_TRAMP
        LDIR
        POP DE
        JP $2740

FP_CALL_TRAMP:
        DB $F5                  ; PUSH AF
        DB $3E,$01              ; LD A,1
        DB $D3,$1F              ; OUT ($1F),A
        DB $F1                  ; POP AF
        DB $CD                  ; CALL nn (operand at $2747)
        DW F_PARSE
        DB $F5                  ; PUSH AF
        DB $3E,$00              ; LD A,0
        DB $D3,$1F              ; OUT ($1F),A
        DB $F1                  ; POP AF
        DB $C9                  ; RET
FP_CALL_TRAMP_END:

; push the two inline cells (low then high) and skip them
H_FLIT16:
        DEFW P_FLIT
P_FLIT:
        LD E,(IX+0)
        LD D,(IX+1)
        RST $10
        LD E,(IX+2)
        LD D,(IX+3)
        RST $10
        INC IX
        INC IX
        INC IX
        INC IX
        JP NEXT

IFDEF SYNTON16_DEV
; [ ( -- ) enter interpret mode; immediate, stock-compatible.
P_LBRACKET:
        LD HL,FLAGS
        RES 6,(HL)
        JP NEXT

; ] ( -- ) enter compile mode.
P_RBRACKET:
        LD HL,FLAGS
        SET 6,(HL)
        JP NEXT

; Stock COMPILER words use code field $1108, the generic COMPILE action.
; The one known corpus case is the manual's 2LITERAL: [ n1 n2 ] 2LITERAL
; compiles H_FLIT16 followed by the two values.  fixups16dev.asm retargets
; that header here; the loaded definer body is not executed.
; The stock COMPILE action checks FLAGS and raises error 4 in interpret mode.
; The dev image is space-tight; this action assumes compile mode (the only
; supported use of the 2literal example).
C_2LITERAL:
        CALL popbc             ; n2
        PUSH BC
        CALL pophl             ; n1
        PUSH HL
        LD DE,H_FLIT16
        CALL compile_cell
        POP DE
        CALL compile_cell
        POP DE
        CALL compile_cell
        JP NEXT
ENDIF
