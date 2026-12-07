; ===========================================================================
; ROGACE - a Rogue clone resident on the Jupiter Ace
; Phase 0/1 of the shakedown ladder (platform dossier docs: ROGUE repo
; docs/platforms/jupiter-ace.md): deterministic map generation, message +
; status lines, 8-way movement with collision, gold pickup.
;
; Clean-room Z80 (core-spec in the ROGUE repo is the semantic reference;
; the 8080 ROG80 port realises the same constants - this file re-realises
; them for the Ace's 32x22 playfield per the dossier).
;
; Machine code, not Forth: the game runs bare from the 16 KB RAM pack
; ($4000, SP $7F00), ROM-free - keyboard via the matrix ports, display
; via direct screen-RAM writes ($2000 CPU-priority store). DI at entry:
; no interrupt service (turn-based play polls the matrix). The Forth
; dictionary/tape packaging lands with a later phase (dossier 4).
;
; Geometry (dossier 2): 32x24 screen, row 0 message, row 23 status,
; rows 1-21 playfield 30x21 (cols 1-30; slot grid 3x3 of 10x7, offset
; (1,1)), row 22 blank. Rooms: slot 0 always present; slot s>=1 present
; unless RAND(8)==7; w = 4+RAND(5), h = 3+RAND(4),
; x = (s%3)*10 + RAND(10-w), y = (s/3)*7 + RAND(7-h).
; Links/stairs/gold/player exactly as ROG80 (core-spec 2): L-links
; per band + slot+3, one COIN per link; stairs room 1+RAND(RNUM-1),
; interior cell; gold 4+RAND(5) piles of 2+RAND(23); player at the
; centre of room 0. PRNG core-spec 6 (NORMATIVE, identical to ROG80):
; seed = seed*25173+13849 mod 65536, RAND(n) = seed mod n, COIN = bit 0.
; Seed: the SEED cell, pre-settable (0 -> 1 default); a title-screen
; key entry is a later phase (dossier TBD #6).
; ===========================================================================

        ORG $4000

START:
        DI                      ; no interrupt service: we poll
        LD SP,$7F00             ; stack at the top of the 16 KB pack
        CALL CLS
        ; boot cells
        LD HL,(SEED)            ; pre-settable seed; 0 -> default 1
        LD A,H
        OR L
        JR NZ,SPD1
        LD HL,1
        LD (SEED),HL
SPD1:
        LD A,1
        LD (DEPTH),A
        LD (LVL),A
        LD A,12
        LD (HP),A
        LD (MAXHP),A
        LD A,16
        LD (STRC),A
        XOR A
        LD (EXPL),A
        LD (EXPL+1),A
        LD (GOLDL),A
        LD (GOLDL+1),A
        LD DE,M_WELCOME
        CALL SETMSG
        CALL GENMAP
        JP MAIN

; ===========================================================================
; MAIN: render, read key, dispatch, wait for release
; ===========================================================================
MAIN:
        CALL FRAME
        CALL GETK
        OR A
        JR Z,MAIN               ; nothing pressed
        CALL DISPATCH
        CALL WAITKEY            ; one action per press
        JR MAIN

; DISPATCH: A = key code. Movement tables, rest, quit.
DISPATCH:
        CP 'q'
        JR Z,DQUIT
        CP ' '                  ; SPACE: rest (no turn cost yet)
        RET Z
        CP 's'                  ; S key: rest
        RET Z
        PUSH AF
        LD HL,MVT               ; movement table: char, dx, dy
        LD B,8
DIS1:   CP (HL)
        JR Z,DIS2
        INC HL
        INC HL
        INC HL
        DEC B
        JR NZ,DIS1
        POP AF
        RET
DIS2:   INC HL
        LD A,(HL)
        LD (X1),A
        INC HL
        LD A,(HL)
        LD (Y1),A
        POP AF
        CALL DMOVE
        RET

DQUIT:
        LD DE,M_BYE
        CALL SETMSG
        CALL FRAME
        JP $0000                ; back to the ROM (test stub parks at 0)

; DMOVE: step by (X1,Y1) = (dx,dy). Void/wall blocked, nothing happens.
; Gold: pick up.
DMOVE:
        LD A,(PX)
        LD B,A
        LD A,(X1)
        ADD A,B
        LD (X1),A               ; X1 = PX + dx
        LD A,(PY)
        LD B,A
        LD A,(Y1)
        ADD A,B
        LD (Y1),A               ; Y1 = PY + dy
        CALL TERXY
        OR A
        RET Z                   ; void: blocked
        CP 2
        RET Z                   ; wall: blocked
        LD A,(X1)
        LD (PX),A
        LD A,(Y1)
        LD (PY),A
        CALL TAKEGOLD
        RET

; ===========================================================================
; GENMAP: deterministic level generation (core-spec 2, Ace geometry)
; ===========================================================================
GENMAP:
        LD HL,MAP               ; clear the map
        LD BC,630
GMCL:   LD (HL),0
        INC HL
        DEC BC
        LD A,B
        OR C
        JR NZ,GMCL
        LD HL,GOLDT             ; mark all gold piles absent
        LD B,30
GMG:    LD (HL),255
        INC HL
        DEC B
        JR NZ,GMG
        LD HL,ROOMT             ; clear room table
        LD B,45
GMR:    LD (HL),0
        INC HL
        DEC B
        JR NZ,GMR
        XOR A
        LD (RNUM),A
        LD A,255
        LD (SCR3),A             ; SCR3 = slot, running -1
GMSLOT:
        LD A,(SCR3)
        INC A
        LD (SCR3),A
        CP 9
        JP NC,GMCONN
        OR A
        JR Z,GMPRES             ; slot 0 always present
        LD BC,8
        CALL RANDN
        CP 7
        JR Z,GMSLOT             ; absent
GMPRES:
        LD BC,5                 ; w = 4+RAND(5)
        CALL RANDN
        ADD A,4
        LD (T1),A
        LD BC,4                 ; h = 3+RAND(4)
        CALL RANDN
        ADD A,3
        LD (T2),A
        LD A,(SCR3)             ; col = s mod 3, band = s div 3
        LD B,A
        LD C,0
GMB1:   LD A,B
        CP 3
        JR C,GMB2
        SUB 3
        LD B,A
        INC C
        JR GMB1
GMB2:   LD A,B
        LD (T3),A               ; T3 = col
        LD A,C
        LD (SCR4),A             ; SCR4 = band
        LD A,(T3)               ; x = col*10 + RAND(10-w)
        LD E,A
        LD D,0
        LD HL,CL10
        ADD HL,DE
        LD A,(HL)
        LD (T3),A
        LD A,(T1)
        LD C,A
        LD A,10
        SUB C                   ; A = 10-w
        LD C,A
        LD B,0
        CALL RANDN
        LD E,A
        LD A,(T3)
        ADD A,E
        LD (T3),A               ; T3 = x
        LD A,(SCR4)             ; y = band*7 + RAND(7-h)
        LD E,A
        LD D,0
        LD HL,CL7
        ADD HL,DE
        LD A,(HL)
        LD (SCR4),A
        LD A,(T2)
        LD C,A
        LD A,7
        SUB C                   ; A = 7-h
        LD C,A
        LD B,0
        CALL RANDN
        LD E,A
        LD A,(SCR4)
        ADD A,E
        LD (SCR4),A             ; SCR4 = y
        LD A,(SCR3)             ; ROOMT[slot] = (x,y,w,h,1)
        CALL ROOMIX
        LD A,(T3)
        LD (HL),A
        INC HL
        LD A,(SCR4)
        LD (HL),A
        INC HL
        LD A,(T1)
        LD (HL),A
        INC HL
        LD A,(T2)
        LD (HL),A
        INC HL
        LD (HL),1
        LD A,(RNUM)
        INC A
        LD (RNUM),A
        CALL CARVER
        JP GMSLOT

; ---------------------------------------------------------------------------
; GMCONN: per present slot, ascending: horizontal link to the next
; present slot in the band, then vertical link if slot+3 is present.
; ---------------------------------------------------------------------------
GMCONN:
        LD A,255
        LD (SCR3),A
GCL:    LD A,(SCR3)
        INC A
        LD (SCR3),A
        CP 9
        JP NC,GMST
        LD A,(SCR3)
        CALL ISPRS
        OR A
        JR Z,GCL
        LD A,(SCR3)             ; T2 = band end slot
        LD E,A
        LD D,0
        LD HL,BTAB
        ADD HL,DE
        LD A,(HL)
        LD (T2),A
        LD A,(SCR3)
        LD (T1),A               ; T1 = candidate, start at slot
GCL1:   LD A,(T1)
        INC A
        LD (T1),A
        LD B,A
        LD A,(T2)
        CP B                    ; band end vs candidate
        JR C,GCLV               ; past band end: no link
        JR Z,GCL2
GCL2:   LD A,(T1)
        CALL ISPRS
        OR A
        JR Z,GCL1
        LD A,(SCR3)
        LD (S1A),A
        LD A,(T1)
        LD (S1B),A
        CALL LINKH
GCLV:   LD A,(SCR3)
        ADD A,3
        LD (T1),A
        CP 9
        JR NC,GCL
        LD A,(T1)
        CALL ISPRS
        OR A
        JR Z,GCL
        LD A,(SCR3)
        LD (S1A),A
        LD A,(T1)
        LD (S1B),A
        CALL LINKV
        JP GCL

; ---------------------------------------------------------------------------
; GMST: stairs, gold, then the player start.
; ---------------------------------------------------------------------------
GMST:   LD A,(RNUM)             ; KTH = RNUM>1 ? 1+RAND(RNUM-1) : 0
        CP 2
        JR C,GMS0
        SUB 1
        LD C,A
        LD B,0
        CALL RANDN
        INC A
        LD (KTH),A
        JR GMS1
GMS0:   XOR A
        LD (KTH),A
GMS1:   CALL KROOM              ; T3 = slot of that room
        CALL PIR                ; X1,Y1 = interior cell
        CALL MADDR
        LD (HL),5               ; stairs
        ; gold: n = 4+RAND(5) piles
        LD BC,5
        CALL RANDN
        ADD A,4
        LD (GNUM),A
        XOR A
        LD (SCR4),A             ; SCR4 = pile counter (1-based)
GMGP:   LD A,(SCR4)
        INC A
        LD (SCR4),A
        LD B,A
        LD A,(GNUM)
        CP B                    ; n vs counter
        JR C,GMPLAY             ; counter > n: done
GMGP2:
        LD A,(RNUM)
        LD C,A
        LD B,0
        CALL RANDN
        LD (KTH),A              ; KTH = RAND(RNUM)
        CALL KROOM
        CALL PIR                ; X1,Y1 = cell
        LD A,(SCR4)
        DEC A
        LD E,A
        LD D,0
        LD HL,GOLDT
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE               ; HL = &piles[SCR4-1]
        LD A,(X1)
        LD (HL),A
        INC HL
        LD A,(Y1)
        LD (HL),A
        INC HL
        PUSH HL
        LD BC,23
        CALL RANDN
        ADD A,2
        POP HL
        LD (HL),A              ; value
        JR GMGP
GMPLAY:
        XOR A                   ; player at the centre of room 0
        CALL ROOMIX
        LD A,(HL)
        LD (T1),A               ; x
        INC HL
        LD A,(HL)
        LD (T2),A               ; y
        INC HL
        LD A,(HL)
        LD C,A
        SRL A                   ; w/2
        LD B,A
        LD A,(T1)
        ADD A,B
        LD (PX),A
        INC HL
        LD A,(HL)
        SRL A                   ; h/2
        LD B,A
        LD A,(T2)
        ADD A,B
        LD (PY),A
        RET

; ---------------------------------------------------------------------------
; CARVER: carve the room whose slot is in SCR3 (ring = wall, inside floor).
; ---------------------------------------------------------------------------
CARVER:
        LD A,(SCR3)
        CALL ROOMIX
        LD A,(HL)
        LD (RX),A
        INC HL
        LD A,(HL)
        LD (RY),A
        INC HL
        LD A,(HL)
        LD (RW),A
        INC HL
        LD A,(HL)
        LD (RH),A
        LD A,(RY)
        LD (Y1),A
CVY:    LD A,(RX)
        LD (X1),A
CVX:    LD A,(X1)               ; ring test: on the border?
        LD B,A
        LD A,(RX)
        CP B
        JR Z,CVRING
        LD A,(RW)
        LD C,A
        LD A,(RX)
        ADD A,C
        DEC A
        CP B
        JR Z,CVRING
        LD A,(Y1)
        LD B,A
        LD A,(RY)
        CP B
        JR Z,CVRING
        LD A,(RH)
        LD C,A
        LD A,(RY)
        ADD A,C
        DEC A
        CP B
        JR Z,CVRING
        LD A,1                  ; floor
        JR CVSET
CVRING: LD A,2                  ; wall
CVSET:  PUSH AF
        CALL MADDR
        POP AF
        LD (HL),A
        LD A,(X1)
        INC A
        LD (X1),A
        LD C,A
        LD A,(RW)
        LD B,A
        LD A,(RX)
        ADD A,B
        DEC A                   ; A = X bound
        CP C
        JR C,CVNEXT             ; bound < X1: row done
        JR CVX
CVNEXT:
        LD A,(Y1)
        INC A
        LD (Y1),A
        LD C,A
        LD A,(RH)
        LD B,A
        LD A,(RY)
        ADD A,B
        DEC A                   ; A = Y bound
        CP C
        JR C,CVDONE
        JR CVY
CVDONE:
        RET

; ---------------------------------------------------------------------------
; LINKH: horizontal link S1A (left) -> S1B (right).
;   LAY = ry+rh/2, LAX = rx+rw-1; LBY = ry'+rh'/2, LBX = bx.
;   COIN: H-first at LAY then V at LBX, else V at LAX then H at LBY.
; ---------------------------------------------------------------------------
LINKH:
        LD A,(S1A)
        CALL ROOMIX
        LD A,(HL)
        LD (T1),A               ; rx
        INC HL
        LD A,(HL)
        LD (T2),A               ; ry
        INC HL
        LD A,(HL)
        LD C,A                  ; rw
        INC HL
        LD A,(HL)
        SRL A                   ; rh/2
        LD E,A
        LD A,(T2)
        ADD A,E
        LD (LAY),A
        LD A,(T1)
        ADD A,C
        DEC A
        LD (LAX),A
        LD A,(S1B)
        CALL ROOMIX
        LD A,(HL)
        LD (T1),A               ; bx
        INC HL
        LD A,(HL)
        LD (T2),A               ; ry'
        INC HL
        LD A,(HL)
        LD C,A                  ; rw'
        INC HL
        LD A,(HL)
        SRL A                   ; rh'/2
        LD E,A
        LD A,(T2)
        ADD A,E
        LD (LBY),A
        LD A,(T1)
        LD (LBX),A              ; LBX = bx (left edge)
        CALL COIN
        OR A
        JR NZ,LHH
        LD A,(LAX)
        LD (VCX),A
        CALL VLINE              ; V at LAX: LAY..LBY
        LD A,(LBY)
        LD (HLY),A
        CALL HLINE              ; H at LBY: LAX..LBX
        RET
LHH:    LD A,(LAY)
        LD (HLY),A
        CALL HLINE              ; H at LAY: LAX..LBX
        LD A,(LBX)
        LD (VCX),A
        CALL VLINE              ; V at LBX: LAY..LBY
        RET

; ---------------------------------------------------------------------------
; LINKV: vertical link S1A (above) -> S1B (below).
;   LAX = rx+rw/2, LAY = ry+rh-1; LBX = rx'+rw'/2, LBY = ry'.
; ---------------------------------------------------------------------------
LINKV:
        LD A,(S1A)
        CALL ROOMIX
        LD A,(HL)
        LD (T1),A               ; rx
        INC HL
        LD A,(HL)
        LD (T2),A               ; ry
        INC HL
        LD A,(HL)
        SRL A                   ; rw/2
        LD E,A
        LD A,(T1)
        ADD A,E
        LD (LAX),A
        LD A,(S1A)
        CALL ROOMIX
        INC HL
        INC HL
        INC HL
        LD A,(HL)               ; rh
        LD (T3),A
        LD C,A
        LD A,(T2)
        ADD A,C
        DEC A
        LD (LAY),A              ; LAY = ry + rh - 1
        LD A,(S1B)
        CALL ROOMIX
        LD A,(HL)
        LD (T1),A               ; rx'
        INC HL
        LD A,(HL)
        LD (T2),A               ; ry'
        INC HL
        LD A,(HL)
        SRL A                   ; rw'/2
        LD E,A
        LD A,(T1)
        ADD A,E
        LD (LBX),A
        LD A,(T2)
        LD (LBY),A              ; LBY = ry' (top edge)
        CALL COIN
        OR A
        JR NZ,LVH
        LD A,(LAX)
        LD (VCX),A
        CALL VLINE              ; V at LAX: LAY..LBY
        LD A,(LBY)
        LD (HLY),A
        CALL HLINE              ; H at LBY: LAX..LBX
        RET
LVH:    LD A,(LAY)
        LD (HLY),A
        CALL HLINE              ; H at LAY: LAX..LBX
        LD A,(LBX)
        LD (VCX),A
        CALL VLINE              ; V at LBX: LAY..LBY
        RET

; HLINE: mark (LAX..LBX, HLY) inclusive, either direction.
HLINE:
        LD A,(HLY)
        LD (Y1),A
        LD A,(LAX)
        LD B,A
        LD A,(LBX)
        CP B
        JR C,HLD                ; LBX < LAX: descending
        LD A,(LAX)
        LD (X1),A
HLA:    CALL MARKXY
        LD A,(X1)
        INC A
        LD (X1),A
        LD B,A
        LD A,(LBX)
        CP B                    ; LBX vs X1
        JR C,HLR
        JR HLA
HLD:    LD A,(LAX)
        LD (X1),A
HLD1:   CALL MARKXY
        LD A,(X1)
        LD C,A                  ; C = X1 just marked
        LD A,(LBX)
        CP C
        JR Z,HLR                ; marked LBX: done
        LD A,(X1)
        DEC A
        LD (X1),A
        JR HLD1
HLR:    RET

; VLINE: mark (VCX, LAY..LBY) inclusive, either direction.
VLINE:
        LD A,(VCX)
        LD (X1),A
        LD A,(LAY)
        LD B,A
        LD A,(LBY)
        CP B
        JR C,VLD                ; LBY < LAY: descending
        LD A,(LAY)
        LD (Y1),A
VLA:    CALL MARKXY
        LD A,(Y1)
        INC A
        LD (Y1),A
        LD B,A
        LD A,(LBY)
        CP B
        JR C,VLR
        JR VLA
VLD:    LD A,(LAY)
        LD (Y1),A
VLD1:   CALL MARKXY
        LD A,(Y1)
        LD C,A
        LD A,(LBY)
        CP C
        JR Z,VLR
        LD A,(Y1)
        DEC A
        LD (Y1),A
        JR VLD1
VLR:    RET

; KROOM: T3 = slot of the KTH-th present room (0-based KTH).
KROOM:
        LD A,255
        LD (SCR3),A
        XOR A
        LD (KCNT),A
KR1:    LD A,(SCR3)
        INC A
        LD (SCR3),A
        CP 9
        JR NC,KR9
        LD A,(SCR3)
        CALL ISPRS
        OR A
        JR Z,KR1
        LD A,(KTH)
        LD B,A
        LD A,(KCNT)
        CP B
        JR Z,KR8
        LD A,(KCNT)
        INC A
        LD (KCNT),A
        JR KR1
KR8:    LD A,(SCR3)
        LD (T3),A
        RET
KR9:    LD A,(SCR3)
        LD (T3),A
        RET

; PIR: X1,Y1 = random interior cell of room T3.
PIR:
        LD A,(T3)
        CALL ROOMIX
        LD A,(HL)
        LD (T1),A               ; x
        INC HL
        LD A,(HL)
        LD (T2),A               ; y
        INC HL
        LD A,(HL)
        LD C,A
        DEC C
        DEC C                   ; C = w-2
        LD B,0
        CALL RANDN
        LD C,A
        LD A,(T1)
        INC A
        ADD A,C
        LD (X1),A
        LD A,(T3)
        CALL ROOMIX
        INC HL
        INC HL
        INC HL
        LD A,(HL)               ; h
        LD C,A
        DEC C
        DEC C                   ; C = h-2
        LD B,0
        CALL RANDN
        LD C,A
        LD A,(T2)
        INC A
        ADD A,C
        LD (Y1),A
        RET

; ===========================================================================
; PRNG (core-spec 6, NORMATIVE): seed = seed*25173+13849 mod 65536
; ===========================================================================
NEXTR:
        LD HL,(SEED)
        EX DE,HL                ; DE = seed
        LD BC,25173
        CALL MUL16              ; HL = seed*25173
        LD BC,13849
        ADD HL,BC
        LD (SEED),HL
        RET

; MUL16: HL = BC*DE mod 2^16.
MUL16:
        LD HL,0
        LD A,16
        LD (CNTM),A
MU1:    OR A                    ; clear carry
        LD A,B
        RRA
        LD B,A
        LD A,C
        RRA
        LD C,A                  ; BC >>= 1 (16-bit, carry = LSB out)
        JR NC,MU2
        ADD HL,DE
MU2:    OR A                    ; clear carry
        LD A,E
        RLA
        LD E,A
        LD A,D
        RLA
        LD D,A                  ; DE <<= 1
        LD A,(CNTM)
        DEC A
        LD (CNTM),A
        JR NZ,MU1
        RET

; MOD16: DE = HL mod BC (HL = quotient).
MOD16:
        LD DE,0
        LD A,16
        LD (CNTM),A
MO1:    ADD HL,HL
        LD A,E
        RLA
        LD E,A
        LD A,D
        RLA
        LD D,A                  ; DE:HL <<= 1
        LD A,E
        SUB C
        LD A,D
        SBC A,B
        JR C,MO2
        LD A,E
        SUB C
        LD E,A
        LD A,D
        SBC A,B
        LD D,A
        INC HL
MO2:    LD A,(CNTM)
        DEC A
        LD (CNTM),A
        JR NZ,MO1
        RET

; RANDN: A = RAND(BC) = seed mod BC (BC >= 1).
RANDN:
        PUSH BC
        CALL NEXTR
        POP BC
        CALL MOD16
        LD A,E
        RET

; COIN: A = seed bit 0 after one step.
COIN:
        CALL NEXTR
        LD A,L
        AND 1
        RET

; ===========================================================================
; Map addressing. MADDR: HL = &MAP[Y1*30 + X1].
; ===========================================================================
MADDR:
        LD A,(Y1)
        LD L,A
        LD H,0
        ADD HL,HL               ; 2y
        LD B,H
        LD C,L                  ; BC = 2y
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL               ; 32y
        OR A                    ; clear carry
        SBC HL,BC               ; 30y
        LD DE,MAP
        ADD HL,DE
        LD A,(X1)
        LD E,A
        LD D,0
        ADD HL,DE
        RET

; TERXY: A = terrain at (X1,Y1).
TERXY:
        CALL MADDR
        LD A,(HL)
        RET

; MARKXY: carve mark at (X1,Y1): void->corridor, wall->door, else keep.
MARKXY:
        CALL MADDR
        LD A,(HL)
        OR A
        JR NZ,MK1
        LD (HL),3
        RET
MK1:    CP 2
        RET NZ
        LD (HL),4
        RET

; ROOMIX: A = slot -> HL = &ROOMT[slot*5].
ROOMIX:
        LD E,A
        LD D,0
        LD HL,CL5
        ADD HL,DE
        LD A,(HL)
        LD L,A
        LD H,0
        LD DE,ROOMT
        ADD HL,DE
        RET

; ISPRS: A = slot -> A = 1 if room present, else 0.
ISPRS:
        CALL ROOMIX
        INC HL
        INC HL
        INC HL
        INC HL
        LD A,(HL)
        OR A
        LD A,1
        RET NZ
        XOR A
        RET

; ===========================================================================
; TAKEGOLD: pick up a pile at (PX,PY), if any. Gold += value, message set.
; ===========================================================================
TAKEGOLD:
        LD HL,GOLDT
        LD C,0
TG1:    LD A,(PX)
        LD B,A
        LD A,(HL)
        CP 255
        JR Z,TG2
        CP B
        JR NZ,TG2
        PUSH HL
        INC HL
        LD A,(HL)
        LD D,A
        LD A,(PY)
        CP D
        POP HL
        JR NZ,TG2
        INC HL                  ; found: value at [HL+2]
        INC HL
        LD A,(HL)
        LD (T1),A
        DEC HL
        DEC HL
        LD (HL),255             ; remove pile
        LD HL,MSG
        LD DE,M_FOUND
        CALL STRCP0
        LD A,(T1)
        LD C,A
        LD B,0
        CALL PR16B
        LD DE,M_GOLDSUF
        CALL STRCP0
        LD (HL),'$'
        LD A,(T1)
        LD C,A
        LD HL,(GOLDL)
        LD B,H
        LD A,L
        ADD A,C
        LD L,A
        LD A,H
        ADC A,0
        LD H,A
        LD (GOLDL),HL
        RET
TG2:    INC HL
        INC HL
        INC HL
        LD A,C
        INC A
        LD C,A
        CP 10
        JR C,TG1
        RET

; ===========================================================================
; FRAME: rows 1-21 playfield (map rows 0-20, cols 1-30), row 0 message,
; row 23 status. Row 22 stays blank (boot CLS).
; ===========================================================================
FRAME:
        XOR A
        LD (Y1),A
FR1:    LD A,(Y1)
        CP 21
        JR NC,FR5
        LD A,(Y1)
        INC A                   ; screen row = Y1+1
        LD L,A
        LD H,0
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL               ; 32*row
        LD DE,$2001
        ADD HL,DE               ; $2000 + 32 + 1
        XOR A
        LD (X1),A
FR2:    CALL GLYPH
        LD (HL),A
        INC HL
        LD A,(X1)
        INC A
        LD (X1),A
        CP 30
        JR C,FR2
        LD A,(Y1)
        INC A
        LD (Y1),A
        JR FR1
FR5:    LD HL,$2000              ; row 0: the message, padded with spaces
        LD DE,MSG
FRM:    LD A,(DE)
        CP '$'
        JR Z,FRMP
        OR A
        JR Z,FRMP
        LD (HL),A
        INC HL
        INC DE
        JR FRM
FRMP:   LD A,$20               ; pad row 0 to col 32 (counted: a
        SUB L                  ; 32-char message must not run away)
        JR Z,FRST              ; already full: pad nothing
        LD B,A
        LD A,' '
FRMP1:  LD (HL),A
        INC HL
        DEC B
        JR NZ,FRMP1
FRST:                                   ; row 23 ($22E0) follows
        ; row 23 ($22E0): F:d H:h/m S:s G:g L:l, padded
        LD HL,$22E0
        LD DE,M_STF
        CALL STRCP0
        LD A,(DEPTH)
        LD C,A
        LD B,0
        CALL PR16B
        LD DE,M_STH
        CALL STRCP0
        LD A,(HP)
        LD C,A
        LD B,0
        CALL PR16B
        LD DE,M_STSLASH
        CALL STRCP0
        LD A,(MAXHP)
        LD C,A
        LD B,0
        CALL PR16B
        LD DE,M_STS
        CALL STRCP0
        LD A,(STRC)
        LD C,A
        LD B,0
        CALL PR16B
        LD DE,M_STG
        CALL STRCP0
        LD (DSTE),HL            ; save the row cursor (the TET80
        LD HL,(GOLDL)           ; PR16B-loads-HL war: the pointer must
        LD B,H                  ; survive the value load)
        LD C,L
        LD HL,(DSTE)
        CALL PR16B
        LD DE,M_STL
        CALL STRCP0
        LD A,(LVL)
        LD C,A
        LD B,0
        CALL PR16B
        LD A,L                  ; pad the status row to col 32
        NEG
        JR Z,FRR
        LD B,A
        LD A,' '
FRS1:   LD (HL),A
        INC HL
        DEC B
        JR NZ,FRS1
FRR:    RET

; GLYPH: A = display glyph at (X1,Y1). Priority: player, gold, terrain.
; Preserves HL (the caller's screen write pointer).
GLYPH:
        PUSH HL
        LD A,(X1)
        LD B,A
        LD A,(Y1)
        LD C,A
        LD A,(PX)
        CP B
        JR NZ,GL1
        LD A,(PY)
        CP C
        JR NZ,GL1
        LD A,'@'
        JR GLX
GL1:    LD HL,GOLDT
        LD E,0
GL2:    LD A,(HL)
        CP 255
        JR Z,GL3
        CP B
        JR NZ,GL3
        INC HL
        LD A,(HL)
        CP C
        DEC HL
        JR NZ,GL3
        LD A,','
        JR GLX
GL3:    INC HL
        INC HL
        INC HL
        INC E
        LD A,E
        CP 10
        JR C,GL2
GL4:    CALL TERXY
        LD E,A
        LD D,0
        LD HL,GTAB
        ADD HL,DE
        LD A,(HL)
GLX:    POP HL
        RET

; ===========================================================================
; PR16B: write BC as decimal at buffer HL; returns HL = end.
; ===========================================================================
PR16B:
        LD (DSTE),HL
        LD A,4
        LD (DGI),A
        LD A,5
        LD (DGC),A
PB1:    CALL DIV10
        LD B,H
        LD C,L
        LD (REMC),A
        LD HL,DGTS
        LD A,(DGI)
        LD E,A
        LD D,0
        ADD HL,DE
        LD A,(REMC)
        LD (HL),A
        LD A,(DGI)
        DEC A
        LD (DGI),A
        LD A,(DGC)
        DEC A
        LD (DGC),A
        OR A
        JR NZ,PB1
        LD C,0
PB2:    LD HL,DGTS
        LD E,C
        LD D,0
        ADD HL,DE
        LD A,(HL)
        OR A
        JR NZ,PB3
        INC C
        LD A,C
        CP 5
        JR C,PB2
        LD HL,(DSTE)
        LD (HL),'0'
        INC HL
        RET
PB3:    LD HL,(DSTE)
PB4:    PUSH HL
        LD HL,DGTS
        LD E,C
        LD D,0
        ADD HL,DE
        LD A,(HL)
        ADD A,'0'
        POP HL
        LD (HL),A
        INC HL
        INC C
        LD A,C
        CP 5
        JR C,PB4
        RET

; DIV10: divide BC by 10. HL = quotient, A = remainder.
DIV10:
        LD D,16
        LD HL,0
        XOR A
        LD E,A
DV1:    LD A,C
        RLA
        LD C,A
        LD A,B
        RLA
        LD B,A
        LD A,E
        RLA
        LD E,A                 ; rem = rem*2 + bit
        CP 10
        JR C,DV2
        SUB 10
        LD E,A
        SCF
        JR DV3
DV2:    CCF
DV3:    JR C,DV3A               ; quotient bit = 1
        ADD HL,HL
        JR DV3B
DV3A:   ADD HL,HL
        INC HL
DV3B:   DEC D
        JR NZ,DV1
        LD A,E
        RET

; ===========================================================================
; Keyboard: the Ace matrix (emulator AceBus.KEY_MATRIX, [C]).
; GETK: A = 0 (none) or the ASCII of the first pressed key found.
; WAITKEY: spin until every key is up (one action per press).
; ===========================================================================
GETK:
        LD B,$FE                ; row address, rotating
        LD C,$FE                ; port low byte
        LD D,0                  ; row index
GK1:    IN A,(C)
        AND $1F
        CP $1F
        JR Z,GK2                ; no key in this half-row
        LD E,A                  ; decode the bit
        LD C,0
GKB1:   RRC A
        JR NC,GKBF              ; carry clear: bit low = pressed
        INC C
        JR GKB1
GK2:    INC D
        RLC B
        LD A,D
        CP 8
        JR C,GK1
        XOR A
        RET
GKBF:   LD A,D                  ; index = row*5 + bit
        LD E,A
        ADD A,A
        ADD A,A
        ADD A,E                 ; 5*row
        ADD A,C
        LD E,A
        LD D,0
        LD HL,KTAB
        ADD HL,DE
        LD A,(HL)
        RET

WAITKEY:
        LD B,$FE
        LD C,$FE
WK1:    IN A,(C)
        AND $1F
        CP $1F
        JR NZ,WK1               ; still something down
        RLC B
        LD A,B
        CP $FE                  ; all 8 rows scanned
        JR NZ,WK1
        RET

; ===========================================================================
; CLS: fill the screen store with spaces ($20).
; ===========================================================================
CLS:
        LD HL,$2000
        LD BC,$400
CLS1:   LD (HL),$20
        INC HL
        DEC BC
        LD A,B
        OR C
        JR NZ,CLS1
        RET

; STRCP0: copy DE -> HL until a 0 byte; returns HL = end.
STRCP0:
SC1:    LD A,(DE)
        OR A
        RET Z
        LD (HL),A
        INC DE
        INC HL
        JR SC1

; SETMSG: MSG = string at DE (0-terminated) + '$'.
SETMSG:
        LD HL,MSG
        CALL STRCP0
        LD (HL),'$'
        RET

; ===========================================================================
; Tables
; ===========================================================================
GTAB:   DB ' ','.','#','#','+','>'
CL10:   DB 0,10,20
CL7:    DB 0,7,14
CL5:    DB 0,5,10,15,20,25,30,35,40
BTAB:   DB 2,2,2,5,5,5,8,8,8
; movement table: char, dx, dy (0FFh = -1)
MVT:    DB 'h',$FF,$00
        DB 'l',$01,$00
        DB 'k',$00,$FF
        DB 'j',$00,$01
        DB 'y',$FF,$FF
        DB 'u',$01,$FF
        DB 'b',$FF,$01
        DB 'n',$01,$01
; keyboard decode: 8 rows x 5 bits, row order $FE..$7F (AceBus.KEY_MATRIX)
KTAB:   DB 0,0,'z','x','c'
        DB 'a','s','d','f','g'
        DB 'q','w','e','r','t'
        DB '1','2','3','4','5'
        DB '0','9','8','7','6'
        DB 'p','o','i','u','y'
        DB 0,'l','k','j','h'
        DB ' ','m','n','b','v'

M_WELCOME:
        DB "welcome to the dungeons of doom!",0
M_FOUND:
        DB "you found ",0
M_GOLDSUF:
        DB " gold",0
M_BYE:  DB "thanks for playing rogace",0
M_STF:  DB "F:",0
M_STH:  DB " H:",0
M_STSLASH:
        DB "/",0
M_STS:  DB " S:",0
M_STG:  DB " G:",0
M_STL:  DB " L:",0

; ===========================================================================
; RAM cells (tests resolve these via the assembler symbol table)
; ===========================================================================
SEED:   DS 2                    ; PRNG state (pre-settable; 0 -> 1)
DEPTH:  DS 1                    ; dungeon level
PX:     DS 1
PY:     DS 1
HP:     DS 1
MAXHP:  DS 1
STRC:   DS 1
LVL:    DS 1
EXPL:   DS 2
GOLDL:  DS 2
X1:     DS 1
Y1:     DS 1
T1:     DS 1
T2:     DS 1
T3:     DS 1
SCR3:   DS 1
SCR4:   DS 1
RNUM:   DS 1
KTH:    DS 1
KCNT:   DS 1
GNUM:   DS 1
S1A:    DS 1
S1B:    DS 1
LAX:    DS 1
LBX:    DS 1
LAY:    DS 1
LBY:    DS 1
VCX:    DS 1
HLY:    DS 1
RX:     DS 1
RY:     DS 1
RW:     DS 1
RH:     DS 1
DSTE:   DS 2
DGTS:   DS 5
DGI:    DS 1
DGC:    DS 1
REMC:   DS 1
CNTM:   DS 1
GOLDT:  DS 30                   ; 10 piles x (x,y,val); x=255 = absent
ROOMT:  DS 45                   ; 9 rooms x (x,y,w,h,present)
MAP:    DS 630                  ; 21 rows x 30 cols terrain
MSG:    DS 34                   ; message buffer ('$'-terminated)

        END
