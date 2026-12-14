; ===========================================================================
; ENGINE - the Farhaul engine for the Jupiter Ace, shared by the engine test
; (fhspike.asm) and the game (farhaul.asm).  See fhspike.asm for how it draws.
; The including file defines the window (WINX, WINY, WINW, WINH, WINSCR),
; the object record offsets, NEAR, SCR/SCRC/CHR, and includes models.asm,
; a glyph pool (POOL, POOLSZ, POOLEND) and engvars.asm.
; Original work (MIT).
; ===========================================================================

; FONTBACK: codes $00-$1F get the block patterns (PLOT uses $10-$17);
; $20-$7F come from the stock ROM's packed font when this is the stock
; ROM (the same unpacking its start-up does), else from SYNTON's font.
FONTBACK:
        LD DE,CHR
        LD C,0
FB1:    LD A,C
        AND 7
        LD B,0
        BIT 0,A
        JR Z,FB2
        LD B,$0F
FB2:    BIT 1,A
        JR Z,FB3
        LD A,B
        OR $F0
        LD B,A
FB3:    LD A,C
        AND 4
        JR Z,FB4
        LD A,$0F
FB4:    LD H,A                  ; bottom half
        LD L,B                  ; top half
        LD B,4
FB5:    LD A,L
        LD (DE),A
        INC DE
        DJNZ FB5
        LD B,4
FB6:    LD A,H
        LD (DE),A
        INC DE
        DJNZ FB6
        INC C
        LD A,C
        CP 32
        JR C,FB1
        LD HL,STOCKSIG          ; is this the stock ROM?
        LD DE,$0071
        LD B,6
FB7:    LD A,(DE)
        CP (HL)
        JR NZ,FBSYN
        INC HL
        INC DE
        DJNZ FB7
        LD HL,$1FFB             ; stock: the (c) glyph, then 95 packed
        LD DE,CHR+$3FF          ; glyphs of 7 rows ($40-$5F: 6 rows
        LD BC,8                 ; and a blank last row), each with a
        LDDR                    ; blank top row added
        EX DE,HL
        LD A,$5F
FB8:    LD C,7
        BIT 5,A
        JR Z,FB9
        LD (HL),B
        DEC HL
        DEC C
FB9:    EX DE,HL
        LDDR
        EX DE,HL
        LD (HL),B
        DEC HL
        DEC A
        JR NZ,FB8
        RET
FBSYN:  LD HL,SFONT
        LD DE,CHR+$100
        LD BC,96*8
        LDIR
        RET
STOCKSIG: DB $21,$FB,$1F,$01,$08,$00

; MKTAB: the square tables. USQ (lo page pair USQL, hi pair USQH):
; usq(i) = i*i/4 for i = 0-511. SQL/SQH: sq of the signed byte index,
; NSQL/NSQH: its negative.
MKTAB:  LD DE,0                 ; q
        LD BC,0                 ; i
MT1:    LD HL,USQL
        ADD HL,BC
        LD (HL),E
        INC H
        INC H
        LD (HL),D
        LD H,B
        LD L,C
        INC HL
        SRL H
        RR L                    ; (i+1)/2
        ADD HL,DE
        EX DE,HL
        INC BC
        LD A,B
        CP 2
        JR NZ,MT1
        LD C,0
MT2:    LD A,C
        BIT 7,A
        JR Z,MT3
        NEG
MT3:    LD L,A
        LD H,USQL/256
        LD E,(HL)
        INC H
        INC H
        LD D,(HL)
        LD H,SQL/256
        LD L,C
        LD (HL),E
        INC H
        LD (HL),D
        XOR A
        SUB E
        LD E,A
        SBC A,A
        SUB D
        LD D,A
        INC H
        LD (HL),E
        INC H
        LD (HL),D
        INC C
        JR NZ,MT2
        RET

; the interrupt routine, copied to ISRAT
ISRSRC: PUSH HL
        LD HL,(TICKS)
        INC HL
        LD (TICKS),HL
        POP HL
        EI
        RETI
ISRLEN  EQU $-ISRSRC

; OBJDRAW: IX = object.  Model record: DB nv, ne, nf, sl, rad: sl is the
; model's scale (world = model << sl: 3 for ships, 5 for the station),
; rad its radius in 16s of world units.  The caller has turned it (ROTOBJA).
OBJDRAW:
        CALL MKMAT
        LD L,(IX+O_MDL)
        LD H,(IX+O_MDL+1)
        LD A,(HL)
        LD (NV),A
        INC HL
        LD A,(HL)
        LD (NE),A
        INC HL
        LD A,(HL)
        LD (NF),A
        INC HL
        LD A,(HL)               ; sl
        INC HL
        INC HL
        PUSH HL
        CALL SETSL
        POP HL
        LD (VERTS),HL
        LD A,(NV)
        LD E,A
        LD D,0
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE
        LD (FACES),HL
        LD A,(NF)
        LD E,A
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE
        LD (EDGES),HL
        LD A,(NE)
        LD E,A
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE
        LD (MIRR),HL
        CALL CAMOBJ
        CALL FACEVIS
        LD HL,VF
        LD A,(NV)
        LD B,A
        XOR A
OD1:    LD (HL),A
        INC HL
        DJNZ OD1
        JP EDGESDRAW

; SETSL: A = the model's scale sl.  XFORM2 shifts its sums right by 6 - sl
; (matrix 1.0 = 64), so the first two of its three shifts in each of the
; six places become NOPs for the station (sl = 5); KSHB = 6 + sl for CAMOBJ.
SETSL:  LD B,A
        ADD A,6
        LD (KSHB),A
        LD A,(CURSL)
        CP B
        RET Z
        LD A,B
        LD (CURSL),A
        LD HL,XSHTAB
        LD C,6
SL1:    LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL
        LD A,B
        CP 3
        JR Z,SL2
        XOR A                   ; NOP x 8
        LD (DE),A
        INC DE
        LD (DE),A
        INC DE
        LD (DE),A
        INC DE
        LD (DE),A
        INC DE
        LD (DE),A
        INC DE
        LD (DE),A
        INC DE
        LD (DE),A
        INC DE
        LD (DE),A
        JR SL3
SL2:    PUSH HL
        LD HL,XSHSRC            ; SRA H / RR L, twice
        LD A,C
        LD BC,8
        LDIR
        LD C,A
        LD B,3
        POP HL
SL3:    DEC C
        JR NZ,SL1
        RET
XSHSRC: SRA H
        RR L
        SRA H
        RR L

; ---------------------------------------------------------------------------
;ROTOBJA: A = flags; turn the object's axes by 1/32 radian: bit 0 pitch
; (nose to roof), bit 1 roll (side to roof), bit 2 yaw (side to nose);
; bits 3-5 turn the same axes the other way
ROTOBJA:
        LD (RFL),A
        AND 9                   ; pitch: nose and roof
        JR Z,RO1
        LD BC,O_N
        LD DE,O_R
        CALL ROTPAIRX
RO1:    LD A,(RFL)
        AND 18                  ; roll: side and roof
        JR Z,RO2
        LD BC,O_S
        LD DE,O_R
        CALL ROTPAIRX
RO2:    LD A,(RFL)
        AND 36                  ; yaw: side and nose
        RET Z
        LD BC,O_S
        LD DE,O_N
ROTPAIRX:                       ; BC, DE = offsets of U, V in IX's record;
        CP 8                    ; A = the flag bit: 8 and up turn back
        JR C,RX1
        PUSH BC
        LD B,D
        LD C,E
        POP DE
RX1:    PUSH IX
        POP HL
        ADD HL,DE
        EX DE,HL                ; DE = &V
        PUSH IX
        POP HL
        ADD HL,BC               ; HL = &U
; ROTPAIR: HL = &U, DE = &V (3 words each): ROT1 on each pair
ROTPAIR:
        LD B,3
RP1:    PUSH BC
        CALL ROT1
        POP BC
        DJNZ RP1
        RET

; ROT1: one 1/32 radian step of the word pair U at HL, V at DE:
; U' = U - U/2048 + V/32,  V' = V - V/2048 - U/32.  HL and DE step on by 2.
ROT1:   PUSH HL                 ; &U
        PUSH DE                 ; &V
        LD C,(HL)
        INC HL
        LD B,(HL)               ; BC = U
        EX DE,HL
        LD E,(HL)
        INC HL
        LD D,(HL)               ; DE = V
        LD H,D
        LD L,E
        CALL ASR5
        ADD HL,BC
        LD A,B                  ; U/2048: high byte / 8, sign-extended
        SRA A
        SRA A
        SRA A
        CALL SUBA
        LD (NU),HL
        LD H,B
        LD L,C
        CALL ASR5
        EX DE,HL                ; DE = U/32, HL = V
        LD A,H
        OR A
        SBC HL,DE
        SRA A
        SRA A
        SRA A
        CALL SUBA
        EX DE,HL                ; DE = V'
        POP HL                  ; &V
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        EX (SP),HL              ; HL = &U, (SP) = &V + 2
        LD DE,(NU)
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        POP DE
        RET

; SUBA: HL = HL - A (A signed)
SUBA:   PUSH BC
        LD C,A
        RLA
        SBC A,A
        LD B,A
        OR A
        SBC HL,BC
        POP BC
        RET

ASR11:  LD L,H
        LD A,H
        RLA
        SBC A,A
        LD H,A
        SRA H
        RR L
ASR2:   SRA H
        RR L
        SRA H
        RR L
        RET
ASR5:   SRA H
        RR L
        SRA H
        RR L
ASR3:   SRA H
        RR L
        JR ASR2

; ---------------------------------------------------------------------------
; CVT7: HL = 1.14 axis component -> A = rounded to 1.0 = 64, -64..63
; (MKMAT, in models.asm, calls it for each of the nine)
CVT7:   LD DE,128
        ADD HL,DE
        LD A,H
        BIT 7,A
        JR NZ,CV1
        CP 64
        RET C
        LD A,63
        RET
CV1:    CP $C0
        RET NC
        LD A,$C0
        RET

; ---------------------------------------------------------------------------
; QMUL: A, C in -64..63 -> DE = A*C (clobbers A, B, HL; keeps C)
QMUL:   LD B,A
        ADD A,C
        LD L,A
        LD H,SQL/256
        LD E,(HL)
        INC H
        LD D,(HL)
        LD A,B
        SUB C
        LD L,A
        DEC H
        LD A,E
        SUB (HL)
        LD E,A
        INC H
        LD A,D
        SBC A,(HL)
        LD D,A
        RET

; DOT3: HL = 3 bytes, IY = 3 bytes -> HL = sum of products
DOT3:   LD A,(HL)
        INC HL
        LD (ROWP),HL
        LD C,(IY+0)
        CALL QMUL
        PUSH DE
        LD HL,(ROWP)
        LD A,(HL)
        INC HL
        LD (ROWP),HL
        LD C,(IY+1)
        CALL QMUL
        PUSH DE
        LD HL,(ROWP)
        LD A,(HL)
        LD C,(IY+2)
        CALL QMUL
        POP HL
        ADD HL,DE
        POP DE
        ADD HL,DE
        RET

; ---------------------------------------------------------------------------
; CAMOBJ: the camera in the ship's frame, scaled to 7 bits: C7[3], and
; KSH, the shift that brings face distances to the same scale
CAMOBJ: ; s: shifts until |PX| | |PY| | |PZ| <= 63
        LD L,(IX+O_PX)
        LD H,(IX+O_PX+1)
        CALL ABSHL
        LD B,H
        LD C,L
        LD L,(IX+O_PY)
        LD H,(IX+O_PY+1)
        CALL ABSHL
        LD A,B
        OR H
        LD B,A
        LD A,C
        OR L
        LD C,A
        LD L,(IX+O_PZ)
        LD H,(IX+O_PZ+1)
        CALL ABSHL
        LD A,B
        OR H
        LD H,A
        LD A,C
        OR L
        LD L,A
        CALL SHCOUNT            ; A = s
        LD (SSH),A
        ; PRED = P >> s
        LD DE,PRED
        LD C,O_PX
        CALL SHP
        LD C,O_PY
        CALL SHP
        LD C,O_PZ
        CALL SHP
        ; CS_j = -(column j . PRED)
        LD IY,PRED
        LD HL,MAT7T
        CALL DOT3
        CALL NEGHL
        LD (CS0),HL
        LD HL,MAT7T+3
        CALL DOT3
        CALL NEGHL
        LD (CS1),HL
        LD HL,MAT7T+6
        CALL DOT3
        CALL NEGHL
        LD (CS2),HL
        ; t
        LD HL,(CS0)
        CALL ABSHL
        LD B,H
        LD C,L
        LD HL,(CS1)
        CALL ABSHL
        LD A,B
        OR H
        LD B,A
        LD A,C
        OR L
        LD C,A
        LD HL,(CS2)
        CALL ABSHL
        LD A,B
        OR H
        LD H,A
        LD A,C
        OR L
        LD L,A
        CALL SHCOUNT            ; A = t
        LD (TSH),A
        LD DE,C7
        LD HL,(CS0)
        CALL SHB
        LD HL,(CS1)
        CALL SHB
        LD HL,(CS2)
        CALL SHB
        LD A,(SSH)
        LD B,A
        LD A,(TSH)
        ADD A,B
        LD HL,KSHB              ; 6 + sl
        SUB (HL)
        LD (KSH),A
        LD HL,C7                ; patch the camera into FDOT
        LD DE,FPATCH
        LD B,3
CMP1:   LD C,(HL)
        INC HL
        PUSH HL
        EX DE,HL
        LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL
        LD A,C
        LD (DE),A
        LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL
        LD (DE),A
        EX DE,HL
        POP HL
        DJNZ CMP1
        RET

; SHCOUNT: HL (non-negative) -> A = right shifts until HL <= 63
SHCOUNT:
        XOR A
SHC1:   LD B,A
        LD A,H
        OR A
        JR NZ,SHC2
        LD A,L
        CP 64
        LD A,B
        RET C
SHC2:   SRL H
        RR L
        LD A,B
        INC A
        JR SHC1

; SHP: (DE) = the object's word at offset C, shifted right by SSH
SHP:    PUSH IX
        POP HL
        LD B,0
        ADD HL,BC
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        LD A,(SSH)
        JR SHN
; SHB: (DE) = HL shifted right by TSH
SHB:    LD A,(TSH)
SHN:    OR A
        JR Z,SHN2
        LD B,A
SHN1:   SRA H
        RR L
        DJNZ SHN1
SHN2:   LD A,L
        LD (DE),A
        INC DE
        RET

ABSHL:  BIT 7,H
        RET Z
NEGHL:  XOR A
        SUB L
        LD L,A
        SBC A,A
        SUB H
        LD H,A
        RET

; ---------------------------------------------------------------------------
; FACEVIS: VIS[f] = n.C7 > d scaled by KSH
FACEVIS:
        LD IY,(FACES)
        LD A,(NF)
        LD B,A
        LD C,0
FV1:    PUSH BC
        LD C,(IY+0)
        LD B,(IY+1)
        LD A,(IY+2)
        LD (VZB),A
        CALL FDOT
        LD (DOTV),HL
        LD L,(IY+3)
        LD H,(IY+4)
        CALL DSHIFT
        EX DE,HL
        LD HL,(DOTV)
        CALL SGT
        POP BC
        LD H,VPG/256
        LD L,C
        LD (HL),A
        LD DE,5
        ADD IY,DE
        INC C
        DJNZ FV1
        RET

; DSHIFT: HL = d shifted by KSH (right if >= 0, left with saturation)
DSHIFT: LD A,(KSH)
        BIT 7,A
        JR NZ,DSL
        OR A
        RET Z
        CP 16
        JR C,DSR
        LD A,15
DSR:    LD B,A
DSR1:   SRA H
        RR L
        DJNZ DSR1
        RET
DSL:    NEG
        LD B,A
DSL1:   LD A,H
        AND $C0
        JR Z,DSL2
        CP $C0
        JR Z,DSL2
        BIT 7,H
        LD HL,$7FFF
        RET Z
        LD HL,$8000
        RET
DSL2:   ADD HL,HL
        DJNZ DSL1
        RET

; SGT: A = 1 if HL > DE (signed), else 0
SGT:    LD A,H
        XOR D
        JP M,SGT2
        EX DE,HL
        OR A
        SBC HL,DE
        LD A,0
        ADC A,0
        RET
SGT2:   LD A,H
        RLCA
        AND 1
        XOR 1
        RET

; ---------------------------------------------------------------------------
; EDGESDRAW: every edge with a visible face.  Vertex flags (VF): 1 in
; the window, 4 projected outside it (then the edge is clipped), 2 not
; projected (behind the near plane or too far out: the edge is left out).
EDGESDRAW:
        LD HL,(EDGES)
        LD A,(NE)
        LD B,A
ED1:    LD E,(HL)               ; v1
        INC HL
        LD D,(HL)               ; v2
        INC HL
        LD C,(HL)               ; f1
        INC HL
        LD A,(HL)               ; f2
        INC HL
        PUSH HL
        PUSH BC
        LD H,VPG/256
        LD L,A
        LD A,(HL)
        LD L,C
        OR (HL)
        JR Z,ED9                ; neither face visible
        LD (EV1),DE             ; EV1 = v1, EV2 = v2
        LD A,E
        ADD A,32
        LD L,A
        LD A,(HL)
        OR A
        JR NZ,ED2
        LD A,E
        CALL PROJV
ED2:    LD H,VPG/256
        LD A,(EV2)
        ADD A,32
        LD L,A
        LD A,(HL)
        OR A
        JR NZ,ED3
        LD A,(EV2)
        CALL PROJV
        LD H,VPG/256
ED3:    LD A,(EV1)
        ADD A,32
        LD L,A
        LD C,(HL)
        LD A,(EV2)
        ADD A,32
        LD L,A
        LD A,(HL)
        OR C
        CP 1
        JR Z,ED4                ; both in the window
        BIT 1,A
        JR NZ,ED9               ; an end not projected
        LD A,(EV1)
        LD DE,CLX0
        CALL GETXY
        LD A,(EV2)
        CALL GETXY
        CALL CLIP
        JR ED9
ED4:    LD A,(EV1)
        ADD A,64
        LD L,A
        LD A,(HL)
        LD (LX0),A
        SET 5,L                 ; +32: VYS
        LD A,(HL)
        LD (LY0),A
        LD A,(EV2)
        ADD A,64
        LD L,A
        LD A,(HL)
        LD (LX1),A
        SET 5,L
        LD A,(HL)
        LD (LY1),A
        CALL LINE
ED9:    POP BC
        POP HL
        DEC B
        JP NZ,ED1
        RET

; GETXY: A = vertex -> its 16-bit x, y at DE, DE + 2; DE steps on by 4
GETXY:  ADD A,64
        LD L,A
        LD H,VPG/256
        LD A,(HL)               ; VXS
        LD (DE),A
        INC DE
        SET 7,L                 ; +128: VXH (64 + 128 = 192)
        LD A,(HL)
        LD (DE),A
        INC DE
        RES 7,L
        SET 5,L                 ; VYS (+96)
        LD A,(HL)
        LD (DE),A
        INC DE
        SET 7,L                 ; VYH (+224)
        LD A,(HL)
        LD (DE),A
        INC DE
        RET

; CLIP: the line CLX0, CLY0 - CLX1, CLY1 (16-bit) clipped to the window by
; halving: a half wholly inside is drawn, one wholly outside a side is
; dropped, and the rest are halved again.
CLIP:   LD HL,(CLX0)
        LD DE,(CLY0)
        CALL OUTC
        LD C,A
        LD HL,(CLX1)
        LD DE,(CLY1)
        CALL OUTC
        LD B,A
        AND C
        RET NZ                  ; both beyond the same side
        LD A,B
        OR C
        JR Z,CLDRAW
        LD HL,(CLX1)
        LD DE,(CLX0)
        CALL CLD                ; |x1 - x0| < 2 and |y1 - y0| < 2: done
        JR NC,CL1
        LD HL,(CLY1)
        LD DE,(CLY0)
        CALL CLD
        RET C
CL1:    LD HL,(CLX1)
        PUSH HL
        LD DE,(CLX0)
        ADD HL,DE
        SRA H
        RR L
        LD (CLX1),HL
        EX (SP),HL              ; (SP) = mx, HL = x1
        LD DE,(CLY1)
        PUSH HL                 ; x1
        PUSH DE                 ; y1
        LD HL,(CLY0)
        ADD HL,DE
        SRA H
        RR L
        LD (CLY1),HL
        PUSH HL                 ; my
        CALL CLIP               ; the first half
        POP HL
        LD (CLY0),HL
        POP HL
        LD (CLY1),HL
        POP HL
        LD (CLX1),HL
        POP HL
        LD (CLX0),HL
        JR CLIP                 ; the second half
CLDRAW: LD A,(CLX0)
        LD (LX0),A
        LD C,A
        LD A,(CLY0)
        LD (LY0),A
        CALL BBPT
        LD A,(CLX1)
        LD (LX1),A
        LD C,A
        LD A,(CLY1)
        LD (LY1),A
        CALL BBPT
        JP LINE

