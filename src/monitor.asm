; SYNTON+ bank-1 monitor (assembled at $0000, placed in bank 1).
;
; Entered from bank 0 by the patched RST $30 vector:
;   LD A,1 / OUT ($1F),A / JP $0000
; Bank 0 boots normally; the monitor runs with bank 1 selected and calls
; bank-0 routines through a small RAM trampoline (visible in both banks).
;
;   D  dump $3C00-$3C3F
;   E  edit bytes (development image only)
;   G  call machine code (development image only)
;   R  return to the Forth prompt (bank 0 warm start)
;
; The trampolines live in the screen pad at $2710/$2720 (outside the visible
; 768-byte screen map), so they remain executable while either bank is selected.

        INCLUDE "../build/bank1_syms.asm"

        ORG $40
MON:
        DI
        LD HL,TRAMP_CODE
        LD DE,TRAMP
        LD BC,TRAMP_CODE_END-TRAMP_CODE
        LDIR
        LD HL,TRAMPJ_CODE
        LD DE,TRAMPJ
        LD BC,TRAMPJ_CODE_END-TRAMPJ_CODE
        LDIR
        LD HL,CLS_ADDR
        CALL CALLB
        LD IX,MSG_BANNER
        CALL PRINT
MON_LOOP:
        LD A,'>'
        CALL EMIT
        CALL GETKEY
        CP 'D'
        JR Z,CMD_D
IFDEF SYNTON16_DEV
        CP 'E'
        JR Z,CMD_E
        CP 'G'
        JR Z,CMD_G
ENDIF
        CP 'R'
        JR Z,CMD_R
        JR MON_LOOP

CMD_D:
        CALL CRLF
        LD HL,$3C00
        LD B,4
DUMP_LINE:
        LD C,16
DUMP_BYTE:
        LD A,(HL)
        CALL HEX8
        LD A,' '
        CALL EMIT
        INC HL
        DEC C
        JR NZ,DUMP_BYTE
        CALL CRLF
        DJNZ DUMP_LINE
        JR MON_LOOP

CMD_R:
WAIT_RELEASE:
        LD HL,KEYSCAN_ADDR
        CALL CALLB
        OR A
        JR NZ,WAIT_RELEASE
        EI
        LD HL,FORTH_ADDR
        JP JUMPB

IFDEF SYNTON16_DEV
; ---- E addr : edit bytes ------------------------------------------------
CMD_E:
        CALL CRLF
        CALL WAITUP
        CALL GETADDR
        LD (EDADDR),HL
        CALL CRLF
ED_LOOP:
        LD HL,(EDADDR)
        CALL PRINT_ADDR
        CALL GETBYTE
        JR C,ED_DONE
        LD HL,(EDADDR)
        LD (HL),A
        INC HL
        LD (EDADDR),HL
        LD A,' '
        CALL EMIT
        JR ED_LOOP
ED_DONE:
        CALL CRLF
        JP MON_LOOP

; ---- G addr : call machine code -----------------------------------------
CMD_G:
        CALL CRLF
        CALL WAITUP
        CALL GETADDR
        CALL CRLF
        CALL CALLB
        CALL CRLF
        JP MON_LOOP

; read four hex digits into HL, echoing them
GETADDR:
        LD IX,MSG_ADDR
        CALL PRINT
        LD HL,0
        LD B,4
GA_LOOP:
        PUSH HL
        PUSH BC
        CALL GETHEX
        POP BC
        POP HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD E,A
        LD D,0
        ADD HL,DE
        DJNZ GA_LOOP
        RET

; wait until no key is held (used between input digits)
WAITUP:
        LD HL,KEYSCAN_ADDR
        CALL CALLB
        OR A
        JR NZ,WAITUP
        RET

; read/echo one hex digit; ignores non-hex keys
GETHEX:
        CALL GETKEY
        PUSH AF
        CALL WAITUP
        POP AF
        CALL HEXVAL
        JR C,GETHEX
        PUSH AF
        CALL HEX4
        POP AF
        RET

; A = byte, carry set on ENTER (and no byte consumed)
GETBYTE:
        CALL GETKEY
        PUSH AF
        CALL WAITUP
        POP AF
        CP 13
        JR Z,GB_ENTER
        CALL HEXVAL
        JR C,GETBYTE
        LD (HEXTMP),A
        PUSH AF
        CALL HEX4
        POP AF
