; SPDX-License-Identifier: MIT
; Copyright (c) 2026 Andrew Christison
;
; SYNTON M3 - Forth kernel
; Clean-room: our own code, executed by our own NEXT/docolon.  The stock ROM
; is an oracle only; see src/rom.asm for the provenance statement.
;
; Register model
;   IX  interpretation pointer (IP)
;   DE  on entry to a word: its body address (code field + 2)
;   HL  the code address during dispatch
;   data stack   at SPARE, grows up
;   return stack the Z80 SP, grows down
;
; Thread cells hold code-field addresses; mem16(cfa) is DOCOLON for colon
; words or a primitive routine.

T0      EQU $3C00
T1      EQU $3C01
T2      EQU $3C02
T3      EQU $3C03
T4      EQU $3C04
T5      EQU $3C05
T6      EQU $3C06
T7      EQU $3C07
CODE_TMP EQU $3C04             ; 2 bytes
VAL_TMP  EQU $3C06             ; 2 bytes
LEN_TMP  EQU $3C03             ; 1 byte
SRCH_PAD EQU $3C01             ; 2 bytes
TEMP    EQU $3C08              ; 4-byte temporary thread
INPTR   EQU $3C0C
CTRLSP  EQU $3C0E
PAGE    EQU $3C17
PLOT_ADDR EQU $3C12
CTRLSTK EQU $2780
PAD     EQU $2700

