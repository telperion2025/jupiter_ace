; ===========================================================================
; FHSPIKE - Farhaul engine for the Jupiter Ace, stage 1
;
; Farhaul's hidden-line wireframe ships on an Ace, which has no bitmap,
; only 128 redefinable 8x8 characters, a 3.25 MHz Z80 and no multiply.
;
;   * Ships are drawn into an off-screen 192x96 bitmap (24x12 cells),
;     laid out cell by cell so that a cell is one 8x8 glyph.
;   * Each frame only the cells with pixels get a glyph, taken in turn
;     from a ring of 106 codes: every code but space, the digits and the
;     letters of the status lines (CFGLNOPRSTY). A frame's glyphs follow
;     the last frame's round the ring, so the glyphs on display are not
;     rewritten until two frames together need more than 106 ("torn").
;     The help page is shown before flying; Q puts the character set back
;     (unpacked from the stock ROM, or SYNTON's own font).
;   * Maths is 7-bit: quarter-square tables built at start (a*b =
;     sq(a+b) - sq(a-b)), 1.0 = 64 in the rotation matrix, model
;     coordinates within +-63. The matrix and the camera vector are
;     patched into the multiply routines (XFORM2, FDOT) once per ship;
;     a vertex and its mirror image (-x, y, z) share the products.
;   * Projection: Z is normalised to 128-255 and its reciprocal read from
;     a table; x and y are one 8x8 multiply each.
;   * Hidden lines as in Farhaul: a face is visible when the camera,
;     taken into the ship's own frame, is in front of the face's plane;
;     an edge is drawn when either of its faces is visible. Only vertices
;     of visible edges are transformed.
;   * No clipping yet: an edge with an end off the window is not drawn.
;
; Keys: 1-4 scene, Q back to Forth.
; Status: frames per second (frames drawn in the last 50 ticks of the
; 50 Hz interrupt), glyphs needed, glyphs torn, cells lost.
;
; Entry and exit follow ROGACE (rog/rogace.asm): LOAD FHSPIKE, then
; FHSPIKE, which is : FHSPIKE <START> CALL ; and the code is the body of
; the second word, FHCODE, at $3C74. Its own stack is at $7F00, its IM 2
; vector table at $7D00 and its interrupt routine at $7C7C.
; Original work (MIT). Ship designs: Farhaul (Commodore 900 version).
; ===========================================================================

SCR     EQU $2400               ; screen, video-priority mirror (no snow)
SCRDOWN EQU $0400               ; SCR - SCRC
SCRC    EQU $2000               ; screen, CPU-priority mirror
CHR     EQU $2C00               ; character RAM, video-priority mirror
WINX    EQU 4                   ; window: 24 x 12 cells at column 4, row 2
WINY    EQU 2
WINW    EQU 24
WINH    EQU 12
WINSCR  EQU SCR+WINY*32+WINX
NEAR    EQU 64                  ; near plane, world units
MAXOBJ  EQU 6
OSZ     EQU 32                  ; object record
O_MDL   EQU 0                   ; word: model, 0 = empty slot
O_PX    EQU 2                   ; words: position, camera frame
O_PY    EQU 4                   ;   x right, y up, z ahead; world units
O_PZ    EQU 6                   ;   (8 world units = 1 model unit)
O_S     EQU 8                   ; side vector, 3 words, 1.14
O_R     EQU 14                  ; roof vector
O_N     EQU 20                  ; nose vector
O_ROT   EQU 26                  ; bit 0 pitch, bit 1 roll, bit 2 yaw
ISRAT   EQU $7C7C
VECTAB  EQU $7D00

        ORG $3C74

START:  LD A,I                  ; I, and P/V = IFF2
        DI
        LD (SAVSP),SP
        LD SP,$7F00
        PUSH AF
        PUSH IX
        PUSH IY
        PUSH BC
        PUSH DE
        PUSH HL
        EXX
        PUSH BC
        PUSH DE
        PUSH HL
        EXX
        EX AF,AF'
        PUSH AF
        EX AF,AF'
        LD (REGSP),SP
        ; clear the variables past the tape image and the bitmap
        LD HL,TAPEEND
        LD (HL),0
        LD DE,TAPEEND+1
        LD BC,RAMEND-TAPEEND-1
        LDIR
        LD HL,SCRC              ; keep the caller's screen
        LD DE,SCRSV
        LD BC,768
        LDIR
        CALL MKTAB
        ; IM 2 with our own tick counter
        LD HL,ISRSRC
        LD DE,ISRAT
        LD BC,ISRLEN
        LDIR
        LD HL,VECTAB
        LD (HL),ISRAT/256
        LD DE,VECTAB+1
        LD BC,256
        LDIR
        LD A,VECTAB/256
        LD I,A
        IM 2
        LD HL,LISTA
        LD (NEWLP),HL
        LD HL,LISTB
        LD (OLDLP),HL
        LD HL,POOL
        LD (POOLPTR),HL
        CALL HELP               ; full character set until a key
        CALL CLS
        CALL STATIC
        LD A,1
        CALL SETSCENE
        LD A,$FF
        LD (LASTK),A
        EI

; ---------------------------------------------------------------------------
MAIN:   CALL GETK
        LD HL,LASTK
        CP (HL)
        JR Z,MAIN1
        LD (HL),A
        CALL DOKEY
MAIN1:  CALL FRAME
        LD HL,(FRAMENO)
        INC HL
        LD (FRAMENO),HL
        LD HL,FCNT
        INC (HL)
        LD HL,(TICKS)
        LD DE,(TMARK)
        OR A
        SBC HL,DE
        LD A,H
        OR A
        JR NZ,MAIN2
        LD A,L
        CP 50
        JR C,MAIN
MAIN2:  LD HL,(TICKS)
        LD (TMARK),HL
        CALL STATS
        JR MAIN

DOKEY:  CP '1'
        RET C
        CP '5'
        JR NC,DK2
        SUB '0'
        JP SETSCENE
DK2:    CP 'q'
        RET NZ
        ; fall into EXIT

; ---------------------------------------------------------------------------
; EXIT: put the character set back, restore the screen, registers, IM 1
; and the interrupt state, and return with JP (IY).
EXIT:   DI
        CALL WAITKEY
        CALL FONTBACK
        LD HL,SCRSV
        LD DE,SCRC
        LD BC,768
        LDIR
        LD SP,(REGSP)
        EX AF,AF'
        POP AF
        EX AF,AF'
        EXX
        POP HL
        POP DE
        POP BC
        EXX
        POP HL
        POP DE
        POP BC
        POP IY
        POP IX
        POP AF
        LD SP,(SAVSP)
        LD I,A
        IM 1
        JP PO,EX8
        EI
EX8:    JP (IY)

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

; HELP: the key page, in the full character set; waits for a key
HELP:   CALL CLS
        LD HL,T_HELP
        LD DE,SCR+2*32+0
HL1:    LD A,(HL)
        INC HL
        OR A
        JR Z,HL3
        CP 10
        JR NZ,HL2
        LD A,E                  ; next line
        AND $E0
        ADD A,32
        LD E,A
        JR NC,HL1
        INC D
        JR HL1
HL2:    LD (DE),A
        INC DE
        JR HL1
HL3:    CALL WAITKEY            ; the ENTER of FHSPIKE
HL4:    CALL GETK
        OR A
        JR Z,HL4
        JP WAITKEY

; the interrupt routine, copied to ISRAT
ISRSRC: PUSH HL
        LD HL,(TICKS)
        INC HL
        LD (TICKS),HL
        POP HL
        EI
        RETI
ISRLEN  EQU $-ISRSRC

; ---------------------------------------------------------------------------
; SETSCENE: A = 1-4
SETSCENE:
        LD (SCENE),A
        LD HL,0
        LD (MAXGA),HL
        XOR A
        LD (TORNA),A
        LD A,(SCENE)
        LD HL,OBJS
        LD (HL),0
        LD DE,OBJS+1
        LD BC,MAXOBJ*OSZ-1
        LDIR
        DEC A
        ADD A,A
        LD E,A
        LD D,0
        LD HL,SCENES
        ADD HL,DE
        LD E,(HL)
        INC HL
        LD D,(HL)
        EX DE,HL                ; HL = scene record
        LD A,(HL)
        LD (NSHIPS),A
        INC HL
        LD B,A
        LD IX,OBJS
SS1:    PUSH BC
        LD E,(HL)               ; model
        INC HL
        LD D,(HL)
        INC HL
        LD (IX+O_MDL),E
        LD (IX+O_MDL+1),D
        LD B,6                  ; px, py, pz
        PUSH IX
SS2:    LD A,(HL)
        LD (IX+O_PX),A
        INC HL
        INC IX
        DJNZ SS2
        POP IX
        LD A,(HL)               ; rotation flags
        LD (IX+O_ROT),A
        INC HL
        LD A,(HL)               ; pre-spin
        INC HL
        PUSH HL
        PUSH AF
        LD (IX+O_S),0           ; identity, 1.0 = $4000
        LD (IX+O_S+1),$40
        LD (IX+O_R+2),0
        LD (IX+O_R+3),$40
        LD (IX+O_N+4),0
        LD (IX+O_N+5),$40
        POP AF
        OR A
        JR Z,SS4
        LD B,A
SS3:    PUSH BC
        LD A,7                  ; all three axes for variety
        CALL ROTOBJA
        POP BC
        DJNZ SS3
SS4:    POP HL
        LD DE,OSZ
        ADD IX,DE
        POP BC
        DJNZ SS1
        ; status lines
        LD A,(SCENE)
        LD DE,SCR+16*32+4
        CALL PR3
        LD A,(NSHIPS)
        LD DE,SCR+16*32+15
        JP PR3

; ---------------------------------------------------------------------------
; FRAME: move, draw every ship into the bitmap, compose glyphs, flip
FRAME:  LD A,255
        LD (BBX0),A
        LD (BBY0),A
        XOR A
        LD (BBX1),A
        LD (BBY1),A
        LD IX,OBJS
        LD B,MAXOBJ
FR1:    PUSH BC
        LD A,(IX+O_MDL+1)
        OR A
        CALL NZ,OBJDRAW
        LD DE,OSZ
        ADD IX,DE
        POP BC
        DJNZ FR1
        CALL COMPOSE
        JP FLIP

; ---------------------------------------------------------------------------
; OBJDRAW: IX = object
OBJDRAW:
        LD A,(IX+O_ROT)
        CALL ROTOBJA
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

; ---------------------------------------------------------------------------
; ROTOBJA: A = flags; rotate the object's axes by 1/32 radian
ROTOBJA:
        LD (RFL),A
        BIT 0,A                 ; pitch: nose and roof
        JR Z,RO1
        LD BC,O_N
        LD DE,O_R
        CALL ROTPAIRX
RO1:    LD A,(RFL)
        BIT 1,A                 ; roll: side and roof
        JR Z,RO2
        LD BC,O_S
        LD DE,O_R
        CALL ROTPAIRX
RO2:    LD A,(RFL)
        BIT 2,A                 ; yaw: side and nose
        RET Z
        LD BC,O_S
        LD DE,O_N
ROTPAIRX:                       ; BC, DE = offsets of U, V in IX's record
        PUSH IX
        POP HL
        ADD HL,DE
        EX DE,HL                ; DE = &V
        PUSH IX
        POP HL
        ADD HL,BC               ; HL = &U
; U' = U - U/2048 + V/32,  V' = V - V/2048 - U/32  (one 1/32 rad step)
; HL = &U, DE = &V (3 words each)
ROTPAIR:
        LD B,3
RP1:    PUSH BC
        PUSH DE                 ; &V
        PUSH HL                 ; &U
        LD C,(HL)
        INC HL
        LD B,(HL)               ; BC = U
        EX DE,HL
        LD E,(HL)
        INC HL
        LD D,(HL)               ; DE = V
        ; U' = U + V/32 - U/2048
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
        ; V' = V - U/32 - V/2048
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
        POP HL                  ; &U
        LD BC,(NU)
        LD (HL),C
        INC HL
        LD (HL),B
        INC HL
        EX (SP),HL              ; &V on top... swap: HL = &V
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        EX DE,HL                ; DE = next V
        POP HL                  ; next U
        POP BC
        DJNZ RP1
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
        SUB 9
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
; EDGESDRAW: every edge with a visible face, both ends on screen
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
        LD A,(HL)
        DEC A
        JR NZ,ED9               ; an end is off the window
        LD A,(EV2)
        ADD A,32
        LD L,A
        LD A,(HL)
        DEC A
        JR NZ,ED9
        LD A,(EV1)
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
        DJNZ ED1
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
; PROJC: project CXW, CYW, CZW for vertex CV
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
        CP 96
        RET NC
        LD C,A
        LD A,(SGN)
        RLA
        LD A,96
        JR C,PV1
        ADD A,C
        JR PV2
PV1:    SUB C
PV2:    LD (SXV),A
        LD HL,(CYW)
        CALL PQ
        RET C
        CP 48
        RET NC
        LD C,A
        LD A,(SGN)
        RLA
        LD A,48
        JR C,PV3
        SUB C                   ; up is smaller y
        JR PV4
PV3:    ADD A,C
PV4:    LD B,A
        LD (SYV),A
        LD H,VPG/256
        LD A,(CV)
        ADD A,96
        LD L,A
        LD (HL),B
        LD A,(SXV)
        LD B,A
        LD A,L
        SUB 32
        LD L,A
        LD (HL),B
        LD A,L
        SUB 32
        LD L,A
        LD (HL),1
        LD A,(SXV)              ; widen the frame's box
        LD C,A
        LD A,(SYV)
        JP BBPT

; PQ: HL = signed coordinate -> A = |HL| * 128 / Z, carry if too far
; out; SGN = the coordinate's high byte. Uses ZE and RTV from PROJV:
; |HL| >> ZE (<< 1 when ZE = -1), times RTV, high byte.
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
PQ3:    LD A,H
        OR A
        JR NZ,PQ9
        LD A,(RTV)
        LD C,A
        LD A,L
; UMULH: A, C unsigned -> A = (A * C) / 256
        LD B,A
        ADD A,C
        LD L,A
        LD A,USQL/256
        ADC A,0
        LD H,A
        LD E,(HL)
        INC H
        INC H
        LD D,(HL)
        LD A,B
        SUB C
        JR NC,PQ4
        NEG
PQ4:    LD L,A
        LD H,USQL/256
        LD A,E
        SUB (HL)
        INC H
        INC H
        LD A,D
        SBC A,(HL)
        OR A
        RET
PQ9:    SCF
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

STATIC: ; frame of inverse spaces around the window
        LD HL,SCR+(WINY-1)*32+WINX-1
        LD B,WINW+2
ST1:    LD (HL),$A0
        INC HL
        DJNZ ST1
        LD HL,SCR+(WINY+WINH)*32+WINX-1
        LD B,WINW+2
ST2:    LD (HL),$A0
        INC HL
        DJNZ ST2
        LD HL,SCR+WINY*32+WINX-1
        LD DE,32
        LD B,WINH
ST3:    LD (HL),$A0
        PUSH HL
        LD A,L
        ADD A,WINW+1
        LD L,A
        JR NC,ST4
        INC H
ST4:    LD (HL),$A0
        POP HL
        ADD HL,DE
        DJNZ ST3
        LD HL,T_L1              ; only space, digits and CFGLNOPRSTY
        LD DE,SCR+16*32+1
        CALL PRSTR
        LD HL,T_L2
        LD DE,SCR+17*32+1
        CALL PRSTR
        LD HL,T_L3
        LD DE,SCR+18*32+1
        JP PRSTR

STATS:  LD A,(FCNT)
        LD DE,SCR+17*32+5
        CALL PR3
        LD A,(MAXG)
        LD DE,SCR+18*32+5
        CALL PR3
        LD A,(TORNM)
        LD DE,SCR+18*32+14
        CALL PR3
        LD A,(LOSTM)
        LD DE,SCR+18*32+23
        CALL PR3
        XOR A
        LD (FCNT),A
        LD (MAXG),A
        LD (LOSTM),A
        LD (TORNM),A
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

; ---------------------------------------------------------------------------
T_L1:   DB "SC          N",0
T_L2:   DB "FPS",0
T_L3:   DB "GLY      TORN     LOST",0
T_HELP: DB "  FARHAUL ON THE JUPITER ACE",10
        DB "     ENGINE TEST, STAGE 1",10,10
        DB " 1  ONE SHIP, FAR",10
        DB " 2  ONE SHIP, NEAR",10
        DB " 3  THREE SHIPS",10
        DB " 4  FIVE SHIPS",10
        DB " Q  BACK TO FORTH",10,10
        DB " WHILE FLYING THE SCREEN SHOWS:",10
        DB " SC    SCENE     N   SHIPS",10
        DB " FPS   FRAMES DRAWN IN A SECOND",10
        DB " GLY   GLYPHS THE FRAME NEEDED",10
        DB " TORN  SHOWN GLYPHS REWRITTEN",10
        DB " LOST  CELLS LEFT OUT",10,10
        DB "      PRESS A KEY TO START",0

ROWTAB: DW BUF+0*192,BUF+1*192,BUF+2*192,BUF+3*192
        DW BUF+4*192,BUF+5*192,BUF+6*192,BUF+7*192
        DW BUF+8*192,BUF+9*192,BUF+10*192,BUF+11*192

; scenes: count, then per ship: model, x, y, z, rotation flags, pre-spin
SCENES: DW SC1,SC2,SC3,SC4
SC1:    DB 1
        DW M_KESTREL,0,0,1600
        DB 3,12
SC2:    DB 1
        DW M_KESTREL,0,0,800
        DB 3,12
SC3:    DB 3
        DW M_KESTREL,-600,150,2400
        DB 3,10
        DW M_MULE,650,-120,2800
        DB 5,30
        DW M_WASP,0,200,1600
        DB 6,50
SC4:    DB 5
        DW M_KESTREL,-750,200,2700
        DB 3,10
        DW M_MULE,750,-150,3000
        DB 5,30
        DW M_WASP,0,250,1800
        DB 6,50
        DW M_CORSAIR,-300,-260,2100
        DB 1,20
        DW M_LANCER,450,240,2400
        DB 2,40

        INCLUDE "models.asm"

SAVSP:  DW 0
REGSP:  DW 0

TAPEEND:
; ---------------------------------------------------------------------------
; RAM past the tape image, cleared by START
        ALIGN 256
USQL:   DS 1024                 ; USQL, USQH = USQL+512
SQL:    DS 1024                 ; SQL, SQH, NSQL, NSQH pages
VPG:    DS 128                  ; VIS +0, VF +32, VXS +64, VYS +96
VF      EQU VPG+32
TICKS:  DS 2
TMARK:  DS 2
FRAMENO: DS 2
FCNT:   DS 1
MAXG:   DS 1                    ; per second: MAXG, LOSTM, TORNM;
LOSTM:  DS 1                    ; per scene, 3 bytes on: MAXGA, LOSTA,
TORNM:  DS 1                    ; TORNA (see MAX2)
MAXGA:  DS 1
LOSTA:  DS 1
TORNA:  DS 1
LASTK:  DS 1
SCENE:  DS 1
NSHIPS: DS 1
RFL:    DS 1
PU:     DS 2
PV:     DS 2
RU:     DS 2
RV:     DS 2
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
SXV:    DS 1
SYV:    DS 1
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
TG:     DS 1
NEWLP:  DS 2
OLDLP:  DS 2
LISTA:  DS 64*3
LISTB:  DS 64*3
OBJS:   DS MAXOBJ*OSZ
SCRSV:  DS 768
        ALIGN 256
BUF:    DS WINW*WINH*8
RAMEND:
