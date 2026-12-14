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
        JR Z,FR2
        LD A,(IX+O_ROT)
        CALL ROTOBJA
        CALL OBJDRAW
FR2:    LD DE,OSZ
        ADD IX,DE
        POP BC
        DJNZ FR1
        CALL COMPOSE
        JP FLIP


; ---------------------------------------------------------------------------
; screen text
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

        INCLUDE "engine.asm"
        INCLUDE "models.asm"
        INCLUDE "spikepool.asm"

SAVSP:  DW 0
REGSP:  DW 0

TAPEEND:
; ---------------------------------------------------------------------------
; RAM past the tape image, cleared by START
TMARK:  DS 2
FRAMENO: DS 2
FCNT:   DS 1
LASTK:  DS 1
SCENE:  DS 1
NSHIPS: DS 1
OBJS:   DS MAXOBJ*OSZ
SCRSV:  DS 768
        INCLUDE "engvars.asm"
RAMEND:
