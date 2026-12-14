; ===========================================================================
; FHSPIKE - Farhaul engine feasibility spike for the Jupiter Ace
;
; Question: can the Ace draw Farhaul's hidden-line wireframe ships fast
; enough to make a game? The Ace has no bitmap, only 128 redefinable 8x8
; characters, a 3.25 MHz Z80 and no multiply instruction.
;
; What this does:
;   * Ships are drawn into an off-screen 192x96 bitmap (24x12 cells),
;     laid out cell by cell so that a cell is one 8x8 glyph.
;   * Only cells that have pixels get a glyph: they are copied into the
;     character RAM from a pool of 64 codes ($00-$1F, $60-$7F), so the
;     upper-case letters, digits and punctuation stay usable on screen.
;   * Double buffering (default): the pool is split in two halves of 32
;     glyphs, used on alternate frames, so the glyphs on display are never
;     rewritten. Single buffering (D) uses all 64 every frame.
;   * Maths is 7-bit: a quarter-square multiply table (a*b = sq(a+b) -
;     sq(a-b)), 1.0 = 64 in the rotation matrix, model coordinates within
;     +-63. Projection uses an 8-step shift-and-subtract division.
;   * Hidden lines as in Farhaul: a face is visible when the camera,
;     taken into the ship's own frame, is in front of the face's plane;
;     an edge is drawn when either of its faces is visible. Only vertices
;     of visible edges are transformed.
;   * No clipping yet: an edge with an end off the window is not drawn.
;
; Keys: 1-4 scene, D single/double buffering, Q back to Forth.
; Screen: frames per second (rendered frames in the last 50 ticks of
; the 50 Hz interrupt), glyphs needed, cells lost when the pool ran out.
;
; Entry and exit follow ROGACE (rog/rogace.asm): LOAD FHSPIKE, then
; FHSPIKE, which is : FHSPIKE <START> CALL ; and the code is the body of
; the second word, FHCODE, at $3C74. Its own stack is at $7F00, its IM 2
; vector table at $7D00 and its interrupt routine at $7C7C.
; Original work (MIT). Ship designs: Farhaul (Commodore 900 version).
; ===========================================================================

SCR     EQU $2400               ; screen, video-priority mirror (no snow)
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
        ; lists and pools
        LD HL,LISTA
        LD (NEWLP),HL
        LD HL,LISTB
        LD (OLDLP),HL
        LD A,2
        LD (MODE),A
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
        JR NC,DK1
        SUB '0'
        JP SETSCENE
DK1:    CP 'd'
        JR NZ,DK2
        LD A,(MODE)
        XOR 3                   ; 1 <-> 2
        LD (MODE),A
        JP SHOWMODE
DK2:    CP 'q'
        RET NZ
        ; fall into EXIT

; ---------------------------------------------------------------------------
; EXIT: put back the block glyphs, blank $60-$7F, restore the screen,
; registers, IM 1 and the interrupt state, and return with JP (IY).
EXIT:   DI
        CALL WAITKEY
        LD DE,CHR
        LD C,0
EX1:    LD A,C
        AND 7
        LD B,0
        BIT 0,A
        JR Z,EX2
        LD B,$0F
EX2:    BIT 1,A
        JR Z,EX3
        LD A,B
        OR $F0
        LD B,A
EX3:    LD A,C
        AND 4
        JR Z,EX4
        LD A,$0F
EX4:    LD H,A                  ; bottom half
        LD L,B                  ; top half
        LD B,4
EX5:    LD A,L
        LD (DE),A
        INC DE
        DJNZ EX5
        LD B,4
EX6:    LD A,H
        LD (DE),A
        INC DE
        DJNZ EX6
        INC C
        LD A,C
        CP 32
        JR C,EX1
        LD HL,CHR+$60*8
        LD B,0
EX7:    LD (HL),0
        INC HL
        DJNZ EX7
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
        LD DE,SCR+16*32+7
        CALL PR3
        LD A,(NSHIPS)
        LD DE,SCR+16*32+21
        CALL PR3
        RET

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
ROTPAIR:
        LD B,3
RP1:    PUSH BC
        LD (PU),HL
        LD (PV),DE
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        LD (RU),HL
        EX DE,HL
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        LD (RV),HL
        CALL ASR5               ; V/32
        LD DE,(RU)
        ADD HL,DE
        PUSH HL
        LD HL,(RU)
        CALL ASR11
        EX DE,HL
        POP HL
        OR A
        SBC HL,DE
        LD (NU),HL
        LD HL,(RU)
        CALL ASR5               ; U/32
        EX DE,HL
        LD HL,(RV)
        OR A
        SBC HL,DE
        PUSH HL
        LD HL,(RV)
        CALL ASR11
        EX DE,HL
        POP HL
        OR A
        SBC HL,DE               ; V'
        EX DE,HL
        LD HL,(PV)
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        PUSH HL
        LD DE,(NU)
        LD HL,(PU)
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        POP DE
        POP BC
        DJNZ RP1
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
; MKMAT: MAT7 (rows: camera x, y, z; columns: side, roof, nose) and its
; transpose MAT7T, each entry the 1.14 value rounded to 1.0 = 64, -64..63
MKMAT:  LD HL,MOFF
        LD DE,MAT7
        LD B,9
MK1:    PUSH BC
        PUSH HL
        PUSH DE
        LD C,(HL)
        LD B,0
        PUSH IX
        POP HL
        ADD HL,BC
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        LD DE,128
        ADD HL,DE
        LD A,H
        BIT 7,A
        JR NZ,MK2
        CP 64
        JR C,MK3
        LD A,63
        JR MK3
MK2:    CP $C0
        JR NC,MK3
        LD A,$C0
MK3:    POP DE
        LD (DE),A
        INC DE
        POP HL
        INC HL
        POP BC
        DJNZ MK1
        ; transpose
        LD HL,MAT7
        LD DE,MAT7T
        LD C,3
MK4:    LD A,(HL)
        LD (DE),A
        INC DE
        INC HL
        INC HL
        INC HL
        LD A,(HL)
        LD (DE),A
        INC DE
        INC HL
        INC HL
        INC HL
        LD A,(HL)
        LD (DE),A
        INC DE
        LD A,L
        SUB 5
        LD L,A
        JR NC,MK5
        DEC H
MK5:    DEC C
        JR NZ,MK4
        RET

MOFF:   DB O_S,O_R,O_N,O_S+2,O_R+2,O_N+2,O_S+4,O_R+4,O_N+4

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
        LD HL,C7
        CALL DOT3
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
ED1:    PUSH BC
        LD A,(HL)
        LD (EV1),A
        INC HL
        LD A,(HL)
        LD (EV2),A
        INC HL
        LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL
        PUSH HL
        LD H,VPG/256
        LD L,E
        LD A,(HL)
        LD L,D
        OR (HL)
        JR Z,ED9
        LD A,(EV1)
        CALL PROJV
        LD A,(EV2)
        CALL PROJV
        LD H,VPG/256
        LD A,(EV1)
        ADD A,32
        LD L,A
        LD A,(HL)
        DEC A
        JR NZ,ED9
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
        LD C,A
        LD A,L
        ADD A,32
        LD L,A
        LD A,(HL)
        LD (LY0),A
        CALL BBPT
        LD A,(EV2)
        ADD A,64
        LD L,A
        LD A,(HL)
        LD (LX1),A
        LD C,A
        LD A,L
        ADD A,32
        LD L,A
        LD A,(HL)
        LD (LY1),A
        CALL BBPT
        CALL LINE
ED9:    POP HL
        POP BC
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
        PUSH HL
        POP IY
        LD HL,MAT7
        CALL DOT3
        CALL ASR3
        LD E,(IX+O_PX)
        LD D,(IX+O_PX+1)
        ADD HL,DE
        LD (CXW),HL
        LD HL,MAT7+3
        CALL DOT3
        CALL ASR3
        LD E,(IX+O_PY)
        LD D,(IX+O_PY+1)
        ADD HL,DE
        LD (CYW),HL
        LD HL,MAT7+6
        CALL DOT3
        CALL ASR3
        LD E,(IX+O_PZ)
        LD D,(IX+O_PZ+1)
        ADD HL,DE
        LD (CZW),HL
        BIT 7,H
        RET NZ
        LD DE,NEAR
        OR A
        SBC HL,DE
        RET C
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
        RET

; PQ: HL = signed coordinate -> A = |HL|*128/Z, carry if too far out;
; SGN = the coordinate's high byte
PQ:     LD A,H
        LD (SGN),A
        CALL ABSHL
        LD A,L
        RRCA
        AND $80
        LD C,A
        SRL H
        RR L
        LD DE,(CZW)
        OR A
        SBC HL,DE
        JR NC,PQ9
        ADD HL,DE
        LD A,C
        CALL DIV8
        OR A
        RET
PQ9:    SCF
        RET

; DIV8: HL:A / DE with HL < DE -> A = quotient
DIV8:   LD B,8
D8L:    ADD A,A
        ADC HL,HL
        JR C,D8S
        SBC HL,DE
        JR NC,D8Q
        ADD HL,DE
        DJNZ D8L
        RET
D8S:    OR A
        SBC HL,DE
D8Q:    INC A
        DJNZ D8L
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
        JR C,YMAJ               ; adx < ady
        ; x-major from (x0,y0)
        CALL PIXADDR
        LD A,(ADY)
        LD D,A
        LD A,(ADX)
        LD E,A
        SRL A
        LD IYL,A
        LD B,E
        INC B
        LD A,(DYS)
        BIT 7,A
        JR NZ,XMU
; x right, y down
XMD:    LD A,(HL)
        OR C
        LD (HL),A
        RRC C
        JR NC,XMD1
        LD A,L
        ADD A,8
        LD L,A
        JR NC,XMD1
        INC H
XMD1:   LD A,IYL
        ADD A,D
        JR C,XMD2
        CP E
        JR C,XMD3
XMD2:   SUB E
        LD IYL,A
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
XMD3:   LD IYL,A
        DJNZ XMD
        RET
; x right, y up
XMU:    LD A,(HL)
        OR C
        LD (HL),A
        RRC C
        JR NC,XMU1
        LD A,L
        ADD A,8
        LD L,A
        JR NC,XMU1
        INC H
XMU1:   LD A,IYL
        ADD A,D
        JR C,XMU2
        CP E
        JR C,XMU3
XMU2:   SUB E
        LD IYL,A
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
XMU3:   LD IYL,A
        DJNZ XMU
        RET

; y-major: always step y down; start from the upper end
YMAJ:   LD A,(DYS)
        BIT 7,A
        JR Z,YM1
        LD A,(LX1)              ; start from (x1,y1), x goes left
        LD (LX0),A
        LD A,(LY1)
        LD (LY0),A
        CALL PIXADDR
        CALL YMSET
        JR YML
YM1:    CALL PIXADDR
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
YMR2:   LD A,IYL
        ADD A,E
        JR C,YMR3
        CP D
        JR C,YMR4
YMR3:   SUB D
        LD IYL,A
        RRC C
        JR NC,YMR5
        LD A,L
        ADD A,8
        LD L,A
        JR NC,YMR5
        INC H
YMR5:   DJNZ YMR
        RET
YMR4:   LD IYL,A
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
YML2:   LD A,IYL
        ADD A,E
        JR C,YML3
        CP D
        JR C,YML4
YML3:   SUB D
        LD IYL,A
        RLC C
        JR NC,YML5
        LD A,L
        SUB 8
        LD L,A
        JR NC,YML5
        DEC H
YML5:   DJNZ YML
        RET
YML4:   LD IYL,A
        DJNZ YML
        RET

YMSET:  LD A,(ADX)
        LD E,A
        LD A,(ADY)
        LD D,A
        LD B,A
        INC B
        SRL A
        LD IYL,A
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
; COMPOSE: give each non-empty cell in the frame's box a glyph from the
; pool, copy its bitmap into the character RAM and clear it
COMPOSE:
        XOR A
        LD (NEWCNT),A
        LD (LOSTF),A
        LD A,(MODE)             ; pick the pool
        CP 1
        LD HL,POOLA
        LD A,64
        JR Z,CO0
        LD A,(FRAMENO)
        RRA
        LD HL,POOLA
        JR NC,CO00
        LD HL,POOLB
CO00:   LD A,32
CO0:    LD (POOLP),HL
        LD (POOLN),A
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
        CALL TAKE
        JR CO4
CO3:    AND $F8
        LD L,A
CO4:    LD A,L
        ADD A,8
        LD L,A
        JR NC,CO5
        INC H
CO5:    INC DE
        DJNZ CO2
        LD A,(CY1)
        LD HL,CY
        CP (HL)
        RET Z
        INC (HL)
        JR CO1

; TAKE: HL = cell (8-aligned), DE = its screen address
TAKE:   PUSH BC
        PUSH DE
        LD A,(NEWCNT)
        LD C,A
        LD B,0
        LD A,(POOLN)
        CP C
        JR Z,TKLOST
        PUSH HL
        LD HL,(POOLP)
        ADD HL,BC
        LD A,(HL)
        LD (TG),A
        LD HL,(NEWLP)
        ADD HL,BC
        ADD HL,BC
        ADD HL,BC
        POP BC                  ; BC = cell
        POP DE                  ; DE = screen address
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        LD A,(TG)
        LD (HL),A
        PUSH DE
        LD H,B
        LD L,C
        LD A,(NEWCNT)
        INC A
        LD (NEWCNT),A
        LD A,(TG)
        LD E,A
        LD D,0
        EX DE,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD BC,CHR
        ADD HL,BC
        EX DE,HL                ; DE = glyph, HL = cell
        LD B,8