GB_SECOND:
        CALL GETKEY
        PUSH AF
        CALL WAITUP
        POP AF
        CALL HEXVAL
        JR C,GB_SECOND
        LD E,A
        PUSH AF
        CALL HEX4
        POP AF
        LD A,(HEXTMP)
        RLCA
        RLCA
        RLCA
        RLCA
        OR E
        OR A                    ; clear carry
        RET
GB_ENTER:
        SCF
        RET

; A = ASCII -> A = $00-$0F, carry clear; carry set if not hex
HEXVAL:
        CP '0'
        JR C,HV_BAD
        CP '9'+1
        JR C,HV_DIGIT
        CP 'A'
        JR C,HV_BAD
        CP 'F'+1
        JR C,HV_ALPHA
HV_BAD:
        SCF
        RET
HV_DIGIT:
        SUB '0'
        OR A
        RET
HV_ALPHA:
        SUB 'A'-10
        OR A
        RET

; print HL as four hex digits, then ": "
PRINT_ADDR:
        PUSH HL
        LD A,H
        CALL HEX8
        POP HL
        PUSH HL
        LD A,L
        CALL HEX8
        POP HL
        LD A,':'
        CALL EMIT
        LD A,' '
        CALL EMIT
        RET

EDADDR  EQU $2700
HEXTMP  EQU $2702
ENDIF

; ---- helpers -------------------------------------------------------------
; IX = zero-terminated string
PRINT:
        LD A,(IX+0)
        OR A
        RET Z
        PUSH IX
        CALL EMIT
        POP IX
        INC IX
        JR PRINT

; newline
CRLF:
        LD HL,CRLF_ADDR
        CALL CALLB
        RET

; A = character
EMIT:
        LD HL,EMIT_ADDR
        CALL CALLB
        RET

; wait for a key; returns A
GETKEY:
        LD HL,KEYSCAN_ADDR
        CALL CALLB
        OR A
        JR Z,GETKEY
        RET

; A = byte -> two hex digits
HEX8:
        PUSH AF
        RRCA
        RRCA
        RRCA
        RRCA
        CALL HEX4
        POP AF
        CALL HEX4
        RET
HEX4:
        AND $0F
        ADD A,$30
        CP $3A
        JR C,HEX4_OK
        ADD A,7
HEX4_OK:
        JP EMIT

; call a bank-0 routine; HL = address
CALLB:
        LD (TRAMP_OPERAND),HL
        CALL TRAMP
        RET

; jump to a bank-0 routine; HL = address, never returns
JUMPB:
        LD (TRAMPJ_OPERAND),HL
        JP TRAMPJ

TRAMP EQU $2710
TRAMP_OPERAND EQU TRAMP+7
TRAMP_CODE:
        DB $F5                  ; PUSH AF
        DB $3E,$00              ; LD A,0
        DB $D3,$1F              ; OUT ($1F),A
        DB $F1                  ; POP AF
        DB $CD,$00,$00          ; CALL nn
        DB $F5                  ; PUSH AF
        DB $3E,$01              ; LD A,1
        DB $D3,$1F              ; OUT ($1F),A
        DB $F1                  ; POP AF
        DB $C9                  ; RET
TRAMP_CODE_END:

TRAMPJ EQU $2720
TRAMPJ_OPERAND EQU TRAMPJ+9
TRAMPJ_CODE:
        DB $3E,$00              ; LD A,0
        DB $D3,$1F              ; OUT ($1F),A
        DB $ED,$7B,$18,$3C      ; LD SP,($3C18)  RAMTOP
        DB $C3,$00,$00          ; JP nn
TRAMPJ_CODE_END:

IFDEF SYNTON16_DEV
MSG_BANNER:
        DB "SYNTON+ MON DEV",13,10
        DB "D=DUMP E=EDIT",13,10
        DB "G=CALL R=RETURN",13,10,0
MSG_ADDR:
        DB "ADDR> ",0
ELSE
MSG_BANNER:
        DB "SYNTON+ MON",13,10
        DB "D=DUMP R=RETURN",13,10,0
ENDIF

MON_END:

; Bank 1 also carries the 1 KB font, copied to RAM by the bank-0 boot.
        ORG $1C00
        INCLUDE "font.asm"