; CLD: carry if |HL - DE| < 2
CLD:    OR A
        SBC HL,DE
        CALL ABSHL
        LD A,H
        OR A
        RET NZ
        LD A,L
        CP 2
        RET

; OUTC: HL = x, DE = y -> A = outcode: 1 left, 2 right, 4 above, 8 below
OUTC:   XOR A
        BIT 7,H
        JR Z,OC1
        LD A,1
        JR OC3
OC1:    OR H
        JR NZ,OC2
        LD A,L
        CP WINW*8
        LD A,0
        JR C,OC3
OC2:    LD A,2
OC3:    BIT 7,D
        JR Z,OC4
        OR 4
        RET
OC4:    LD B,A
        LD A,D
        OR A
        JR NZ,OC5
        LD A,E
        CP WINH*8
        LD A,B
        RET C
OC5:    LD A,B
        OR 8
        RET

; BBPT: C = x, A = y: widen the frame's box
BBPT:   PUSH HL
        LD HL,BBY0
        CP (HL)
        JR NC,BB1
        LD (HL),A
BB1:    LD HL,BBY1
        CP (HL)
        JR C,BB2
        LD (HL),A
BB2:    LD A,C
        LD HL,BBX0
        CP (HL)
        JR NC,BB3
        LD (HL),A
BB3:    LD HL,BBX1
        CP (HL)
        JR C,BB4
        LD (HL),A
BB4:    POP HL
        RET

; ---------------------------------------------------------------------------
; PROJV: A = vertex; fills VF (1 on screen, 2 not), VXS, VYS once per ship
PROJV:  LD (CV),A
        ADD A,32
        LD L,A
        LD H,VPG/256
        LD A,(HL)
        OR A
        RET NZ
        LD (HL),2
        LD A,(CV)
        LD L,A
        LD H,0
        LD E,L
        LD D,H
        ADD HL,HL
        ADD HL,DE
        LD DE,(VERTS)
        ADD HL,DE
        LD C,(HL)
        INC HL
        LD B,(HL)
        INC HL
        LD A,(HL)
        LD (VZB),A
        ; a mirror partner (-x, y, z) not done yet shares the products
        LD A,(CV)
        LD E,A
        LD D,0
        LD HL,(MIRR)
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,PJ1
        LD (CM),A
        ADD A,32
        LD L,A
        LD H,VPG/256
        LD A,(HL)
        OR A
        JR NZ,PJ1
        LD (HL),2
        CALL XFORM2
        CALL PROJC
        LD HL,CXW2
        LD DE,CXW
        LD BC,6
        LDIR
        LD A,(CM)
        LD (CV),A
        JR PROJC
PJ1:    CALL XFORM2            ; no partner to share with
; PROJC: project CXW, CYW, CZW for vertex CV: VF = 1 in the window,
; 4 outside it (16-bit coordinates kept), left at 2 when not projectable
PROJC:  LD HL,(CZW)
        BIT 7,H
        RET NZ
        LD DE,NEAR
        OR A
        SBC HL,DE
        RET C
        ADD HL,DE
        ; Z = zm * 2^e with zm in 128-255 (e = -1 for Z < 128)
        LD B,0
        LD A,H
        OR A
        JR NZ,PJ2
        LD A,L
        CP 128
        JR NC,PJ3
        ADD A,A
        LD L,A
        LD B,$FF
        JR PJ3
PJ2:    INC B
        SRL H
        RR L
        LD A,H
        OR A
        JR NZ,PJ2
PJ3:    LD A,B
        LD (ZE),A
        LD A,L
        SUB 128
        LD E,A
        LD D,0
        LD HL,RTAB
        ADD HL,DE
        LD A,(HL)
        LD (RTV),A
        LD HL,(CXW)
        CALL PQ
        RET C
        EX DE,HL
        LD HL,WINW*4            ; centre
        LD A,(SGN)
        RLA
        JR C,PV1
        ADD HL,DE
        JR PV2
PV1:    OR A
        SBC HL,DE
PV2:    LD (SXW),HL
        LD HL,(CYW)
        CALL PQ
        RET C
        EX DE,HL
        LD HL,WINH*4
        LD A,(SGN)
        RLA
        JR C,PV3
        OR A                    ; up is smaller y
        SBC HL,DE
        JR PV4
PV3:    ADD HL,DE
PV4:    EX DE,HL                ; DE = y
        LD H,VPG/256
        LD A,(CV)
        ADD A,96
        LD L,A
        LD (HL),E               ; VYS
        SET 7,L
        LD (HL),D               ; VYH
        LD BC,(SXW)
        RES 5,L                 ; VXH (+192)
        LD (HL),B
        RES 7,L
        LD (HL),C               ; VXS (+64)
        RES 6,L
        SET 5,L                 ; VF (+32)
        LD (HL),4
        LD A,B                  ; in the window?
        OR D
        RET NZ
        LD A,C
        CP WINW*8
        RET NC
        LD A,E
        CP WINH*8
        RET NC
        LD (HL),1
        JP BBPT                 ; C = x, A = y: widen the frame's box

; PQ: HL = signed coordinate -> HL = |HL| * 128 / Z, carry if too far out
; (beyond 16 times Z); SGN = the coordinate's high byte.  Uses ZE and RTV
; from PROJC: |HL| >> ZE (<< 1 when ZE = -1), times RTV, over 256.
PQ:     LD A,H
        LD (SGN),A
        CALL ABSHL
        LD A,(ZE)
        OR A
        JR Z,PQ3
        JP M,PQ2
        LD B,A
PQ1:    SRL H
        RR L
        DJNZ PQ1
        JR PQ3
PQ2:    ADD HL,HL
PQ3:    LD A,(RTV)
        LD C,A
        LD A,H
        OR A
        JR NZ,PQ4
        LD A,L                  ; the usual case: one 8 x 8 multiply
        CALL UMUL
        LD L,H
        LD H,0
        RET                     ; (UMUL leaves carry clear)
PQ4:    CP 16
        CCF
        RET C
        LD (PQH),A
        LD A,L
        CALL UMUL
        LD A,H
        LD (PQT),A
        LD A,(PQH)
        CALL UMUL
        LD A,(PQT)
        ADD A,L
        LD L,A
        RET NC
        INC H
        OR A
        RET

; UMUL: A, C unsigned, A + C < 512 -> HL = A * C (keeps C; A, B, DE)
UMUL:   LD B,A
        ADD A,C
        LD E,A
        LD A,USQL/256
        ADC A,0
        LD D,A                  ; DE -> usq(a + c)
        LD A,B
        SUB C
        JR NC,UM1
        NEG
UM1:    LD L,A
        LD H,USQL/256           ; HL -> usq(|a - c|)
        LD A,(DE)
        SUB (HL)
        LD B,A
        INC D
        INC D
        INC H
        INC H
        LD A,(DE)
        SBC A,(HL)
        LD H,A
        LD L,B
        RET

; ---------------------------------------------------------------------------
; LINE: (LX0,LY0)-(LX1,LY1) into the cell-ordered bitmap BUF.
; Cells are 8 bytes, 8-aligned, so y & 7 is the low 3 bits of the address.
LINE:   LD A,(LX1)
        LD HL,LX0
        SUB (HL)
        JR NC,LN1
        LD HL,(LX0)             ; swap the ends: x0 <= x1
        LD DE,(LX1)
        LD (LX0),DE
        LD (LX1),HL
        NEG
LN1:    LD (ADX),A
        LD A,(LY1)
        LD HL,LY0
        SUB (HL)
        LD (DYS),A
        BIT 7,A
        JR Z,LN2
        NEG
LN2:    LD (ADY),A
        LD E,A
        LD A,(ADX)
        CP E
        JP C,YMAJ               ; adx < ady
        ; x-major from (x0,y0); pixels gather in D and are written a
        ; byte at a time
        CALL PIXADDR
        LD A,(DYS)
        BIT 7,A
        LD A,(ADY)
        JR NZ,LN3
        LD (XDP1+1),A
        LD A,(ADX)
        LD (XDP2+1),A
        LD (XDP3+1),A
        JR LN4
LN3:    LD (XUP1+1),A
        LD A,(ADX)
        LD (XUP2+1),A
        LD (XUP3+1),A
LN4:    LD B,A
        INC B
        SRL A
        LD E,A
        LD D,0
        LD A,(DYS)
        BIT 7,A
        JR NZ,XMU
; x right, y down
XMD:    LD A,D
        OR C
        LD D,A
        RRC C
        JR C,XMDB
XMD1:   LD A,E
XDP1:   ADD A,0                 ; ady
        JR C,XMD2
XDP2:   CP 0                    ; adx
        JR C,XMD3
XMD2:
XDP3:   SUB 0                   ; adx
        LD E,A
        LD A,D                  ; flush before the y step
        OR (HL)
        LD (HL),A
        LD D,0
        LD A,L
        AND 7
        CP 7
        JR Z,XMD4
        INC L
        DJNZ XMD
        RET
XMD4:   LD A,L
        ADD A,185
        LD L,A
        JR NC,XMD5
        INC H
XMD5:   DJNZ XMD
        RET
XMD3:   LD E,A
        DJNZ XMD
        JR XFLUSH
XMDB:   LD A,D                  ; byte boundary: flush, next cell
        OR (HL)
        LD (HL),A
        LD D,0
        LD A,L
        ADD A,8
        LD L,A
        JR NC,XMD1
        INC H
        JR XMD1
XFLUSH: LD A,D
        OR (HL)
        LD (HL),A
        RET
; x right, y up
XMU:    LD A,D
        OR C
        LD D,A
        RRC C
        JR C,XMUB
XMU1:   LD A,E
XUP1:   ADD A,0
        JR C,XMU2
XUP2:   CP 0
        JR C,XMU3
XMU2:
XUP3:   SUB 0
        LD E,A
        LD A,D
        OR (HL)
        LD (HL),A
        LD D,0
        LD A,L
        AND 7
        JR Z,XMU4
        DEC L
        DJNZ XMU
        RET
XMU4:   LD A,L
        SUB 185
        LD L,A
        JR NC,XMU5
        DEC H
XMU5:   DJNZ XMU
        RET
XMU3:   LD E,A
        DJNZ XMU
        JR XFLUSH
XMUB:   LD A,D
        OR (HL)
        LD (HL),A
        LD D,0
        LD A,L
        ADD A,8
        LD L,A
        JR NC,XMU1
        INC H
        JR XMU1

; y-major: always step y down; start from the upper end
YMAJ:   LD A,(DYS)
        BIT 7,A
        JR Z,YM1
        LD A,(LX1)              ; start from (x1,y1), x goes left
        LD (LX0),A
        LD A,(LY1)
        LD (LY0),A
        CALL PIXADDR
        LD A,(ADX)
        LD (YLP1+1),A
        LD A,(ADY)
        LD (YLP2+1),A
        LD (YLP3+1),A
        CALL YMSET
        JR YML
YM1:    CALL PIXADDR
        LD A,(ADX)
        LD (YRP1+1),A
        LD A,(ADY)
        LD (YRP2+1),A
        LD (YRP3+1),A
        CALL YMSET
; y down, x right
YMR:    LD A,(HL)
        OR C
        LD (HL),A
        LD A,L
        AND 7
        CP 7
        JR Z,YMR1
        INC L
        JR YMR2
YMR1:   LD A,L
        ADD A,185
        LD L,A
        JR NC,YMR2
        INC H
YMR2:   LD A,E
YRP1:   ADD A,0                 ; adx
        JR C,YMR3
YRP2:   CP 0                    ; ady
        JR C,YMR4
YMR3:
YRP3:   SUB 0                   ; ady
        LD E,A
        RRC C
        JR NC,YMR5
        LD A,L
        ADD A,8
        LD L,A
        JR NC,YMR5
        INC H
YMR5:   DJNZ YMR
        RET
YMR4:   LD E,A
        DJNZ YMR
        RET
; y down, x left
YML:    LD A,(HL)
        OR C
        LD (HL),A
        LD A,L
        AND 7
        CP 7
        JR Z,YML1
        INC L
        JR YML2
YML1:   LD A,L
        ADD A,185
        LD L,A
        JR NC,YML2
        INC H
YML2:   LD A,E
YLP1:   ADD A,0
        JR C,YML3
YLP2:   CP 0
        JR C,YML4
YML3:
YLP3:   SUB 0
        LD E,A
        RLC C
        JR NC,YML5
        LD A,L
        SUB 8
        LD L,A
        JR NC,YML5
        DEC H
YML5:   DJNZ YML
        RET
YML4:   LD E,A
        DJNZ YML
        RET

YMSET:  LD A,(ADY)
        LD B,A
        INC B
        SRL A
        LD E,A
        RET

; PIXADDR: (LX0,LY0) -> HL = byte, C = bit mask
PIXADDR:
        LD A,(LY0)
        LD C,A
        RRCA
        RRCA
        RRCA
        AND $1F
        ADD A,A
        LD L,A
        LD H,0
        LD DE,ROWTAB
        ADD HL,DE
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD A,(LX0)
        AND $F8
        LD L,A
        LD H,0
        ADD HL,DE
        LD A,C
        AND 7
        OR L
        LD L,A
        LD A,(LX0)
        AND 7
        LD B,A
        LD A,$80
        JR Z,PA2
PA1:    RRCA
        DJNZ PA1
PA2:    LD C,A
        RET

; ---------------------------------------------------------------------------
; COMPOSE: give each non-empty cell in the frame's box the next glyph
; round the ring, copy its bitmap into the character RAM and clear it
COMPOSE:
        XOR A
        LD (NEWCNT),A
        LD (LOSTF),A
        LD A,(BBX1)
        LD HL,BBX0
        CP (HL)
        RET C                   ; nothing drawn
        LD A,(BBX0)
        RRCA
        RRCA
        RRCA
        AND $1F
        LD (CX0),A
        LD A,(BBX1)
        RRCA
        RRCA
        RRCA
        AND $1F
        LD HL,CX0
        SUB (HL)
        INC A
        LD (CWID),A
        LD A,(BBY0)
        RRCA
        RRCA
        RRCA
        AND $1F
        LD (CY),A
        LD A,(BBY1)
        RRCA
        RRCA
        RRCA
        AND $1F
        LD (CY1),A
        LD IX,(NEWLP)           ; IX: list of (screen address, glyph)
        LD IY,(POOLPTR)         ; IY: the ring
        LD C,POOLSZ             ; C: glyphs left this frame
CO1:    LD A,(CY)               ; one row of cells
        ADD A,A
        LD L,A
        LD H,0
        LD DE,ROWTAB
        ADD HL,DE
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD A,(CX0)
        ADD A,A
        ADD A,A
        ADD A,A
        LD L,A
        LD H,0
        ADD HL,DE
        PUSH HL
        LD A,(CY)               ; screen: WINSCR + cy*32 + cx0
        LD L,A
        LD H,0
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD DE,WINSCR
        ADD HL,DE
        LD A,(CX0)
        LD E,A
        LD D,0
        ADD HL,DE
        EX DE,HL
        POP HL
        LD A,(CWID)
        LD B,A
CO2:    LD A,(HL)
        INC L
        OR (HL)
        INC L
        OR (HL)
        INC L
        OR (HL)
        INC L
        OR (HL)
        INC L
        OR (HL)
        INC L
        OR (HL)
        INC L
        OR (HL)
        LD A,L                  ; flags survive LD
        JR Z,CO3
        AND $F8
        LD L,A
        LD A,C
        OR A
        JR Z,COLOST
        DEC C
        PUSH DE
        LD (IX+0),E
        LD (IX+1),D
        LD A,(IY+0)             ; the next glyph round the ring
        LD (IX+2),A
        INC IX
        INC IX
        INC IX
        INC IY
        RLCA                    ; DE = CHR + glyph * 8
        RLCA
        RLCA
        LD E,A
        AND 7
        ADD A,CHR/256
        LD D,A
        LD A,E
        AND $F8
        LD E,A
        PUSH BC
        LDI
        LDI
        LDI
        LDI
        LDI
        LDI
        LDI
        LDI
        POP BC
        LD A,L                  ; back to the cell (LDI may have
        SUB 8                   ; crossed a page) and clear it
        LD L,A
        JR NC,CO6
        DEC H
CO6:    XOR A
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        POP DE
        LD A,IYL                ; wrap the ring
        CP POOLEND%256
        JR NZ,CO3
        LD IY,POOL
        JR CO3
COLOST: XOR A                   ; out of glyphs: clear and count
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        INC L
        LD (HL),A
        LD A,(LOSTF)
        INC A
        LD (LOSTF),A
CO3:    LD A,L
        AND $F8
        ADD A,8
        LD L,A
        JR NC,CO5
        INC H
CO5:    INC DE
        DEC B
        JP NZ,CO2
        LD A,(CY1)
        LD HL,CY
        CP (HL)
        JR Z,CO9
        INC (HL)
        JP CO1
CO9:    LD A,POOLSZ
        SUB C
        LD (NEWCNT),A
        LD (POOLPTR),IY
        RET

; FLIP: show this frame's cells, then blank the last frame's cells that
; still hold their old glyph, and swap the lists
FLIP:   LD HL,(NEWLP)
        LD A,(NEWCNT)
        OR A
        JR Z,FL2
        LD B,A
FL1:    LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL
        LD A,(HL)
        INC HL
        LD (DE),A
        DJNZ FL1
FL2:    LD HL,(OLDLP)
        LD A,(OLDCNT)
        OR A
        JR Z,FL4
        LD B,A
FL3:    LD E,(HL)
        INC HL
        LD A,(HL)
        SUB SCRDOWN/256         ; read through the CPU-priority mirror
        LD D,A
        INC HL
        LD A,(DE)
        CP (HL)
        INC HL
        JR NZ,FL3N
        LD A,D
        ADD A,SCRDOWN/256
        LD D,A
        LD A,' '
        LD (DE),A
FL3N:   DJNZ FL3
FL4:    ; stats: demand, torn (both frames' glyphs past the ring), lost;
        ; each kept per second (shown) and per scene (for measure.py)
        LD A,(NEWCNT)
        LD HL,LOSTF
        ADD A,(HL)
        LD HL,MAXG
        CALL MAX2
        LD A,(LOSTF)
        LD HL,LOSTM
        CALL MAX2
        LD A,(OLDCNT)
        LD HL,NEWCNT
        ADD A,(HL)
        SUB POOLSZ
        JR C,FL7
        LD HL,TORNM
        CALL MAX2
FL7:    LD HL,(OLDLP)
        LD DE,(NEWLP)
        LD (OLDLP),DE
        LD (NEWLP),HL
        LD A,(NEWCNT)
        LD (OLDCNT),A
        RET

; MAX2: (HL) = max((HL), A), and the same for the per-scene copy at HL+3
MAX2:   CP (HL)
        JR C,MX1
        LD (HL),A
MX1:    INC HL
        INC HL
        INC HL
        CP (HL)
        RET C
        LD (HL),A
        RET

; ---------------------------------------------------------------------------
; screen text
CLS:    LD HL,SCRC
        LD BC,$300
CLS1:   LD (HL),' '
        INC HL
        DEC BC
        LD A,B
        OR C
        JR NZ,CLS1
        RET

PRSTR:  LD A,(HL)
        OR A
        RET Z
        LD (DE),A
        INC HL
        INC DE
        JR PRSTR

; PR3: A (0-255) as 3 characters at DE
PR3:    LD H,A
        LD C,0
        LD B,100
        CALL PD
        LD B,10
        CALL PD
        LD A,H
        ADD A,'0'
        LD (DE),A
        RET
PD:     LD A,H
        LD L,'0'-1
PD1:    INC L
        SUB B
        JR NC,PD1
        ADD A,B
        LD H,A
        LD A,L
        CP '0'
        JR NZ,PD2
        LD A,C
        OR A
        LD A,' '
        JR Z,PD3
        LD A,'0'
PD2:    LD C,1
PD3:    LD (DE),A
        INC DE
        RET

; ---------------------------------------------------------------------------
; keyboard (as ROGACE): A = key, 0 for none
GETK:   LD B,$FE
        LD C,$FE
        LD D,0
GK1:    IN A,(C)
        AND $1F
        CP $1F
        JR Z,GK2
        LD C,0
GKB1:   RRC A
        JR NC,GKBF
        INC C
        JR GKB1
GK2:    INC D
        RLC B
        LD A,D
        CP 8
        JR C,GK1
        XOR A
        RET
GKBF:   LD A,D
        LD E,A
        ADD A,A
        ADD A,A
        ADD A,E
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
        JR NZ,WK1
        RLC B
        LD A,B
        CP $FE
        JR NZ,WK1
        RET

KTAB:   DB 0,0,'z','x','c'
        DB 'a','s','d','f','g'
        DB 'q','w','e','r','t'
        DB '1','2','3','4','5'
        DB '0','9','8','7','6'
        DB 'p','o','i','u','y'
        DB 13,'l','k','j','h'
        DB ' ','m','n','b','v'

ROWTAB: DW BUF+0*192,BUF+1*192,BUF+2*192,BUF+3*192
        DW BUF+4*192,BUF+5*192,BUF+6*192,BUF+7*192
        DW BUF+8*192,BUF+9*192,BUF+10*192,BUF+11*192
