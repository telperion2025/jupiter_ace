; SPDX-License-Identifier: MIT
; Copyright (c) 2026 Andrew Christison
;
; SYNTON+ BSAVE/BLOAD for bytes files (assembled at $1200 in bank 1).
;
; The bank-0 wrappers parse the file name and jump here through FP_GO.  Tape
; helpers in bank 0 are called through a RAM bridge at $2780 (the control
; stack area, empty while a word runs), so the tape state at $2710 is not
; disturbed.  Errors jump to the bank-0 `tape_err` through a jump bridge.

        INCLUDE "../build/tape_env.asm"

        ORG $1500

SPARE       EQU $3C3B
T2          EQU $3C02
T4          EQU $3C04
BS_M        EQU $2749              ; payload address (survives tape helpers)
BS_N        EQU $274B              ; payload length
TAPE_LVL    EQU $2710
TAPE_SUM    EQU $2713
TAPE_LEN    EQU $2716
TAPE_PTR    EQU $2718
TAPE_PULS   EQU $271B
TAPE_REQ    EQU $271D
TAPE_HDR    EQU $2730
FPTRET      EQU $02FD
BCALL       EQU $2780
BCALL_OP    EQU $2787
JMPB        EQU $2790
JMPB_OP     EQU $2799
TAIL_N      EQU 33
MARK_N      EQU 39

; ---------------------------------------------------------------------------
; BSAVE (m n -- ) after the name: write a bytes file (type $20).
; ---------------------------------------------------------------------------
F_BSAVE:
        CALL SETUP
        CALL POPDE                 ; n
        LD (BS_N),DE
        CALL POPDE                 ; m
        LD (BS_M),DE
        DI
        LD A,$20                   ; bytes file
        LD (TAPE_HDR),A
        LD HL,(BS_N)
        LD (TAPE_LEN),HL
        LD (TAPE_HDR+11),HL
        LD HL,(BS_M)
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
        LD HL,WRITE_PILOT
        CALL BCALL_HL
        LD HL,WRITE_SYNC
        CALL BCALL_HL
        LD HL,TAPE_MARK_PAYLOAD
        LD (BCALL_OP),HL
        XOR A
        LD HL,TAPE_HDR
        LD BC,25
        CALL BCALL
        LD HL,1024
        LD (TAPE_PULS),HL
        LD HL,WRITE_PILOT
        CALL BCALL_HL
        LD HL,WRITE_SYNC
        CALL BCALL_HL
        LD HL,TAPE_MARK_PAYLOAD
        LD (BCALL_OP),HL
        LD A,$FF
        LD HL,(BS_M)
        LD BC,(BS_N)
        CALL BCALL
        LD HL,TAPE_PULSE
        LD (BCALL_OP),HL
        LD HL,TAIL_N
        CALL BCALL
        LD HL,TAPE_PULSE
        LD (BCALL_OP),HL
        LD HL,MARK_N
        CALL BCALL
        LD HL,print_ok
        CALL BCALL_HL
        EI
        JP FPTRET

; ---------------------------------------------------------------------------
; BLOAD (m n -- ) after the name: read a bytes file.
; ---------------------------------------------------------------------------
F_BLOAD:
        CALL SETUP
        CALL POPDE                 ; n (0 = ignore)
        LD (BS_N),DE
        CALL POPDE                 ; m (0 = saved address)
        LD (BS_M),DE
        DI
BLOAD_NEXT:
        LD HL,READ_BLOCK_START
        CALL BCALL_HL
        JP C, ERRJMP
        LD HL,TAPE_READ_BYTE
        CALL BCALL_HL
        OR A
        JP NZ, ERRJMP
        LD HL,TAPE_READ_PAYLOAD
        LD (BCALL_OP),HL
        LD HL,TAPE_HDR
        LD BC,25
        CALL BCALL
        LD HL,TAPE_READ_BYTE
        CALL BCALL_HL
        LD D,A
        LD A,(TAPE_SUM)
        CP D
        JP NZ, ERRJMP
        LD HL,TAPE_HDR+1
        LD DE,TAPE_REQ
        LD B,10
BLOAD_CMP:
        LD A,(DE)
        CP (HL)
        JP NZ, BLOAD_SKIP
        INC HL
        INC DE
        DJNZ BLOAD_CMP
        LD A,(TAPE_HDR)
        OR A
        JP Z, ERRJMP               ; dictionary file, not bytes
        LD HL,READ_BLOCK_START
        CALL BCALL_HL
        JP C, ERRJMP
        LD HL,TAPE_READ_BYTE
        CALL BCALL_HL
        CP $FF
        JP NZ, ERRJMP
        LD HL,(TAPE_HDR+11)
        LD (TAPE_LEN),HL
        LD DE,(BS_N)
        LD A,D
        OR E
        JR Z, BLOAD_COPY
        OR A
        SBC HL,DE
        JR Z, BLOAD_COPY
        JR C, BLOAD_COPY
        JP ERRJMP                  ; file larger than n
BLOAD_COPY:
        LD HL,(BS_M)
        LD A,H
        OR L
        JR NZ, BLOAD_DEST
        LD HL,(TAPE_HDR+13)
BLOAD_DEST:
        LD (TAPE_PTR),HL
        LD HL,TAPE_READ_PAYLOAD
        LD (BCALL_OP),HL
        LD HL,(TAPE_PTR)
        LD BC,(TAPE_LEN)
        CALL BCALL
        LD HL,TAPE_READ_BYTE
        CALL BCALL_HL
        LD D,A
        LD A,(TAPE_SUM)
        CP D
        JP NZ, ERRJMP
        LD HL,print_ok
        CALL BCALL_HL
        EI
        JP FPTRET
BLOAD_SKIP:
        LD HL,READ_BLOCK_START
        CALL BCALL_HL
        JP C, ERRJMP
        LD HL,TAPE_READ_BYTE
        CALL BCALL_HL
        LD HL,(TAPE_HDR+11)
        LD B,H
        LD C,L
        LD HL,TAPE_SKIP_PAYLOAD
        LD (BCALL_OP),HL
        CALL BCALL
        LD HL,TAPE_READ_BYTE
        CALL BCALL_HL
        JP BLOAD_NEXT

; ---------------------------------------------------------------------------
; helpers
; ---------------------------------------------------------------------------
ERRJMP:
        LD HL,tape_err
        LD (JMPB_OP),HL
        JP JMPB

; HL = bank-0 routine; returns with the routine's A and flags
BCALL_HL:
        LD (BCALL_OP),HL
        CALL BCALL
        RET

; copy the call and jump bridges into the (unused) control-stack area
SETUP:
        LD HL,CALLB_CODE
        LD DE,BCALL
        LD BC,CALLB_CODE_END-CALLB_CODE
        LDIR
        LD HL,JMPB_CODE
        LD DE,JMPB
        LD BC,JMPB_CODE_END-JMPB_CODE
        LDIR
        RET

POPDE:
        LD HL,(SPARE)
        DEC HL
        LD D,(HL)
        DEC HL
        LD E,(HL)
        LD (SPARE),HL
        RET

CALLB_CODE:
        DB $F5                     ; PUSH AF
        DB $3E,$00                 ; LD A,0
        DB $D3,$1F                 ; OUT ($1F),A
        DB $F1                     ; POP AF
        DB $CD,$00,$00             ; CALL nn  (operand at $2787)
        DB $F5                     ; PUSH AF
        DB $3E,$01                 ; LD A,1
        DB $D3,$1F                 ; OUT ($1F),A
        DB $F1                     ; POP AF
        DB $C9                     ; RET
CALLB_CODE_END:

JMPB_CODE:
        DB $3E,$00                 ; LD A,0
        DB $D3,$1F                 ; OUT ($1F),A
        DB $ED,$7B,$18,$3C         ; LD SP,($3C18) RAMTOP
        DB $C3,$00,$00             ; JP nn  (operand at $2799)
JMPB_CODE_END:
