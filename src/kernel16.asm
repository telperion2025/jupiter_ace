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

; BSAVE (m n -- ) after the name: write a bytes file (type $20).
P_BSAVE16:
        CALL word
        LD A,(PAD)
        OR A
        JP Z, tape_err
        RST $18                 ; n
        LD (T2),DE
        RST $18                 ; m
        LD (T4),DE
        DI
        CALL TAPE_NAME_IN_HDR
        LD A,$20                ; bytes file
        LD (TAPE_HDR),A
        LD HL,(T2)
        LD (TAPE_LEN),HL
        LD (TAPE_HDR+11),HL
        LD HL,(T4)
        LD (TAPE_HDR+13),HL
        LD HL,TAPE_HDR+15
        LD B,10
        XOR A
bs_zero:
        LD (HL),A
        INC HL
        DJNZ bs_zero
        LD (TAPE_LVL),A
        LD HL,8192
        LD (TAPE_PULS),HL
        CALL WRITE_PILOT
        CALL WRITE_SYNC
        XOR A
        CALL TAPE_WRITE_BYTE
        LD HL,TAPE_HDR
        LD BC,25
        CALL TAPE_WRITE_PAYLOAD
        LD HL,1024
        LD (TAPE_PULS),HL
        CALL WRITE_PILOT
        CALL WRITE_SYNC
        LD A,$FF
        CALL TAPE_WRITE_BYTE
        LD HL,(T4)
        LD BC,(T2)
        CALL TAPE_WRITE_PAYLOAD
        LD HL,TAIL_N
        CALL TAPE_PULSE
        LD HL,MARK_N
        CALL TAPE_PULSE
        CALL print_ok
        EI
        JP NEXT

; BLOAD (m n -- ) after the name: read a bytes file.
P_BLOAD16:
        CALL word
        LD A,(PAD)
        OR A
        JP Z, tape_err
        RST $18                 ; n (0 = ignore)
        LD (T2),DE
        RST $18                 ; m (0 = saved address)
        LD (T4),DE
        DI
        CALL TAPE_NAME_IN_REQ
BLOAD16_NEXT:
        CALL READ_BLOCK_START
        JP C, tape_err
        CALL TAPE_READ_BYTE
        OR A
        JP NZ, tape_err
        LD HL,TAPE_HDR
        LD BC,25
        CALL TAPE_READ_PAYLOAD
        CALL TAPE_READ_BYTE
        LD D,A
        LD A,(TAPE_SUM)
        CP D
        JP NZ, tape_err
        LD HL,TAPE_HDR+1
        LD DE,TAPE_REQ
        LD B,10
BLOAD16_CMP:
        LD A,(DE)
        CP (HL)
        JP NZ, BLOAD16_SKIP
        INC HL
        INC DE
        DJNZ BLOAD16_CMP
        LD A,(TAPE_HDR)
        OR A
        JP Z, tape_err           ; dictionary file, not bytes
        CALL READ_BLOCK_START
        JP C, tape_err
        CALL TAPE_READ_BYTE
        CP $FF
        JP NZ, tape_err
        LD HL,(TAPE_HDR+11)
        LD (TAPE_LEN),HL
        LD DE,(T2)
        LD A,D
        OR E
        JR Z, BLOAD16_COPY
        OR A
        SBC HL,DE
        JR Z, BLOAD16_COPY
        JR C, BLOAD16_COPY
        JP tape_err              ; file larger than n
BLOAD16_COPY:
        LD HL,(T4)
        LD A,H
        OR L
        JR NZ, BLOAD16_DEST
        LD HL,(TAPE_HDR+13)
BLOAD16_DEST:
        LD (TAPE_PTR),HL
        LD HL,(TAPE_PTR)
        LD BC,(TAPE_LEN)
        CALL TAPE_READ_PAYLOAD
        CALL TAPE_READ_BYTE
        LD D,A
        LD A,(TAPE_SUM)
        CP D
        JP NZ, tape_err
        CALL print_ok
        EI
        JP NEXT
BLOAD16_SKIP:
        CALL READ_BLOCK_START
        JP C, tape_err
        CALL TAPE_READ_BYTE
        LD HL,(TAPE_HDR+11)
        LD B,H
        LD C,L
        CALL TAPE_SKIP_PAYLOAD
        CALL TAPE_READ_BYTE
        JP BLOAD16_NEXT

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