; Tape state, held in the PAD (free while SAVE/LOAD runs; the CTRLSTK at
; $2780 is above it).  TAPE_HDR is the 25-byte stock header.  Addressed
; through the CPU-priority alias ($23xx = the same bytes as $27xx): on a
; real Ace a $27xx access waits up to 128 T for the beam to leave the
; display window, which would jitter every SAVE/LOAD pulse (TBD #2).
TAPE_LVL   EQU $2310           ; current port high byte ($00/$08)
TAPE_BYTE  EQU $2311
TAPE_BITS  EQU $2312
TAPE_SUM   EQU $2313
TAPE_CNT   EQU $2314           ; 2 bytes
TAPE_LEN   EQU $2316           ; 2 bytes
TAPE_PTR   EQU $2318           ; 2 bytes
TAPE_PREV  EQU $231A           ; EAR level at the last edge
TAPE_PULS  EQU $231B           ; 2 bytes: pilot pulse count
TAPE_REQ   EQU $231D           ; requested name, 10 bytes
TAPE_HDR   EQU $2330           ; 25-byte header
HLD        EQU $2750           ; pictured-numeric hold pointer (M6)
NUMBUF     EQU $277F           ; pictured-numeric buffer, grows down

; LOAD relocation scratch (M6).  The PAD at $2700 is free once a block has
; been read; the tape state above it is not live during the walk.
FIXL       EQU $2700           ; current word length-field address
FIXB       EQU $2702           ; body upper bound (newer word's header start)
FIXI       EQU $2704           ; thread cursor
FIXH       EQU $2706           ; this word's header start
FIXW       EQU $2708           ; scratch cell
FIXS       EQU $270A           ; lookup key
FIXC       EQU $270C           ; current code-field address
QRET       EQU $2752           ; QUERY called from a program: return after one line
UMCNT      EQU $270E           ; U* bit counter (PAD is free during arithmetic)
CLS_BUF    EQU $2754           ; rest of the input line, copied before CLS

; Pulse counts (tape_pulse delays ~26 T per unit, plus ~60 T of call
; overhead; the stock durations are 2011/601/791/801/1591/917/1083 T).
PILOT_N    EQU 75
SYNC1_N    EQU 21
SYNC2_N    EQU 28
BIT0_N     EQU 28
BIT1_N     EQU 59
TAIL_N     EQU 33
MARK_N     EQU 39
PILOT_MIN  EQU 30              ; read-side classifier, loop units

; ---------------------------------------------------------------------------
        ORG $0300
NEXT:
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
        LD A,(DE)
        INC DE
        LD L,A
        LD A,(DE)
        INC DE
        LD H,A
        JP (HL)

DOCOLON:
        PUSH IX
        PUSH DE
        POP IX
        JP NEXT

P_EXIT:
        POP IX
        JP NEXT

P_STOP:
        JP EXEC_DONE

; ---------------------------------------------------------------------------
; data-stack helpers
; ---------------------------------------------------------------------------
popbc:
        LD HL,(SPARE)
        DEC HL
        LD B,(HL)
        DEC HL
        LD C,(HL)
        LD (SPARE),HL
        RET

pushbc:
        LD HL,(SPARE)
        LD (HL),C
        INC HL
        LD (HL),B
        INC HL
        LD (SPARE),HL
        RET

pophl:
        LD HL,(SPARE)
        DEC HL
        LD B,(HL)
        DEC HL
        LD C,(HL)
        LD (SPARE),HL
        LD H,B
        LD L,C
        RET

pushhl:
        LD BC,(SPARE)
        LD A,L
        LD (BC),A
        INC BC
        LD A,H
        LD (BC),A
        INC BC
        LD (SPARE),BC
        RET

; signed compare: BC < DE ? carry set.  Preserves BC, DE.
SCMP:
        PUSH BC
        PUSH DE
        LD A,B
        XOR $80
        LD H,A
        LD A,C
        LD L,A
        POP DE
        PUSH DE
        LD A,D
        XOR $80
        LD B,A
        LD A,E
        LD C,A
        LD A,H
        CP B
        JR NZ, scmp1
        LD A,L
        CP C
scmp1:
        POP DE
        POP BC
        RET

; HL = HL * DE (low 16 bits)
MUL16:
        LD B,H
        LD C,L
        LD HL,0
        LD A,16
m16_loop:
        BIT 0,E
        JR Z, m16_skip
        ADD HL,BC
m16_skip:
        SLA C
        RL B
        SRL D
        RR E
        DEC A
        JR NZ, m16_loop
        RET

; unsigned divide: HL / DE -> HL quotient, DE remainder
UDIV:
        LD BC,0
        LD A,16
ud_loop:
        SLA L
        RL H
        RL C
        RL B
        PUSH HL
        LD H,B
        LD L,C
        OR A
        SBC HL,DE
        JR C, ud_nosub
        LD B,H
        LD C,L
        POP HL
        INC L
        JR ud_next
ud_nosub:
        POP HL
ud_next:
        DEC A
        JR NZ, ud_loop
        LD D,B
        LD E,C
        RET

; ---------------------------------------------------------------------------
; stack primitives
; ---------------------------------------------------------------------------
P_DUP:
        RST $18
        RST $10
        RST $10
        JP NEXT

P_DROP:
        RST $18
        JP NEXT

P_SWAP:
        RST $18
        CALL popbc
        RST $10
        LD D,B
        LD E,C
        RST $10
        JP NEXT

P_OVER:
        RST $18
        CALL popbc
        CALL pushbc
        RST $10
        CALL pushbc
        JP NEXT

P_ROT:                         ; ( a b c -- b c a )
        RST $18                ; DE = c
        CALL popbc             ; BC = b
        PUSH DE
        PUSH BC
        CALL pophl             ; HL = a
        EX (SP),HL             ; HL = b, a saved
        CALL pushhl            ; b
        POP HL                 ; a
        POP DE                 ; c
        PUSH HL
        RST $10                ; c (RST $10 uses HL)
        POP HL
        CALL pushhl            ; a
        JP NEXT

P_QDUP:
        RST $18
        LD A,D
        OR E
        JR Z, qdup_zero
        RST $10
        RST $10
        JP NEXT
qdup_zero:
        RST $10                ; zero: leave exactly one copy
        JP NEXT

; ---------------------------------------------------------------------------
; arithmetic / logic
; ---------------------------------------------------------------------------
P_ADD:
        RST $18
        CALL popbc
        LD H,B
        LD L,C
        ADD HL,DE
        CALL pushhl
        JP NEXT

P_SUB:
        RST $18
        CALL popbc
        LD H,B
        LD L,C
        OR A
        SBC HL,DE
        CALL pushhl
        JP NEXT

P_MUL:
        RST $18
        CALL popbc
        LD H,B
        LD L,C
        CALL MUL16
        CALL pushhl
        JP NEXT

P_NEGATE:
        RST $18
        LD H,0
        LD L,0
        OR A
        SBC HL,DE
        CALL pushhl
        JP NEXT

P_ABS:
        RST $18
        BIT 7,D
        JR Z, abs_pos
        LD A,D
        CPL
        LD D,A
        LD A,E
        CPL
        LD E,A
        INC DE
abs_pos:
        RST $10
        JP NEXT

P_MIN:
        RST $18
        CALL popbc
        CALL SCMP
        JR C, min_a
        RST $10
        JP NEXT
min_a:
        CALL pushbc
        JP NEXT

P_MAX:
        RST $18
        CALL popbc
        CALL SCMP
        JR C, max_b
        CALL pushbc
        JP NEXT
max_b:
        RST $10
        JP NEXT

P_EQ:
        RST $18
        CALL popbc
        LD A,B
        CP D
        JR NZ, eq_no
        LD A,C
        CP E
        JR NZ, eq_no
        LD DE,1
        RST $10
        JP NEXT
eq_no:
        LD DE,0
        RST $10
        JP NEXT

P_LT:
        RST $18
        CALL popbc
        CALL SCMP
        JR C, lt_yes
        LD DE,0
        RST $10
        JP NEXT
lt_yes:
        LD DE,1
        RST $10
        JP NEXT

P_GT:
        RST $18
        CALL popbc
        LD H,B
        LD L,C
        LD B,D
        LD C,E
        LD D,H
        LD E,L
        CALL SCMP
        JR C, gt_yes
        LD DE,0
        RST $10
        JP NEXT
gt_yes:
        LD DE,1
        RST $10
        JP NEXT

P_ZEQ:
        RST $18
        LD A,D
        OR E
        JR Z, zeq_yes
        LD DE,0
        RST $10
        JP NEXT
zeq_yes:
        LD DE,1
        RST $10
        JP NEXT

P_ZLT:
        RST $18
        BIT 7,D
        JR NZ, zlt_yes
        LD DE,0
        RST $10
        JP NEXT
zlt_yes:
        LD DE,1
        RST $10
        JP NEXT

P_AND:
        RST $18
        CALL popbc
        LD A,B
        AND D
        LD H,A
        LD A,C
        AND E
        LD L,A
        CALL pushhl
        JP NEXT

P_OR:
        RST $18
        CALL popbc
        LD A,B
        OR D
        LD H,A
        LD A,C
        OR E
        LD L,A
        CALL pushhl
        JP NEXT

P_XOR:
        RST $18
        CALL popbc
        LD A,B
        XOR D
        LD H,A
        LD A,C
        XOR E
        LD L,A
        CALL pushhl
        JP NEXT

P_DIVMOD:
        RST $18
        CALL popbc
        ; sign of quotient in T0, sign of dividend in T1
        LD A,B
        XOR D
        AND $80
        LD (T0),A
        LD A,B
        AND $80
        LD (T1),A
        ; abs dividend -> HL
        LD H,B
        LD L,C
        BIT 7,H
        JR Z, dm_a_pos
        LD A,H
        CPL
        LD H,A
        LD A,L
        CPL
        LD L,A
        INC HL
dm_a_pos:
        ; abs divisor -> DE
        BIT 7,D
        JR Z, dm_b_pos
        LD A,D
        CPL
        LD D,A
        LD A,E
        CPL
        LD E,A
        INC DE
dm_b_pos:
        CALL UDIV              ; HL=quot, DE=rem
        ; apply remainder sign (dividend)
        PUSH HL
        LD A,(T1)
        OR A
        JR Z, dm_rem_pos
        LD A,D
        CPL
        LD D,A
        LD A,E
        CPL
        LD E,A
        INC DE
dm_rem_pos:
        POP HL
        ; apply quotient sign
        PUSH DE                ; save remainder
        LD A,(T0)
        OR A
        JR Z, dm_quot_pos
        LD A,H
        CPL
        LD H,A
        LD A,L
        CPL
        LD L,A
        INC HL
dm_quot_pos:
        POP DE                 ; DE=remainder
        PUSH HL                ; save quotient (RST $10 clobbers HL)
        RST $10                ; push remainder
        POP HL
        LD D,H
        LD E,L
        RST $10                ; push quotient
        JP NEXT

; ---------------------------------------------------------------------------
; memory
; ---------------------------------------------------------------------------
P_FETCH:
        RST $18
        LD A,(DE)
        INC DE
        LD L,A
        LD A,(DE)
        LD H,A
        CALL pushhl
        JP NEXT

P_STORE:
        RST $18
        CALL popbc
        LD A,C
        LD (DE),A
        INC DE
        LD A,B
        LD (DE),A
        JP NEXT

P_CFETCH:
        RST $18
        LD A,(DE)
        LD E,A
        LD D,0
        RST $10
        JP NEXT

P_CSTORE:
        RST $18
        CALL popbc
        LD A,C
        LD (DE),A
        JP NEXT

P_HERE:
        LD HL,(STKBOT)
        CALL pushhl
        JP NEXT

P_ALLOT:
        RST $18
        LD HL,(STKBOT)
        ADD HL,DE
        LD (STKBOT),HL
        CALL ADJUST_SPARE
        JP NEXT

P_COMMA:
        RST $18
        LD HL,(STKBOT)
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        LD (STKBOT),HL
        CALL ADJUST_SPARE
        JP NEXT

ADJUST_SPARE:
        LD HL,(STKBOT)
        LD DE,12
        ADD HL,DE
        LD (SPARE),HL
        RET

; ---------------------------------------------------------------------------
; output
; ---------------------------------------------------------------------------
P_EMIT:
        RST $18
        LD A,E
        CALL emit
        JP NEXT

P_CR:
        CALL crlf
        JP NEXT

P_SPACE:
        LD A,32
        CALL emit
        JP NEXT

P_TYPE:
        RST $18                ; DE = length
        CALL pophl             ; HL = address
type_loop:
        LD A,D
        OR E
        JR Z, type_done
        LD A,(HL)
        CALL emit
        INC HL
        DEC DE
        JR type_loop
type_done:
        JP NEXT

P_SPACES:
        RST $18
sp_loop:
        LD A,D
        OR E
        JR Z, sp_done
        LD A,32
        CALL emit
        DEC DE
        JR sp_loop
sp_done:
        JP NEXT

P_DOT:                         ; stock . ends with a space
        RST $18
        CALL print_num
        JP P_SPACE

; print DE as signed decimal
print_num:
        LD A,0
        LD (T6),A              ; started flag
        BIT 7,D
        JR Z, pn_1
        LD A,'-'
        CALL emit
        LD A,D
        CPL
        LD D,A
        LD A,E
        CPL
        LD E,A
        INC DE
pn_1:
        LD BC,10000
        CALL pdigit
        LD BC,1000
        CALL pdigit
        LD BC,100
        CALL pdigit
        LD BC,10
        CALL pdigit
        LD BC,1
        CALL pdigit
        RET

pdigit:
        LD A,0
pd_loop:
        PUSH HL
        LD H,D
        LD L,E
        OR A
        SBC HL,BC
        JR C, pd_less
        LD D,H
        LD E,L
        POP HL
        INC A
        JR pd_loop
pd_less:
        POP HL
        LD (T7),A              ; digit
        OR A
        JR NZ, pd_show
        LD A,(T6)
        OR A
        JR NZ, pd_show
        LD A,B
        OR C
        CP 1
        JR NZ, pd_ret
pd_show:
        LD A,1
        LD (T6),A
        LD A,(T7)
        ADD A,'0'
        CALL emit
pd_ret:
        RET

; ---------------------------------------------------------------------------
; return stack / loops
; ---------------------------------------------------------------------------
P_TOR:
        RST $18
        PUSH DE
        JP NEXT

P_FROMR:
        POP DE
        RST $10
        JP NEXT

P_I:
        LD HL,0
pi_copy:
        ADD HL,SP
        LD E,(HL)
        INC HL
        LD D,(HL)
        RST $10
        JP NEXT

; J: the outer loop index.  Our (DO) frame is index at SP, limit at SP+2,
; so the outer counter sits two cells further down.
P_J:
        LD HL,4
        JR pi_copy

; PAD: the stock scratch address ($2701).
P_PAD:
        LD DE,$2701
        RST $10
        JP NEXT

P_DO:
        RST $18
        CALL popbc
        PUSH BC
        PUSH DE
        LD A,B
        CP D
        JR NZ, do_cont
        LD A,C
        CP E
        JR NZ, do_cont
        POP BC
        POP BC
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
        ADD IX,DE
do_cont:
        INC IX
        INC IX
        JP NEXT

; Stock (DO): no inline exit offset.  The stock thread layout is
; CLS ... LIT n LIT 0 (DO) ... (LOOP) offset.
P_SDO:
        RST $18
        CALL popbc
        PUSH BC
        PUSH DE
        JP NEXT

P_LOOP:
        LD HL,0
        ADD HL,SP
        LD E,(HL)
        INC HL
        LD D,(HL)
        INC DE
        LD (HL),D
        DEC HL
        LD (HL),E
        LD HL,0
        ADD HL,SP
        INC HL
        INC HL
        LD A,(HL)
        CP E
        JR NZ, loop_cont
        INC HL
        LD A,(HL)
        CP D
        JR NZ, loop_cont
        POP BC
        POP BC
        INC IX
        INC IX
        JP NEXT
loop_cont:
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
        ADD IX,DE
        JP NEXT

; Stock (LOOP)/(+LOOP) offsets are relative to the address one byte into the
; offset cell, not to the cell after it.
; Stock (LOOP): step +1, shared signed crossing test with (+LOOP).
P_SLOOP:
        LD DE,1
        JR ploop_common

; Stock (+LOOP): add n to the counter and exit when it crosses the limit.
P_PLOOP:
        RST $18
ploop_common:
        LD (T4),DE             ; step n
        LD HL,0
        ADD HL,SP
        LD C,(HL)
        INC HL
        LD B,(HL)              ; BC = counter
        LD H,B
        LD L,C
        LD DE,(T4)
        ADD HL,DE              ; new counter
        LD B,H
        LD C,L
        LD HL,0
        ADD HL,SP
        INC HL
        INC HL
        LD E,(HL)
        INC HL
        LD D,(HL)              ; DE = limit
        LD A,(T4+1)
        BIT 7,A
        JR NZ, ppl_neg
        CALL SCMP              ; carry if new < limit
        JR C, ppl_cont
        JR ppl_exit
ppl_neg:
        CALL SCMP
        JR NC, ppl_cont
ppl_exit:
        POP BC
        POP BC
        INC IX
        INC IX
        JP NEXT
ppl_cont:
        LD HL,0
        ADD HL,SP
        LD (HL),C
        INC HL
        LD (HL),B
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
        DEC IX
        ADD IX,DE
        JP NEXT

; Stock LEAVE: no inline offset.  Set the counter one below the limit so
; the next LOOP/(+LOOP) reaches it: stock exits on a crossing, and a
; compiled LOOP exits on equality.
P_SLEAVE:
        LD HL,2
        ADD HL,SP
        LD E,(HL)
        INC HL
        LD D,(HL)              ; DE = limit
        DEC DE                 ; LOOP will increment this to the limit
        LD HL,0
        ADD HL,SP
        LD (HL),E
        INC HL
        LD (HL),D
        JP NEXT

; ---------------------------------------------------------------------------
; literals / branches
; ---------------------------------------------------------------------------
P_LIT:
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
        RST $10
        JP NEXT

P_BRANCH:
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
        ADD IX,DE
        JP NEXT

; Stock BRANCH/?BRANCH offsets are relative to offset_addr+1, like LOOP.
P_SBRANCH:
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
        DEC IX
        ADD IX,DE
        JP NEXT

P_SQBRANCH:
        RST $18
        LD A,D
        OR E
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
        JR Z, sqb_take
        JP NEXT
sqb_take:
        DEC IX
        ADD IX,DE
        JP NEXT

P_QBRANCH:
        RST $18
        LD A,D
        OR E
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
        JR Z, qb_take
        JP NEXT
qb_take:
        ADD IX,DE
        JP NEXT

; ---------------------------------------------------------------------------
; string output: DE points at the inline length + text
; ---------------------------------------------------------------------------
P_DOTQ:
        LD A,(IX+0)
        LD B,A
        INC IX
pdotq_loop:
        LD A,(IX+0)
        CALL emit
        INC IX
        DJNZ pdotq_loop
        JP NEXT

; Stock stk-data: push the following byte as a cell and skip just that byte,
; so the rest of the thread can continue on an odd address.
P_BLIT:
        LD A,(IX+0)
        LD E,A
        LD D,0
        INC IX
        RST $10
        JP NEXT

; Stock inline string: a 16-bit length cell, then the characters.
P_SSTRING:
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
sstr_loop:
        LD A,D
        OR E
        JR Z, sstr_done
        LD A,(IX+0)
        CALL emit
        INC IX
        DEC DE
        JR sstr_loop
sstr_done:
        JP NEXT

; ---------------------------------------------------------------------------
; body-address / constant words
; ---------------------------------------------------------------------------
; A stock DOES> child's code field points at the CALL $0FF0 stub in its
; DEFINER body; the loader retargets that CALL here.  The CALL pushed the
; address of the action thread that follows the stub: nest into it (as
; DOCOLON does) with the child's body address on the data stack.
P_DODOES:
        POP HL
        PUSH IX
        PUSH HL
        POP IX
        ; fall through: push the body address
P_DOBODY:
        RST $10
        JP NEXT

P_DOCONST:
        LD A,(DE)
        INC DE
        LD L,A
        LD A,(DE)
        LD H,A
        CALL pushhl
        JP NEXT

P_VOC:
        JP NEXT

P_BASE:
        LD DE,$3C3F
        RST $10
        JP NEXT

P_DECIMAL:
        LD A,10
        LD (BASE),A
        JP NEXT

; ---------------------------------------------------------------------------
; WORD / FIND / NUMBER
; ---------------------------------------------------------------------------
P_WORD:
        CALL word
        RST $10
        JP NEXT

word:
        LD HL,(INPTR)
        LD BC,(ENDBUF)
wrd_skip:
        LD A,H
        CP B
        JR NZ, wrd_chk
        LD A,L
        CP C
        JR Z, wrd_none
wrd_chk:
        LD A,(HL)
        CP 32
        JR NZ, wrd_start
        INC HL
        JR wrd_skip
wrd_none:
        LD (INPTR),HL
        LD DE,0
        RET
wrd_start:
        LD (INPTR),HL
        LD DE,PAD
        XOR A
        LD (DE),A
        INC DE
wrd_copy:
        LD A,H
        CP B
        JR NZ, wrd_c1
        LD A,L
        CP C
        JR Z, wrd_done
wrd_c1:
        LD A,(HL)
        CP 32
        JR Z, wrd_done
        LD (DE),A
        INC DE
        INC HL
        LD A,(PAD)
        INC A
        LD (PAD),A
        JR wrd_copy
wrd_done:
        LD (INPTR),HL
        LD DE,PAD
        RET

; DE = PAD -> DE = cfa or 0
P_FIND:
        RST $18
        CALL search
        RST $10
        JP NEXT

search:
        LD A,(DE)
        LD (T0),A
        LD (SRCH_PAD),DE
        OR A
        JR Z, s_none
        PUSH DE
        LD HL,(CONTEXT)
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
s_loop:
        LD A,H
        OR L
        JR Z, s_none_pop
        LD A,(HL)
        AND $3F
        LD B,A
        LD A,(T0)
        CP B
        JR NZ, s_next
        PUSH HL
        LD A,(T0)
        LD B,A
        LD E,A
        LD D,0
        OR A
        SBC HL,DE
        DEC HL
        DEC HL
        DEC HL
        DEC HL
        LD DE,(SRCH_PAD)
        INC DE
s_cmp:
        LD A,(DE)
        LD C,A
        LD A,(HL)
        AND $7F
        CP C
        JR NZ, s_mismatch
        INC DE
        INC HL
        DEC B
        JR NZ, s_cmp
        POP HL
        INC HL
        EX DE,HL
        POP HL
        RET
s_mismatch:
        POP HL
s_next:
        DEC HL
        DEC HL
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        JR s_loop
s_none_pop:
        POP HL
s_none:
        LD DE,0
        RET

; DE = PAD -> A=1, DE=value | A=0
P_NUMBER:
        RST $18
        CALL number
        PUSH AF
IFDEF SYNTON16
        LD A,(NUMF)
        OR A
        JR Z, pnum_int
        LD DE,(FNUM+0)
        RST $10
        LD DE,(FNUM+2)
        RST $10
        POP AF
        JP NEXT
pnum_int:
ENDIF
        RST $10
        POP AF
        JP NEXT

number:
IFDEF SYNTON16
        XOR A
        LD (NUMF),A
        PUSH DE
        CALL fp_parse
        POP DE
        OR A
        RET NZ
ENDIF
        LD A,(DE)
        LD (T0),A
        OR A
        JR Z, num_fail
        INC DE
        LD HL,0
        XOR A
        LD (T1),A
        LD A,(DE)
        CP '-'
        JR NZ, num_start
        LD A,1
        LD (T1),A
        INC DE
        LD A,(T0)
        DEC A
        LD (T0),A
        OR A
        JR Z, num_fail
num_start:
        LD A,(BASE)
        LD (T3),A
num_loop:
        LD A,(DE)
        SUB '0'
        CP 10
        JR C, num_dig
        LD A,(DE)
        SUB 'A'
        CP 26
        JR NC, num_fail
        ADD A,10
num_dig:
        LD (T2),A
        LD A,(T3)
        LD B,A
        LD A,(T2)
        CP B
        JR NC, num_fail
        PUSH DE
        LD D,0
        LD A,(T3)
        LD E,A
        CALL MUL16
        POP DE
        LD A,(T2)
        LD C,A
        LD B,0
        ADD HL,BC
        INC DE
        LD A,(T0)
        DEC A
        LD (T0),A
        JR NZ, num_loop
        LD A,(T1)
        OR A
        JR Z, num_ok
        LD A,H
        CPL
        LD H,A
        LD A,L
        CPL
        LD L,A
        INC HL
num_ok:
        LD D,H
        LD E,L
        LD A,1
        RET
num_fail:
        XOR A
        LD DE,0
        RET

; ---------------------------------------------------------------------------
; EXECUTE: run a cfa and return to the current thread
; ---------------------------------------------------------------------------
P_EXECUTE:
        RST $18
        PUSH IX
        LD HL,TEMP
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        LD BC,H_EXIT
        LD (HL),C
        INC HL
        LD (HL),B
        LD IX,TEMP
        JP NEXT

; ---------------------------------------------------------------------------
; tick: parse a name and push its cfa
; ---------------------------------------------------------------------------
P_TICK:
        CALL word
        LD A,E
        OR D
        JR Z, tick_none
        CALL search
        LD A,E
        OR D
        JR Z, tick_none
        RST $10
        JP NEXT
tick_none:
        CALL print_q
        JP NEXT

; FORGET <name>: drop the word and everything newer, stock style.
P_FORGET:
        CALL word
        LD A,(PAD)
        OR A
        JP Z, print_q_next
        CALL search
        LD A,E
        OR D
        JP Z, print_q_next
        LD (T0),DE             ; cfa
        LD H,D
        LD L,E
        DEC HL                 ; length field
        LD A,(HL)
        AND $3F
        LD B,A
        PUSH HL
        LD E,B
        LD D,0
        OR A
        SBC HL,DE
        DEC HL
        DEC HL
        DEC HL
        DEC HL                 ; header start
        LD (STKBOT),HL
        POP HL
        DEC HL
        DEC HL                 ; link field
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD ($3C4C),DE          ; new word-list head
        CALL ADJUST_SPARE
        JP NEXT

print_q_next:
        CALL print_q
        JP NEXT

; ---------------------------------------------------------------------------
; interpreter
; ---------------------------------------------------------------------------
forth:
        XOR A
        LD (QRET),A
        CALL newline
prompt:
        CALL cursor_on
wait_key:
        LD HL,STATIN
        BIT 0,(HL)
        JR Z, wait_key
        RES 0,(HL)
        CALL cursor_off
        LD A,(KEYCOD)
        CP 13
        JR Z, do_enter
        CP 32
        JR C, do_edit
IFDEF SYNTON_DEV
        CALL ed_insert
        JP prompt
ELSE
        LD HL,(SCRPOS)
        LD A,H
        CP $27
        JR NC, prompt
        LD A,L
        CP $FF
        JR NC, prompt
        LD A,(KEYCOD)
        CALL emit
        JP prompt
ENDIF
do_edit:
        CALL edit_key
        JP prompt
do_enter:
        ; Stock order: the input row scrolls up to row 22 first, then the
        ; line is interpreted in place, so output (and PLOT) lands on the
        ; line the user typed instead of being scrolled away afterwards.
IFDEF SYNTON_DEV
        CALL scroll
        LD HL,(ENDBUF)
        LD DE,$0020
        OR A
        SBC HL,DE
        LD (ENDBUF),HL
        LD (SCRPOS),HL
        LD HL,$26C0
        LD (INPTR),HL
        CALL interpret
ELSE
        LD HL,(SCRPOS)
        LD (ENDBUF),HL
        CALL scroll
        LD HL,(ENDBUF)
        LD DE,$0020
        OR A
        SBC HL,DE
        LD (ENDBUF),HL
        LD (SCRPOS),HL
        LD HL,$26C0
        LD (INPTR),HL
        CALL interpret
ENDIF
        LD A,(QRET)
        OR A
        JR Z, do_enter_loop
        XOR A
        LD (QRET),A
        JP NEXT
do_enter_loop:
        JP forth

interpret:
        CALL word
        LD A,E
        OR D
        RET Z
        CALL search
        LD A,E
        OR D
        JR Z, not_found
        LD A,(FLAGS)
        AND $40
        JR Z, do_exec
        DEC DE
        LD A,(DE)
        INC DE
        AND $40
        JR NZ, do_exec
        CALL compile_cell
        JP interpret
do_exec:
        JP EXEC_WORD
EXEC_DONE:
        JP interpret
not_found:
        LD DE,PAD
        CALL number
        OR A
        JR Z, bad_word
IFDEF SYNTON16
        LD A,(NUMF)
        OR A
        JR NZ, nf_float
ENDIF
        LD A,(FLAGS)
        AND $40
        JR Z, push_num
        CALL compile_lit
        JP interpret
IFDEF SYNTON16
nf_float:
        LD A,(FLAGS)
        AND $40
        JR Z, nf_pushf
        CALL compile_fnum
        JP interpret
nf_pushf:
        LD DE,(FNUM+0)
        RST $10
        LD DE,(FNUM+2)
        RST $10
        JP interpret
ENDIF
push_num:
        RST $10
        JP interpret
bad_word:
        CALL print_q
        RET

; DE = cfa; run it and come back to EXEC_DONE
EXEC_WORD:
        LD HL,TEMP
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        LD BC,STOP_CF
        LD (HL),C
        INC HL
        LD (HL),B
        LD IX,TEMP
        JP NEXT
STOP_CF:
        DEFW P_STOP

print_q:
        LD A,'?'
        CALL emit
        RET

; A stock reference we could not resolve: report and continue rather than
; letting the stock value execute an unrelated word of ours.
P_UNKNOWN:
        CALL print_q
        JP NEXT

; ---------------------------------------------------------------------------
; compiler support
; ---------------------------------------------------------------------------
compile_cell:
        LD HL,(STKBOT)
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        LD (STKBOT),HL
        CALL ADJUST_SPARE
        RET

compile_lit:
        PUSH DE
        LD DE,H_LIT
        CALL compile_cell
        POP DE
        CALL compile_cell
        RET

cpush:
        LD BC,(CTRLSP)
        LD A,L
        LD (BC),A
        INC BC
        LD A,H
        LD (BC),A
        INC BC
        LD (CTRLSP),BC
        RET

cpop:
        LD BC,(CTRLSP)
        DEC BC
        LD A,(BC)
        LD H,A
        DEC BC
        LD A,(BC)
        LD L,A
        LD (CTRLSP),BC
        RET

; BC = offset address, DE = target
patch:
        PUSH DE
        INC BC
        INC BC
        LD H,B
        LD L,C
        OR A
        SBC HL,DE
        LD A,H
        CPL
        LD H,A
        LD A,L
        CPL
        LD L,A
        INC HL
        POP DE
        DEC BC
        DEC BC
        LD A,L
        LD (BC),A
        INC BC
        LD A,H
        LD (BC),A
        RET

; ---------------------------------------------------------------------------
; defining words
; ---------------------------------------------------------------------------
C_COLON:
        CALL word
        LD A,E
        OR D
        JR Z, c_colon_done
        LD DE,DOCOLON
        CALL create_header
        LD (STKBOT),HL
        CALL ADJUST_SPARE
        LD HL,FLAGS
        SET 6,(HL)
c_colon_done:
        JP NEXT

C_SEMI:
        LD DE,H_EXIT
        CALL compile_cell
        LD HL,FLAGS
        RES 6,(HL)
        LD DE,MSG_OK
        LD BC,3
        CALL print_type
        JP NEXT

C_IF:
        LD DE,H_QBRANCH
        CALL compile_cell
        LD HL,(STKBOT)
        CALL cpush
        INC HL
        INC HL
        LD (STKBOT),HL
        CALL ADJUST_SPARE
        JP NEXT

C_THEN:
        CALL cpop
        PUSH HL
        LD DE,(STKBOT)
        POP BC
        CALL patch
        JP NEXT

C_ELSE:
        LD DE,H_BRANCH
        CALL compile_cell
        LD HL,(STKBOT)
        PUSH HL
        INC HL
        INC HL
        LD (STKBOT),HL
        CALL ADJUST_SPARE
        CALL cpop
        PUSH HL
        POP BC
        POP DE
        INC DE
        INC DE
        CALL patch
        LD HL,(STKBOT)
        DEC HL
        DEC HL
        CALL cpush
        JP NEXT

C_BEGIN:
        LD HL,(STKBOT)
        CALL cpush
        JP NEXT

C_UNTIL:
        LD DE,H_QBRANCH
        CALL compile_cell
        LD BC,(STKBOT)
        PUSH BC
        CALL cpop
        LD D,H
        LD E,L
        POP BC
        CALL patch
        LD HL,(STKBOT)
        INC HL
        INC HL
        LD (STKBOT),HL
        CALL ADJUST_SPARE
        JP NEXT

C_DO:
        LD DE,H_DO
        CALL compile_cell
        LD HL,(STKBOT)
        CALL cpush
        INC HL
        INC HL
        LD (STKBOT),HL
        CALL ADJUST_SPARE
        LD HL,(STKBOT)
        CALL cpush
        JP NEXT

C_LOOP:
        LD DE,H_LOOP
        CALL compile_cell
        LD BC,(STKBOT)
        PUSH BC
        CALL cpop
        LD D,H
        LD E,L
        POP BC
        CALL patch
        LD HL,(STKBOT)
        INC HL
        INC HL
        LD (STKBOT),HL
        CALL ADJUST_SPARE
        CALL cpop
        PUSH HL
        POP BC
        LD DE,(STKBOT)
        CALL patch
        JP NEXT

C_LPAREN:
        LD HL,(INPTR)
        LD BC,(ENDBUF)
lp_loop:
        LD A,H
        CP B
        JR NZ, lp_chk
        LD A,L
        CP C
        JR Z, lp_done
lp_chk:
        LD A,(HL)
        INC HL
        CP ')'
        JR NZ, lp_loop
lp_done:
        LD (INPTR),HL
        JP NEXT

C_DOTQ:
        LD DE,DOTQ_CF
        CALL compile_cell
        LD HL,(STKBOT)
        LD (HL),0
        INC HL
        PUSH HL
        XOR A
        LD (T6),A
        LD DE,(INPTR)
        LD BC,(ENDBUF)
dq_loop:
        LD A,D
        CP B
        JR NZ, dq_chk
        LD A,E
        CP C
        JR Z, dq_done
dq_chk:
        LD A,(DE)
        INC DE
        CP '"'
        JR Z, dq_done
        LD (HL),A
        INC HL
        LD A,(T6)
        INC A
        LD (T6),A
        JR dq_loop
dq_done:
        LD (INPTR),DE
        POP HL
        DEC HL
        LD A,(T6)
        LD (HL),A
        INC HL
        LD E,A
        LD D,0
        ADD HL,DE
        LD (STKBOT),HL
        CALL ADJUST_SPARE
        JP NEXT
DOTQ_CF:
        DEFW P_DOTQ

; create a header; DE = code address; returns HL = body address
create_header:
        LD (CODE_TMP),DE
        LD HL,(STKBOT)
        LD A,(PAD)
        LD (LEN_TMP),A
        LD B,A
        LD DE,PAD+1
ch_copy:
        LD A,(DE)
        INC DE
        DEC B
        JR Z, ch_last
        LD (HL),A
        INC HL
        JR ch_copy
ch_last:
        OR $80
        LD (HL),A
        INC HL
        XOR A
        LD (HL),A
        INC HL
        LD (HL),A
        INC HL
        PUSH HL
        LD HL,(CONTEXT)
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        POP DE
        LD A,L
        LD (DE),A
        INC DE
        LD A,H
        LD (DE),A
        INC DE
        LD A,(LEN_TMP)
        LD (DE),A
        INC DE
        LD HL,(CODE_TMP)
        LD A,L
        LD (DE),A
        INC DE
        LD A,H
        LD (DE),A
        INC DE
        LD H,D
        LD L,E
        DEC HL
        DEC HL
        DEC HL
        PUSH DE
        LD BC,(CONTEXT)
        LD A,L
        LD (BC),A
        INC BC
        LD A,H
        LD (BC),A
        POP HL
        RET

C_VARIABLE:
        CALL word
        LD A,E
        OR D
        JR Z, c_var_done
        RST $18
        LD (VAL_TMP),DE
        LD DE,P_DOBODY
        CALL create_header
        LD DE,(VAL_TMP)
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        LD (STKBOT),HL
        CALL ADJUST_SPARE
c_var_done:
        JP NEXT

C_CONSTANT:
        CALL word
        LD A,E
        OR D
        JR Z, c_const_done
        RST $18
        LD (VAL_TMP),DE
        LD DE,P_DOCONST
        CALL create_header
        LD DE,(VAL_TMP)
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        LD (STKBOT),HL
        CALL ADJUST_SPARE
c_const_done:
        JP NEXT

C_CREATE:
        CALL word
        LD A,E
        OR D
        JR Z, c_create_done
        LD DE,P_DOBODY
        CALL create_header
        LD (STKBOT),HL
        CALL ADJUST_SPARE
c_create_done:
        JP NEXT

; ---------------------------------------------------------------------------
; M4 I/O: AT, PLOT, BEEP, INKEY
; ---------------------------------------------------------------------------
P_AT:
        RST $18                ; col
        CALL popbc             ; row
        LD A,B
        OR A
        JR NZ, at_err
        LD A,C
        CP 23
        JR NC, at_err
        LD H,0
        LD L,C
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD A,E
        AND $1F
        LD E,A
        LD D,0
        ADD HL,DE
        LD DE,$2400
        ADD HL,DE
        LD (SCRPOS),HL
        JP NEXT
at_err:
        CALL print_q
        JP NEXT

; PLOT ( x y n -- ).  Geometry: col=x/2, row=22-y/2; quadrants
; bit0=TR bit1=TL bit2=BR; the 16 combinations live in $10-$17/$90-$97.
P_PLOT:
        RST $18                ; DE = n
        LD A,E
        AND $03
        LD (T4),A              ; mode
        CALL popbc             ; BC = y (clobbers HL/BC)
        LD A,C
        LD (T2),A
        LD A,B
        LD (T3),A
        CALL pophl             ; HL = x (clobbers BC/HL)
        LD A,L
        LD (T0),A
        LD A,H
        LD (T1),A
        LD A,(T1)
        OR A
        JP NZ, plot_done
        LD A,(T0)
        CP 64
        JP NC, plot_done
        LD A,(T3)
        OR A
        JP NZ, plot_done
        LD A,(T2)
        CP 48
        JP NC, plot_done
        LD A,(T0)
        SRL A
        LD (T1),A              ; col
        LD A,(T2)
        SRL A
        LD B,A
        LD A,22
        SUB B
        AND $1F                ; y=46/47 wrap to row 31 ($27E0), as the stock
        LD B,A                 ; row
        LD H,0
        LD L,B
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD A,(T1)
        LD E,A
        LD D,0
        ADD HL,DE
        LD DE,$2400
        ADD HL,DE
        LD (PLOT_ADDR),HL
        LD A,(HL)
        LD C,A                 ; keep the inverse-video bit
        AND $7F
        CP $10
        JR C, plot_norm
        CP $18
        JR C, plot_norm_done
plot_norm:
        LD A,$10
plot_norm_done:
        LD B,A                 ; graphics code $10-$17
        LD A,C
        AND $80
        JR Z, plot_idx_base
        LD A,B
        AND $07
        ADD A,8               ; $90-$97 table half
        JR plot_idx
plot_idx_base:
        LD A,B
        AND $07
plot_idx:
        LD E,A
        LD D,0
        LD HL,QUAD
        ADD HL,DE
        LD A,(HL)
        LD (T5),A              ; pattern
        LD A,(T2)
        AND 1
        LD B,A                 ; top?
        LD A,(T0)
        AND 1
        LD C,A                 ; right?
        LD A,B
        OR A
        JR Z, plot_bot
        LD A,C
        OR A
        JR Z, plot_tl
        LD A,2                 ; TR
        JR plot_bit
plot_tl:
        LD A,1                 ; TL
        JR plot_bit
plot_bot:
        LD A,C
        OR A
        JR Z, plot_bl
        LD A,8                 ; BR
        JR plot_bit
plot_bl:
        LD A,4                 ; BL
plot_bit:
        LD C,A
        LD A,(T4)
        CP 1
        JR Z, plot_set
        CP 3
        JR Z, plot_toggle
        CP 0
        JR Z, plot_clear
        JR plot_coords
plot_set:
        LD A,(T5)
        OR C
        LD (T5),A
        JR plot_encode
plot_toggle:
        LD A,(T5)
        XOR C
        LD (T5),A
        JR plot_encode
plot_clear:
        LD A,C
        CPL
        LD C,A
        LD A,(T5)
        AND C
        LD (T5),A
plot_encode:
        LD A,(T5)
        LD E,A
        LD D,0
        LD HL,CODE
        ADD HL,DE
        LD A,(HL)
        LD HL,(PLOT_ADDR)
        LD (HL),A
plot_coords:
        LD A,(T0)
        LD (XCOORD),A
        LD A,(T2)
        LD (YCOORD),A
plot_done:
        JP NEXT

QUAD:
        DB 0,2,1,3,8,10,9,11,15,13,14,12,7,5,6,4
CODE:
        DB $10,$12,$11,$13,$97,$95,$96,$94
        DB $14,$16,$15,$17,$93,$91,$92,$90

; BEEP ( m n -- ): period 8*m us, n ms.
P_BEEP:
        RST $18                ; DE = n (duration, ms)
        CALL popbc             ; BC = m (8*m us period)
        LD A,B
        OR C
        JP Z, NEXT             ; m = 0: no tone
        LD (T0),DE             ; n
        LD (T2),BC             ; m
        LD HL,(T0)
        LD DE,125
        CALL MUL16             ; n*125
        LD DE,(T2)
        CALL UDIV              ; full periods = n*125/m  (125 x 8 us = 1 ms)
        LD (CODE_TMP),HL       ; period counter (2 bytes)
        ; Each delay loop is 13*m T (one T unit = 4/13 us, so 13*m T is
        ; the 4*m us half-period).  Trim the fixed instruction overhead
        ; separately per half so both halves land on ~13*m T (401 us at
        ; m=100); the out->in half carries the loop bookkeeping.
        LD A,(T2)
        SUB 1
        JR NC, beep_trim1
        LD A,1
beep_trim1:
        LD (T6),A
        LD A,(T2)
        SUB 7
        JR NC, beep_trim2
        LD A,1
beep_trim2:
        LD (T7),A
beep_loop:
        LD HL,(CODE_TMP)
        LD A,H
        OR L
        JR Z, beep_done
        DEC HL
        LD (CODE_TMP),HL
        IN A,($FE)             ; diaphragm in
        LD A,(T6)
        LD B,A
beep_d1:
        DJNZ beep_d1
        OUT ($FE),A            ; diaphragm out
        LD A,(T7)
        LD B,A
beep_d2:
        DJNZ beep_d2
        JR beep_loop
beep_done:
        JP NEXT

P_INKEY:
        CALL keyscan
        LD E,A
        LD D,0
        OR A
        JR Z, inkey_push
        ; Consume the key so the editor's interrupt latch does not echo a
        ; key that INKEY has already returned (shared-scan behaviour).
        LD HL,STATIN
        RES 0,(HL)
        LD HL,KEYCOD
        LD (HL),A
inkey_push:
        RST $10
        JP NEXT

; editor keys (< 32): DEL=5, DEL-LINE=10, LEFT=1, RIGHT=3;
; dev adds CAPS=2, GRAPH=4, UP=7, INV=8, DOWN=9.
IFDEF SYNTON_DEV
ed_insert:
        ; A = character; insert at CURSOR, shifting the logical line right.
        LD B,A
ei_graph:
        LD A,(STATIN)
        LD D,A
        BIT 2,A
        JR Z, ei_inv
        LD A,B
        AND $9F
        LD B,A
ei_inv:
        BIT 3,D
        JR Z, ei_room
        LD A,B
        OR $80
        LD B,A
ei_room:
        LD A,B
        LD (CURSAVE),A
        LD HL,(ENDBUF)
        LD A,H
        CP $27
        RET NC                  ; line is full
        LD DE,(CURSOR)
        OR A
        SBC HL,DE               ; BC = ENDBUF - CURSOR
        LD B,H
        LD C,L
        LD A,B
        OR C
        JR Z, ei_write
        LD HL,(ENDBUF)
        DEC HL
        LD DE,(ENDBUF)
        LDDR
ei_write:
        LD HL,(CURSOR)
        LD A,(CURSAVE)
        LD (HL),A
        INC HL
        LD (CURSOR),HL
        LD (SCRPOS),HL
        LD HL,(ENDBUF)
        INC HL
        LD (ENDBUF),HL
        RET

edit_key:
        CP 1
        JP Z, ed_left
        CP 2
        JP Z, ed_caps
        CP 3
        JP Z, ed_right
        CP 4
        JP Z, ed_graph
        CP 5
        JP Z, ed_del
        CP 7
        JP Z, ed_up
        CP 8
        JP Z, ed_inv
        CP 9
        JP Z, ed_down
        CP 10
        JP Z, ed_delline
        RET
ed_left:
        LD HL,(CURSOR)
        LD DE,$26E0
        OR A
        SBC HL,DE
        RET Z
        LD HL,(CURSOR)
        DEC HL
        LD (CURSOR),HL
        LD (SCRPOS),HL
        RET
ed_right:
        LD HL,(CURSOR)
        LD DE,(ENDBUF)
        OR A
        SBC HL,DE
        RET Z
        LD HL,(CURSOR)
        INC HL
        LD (CURSOR),HL
        LD (SCRPOS),HL
        RET
ed_up:
        LD HL,$26E0
        JR ed_setcur
ed_down:
        LD HL,(ENDBUF)
ed_setcur:
        LD (CURSOR),HL
        LD (SCRPOS),HL
        RET
ed_caps:
        LD A,2
        JR ed_toggle
ed_graph:
        LD A,4
        JR ed_toggle
ed_inv:
        LD A,8
ed_toggle:
        LD HL,STATIN
        XOR (HL)
        LD (HL),A
        RET
ed_del:
        LD HL,(CURSOR)
        LD DE,$26E0
        OR A
        SBC HL,DE
        RET Z
        LD HL,(ENDBUF)
        LD DE,(CURSOR)
        OR A
        SBC HL,DE
        LD B,H
        LD C,L
        LD A,B
        OR C
        JR Z, ed_del_done
        LD HL,(CURSOR)
        LD DE,(CURSOR)
        DEC DE
        LDIR
ed_del_done:
        LD HL,(CURSOR)
        DEC HL
        LD (CURSOR),HL
        LD (SCRPOS),HL
        LD HL,(ENDBUF)
        DEC HL
        LD (ENDBUF),HL
        LD (HL),32
        RET
ed_delline:
        JP newline
ELSE
edit_key:
        CP 5
        JR Z, ed_del
        CP 10
        JR Z, ed_delline
        CP 1
        JR Z, ed_left
        CP 3
        JR Z, ed_right
        RET
ed_del:
        LD HL,(SCRPOS)
        LD DE,$26E0
        OR A
        SBC HL,DE
        RET Z
        LD HL,(SCRPOS)
        DEC HL
        LD (SCRPOS),HL
        LD (HL),32
        RET
ed_delline:
        LD HL,$26E0
        LD B,32
ed_dl_loop:
        LD (HL),32
        INC HL
        DJNZ ed_dl_loop
        LD HL,$26E0
        LD (SCRPOS),HL
        RET
ed_left:
        LD HL,(SCRPOS)
        LD DE,$26E0
        OR A
        SBC HL,DE
        RET Z
        LD HL,(SCRPOS)
        DEC HL
        LD (SCRPOS),HL
        RET
ed_right:
        LD HL,(SCRPOS)
        LD DE,$26FF
        OR A
        SBC HL,DE
        RET NC
        LD HL,(SCRPOS)
        INC HL
        LD (SCRPOS),HL
        RET
ENDIF


; ---------------------------------------------------------------------------
; M5 tape: SAVE and LOAD (stock pulse law, our own dictionary layout)
; ---------------------------------------------------------------------------
; tape_pulse: HL = delay units; toggles the tape output and holds it.
TAPE_PULSE:
        LD A,(TAPE_LVL)
        XOR $08
        LD (TAPE_LVL),A
        LD B,A
        LD C,$FE
        OUT (C),A
TP_DELAY:
        DEC HL
        LD A,H
        OR L
        JR NZ, TP_DELAY
        RET

; Pilot: TAPE_PULS pulses of PILOT_N units.
WRITE_PILOT:
        LD HL,(TAPE_PULS)
WP_LOOP:
        PUSH HL
        LD HL,PILOT_N
        CALL TAPE_PULSE
        POP HL
        DEC HL
        LD A,H
        OR L
        JR NZ, WP_LOOP
        RET

WRITE_SYNC:
        LD HL,SYNC1_N
        CALL TAPE_PULSE
        LD HL,SYNC2_N
        CALL TAPE_PULSE
        RET

; A = byte, MSB first as two equal pulses per bit.
TAPE_WRITE_BYTE:
        LD (TAPE_BYTE),A
        LD A,8
        LD (TAPE_BITS),A
TWB_LOOP:
        LD A,(TAPE_BYTE)
        SLA A                  ; carry = MSB
        LD (TAPE_BYTE),A
        JR C, TWB_ONE
        LD HL,BIT0_N
        JR TWB_EMIT
TWB_ONE:
        LD HL,BIT1_N
TWB_EMIT:
        PUSH HL
        CALL TAPE_PULSE
        POP HL
        ; the second half also carries the bit-loop bookkeeping before the
        ; next pulse, so trim it to keep both halves the same length.  The
        ; last bit of a byte also carries the next-byte setup, so trim a
        ; little more, but stay inside the decoder's short-pulse band.
        LD DE,2
        LD A,(TAPE_BITS)
        CP 1
        JR NZ, TWB_TRIM
        LD DE,9
TWB_TRIM:
        OR A
        SBC HL,DE
        CALL TAPE_PULSE
        LD A,(TAPE_BITS)
        DEC A
        LD (TAPE_BITS),A
        JR NZ, TWB_LOOP
        RET

; HL = source, BC = count; writes the bytes then the XOR checksum.
TAPE_WRITE_PAYLOAD:
        XOR A
        LD (TAPE_SUM),A
TWP_LOOP:
        LD A,B
        OR C
        JR Z, TWP_DONE
        LD A,(HL)
        PUSH HL
        PUSH BC
        CALL TAPE_WRITE_BYTE
        POP BC
        POP HL
        LD A,(HL)
        LD D,A
        LD A,(TAPE_SUM)
        XOR D
        LD (TAPE_SUM),A
        INC HL
        DEC BC
        JR TWP_LOOP
TWP_DONE:
        LD A,(TAPE_SUM)
        CALL TAPE_WRITE_BYTE
        RET

; wait for the next edge; TAPE_PREV becomes the level after it, i.e. the
; start of a pulse.
TAPE_WAIT_EDGE:
        LD A,(TAPE_PREV)
        LD D,A
        LD BC,$7FFE
        LD HL,0
TWE_LOOP:
        INC HL
        LD A,H
        OR L
        JR Z, TWE_FAIL         ; no tape: give up after one full wrap
        IN A,(C)
        AND $20
        CP D
        JR Z, TWE_LOOP
        LD (TAPE_PREV),A
        OR A
        RET
TWE_FAIL:
        SCF
        RET

; measure the pulse that starts at the last edge.  Returns HL = loop units
; (~41 T each); TAPE_PREV is left at the next pulse's start, so the next
; call measures immediately (no pulse is skipped).
TAPE_MEASURE:
        LD A,(TAPE_PREV)
        LD D,A
        LD BC,$7FFE
        LD HL,0
TRP_MEAS:
        INC HL
        LD A,H
        OR L
        JR Z, TRP_TIMEOUT      ; no edge for a full 16-bit wrap
        IN A,(C)
        AND $20
        CP D
        JR Z, TRP_MEAS
        LD (TAPE_PREV),A
        RET
TRP_TIMEOUT:
        LD HL,0
        RET

; Wait out the leader and the two sync pulses.
; A = marker, HL = source, BC = length: write the marker byte and its
; payload back to back so the inter-byte gap stays stock-sized.
IFDEF SYNTON16
TAPE_MARK_PAYLOAD:
        PUSH HL
        PUSH BC
        CALL TAPE_WRITE_BYTE
        POP BC
        POP HL
        JP TAPE_WRITE_PAYLOAD
ENDIF

READ_BLOCK_START:
        CALL TAPE_SYNC_PREV
        CALL TAPE_WAIT_EDGE
        RET C                  ; no edge: no tape / end of tape
RBS_WAIT:
        CALL TAPE_MEASURE
        LD A,H
        OR L
        JR Z, RBS_FAIL         ; counter wrapped with no edge
        LD A,H
        OR A
        JR NZ, RBS_RUN         ; > 255 units: a leader pulse
        LD A,L
        CP PILOT_MIN
        JR C, RBS_WAIT
RBS_RUN:
        CALL TAPE_MEASURE
        LD A,H
        OR A
        JR NZ, RBS_RUN
        LD A,L
        CP PILOT_MIN
        JR NC, RBS_RUN
        ; the pulse that ended the leader was sync 1; take sync 2
        CALL TAPE_MEASURE
        OR A
        RET
RBS_FAIL:
        SCF
        RET

TAPE_SYNC_PREV:
        LD BC,$7FFE
        IN A,(C)
        AND $20
        LD (TAPE_PREV),A
        RET

; Read one bit: two consecutive pulses of the same length, measured without
; returning between them.  A call boundary inside a pulse used to split the
; timing and misclassify the occasional bit on stock tapes.
TAPE_READ_BIT:
        LD A,(TAPE_PREV)
        LD D,A
        LD BC,$7FFE
        LD HL,0
        LD E,2
TRB_WAIT:
        INC HL
        IN A,(C)
        AND $20
        CP D
        JR Z, TRB_WAIT
        LD (TAPE_PREV),A
        LD D,A
        DEC E
        JR NZ, TRB_WAIT
        LD A,H
        OR A
        JR NZ, TRB_LONG
        LD A,L
        CP 41                  ; short cell ~28 units, long ~54
        JR NC, TRB_LONG
        OR A
        RET
TRB_LONG:
        SCF
        RET

; A = byte read (MSB first; every bit is two pulses).
TAPE_READ_BYTE:
        XOR A
        LD (TAPE_BYTE),A
        LD A,8
        LD (TAPE_BITS),A
TRB_LOOP:
        CALL TAPE_READ_BIT
        LD A,(TAPE_BYTE)
        RLA                     ; shift in the bit (carry from the read)
        LD (TAPE_BYTE),A
        LD A,(TAPE_BITS)
        DEC A
        LD (TAPE_BITS),A
        JR NZ, TRB_LOOP
        LD A,(TAPE_BYTE)
        RET

; HL = destination, BC = count; checksum in TAPE_SUM.
TAPE_READ_PAYLOAD:
        XOR A
        LD (TAPE_SUM),A
TRP_LOOP:
        LD A,B
        OR C
        JR Z, TRP_DONE
        PUSH HL
        PUSH BC
        CALL TAPE_READ_BYTE
        POP BC
        POP HL
        LD (HL),A
        INC HL
        LD D,A
        LD A,(TAPE_SUM)
        XOR D
        LD (TAPE_SUM),A
        DEC BC
        JR TRP_LOOP
TRP_DONE:
        RET

; BC = count; read and discard, still accumulating the XOR checksum.
TAPE_SKIP_PAYLOAD:
        XOR A
        LD (TAPE_SUM),A
TSP_LOOP:
        LD A,B
        OR C
        RET Z
        PUSH BC
        CALL TAPE_READ_BYTE
        POP BC
        LD D,A
        LD A,(TAPE_SUM)
        XOR D
        LD (TAPE_SUM),A
        DEC BC
        JR TSP_LOOP

; SAVE <name>: write the dictionary [$3C51,HERE) as two stock blocks.
P_SAVE:
        CALL word
        LD A,(PAD)
        OR A
        JP Z, tape_err
        DI
        CALL TAPE_NAME_IN_HDR
        XOR A
        LD (TAPE_HDR),A        ; type 0 = dictionary
        LD HL,(STKBOT)
        LD DE,$3C51
        OR A
        SBC HL,DE
        LD (TAPE_LEN),HL
        LD (TAPE_HDR+11),HL
        LD HL,$3C51
        LD (TAPE_HDR+13),HL
        LD HL,($3C4C)          ; word-list head (latest len byte)
        LD (TAPE_HDR+15),HL
        LD HL,(CURRENT)
        LD (TAPE_HDR+17),HL
        LD HL,(CONTEXT)
        LD (TAPE_HDR+19),HL
        LD HL,(VOCLNK)
        LD (TAPE_HDR+21),HL
        LD HL,(STKBOT)
        LD (TAPE_HDR+23),HL
        XOR A
        LD (TAPE_LVL),A
        LD HL,8192
        LD (TAPE_PULS),HL
        CALL WRITE_PILOT
        CALL WRITE_SYNC
        XOR A
        CALL TAPE_WRITE_BYTE   ; header marker 0
        LD HL,TAPE_HDR
        LD BC,25
        CALL TAPE_WRITE_PAYLOAD
        LD HL,1024
        LD (TAPE_PULS),HL
        CALL WRITE_PILOT
        CALL WRITE_SYNC
        LD A,$FF
        CALL TAPE_WRITE_BYTE   ; data marker $FF
        LD HL,$3C51
        LD BC,(TAPE_LEN)
        CALL TAPE_WRITE_PAYLOAD
        LD HL,TAIL_N
        CALL TAPE_PULSE
        LD HL,MARK_N
        CALL TAPE_PULSE
        CALL print_ok
        EI
        JP NEXT

; LOAD <name>: read a header and data block, restore the dictionary.
P_LOAD:
        CALL word
        LD A,(PAD)
        OR A
        JP Z, tape_err
        DI
        CALL TAPE_NAME_IN_REQ
LOAD_NEXT:
        CALL READ_BLOCK_START
        JP C, tape_err
        CALL TAPE_READ_BYTE
        LD (T0),A              ; block type (0 = dictionary)
        LD HL,TAPE_HDR
        LD BC,25
        CALL TAPE_READ_PAYLOAD
        CALL TAPE_READ_BYTE
        LD D,A
        LD A,(TAPE_SUM)
        CP D
        JP NZ, tape_err
        LD A,(T0)
        OR A
        JP NZ, LOAD_SKIP       ; a bytes file, not a dictionary
        ; name must match the one requested
        LD HL,TAPE_HDR+1
        LD DE,TAPE_REQ
        LD B,10
LD_CMP:
        LD A,(DE)
        CP (HL)
        JP NZ, LOAD_SKIP
        INC HL
        INC DE
        DJNZ LD_CMP
        CALL READ_BLOCK_START
        JP C, tape_err
        CALL TAPE_READ_BYTE
        CP $FF
        JP NZ, tape_err
        LD HL,(TAPE_HDR+13)
        LD (TAPE_PTR),HL
        LD HL,(TAPE_HDR+11)
        LD (TAPE_LEN),HL
        LD HL,(TAPE_PTR)
        LD BC,(TAPE_LEN)
        CALL TAPE_READ_PAYLOAD
        CALL TAPE_READ_BYTE
        LD D,A
        LD A,(TAPE_SUM)
        CP D
        JP NZ, tape_err
        ; restore the dictionary chain and stack base
        LD HL,(TAPE_HDR+15)
        LD ($3C4C),HL
        LD HL,(TAPE_HDR+17)
        LD (CURRENT),HL
        LD HL,(TAPE_HDR+19)
        LD (CONTEXT),HL
        LD HL,(TAPE_HDR+21)
        LD (VOCLNK),HL
        LD HL,(TAPE_HDR+23)
        LD (STKBOT),HL
        CALL FIX_DICT
        CALL ADJUST_SPARE
        CALL print_ok
        EI
        JP NEXT

; Not the requested name: consume the matching data block and search on.
LOAD_SKIP:
        CALL READ_BLOCK_START
        JP C, tape_err
        CALL TAPE_READ_BYTE     ; data marker
        LD HL,(TAPE_HDR+11)
        LD (TAPE_LEN),HL
        LD B,H
        LD C,L
        CALL TAPE_SKIP_PAYLOAD
        CALL TAPE_READ_BYTE     ; block checksum (discarded)
        JP LOAD_NEXT

; copy the parsed name (PAD) into the header name field, space-padded.
TAPE_NAME_IN_HDR:
        LD DE,TAPE_HDR+1
        JR TAPE_NAME_COPY
; ... and into the LOAD request buffer.
TAPE_NAME_IN_REQ:
        LD DE,TAPE_REQ
TAPE_NAME_COPY:
        LD H,D
        LD L,E
        LD B,10
        LD A,32
TNP_FILL:
        LD (HL),A
        INC HL
        DJNZ TNP_FILL
        LD A,(PAD)
        CP 11
        JR C, TNP_LEN
        LD A,10
TNP_LEN:
        LD B,A
        OR A
        RET Z
        LD HL,PAD+1
TNP_LOOP:
        LD A,(HL)
        LD (DE),A
        INC HL
        INC DE
        DJNZ TNP_LOOP
        RET

print_ok:
        LD DE,MSG_OK
        LD BC,3
        CALL print_type
        RET

tape_err:
        CALL print_q
        EI
        JP NEXT

; ---------------------------------------------------------------------------
; screen helpers
; ---------------------------------------------------------------------------
newline:
        LD HL,$26E0
        LD B,32
nl_loop:
        LD (HL),32
        INC HL
        DJNZ nl_loop
        LD HL,$26E0
        LD (SCRPOS),HL
        LD (INPTR),HL
        LD (ENDBUF),HL
IFDEF SYNTON_DEV
        LD (CURSOR),HL
ENDIF
        RET

scroll:
        LD HL,$2420
        LD DE,$2400
        LD BC,$02E0
        LDIR
        LD HL,$26E0
        LD B,32
sc_loop:
        LD (HL),32
        INC HL
        DJNZ sc_loop
        LD HL,$26E0
        LD (SCRPOS),HL
        RET

print_type:
        ; DE = address, BC = length
pt_loop:
        LD A,B
        OR C
        RET Z
        LD A,(DE)
        CALL emit
        INC DE
        DEC BC
        JR pt_loop

MSG_OK:
        DB " OK"

; ---------------------------------------------------------------------------
; M6 stock-compatibility words
;
; The preserved tapes reference these by code-field address.  Our LOAD
; rewrites those references to the code fields of the words below, so the
; implementations are ours and the addresses are free.
; ---------------------------------------------------------------------------

; CLS ( -- ) clear the screen.
P_CLS:
        ; The interpreter parses the input line out of screen memory, so a
        ; plain clear would erase the words after CLS.  Copy the remainder to
        ; CLS_BUF and point the parser there.
        LD HL,(INPTR)
        LD DE,CLS_BUF
        LD BC,(ENDBUF)
CLS_CP:
        LD A,H
        CP B
        JR NZ, CLS_CC
        LD A,L
        CP C
        JR Z, CLS_CD
CLS_CC:
        LD A,(HL)
        LD (DE),A
        INC HL
        INC DE
        JR CLS_CP
CLS_CD:
        PUSH DE
        CALL cls
        POP DE
        LD (ENDBUF),DE
        LD HL,CLS_BUF
        LD (INPTR),HL
        LD HL,$2400
        LD (SCRPOS),HL
        XOR A
        LD (XCOORD),A
        LD (YCOORD),A
        JP NEXT

; ABORT ( -- ) empty the data stack and return to the prompt.
P_ABORT:
        LD HL,(STKBOT)
        LD (SPARE),HL
        JP forth

; QUERY ( -- ) display the input row, read and interpret one line, then
; return to the caller (games use this to ask a question).
P_QUERY:
        LD HL,$26E0
        LD (SCRPOS),HL
        LD (INSCRN),HL
        LD (CURSOR),HL
        LD (ENDBUF),HL
        LD (LHALF),HL
        LD A,1
        LD (QRET),A
        JP prompt

; LINE ( -- ) interpret the current input buffer.
P_LINE:
        CALL interpret
        JP NEXT

; VLIST ( -- ) stock lists the vocabulary; ours acknowledges.
P_VLIST:
        CALL print_ok
        JP NEXT

; INVIS / FAST / SLOW ( -- ) compilation and timing controls.  Our compiler
; has no smudge bit and the emulator is frame-granular, so these are no-ops.
P_INVIS:
        JP NEXT
P_FAST:
        JP NEXT
P_SLOW:
        JP NEXT

; PICK ( ... n -- ... nth )  stock counts from 1: 1 PICK = DUP,
; 2 PICK = OVER.
P_PICK:
        RST $18
        LD H,D
        LD L,E
        ADD HL,HL              ; 2n
        LD B,H
        LD C,L
        LD HL,(SPARE)
        OR A
        SBC HL,BC              ; nth cell, counting the top as 1
        LD E,(HL)
        INC HL
        LD D,(HL)
        RST $10
        JP NEXT

; ROLL ( ... n -- ... ) move the nth item to the top, counting the
; top as 1 like stock: 2 ROLL = SWAP, 3 ROLL = ROT, 0 and 1 do nothing.
P_ROLL:
        RST $18
        LD A,D
        OR A
        JR NZ, ROLL_GO
        LD A,E
        CP 2
        JP C, NEXT             ; 0 and 1 ROLL are no-ops
ROLL_GO:
        LD H,D
        LD L,E
        ADD HL,HL
        LD B,H
        LD C,L
        LD HL,(SPARE)
        OR A
        SBC HL,BC
        LD (T0),HL             ; destination
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD (T2),DE             ; value
        INC HL                 ; source
ROLL_LP:
        LD DE,(SPARE)
        LD A,H
        CP D
        JR NZ, ROLL_CHK
        LD A,L
        CP E
        JR Z, ROLL_END
ROLL_CHK:
        JR NC, ROLL_END
        LD A,(HL)
        INC HL
        LD D,A
        LD A,(HL)
        LD E,A
        PUSH HL
        LD HL,(T0)
        LD (HL),D
        INC HL
        LD (HL),E
        INC HL
        LD (T0),HL
        POP HL
        INC HL
        JR ROLL_LP
ROLL_END:
        LD HL,(T0)
        LD DE,(T2)
        LD (HL),E
        INC HL
        LD (HL),D
        JP NEXT

; U< ( a b -- flag ) unsigned less-than.
P_ULT:
        RST $18
        CALL popbc
        LD H,B
        LD L,C
        OR A
        SBC HL,DE
        JR C, ult_yes
        LD DE,0
        RST $10
        JP NEXT
ult_yes:
        LD DE,1
        RST $10
        JP NEXT

; U* ( a b -- lo hi ) unsigned 16x16 -> 32.
P_UMUL:
        RST $18
        CALL popbc
        LD (T4),BC             ; multiplicand
        LD (T6),DE             ; multiplier
        LD HL,0
        LD (T0),HL             ; accumulator low
        LD (T2),HL             ; accumulator high
        LD A,16
        LD (UMCNT),A
UM_LOOP:
        LD HL,(T0)
        ADD HL,HL
        LD (T0),HL
        LD HL,(T2)
        ADC HL,HL
        LD (T2),HL
        LD HL,(T6)
        ADD HL,HL
        LD (T6),HL
        JR NC, UM_NEXT
        LD HL,(T0)
        LD BC,(T4)
        ADD HL,BC
        LD (T0),HL
        LD HL,(T2)
        LD BC,0
        ADC HL,BC
        LD (T2),HL
UM_NEXT:
        LD A,(UMCNT)
        DEC A
        LD (UMCNT),A
        JR NZ, UM_LOOP
        LD HL,(T0)
        CALL pushhl
        LD HL,(T2)
        CALL pushhl
        JP NEXT

; D+ ( lo1 hi1 lo2 hi2 -- lo3 hi3 )
P_DPLUS:
        RST $18
        LD (T2),DE             ; hi2
        CALL popbc
        LD (T4),BC             ; lo2
        RST $18
        LD (T6),DE             ; hi1
        CALL pophl             ; lo1
        LD DE,(T4)
        ADD HL,DE
        LD (T0),HL             ; low
        LD HL,(T6)
        LD DE,(T2)
        ADC HL,DE              ; high
        LD (T2),HL
        LD HL,(T0)
        CALL pushhl
        LD HL,(T2)
        CALL pushhl
        JP NEXT

; Stock CODE-word stub target.  A CODE word's entry does CALL $0FF0 with
; DE = body; the stock routine pushes DE and re-enters the thread, whose
; inline CALL then jumps to the body.  We skip that dance and run the body
; directly, returning through our NEXT at its JP (IY).
STOCK_0FF0:
        POP HL                  ; discard the inline-thread return address
        LD H,D
        LD L,E                  ; HL = machine-code body
        LD IY,NEXT
        JP (HL)

; Patch CALL/JP $0FF0 in a CODE body (HL = start, DE = replacement,
; scan 48 bytes).
PATCH_CODE:
        LD B,48
PC_LOOP:
        LD A,(HL)
        CP $CD
        JR Z, PC_MAYBE
        CP $C3
        JR Z, PC_MAYBE
        INC HL
        DJNZ PC_LOOP
        RET
PC_MAYBE:
        PUSH HL
        INC HL
        LD A,(HL)
        CP $F0
        JR NZ, PC_POP
        INC HL
        LD A,(HL)
        CP $0F
        JR NZ, PC_POP
        POP HL
        INC HL
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        DJNZ PC_LOOP
        RET
PC_POP:
        POP HL
        INC HL
        DJNZ PC_LOOP
        RET

; CALL ( addr -- ) enter a machine-code routine.  The stock convention is
; that the routine ends with JP (IY); we point IY at our NEXT.
P_CALL:
        RST $18
        LD H,D
        LD L,E
        LD IY,NEXT
        JP (HL)

; BLOAD / F+ are present in stock threads but not on the M6 runtime path;
; flag them rather than executing garbage.
P_BLOAD:
        CALL print_q
        JP NEXT
P_FPLUS:
        CALL print_q
        JP NEXT

; ---------------------------------------------------------------------------
; pictured numeric output: <# # #S #> HOLD SIGN
; A double is two cells, low then high (high on top).  The buffer grows
; down from NUMBUF.
; ---------------------------------------------------------------------------
P_LESSNUM:
        LD HL,NUMBUF
        LD (HLD),HL
        JP NEXT

; HOLD ( c -- ) prepend a character.
P_HOLD:
        RST $18
        LD HL,(HLD)
        DEC HL
        LD (HL),E
        LD (HLD),HL
        JP NEXT

; SIGN ( n -- ) prepend '-' when n is negative.
P_SIGN:
        RST $18
        BIT 7,D
        JR Z, sign_done
        LD HL,(HLD)
        DEC HL
        LD (HL),'-'
        LD (HLD),HL
sign_done:
        JP NEXT

; One digit: pop the double, divide by BASE, HOLD the remainder.
NUM_STEP:
        RST $18
        LD (T2),DE             ; dividend high
        CALL popbc
        LD (T4),BC             ; dividend low
        LD A,(BASE)
        LD IYL,A               ; divisor low (IY is free here)
        LD IYH,0
        LD HL,0                 ; remainder
        LD BC,(T4)
        LD DE,(T2)
        LD A,32
        LD (T6),A
DIV_LP:
        SLA C
        RL B
        RL E
        RL D
        ADC HL,HL
        LD A,IYH
        CP H
        JR C, DIV_SUB          ; dividend hi > divisor hi
        JR NZ, DIV_NOSUB
        LD A,IYL
        CP L
        JR C, DIV_SUB          ; remainder low > divisor low
        JR NZ, DIV_NOSUB
DIV_SUB:
        LD A,L
        SUB IYL
        LD L,A
        LD A,H
        SBC A,IYH
        LD H,A
        INC BC
DIV_NOSUB:
        LD A,(T6)
        DEC A
        LD (T6),A
        JR NZ, DIV_LP
        PUSH DE
        PUSH BC
        LD A,L                 ; remainder
        CP 10
        JR C, DIV_DIGIT
        ADD A,'A'-10
        JR DIV_HOLD
DIV_DIGIT:
        ADD A,'0'
DIV_HOLD:
        LD E,A
        LD HL,(HLD)
        DEC HL
        LD (HL),E
        LD (HLD),HL
        POP BC
        POP DE
        CALL pushbc
        CALL pushde
        RET

; '#' ( d1 -- d2 )
P_NUM:
        CALL NUM_STEP
        JP NEXT

; '#S' ( d -- 0 0 ) repeat until the double is zero.
P_NUMS:
NUMS_LP:
        LD HL,(SPARE)
        DEC HL
        LD D,(HL)
        DEC HL
        LD E,(HL)
        DEC HL
        LD B,(HL)
        DEC HL
        LD C,(HL)
        LD A,D
        OR E
        OR B
        OR C
        JR NZ, NUMS_MORE
        JP NEXT
NUMS_MORE:
        CALL NUM_STEP
        JR NUMS_LP

; '#>' ( d -- addr len ) drop the double, return the held string.
P_NUMGREATER:
        RST $18
        RST $18
        LD HL,(HLD)
        CALL pushhl
        LD HL,NUMBUF
        LD DE,(HLD)
        OR A
        SBC HL,DE              ; len = NUMBUF - HLD
        CALL pushhl
        JP NEXT

; ---------------------------------------------------------------------------
; M6 LOAD relocation
;
; Walk the dictionary just LOADed, top word first.  Header code values
; (DOCOLON, body-address, does>) are translated through CODE_TAB.  Colon
; bodies are parsed as threads, skipping the inline operands of LIT, BRANCH,
; ?BRANCH and STRING, and every stock code-field cell is rewritten through
; FIX_TAB.  Cells we do not recognise are left as loaded.
; ---------------------------------------------------------------------------
CF_LOOKUP:
        ; HL = stock code-field address; DE = ours, carry set when found.
        LD (FIXS),HL
        LD DE,FIX_TAB
CF_LP:
        LD A,(DE)
        LD L,A
        INC DE
        LD A,(DE)
        LD H,A
        INC DE
        LD A,H
        CP $FF
        JR NZ, CF_CMP
        LD A,L
        CP $FF
        JR Z, CF_NO
CF_CMP:
        LD A,(FIXS+1)
        CP H
        JR C, CF_NO            ; key high < entry high: past it
        JR NZ, CF_NEXT
        LD A,(FIXS)
        CP L
        JR C, CF_NO
        JR NZ, CF_NEXT
        LD A,(DE)
        LD L,A
        INC DE
        LD A,(DE)
        LD H,A
        EX DE,HL
        SCF
        RET
CF_NEXT:
        INC DE
        INC DE
        JR CF_LP
CF_NO:
        OR A
        RET

CODE_LOOKUP:
        LD (FIXS),HL
        LD DE,CODE_TAB
CL_LP:
        LD A,(DE)
        LD L,A
        INC DE
        LD A,(DE)
        LD H,A
        INC DE
        LD A,H
        CP $FF
        JR NZ, CL_CMP
        LD A,L
        CP $FF
        JR Z, CL_NO
CL_CMP:
        LD A,(FIXS+1)
        CP H
        JR C, CL_NO
        JR NZ, CL_NEXT
        LD A,(FIXS)
        CP L
        JR C, CL_NO
        JR NZ, CL_NEXT
        LD A,(DE)
        LD L,A
        INC DE
        LD A,(DE)
        LD H,A
        EX DE,HL
        SCF
        RET
CL_NEXT:
        INC DE
        INC DE
        JR CL_LP
CL_NO:
        OR A
        RET

FIX_DICT:
        ; Our own SAVE writes our header code values.  A stock dictionary
        ; still has DOCOLON/body-address/constant/does> code values from the
        ; 1982 ROM.  Use the code-value table so every stock form is covered
        ; (including $0FF5 constants), and skip relocation for our own tapes.
IFDEF SYNTON16
        ; A stock dictionary can end in a DOES> word whose code field is a
        ; RAM stub.  Scan up to 24 headers for a code value from CODE_TAB.
        LD HL,($3C4C)
        LD B,24
FIXD_SCAN:
        INC HL
        LD E,(HL)
        INC HL
        LD D,(HL)
        PUSH HL
        EX DE,HL
        CALL CODE_LOOKUP
        POP HL
        JR C, FIXD_SCAN_HIT
        DEC HL
        DEC HL
        DEC HL
        DEC HL
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD A,D
        CP $3C                 ; links run from $3C51 up into any RAM pack
        JR C, FIXD_SCAN_MISS
        JR NZ, FIXD_SCAN_OK
        LD A,E
        CP $51
        JR C, FIXD_SCAN_MISS
FIXD_SCAN_OK:
        EX DE,HL
        DEC B
        JR NZ, FIXD_SCAN
FIXD_SCAN_MISS:
        RET                     ; no stock code value: our dictionary
FIXD_SCAN_HIT:
        JR FIXD_STOCK
ELSE
        LD HL,($3C4C)
        INC HL
        LD E,(HL)
        INC HL
        LD D,(HL)
        EX DE,HL
        CALL CODE_LOOKUP
        RET NC                  ; not a stock code value: our dictionary
ENDIF
FIXD_STOCK:
        LD HL,($3C4C)          ; latest word's length-field address
        LD (FIXL),HL
        LD HL,(STKBOT)         ; top word's body ends here
        LD (FIXB),HL
FIXW_LOOP:
        LD HL,(FIXL)
        ; stop at the end of the loaded dictionary
        LD DE,(STKBOT)
        LD A,H
        CP D
        JP C, FIXW_RANGE
        JP NZ, FIXD_END
        LD A,L
        CP E
        JP NC, FIXD_END
FIXW_RANGE:
        LD A,H
        CP $3C                 ; below STKBOT (checked above), so a
        JP C, FIXD_END          ; 16K+ pack dictionary is walked too
        JR NZ, FIXW_ADDR_OK
        LD A,L
        CP $51
        JP C, FIXD_END
FIXW_ADDR_OK:
        ; header start = L - 4 - (mem[L] & $3F)
        LD A,(HL)
        AND $3F
        JP Z, FIXD_END          ; not a length field
        CP 41
        JP NC, FIXD_END
        LD E,A
        LD D,0
        LD HL,(FIXL)
        OR A
        SBC HL,DE
        DEC HL
        DEC HL
        DEC HL
        DEC HL
        LD (FIXH),HL
        ; header must lie inside the loaded dictionary
        LD A,H
        CP $3C
        JP C, FIXD_END
        JP NZ, FIXW_HDR_OK
        LD A,L
        CP $51
        JP C, FIXD_END
FIXW_HDR_OK:
        ; relocate the header code value
        LD HL,(FIXL)
        INC HL
        LD (FIXC),HL           ; code-field address
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD (FIXW),DE
        EX DE,HL
        PUSH HL
        CALL CODE_LOOKUP
        JR NC, FIXW_NOCODE
        POP HL
        LD HL,(FIXC)
        LD (HL),E
        INC HL
        LD (HL),D
        JR FIXW_THREAD
FIXW_NOCODE:
        POP HL
FIXW_THREAD:
        ; CODE words: patch the stock CALL $0FF0 stub in the RAM body
        LD HL,(FIXW)
        LD A,H
        CP $3C                 ; a RAM code value (cfa+2 is checked below)
        JR C, FIXW_COLON
        ; A CODE word's body starts at cfa+2; DOES> stubs live earlier,
        ; inside their defining word's body, which is walked below.
        LD DE,(FIXC)
        INC DE
        INC DE
        OR A
        SBC HL,DE
        JR NZ, FIXW_COLON
        LD DE,STOCK_0FF0
        LD HL,(FIXW)
        CALL PATCH_CODE
FIXW_COLON:
        ; Colon words, and DEFINER words (stock $1085) whose body is a
        ; thread carrying an inline DOES> stub.
        LD HL,(FIXW)
        LD A,H
        CP $0E
        JR NZ, fx_not_colon
        LD A,L
        CP $C3
        JR Z, fx_colon_ok
fx_not_colon:
        LD A,H
        CP $10
        JP NZ, FIXW_NEXT
        LD A,L
        CP $85
        JP NZ, FIXW_NEXT
fx_colon_ok:
        LD HL,(FIXL)
        INC HL
        INC HL
        INC HL
        LD (FIXI),HL
FX_TLOOP:
        LD HL,(FIXI)
        LD DE,(FIXB)
        LD A,H
        CP D
        JR C, FX_TGO
        JP NZ, FX_TSTOP
        LD A,L
        CP E
        JP NC, FX_TSTOP
FX_TGO:
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD (FIXW),DE
        ; DOES> stub: CALL $0FF0 is three machine bytes in an otherwise
        ; cell-aligned thread; retarget it to our DODOES and step over it.
        LD A,D
        CP $F0
        JR NZ, FX_CALL2
        LD A,E
        CP $CD
        JP Z, FX_DOES
FX_CALL2:
        ; EXIT ends the thread
        LD A,D
        CP $04
        JR NZ, FX_STRCHK
        LD A,E
        CP $B6
        JP Z, FX_EXIT
FX_STRCHK:
        ; STRING has a two-byte length cell and inline text
        LD A,D
        CP $13
        JR NZ, FX_SKIPCHK
        LD A,E
        CP $96
        JP Z, FX_STRING
FX_SKIPCHK:
        ; (DO) / (LOOP) / (LEAVE) carry a two-byte inline offset
        LD A,D
        CP $13
        JR NZ, FX_SK0
        LD A,E
        CP $32
        JP Z, FX_SKIP4
        CP $3C
        JP Z, FX_SKIP4
FX_SK0:
        ; LIT / stk-data / BRANCH / ?BRANCH carry an inline operand
        LD A,D
        CP $10
        JR NZ, FX_SK1
        LD A,E
IFDEF SYNTON16
        CP $64
        JP Z, FX_SKIP6         ; float literal: two data cells
ENDIF
        CP $4B
        JP Z, FX_SKIP3         ; stk-data: one-byte literal
        CP $11
        JR Z, FX_SKIP4
FX_SK1:
        LD A,D
        CP $12
        JR NZ, FX_REWRITE
        LD A,E
        CP $71
        JR C, FX_REWRITE
        CP $8E
        JR NC, FX_REWRITE
        JP FX_SKIP4            ; branch/?branch/headerless branch cells
FX_REWRITE:
        LD HL,(FIXW)
        CALL CF_LOOKUP
        JR C, FX_REW_WRITE
        ; a stock ROM-range cell we do not know: stub it, never execute it
        LD A,(FIXW+1)
        OR A
        JR NZ, FX_ADV2
        LD DE,H_UNKNOWN
        LD HL,(FIXI)
        LD (HL),E
        INC HL
        LD (HL),D
        JR FX_ADV2
FX_REW_WRITE:
        LD HL,(FIXI)
        LD (HL),E
        INC HL
        LD (HL),D
FX_ADV2:
        LD HL,(FIXI)
        INC HL
        INC HL
        LD (FIXI),HL
        JP FX_TLOOP
FX_SKIP4:
        LD HL,(FIXW)
        CALL CF_LOOKUP
        JR NC, FX_SKIP4A
        LD HL,(FIXI)
        LD (HL),E
        INC HL
        LD (HL),D
FX_SKIP4A:
        LD HL,(FIXI)
        INC HL
        INC HL
        INC HL
        INC HL
        LD (FIXI),HL
        JP FX_TLOOP
FX_SKIP3:
        LD HL,$104B
        CALL CF_LOOKUP
        JR NC, FX_SKIP3A
        LD HL,(FIXI)
        LD (HL),E
        INC HL
        LD (HL),D
FX_SKIP3A:
        LD HL,(FIXI)
        INC HL
        INC HL
        INC HL
        LD (FIXI),HL
        JP FX_TLOOP
FX_STRING:
        LD HL,$1396
        CALL CF_LOOKUP
        JR NC, FX_STRADV
        LD HL,(FIXI)
        LD (HL),E
        INC HL
        LD (HL),D
FX_STRADV:
        LD HL,(FIXI)
        INC HL
        INC HL
        LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL
        ADD HL,DE
        LD (FIXI),HL
        JP FX_TLOOP
FX_DOES:
        LD HL,(FIXI)
        INC HL
        LD DE,P_DODOES
        LD (HL),E
        INC HL
        LD (HL),D
        LD HL,(FIXI)
        INC HL
        INC HL
        INC HL
        LD (FIXI),HL
        JP FX_TLOOP

FX_EXIT:
        LD HL,$04B6
        CALL CF_LOOKUP
        JR NC, FX_ADV2
        LD HL,(FIXI)
        LD (HL),E
        INC HL
        LD (HL),D
        JP FX_ADV2
IFDEF SYNTON16
FX_SKIP6:
        LD HL,(FIXW)
        CALL CF_LOOKUP
        JR NC, FX_SKIP6A
        LD HL,(FIXI)
        LD (HL),E
        INC HL
        LD (HL),D
FX_SKIP6A:
        LD HL,(FIXI)
        LD DE,6
        ADD HL,DE
        LD (FIXI),HL
        JP FX_TLOOP
ENDIF
FX_TSTOP:
FIXW_NEXT:
        LD HL,(FIXH)
        LD (FIXB),HL           ; bound for the next (older) word
        LD HL,(FIXL)
        DEC HL
        DEC HL
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD (FIXL),DE
        JP FIXW_LOOP
FIXD_END:
        RET

IFDEF SYNTON16
        INCLUDE "kernel16.asm"
ENDIF

; ---------------------------------------------------------------------------
; M6 tables first, then the dictionary, so the stock pin area $1BB1 stays
; free.  The tables reference the dictionary labels symbolically.
M6_CODE_END:
        ORG M6_CODE_END+$10
IFDEF SYNTON16
  IFDEF SYNTON16_DEV
        INCLUDE "fixups16dev.asm"
  ELSE
        INCLUDE "fixups16.asm"
  ENDIF
ELSE
        INCLUDE "fixups.asm"
ENDIF
M6_TABLES_END:
        ORG M6_TABLES_END+$10
IFDEF SYNTON16
  IFDEF SYNTON16_DEV
        INCLUDE "dict16dev.asm"
  ELSE
        INCLUDE "dict16.asm"
  ENDIF
ELSE
        INCLUDE "dict.asm"
ENDIF