TK1:    LD A,(HL)
        LD (DE),A
        LD (HL),0
        INC L
        INC DE
        DJNZ TK1
        LD A,L
        SUB 8
        LD L,A
        POP DE
        POP BC
        RET
TKLOST: LD B,8
TK2:    LD (HL),0
        INC L
        DJNZ TK2
        LD A,L
        SUB 8
        LD L,A
        LD A,(LOSTF)
        INC A
        LD (LOSTF),A
        POP DE
        POP BC
        RET

; FLIP: blank last frame's cells, show this frame's, swap the lists
FLIP:   LD HL,(OLDLP)
        LD A,(OLDCNT)
        OR A
        JR Z,FL2
        LD B,A
FL1:    LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL
        INC HL
        LD A,' '
        LD (DE),A
        DJNZ FL1
FL2:    LD HL,(NEWLP)
        LD A,(NEWCNT)
        OR A
        JR Z,FL4
        LD B,A
FL3:    LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL
        LD A,(HL)
        INC HL
        LD (DE),A
        DJNZ FL3
FL4:    LD HL,(OLDLP)
        LD DE,(NEWLP)
        LD (OLDLP),DE
        LD (NEWLP),HL
        LD A,(NEWCNT)
        LD (OLDCNT),A
        LD HL,LOSTF             ; demand = glyphs given + cells lost
        ADD A,(HL)
        LD HL,MAXG
        CP (HL)
        JR C,FL5
        LD (HL),A
FL5:    LD A,(LOSTF)
        LD HL,LOSTM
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

STATIC: LD HL,T_TITLE
        LD DE,SCR+0*32+0
        CALL PRSTR
        ; frame of inverse spaces around the window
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
        LD HL,T_L1
        LD DE,SCR+16*32+1
        CALL PRSTR
        LD HL,T_L2
        LD DE,SCR+17*32+1
        CALL PRSTR
        LD HL,T_L3
        LD DE,SCR+18*32+1
        CALL PRSTR
        LD HL,T_L5
        LD DE,SCR+21*32+1
        CALL PRSTR
        LD HL,T_L6
        LD DE,SCR+22*32+1
        CALL PRSTR
SHOWMODE:
        LD A,(MODE)
        CP 1
        LD HL,T_DBL
        JR NZ,SM1
        LD HL,T_SGL
SM1:    LD DE,SCR+19*32+1
        JP PRSTR

STATS:  LD A,(FCNT)
        LD DE,SCR+17*32+5
        CALL PR3
        LD A,(MAXG)
        LD DE,SCR+18*32+8
        CALL PR3
        LD A,(LOSTM)
        LD DE,SCR+18*32+18
        CALL PR3
        XOR A
        LD (FCNT),A
        LD (MAXG),A
        LD (LOSTM),A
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
T_TITLE: DB "FARHAUL ON THE ACE: ENGINE SPIKE",0
T_L1:   DB "SCENE         SHIPS",0
T_L2:   DB "FPS     (FRAMES IN 1 SECOND)",0
T_L3:   DB "GLYPHS      LOST",0
T_L5:   DB "1-4 SCENE   D BUFFERING",0
T_L6:   DB "Q BACK TO FORTH",0
T_DBL:  DB "DOUBLE BUFFERED, 2 X 32 GLYPHS",0
T_SGL:  DB "SINGLE BUFFERED, 64 GLYPHS    ",0

POOLA:  DB 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
        DB 16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
POOLB:  DB 96,97,98,99,100,101,102,103,104,105,106,107,108,109,110,111
        DB 112,113,114,115,116,117,118,119,120,121,122,123,124,125,126,127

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
VPG:    DS 128                  ; VIS +0, VF +32, VXS +64, VYS +96
VF      EQU VPG+32
TICKS:  DS 2
TMARK:  DS 2
FRAMENO: DS 2
FCNT:   DS 1
MAXG:   DS 1
LOSTM:  DS 1
LASTK:  DS 1
MODE:   DS 1
SCENE:  DS 1
NSHIPS: DS 1
RFL:    DS 1
PU:     DS 2
PV:     DS 2
RU:     DS 2
RV:     DS 2
NU:     DS 2
MAT7:   DS 9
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
CXW:    DS 2
CYW:    DS 2
CZW:    DS 2
SGN:    DS 1
SXV:    DS 1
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
POOLP:  DS 2
POOLN:  DS 1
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
