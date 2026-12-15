; ===========================================================================
; FARHAUL - an open-world space trading and combat game for the Jupiter Ace
;
; The Ace version of Farhaul from the Commodore 900 project: the same
; ships, galaxy, goods, equipment and rules, on the engine of
; fhspike.asm (engine.asm): hidden-line wireframe ships drawn into an
; off-screen bitmap and shown through a ring of redefined characters.
;
;   farhaul.asm   start and exit, the title page, flight
;   fhfight.asm   combat, the other ships, the dashboard and scanner
;   fhdock.asm    the galaxy, markets and the docked pages
;   fhtape.asm    commander save and load on tape, beeper sounds
;
; Packaged like FHSPIKE: LOAD FARHAUL, then FARHAUL, which is
; : FARHAUL <START> CALL ; and the code is the body of the second word,
; FHGAME, at $3C74.  It needs the 32K RAM pack: its RAM runs past $8000,
; its stack is at $BD00, its IM 2 vector table at $BE00 and its interrupt
; routine at $BDBD.
; Original work (MIT).  Ship designs, galaxy and rules: Farhaul
; (Commodore 900 version, house software of the same author).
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
MAXOBJ  EQU 6                   ; slot 0: the station, 1-5: ships
OSZ     EQU 40                  ; object record
O_MDL   EQU 0                   ; word: model, 0 = empty slot
O_PX    EQU 2                   ; words: position, the player's frame
O_PY    EQU 4                   ;   x right, y up, z ahead
O_PZ    EQU 6                   ;   (a ship's model unit is 8 of these)
O_S     EQU 8                   ; side vector, 3 words, 1.14
O_R     EQU 14                  ; roof vector
O_N     EQU 20                  ; nose vector
O_ROT   EQU 26                  ; turning this frame (ROTOBJA flags)
O_SPD   EQU 27                  ; speed, world units a tick (1/50 s)
O_AI    EQU 28                  ; behaviour
O_EN    EQU 29                  ; energy
O_EX    EQU 30                  ; explosion frame, 0 = none
O_TG    EQU 31                  ; missile: target slot (255 = the player);
                                ; pirate: missiles left
O_TM    EQU 32                  ; laser timer
O_CG    EQU 33                  ; canister: the good; missile: 1 = ours
O_AG    EQU 34                  ; 1 = shot at by the player
O_FL    EQU 35                  ; bit 0 firing, bit 1 turns slowly
O_RAD   EQU 36                  ; word: radius, world units
AI_NONE EQU 0
AI_TRADER EQU 1
AI_PIRATE EQU 2
AI_POLICE EQU 3
AI_MISSILE EQU 4
AI_CAN  EQU 5
AI_STATION EQU 6
MAXSPD  EQU 48                  ; the player's top speed, units a tick
ISRAT   EQU $BDBD
VECTAB  EQU $BE00
STACK   EQU $BD00

        ORG $3C74

START:  LD HL,($7FFE)            ; the 32K pack?  ($BFFE is not a mirror
        PUSH HL                 ; of $7FFE.)  Forth's return stack is at
        LD HL,($BFFE)           ; the top of RAM, so both words are put
        PUSH HL                 ; back afterwards
        LD HL,$BFFE
        LD (HL),$55
        LD A,$AA
        LD ($7FFE),A
        LD B,(HL)
        POP HL
        LD ($BFFE),HL
        POP HL
        LD ($7FFE),HL
        LD A,B
        CP $55
        JR Z,ST0
        LD HL,T_NEED32          ; no: say so and go back to Forth
        LD DE,SCR+22*32
        LD BC,32
        LDIR
        JP (IY)
ST0:    LD A,I                  ; I, and P/V = IFF2
        DI
        LD (SAVSP),SP
        LD SP,STACK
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
        LD HL,TAPEEND           ; clear the RAM past the tape image
        LD (HL),0
        LD DE,TAPEEND+1
        LD BC,RAMEND-TAPEEND-1
        LDIR
        LD HL,SCRC              ; keep the caller's screen
        LD DE,SCRSV
        LD BC,768
        LDIR
        CALL MKTAB
        LD HL,ISRSRC            ; IM 2 with our own tick counter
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
        LD HL,$ACE1
        LD (SEED),HL
        EI
        ; title page: N new commander, L load one from tape, Q quit
TITLE:  CALL CLS
        LD HL,T_TITLE
        CALL TPAGE
TI1:    CALL WAITKEY
TI2:    CALL GETK
        OR A
        JR Z,TI2
        CP 'q'
        JR Z,EXIT
        CP 'l'
        JR Z,TI3
        CP 'n'
        JR NZ,TI1
        CALL TINIT
        JR DOCKGO
TI3:    CALL CLOAD
        JR C,TITLE              ; stopped: back to the title
        ; fall into DOCKGO

; ---------------------------------------------------------------------------
; DOCKGO: docked at the station of CURSYS, then fly
DOCKGO: CALL FONTBACK
        CALL REFIT
        CALL MKMARKET
        CALL DOCKED             ; carry: Q pressed
        JR C,EXIT
        CALL SNAPSHOT           ; who flies again if this ship is lost
        CALL FLYINIT
        CALL LAUNCHSC
        LD HL,M_LAUNCH
        CALL MSG
        CALL FLIGHT             ; A = how it ended
        CP 1
        JR Z,DOCKGO             ; docked
        CP 2
        JR Z,EXIT               ; quit
        CALL FONTBACK           ; destroyed
        CALL CLS
        LD HL,T_DEAD
        CALL TPAGE
        CALL SND_BOOM
        CALL SND_BOOM
        CALL WAITKEY
DE1:    CALL GETK
        OR A
        JR Z,DE1
        CALL RESTORE
        JR DOCKGO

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

; ---------------------------------------------------------------------------
; FLYINIT: the flight screen, no objects, a full ship
FLYINIT:
        CALL CLS
        LD HL,OBJS
        LD (HL),0
        LD DE,OBJS+1
        LD BC,MAXOBJ*OSZ-1
        LDIR
        XOR A
        LD (OLDCNT),A
        LD (LFIRE),A
        LD (LCOOL),A
        LD (KPREV),A
        LD (RACC),A
        LD (MSGT),A
        LD (DEAD),A
        LD (ENDF),A
        LD HL,400
        LD (SPT),HL
        CALL STATIC
        LD HL,(TICKS)
        LD (LASTT),HL
        RET

; ---------------------------------------------------------------------------
; FLIGHT: fly until docked (A = 1), quit (2) or destroyed (3)
FLIGHT: CALL WAITKEY
FL0:    LD HL,(TICKS)           ; ticks since the last frame, 1 to 6
        LD DE,(LASTT)
        LD (LASTT),HL
        OR A
        SBC HL,DE
        LD A,H
        OR A
        LD A,L
        JR Z,FLA
        LD A,6
FLA:    OR A
        JR NZ,FLB
        INC A
FLB:    CP 7
        JR C,FLC
        LD A,6
FLC:    LD (DT),A
        LD HL,RACC              ; turning steps: one every 2 ticks, up to 3
        ADD A,(HL)
        LD B,A
        SRL A
        CP 4
        JR C,FLD
        LD A,3
        LD B,6
FLD:    LD (NSTEP),A
        LD A,B
        AND 1
        LD (HL),A
        CALL INPUT
        LD A,(ENDF)
        OR A
        RET NZ                  ; quit
        CALL COMBAT
        LD A,(DEAD)
        OR A
        LD A,3
        RET NZ
        CALL MOVEALL
        CALL DOCKCHK
        LD A,(ENDF)
        OR A
        RET NZ                  ; docked
        CALL DRAWALL
        CALL COMPOSE
        CALL FLIP
        CALL DASH
        CALL SCANNER
        CALL MSGTICK
        LD HL,(FRAMENO)
        INC HL
        LD (FRAMENO),HL
        JP FL0

; ---------------------------------------------------------------------------
; INPUT: the keyboard, all rows at once (several keys may be held)
INPUT:  LD HL,KROWS
        LD BC,$FEFE
IN1:    IN A,(C)
        CPL
        AND $1F
        LD (HL),A
        INC HL
        RLC B
        JR C,IN1
        ; keys pressed since the last frame: KNEW = row bits now, not before
        ; (only the keys of the one-shot table matter)
        LD A,(KROWS+0)          ; shift + Q: back to Forth
        AND 1
        JR Z,IN2
        LD A,(KROWS+2)
        AND 1
        JR Z,IN2
        LD A,2
        LD (ENDF),A
        RET
IN2:    ; one-shot keys, as a bit mask: M 1, E 2, H 4, G 8
        LD C,0
        LD A,(KROWS+7)
        AND 2
        JR Z,IN3
        SET 0,C
IN3:    LD A,(KROWS+2)
        AND 4
        JR Z,IN4
        SET 1,C
IN4:    LD A,(KROWS+6)
        AND 16
        JR Z,IN5
        SET 2,C
IN5:    LD A,(KROWS+1)
        AND 16
        JR Z,IN6
        SET 3,C
IN6:    LD A,(KPREV)
        CPL
        AND C
        LD B,A                  ; B = newly pressed
        LD A,C
        LD (KPREV),A
        BIT 0,B
        CALL NZ,PMISSILE
        BIT 1,B
        CALL NZ,PECM
        BIT 2,B
        CALL NZ,HYPER
        BIT 3,B
        CALL NZ,GALJUMP
        ; fire: A held, every 8 ticks
        LD A,(KROWS+1)
        AND 1
        CALL NZ,PFIRE
        ; speed: SPACE faster, V slower
        LD A,(KROWS+7)
        AND 1
        JR Z,IN7
        LD A,(PSPD)
        ADD A,2
        CP MAXSPD+1
        JR C,IN6A
        LD A,MAXSPD
IN6A:   LD (PSPD),A
IN7:    LD A,(KROWS+7)
        AND 16
        JR Z,IN8
        LD A,(PSPD)
        SUB 2
        JR NC,IN7A
        XOR A
IN7A:   LD (PSPD),A
IN8:    ; turning: K L roll, S X pitch
        LD A,(NSTEP)
        OR A
        RET Z
        LD A,(KROWS+6)
        AND 4
        LD BC,$0002             ; roll left: U = x, V = y
        CALL NZ,PTURN
        LD A,(KROWS+6)
        AND 2
        LD BC,$0200             ; roll right: U = y, V = x
        CALL NZ,PTURN
        LD A,(KROWS+1)
        AND 2
        LD BC,$0402             ; climb: U = z, V = y
        CALL NZ,PTURN
        LD A,(KROWS+0)
        AND 8
        LD BC,$0204             ; dive: U = y, V = z
        RET Z
; PTURN: the player turns: B, C = offsets of U, V in each of the position
; and the three axes of every object, NSTEP steps of 1/32 radian
PTURN:  LD A,(NSTEP)
PT0:    PUSH AF
        LD IX,OBJS
        LD A,MAXOBJ
PT1:    PUSH AF
        LD A,(IX+O_MDL+1)
        OR A
        JR Z,PT3
        PUSH IX
        POP HL
        LD DE,O_PX
        ADD HL,DE
        PUSH HL
        LD E,C
        ADD HL,DE
        EX (SP),HL
        LD E,B
        ADD HL,DE
        POP DE                  ; HL = &U, DE = &V
        PUSH BC
        LD B,4
PT2:    PUSH BC
        CALL ROT1
        LD BC,4
        ADD HL,BC
        EX DE,HL
        ADD HL,BC
        EX DE,HL
        POP BC
        DJNZ PT2
        POP BC
PT3:    LD DE,OSZ
        ADD IX,DE
        POP AF
        DEC A
        JR NZ,PT1
        POP AF
        DEC A
        JR NZ,PT0
        RET

; ---------------------------------------------------------------------------
; MOVEALL: every object moves along its nose and turns; the player's
; speed moves them all back
MOVEALL:
        LD IX,OBJS
        LD B,MAXOBJ
MA1:    PUSH BC
        LD A,(IX+O_MDL+1)
        OR A
        CALL NZ,MOVEOBJ
        LD DE,OSZ
        ADD IX,DE
        POP BC
        DJNZ MA1
        RET

MOVEOBJ:
        LD A,(IX+O_SPD)         ; d = speed * ticks
        OR A
        JR Z,MO3
        LD C,A
        LD A,(DT)
        LD B,A
        XOR A
MO1:    ADD A,C
        DJNZ MO1
        LD (MOVD),A
        LD B,0                  ; the three axes
MO2:    PUSH BC
        PUSH IX
        POP HL
        LD C,B
        LD B,0
        ADD HL,BC
        PUSH HL
        LD DE,O_N
        ADD HL,DE
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        CALL CVT7               ; A = nose component, 1.0 = 64
        LD (MOVN),A
        BIT 7,A
        JR Z,MO2A
        NEG
MO2A:   LD C,A
        LD A,(MOVD)
        CALL UMUL               ; HL = |n| * d
        ADD HL,HL               ; / 64
        ADD HL,HL
        LD L,H
        LD H,0
        LD A,(MOVN)
        BIT 7,A
        CALL NZ,NEGHL
        EX DE,HL
        POP HL                  ; &pos (O_PX + 2 * axis)
        LD BC,O_PX
        ADD HL,BC
        LD A,(HL)
        ADD A,E
        LD (HL),A
        INC HL
        LD A,(HL)
        ADC A,D
        LD (HL),A
        POP BC
        INC B
        INC B
        LD A,B
        CP 6
        JR C,MO2
MO3:    LD A,(IX+O_ROT)         ; its own turning
        OR A
        JR Z,MO5
        BIT 1,(IX+O_FL)         ; slow: every 4th frame
        JR Z,MO3A
        LD A,(FRAMENO)
        AND 3
        JR NZ,MO5
        LD B,1
        JR MO4
MO3A:   LD A,(NSTEP)
        OR A
        JR NZ,MO3B
        INC A
MO3B:   LD B,A
        LD A,(IX+O_AI)          ; missiles turn twice as fast
        CP AI_MISSILE
        JR NZ,MO4
        SLA B
MO4:    PUSH BC
        LD A,(IX+O_ROT)
        CALL ROTOBJA
        POP BC
        DJNZ MO4
MO5:    LD A,(PSPD)             ; the player's motion: z -= speed * ticks
        OR A
        JR Z,MO7
        LD C,A
        LD A,(DT)
        LD B,A
        LD HL,0
        LD D,0
        LD E,C
MO6:    ADD HL,DE
        DJNZ MO6
        EX DE,HL
        LD L,(IX+O_PZ)
        LD H,(IX+O_PZ+1)
        OR A
        SBC HL,DE
        LD (IX+O_PZ),L
        LD (IX+O_PZ+1),H
MO7:    ; far away: ships go, the station stays at the edge
        LD DE,O_PX
        CALL FARCHK
        LD DE,O_PY
        CALL FARCHK
        LD DE,O_PZ
; FARCHK: the coordinate at offset DE beyond +-28000?
FARCHK: PUSH IX
        POP HL
        ADD HL,DE
        PUSH HL
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        LD DE,28000
        BIT 7,H
        JR Z,FC1
        LD DE,-28000
        EX DE,HL
FC1:    OR A
        SBC HL,DE               ; positive: past the edge
        POP HL
        RET M
        RET Z
        LD A,(IX+O_AI)
        CP AI_STATION
        JP NZ,OBJFREE
        LD A,(HL)               ; the station: back to the edge
        INC HL
        BIT 7,(HL)
        DEC HL
        LD DE,28000
        JR Z,FC2
        LD DE,-28000
FC2:    LD (HL),E
        INC HL
        LD (HL),D
        RET

; ---------------------------------------------------------------------------
; DRAWALL: every object into the bitmap, then the sights and laser
DRAWALL:
        LD A,255
        LD (BBX0),A
        LD (BBY0),A
        XOR A
        LD (BBX1),A
        LD (BBY1),A
        LD IX,OBJS
        LD B,MAXOBJ
DA1:    PUSH BC
        LD A,(IX+O_MDL+1)
        OR A
        CALL NZ,DRAWOBJ
        LD DE,OSZ
        ADD IX,DE
        POP BC
        DJNZ DA1
        ; the sights: four ticks round the centre
        LD HL,SIGHTS
        LD B,4
        LD A,(LFIRE)            ; and the laser beams when firing
        OR A
        JR Z,DA2
        DEC A
        LD (LFIRE),A
        LD B,6
DA2:    PUSH BC
        LD DE,LX0
        LDI
        LDI
        LDI
        LDI
        PUSH HL
        LD A,(LX0)
        LD C,A
        LD A,(LY0)
        CALL BBPT
        LD A,(LX1)
        LD C,A
        LD A,(LY1)
        CALL BBPT
        CALL LINE
        POP HL
        POP BC
        DJNZ DA2
        RET
SIGHTS: DB 96,38,96,43, 96,53,96,58, 86,48,91,48, 101,48,106,48
        DB 4,95,92,51, 187,95,100,51

; DRAWOBJ: IX = object: wireframe, a dot when far, or its explosion
DRAWOBJ:
        LD A,(IX+O_EX)
        OR A
        JP NZ,DEBRIS
        LD L,(IX+O_PZ)          ; behind?  z + rad < NEAR
        LD H,(IX+O_PZ+1)
        LD E,(IX+O_RAD)
        LD D,(IX+O_RAD+1)
        PUSH HL
        ADD HL,DE
        LD BC,NEAR
        OR A
        SBC HL,BC
        POP HL
        RET M
        ; off to a side?  |x| - rad > z, |y| - rad > z
        LD (DOZ),HL
        LD L,(IX+O_PX)
        LD H,(IX+O_PX+1)
        CALL SIDECHK
        RET C
        LD L,(IX+O_PY)
        LD H,(IX+O_PY+1)
        CALL SIDECHK
        RET C
        ; far: z > 32 * rad draws a dot
        LD L,(IX+O_RAD)
        LD H,(IX+O_RAD+1)
        LD A,(DOZ+1)            ; behind: no dot
        BIT 7,A
        JR NZ,DO2
        LD A,H
        CP 4
        JR NC,DO2               ; big: never a dot
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        EX DE,HL
        LD HL,(DOZ)
        OR A
        SBC HL,DE
        JR C,DO2
        CALL PROJPT
        CP 1
        RET NZ
        JP PLOT
DO2:    CALL OBJDRAW
        BIT 0,(IX+O_FL)         ; its laser, from its centre
        RET Z
        CALL PROJPT
        CP 1
        RET NZ
        LD A,(SXW)
        LD (LX0),A
        LD A,(VPG+96+31)
        LD (LY0),A
        LD A,96
        LD (LX1),A
        LD A,95
        LD (LY1),A
        LD C,A
        CALL BBPT
        JP LINE

; SIDECHK: HL = x or y: carry if |HL| - rad > DOZ (out of sight)
SIDECHK:
        CALL ABSHL
        LD E,(IX+O_RAD)
        LD D,(IX+O_RAD+1)
        OR A
        SBC HL,DE
        JR C,SI1
        JR Z,SI1
        LD DE,(DOZ)
        EX DE,HL
        OR A
        SBC HL,DE               ; carry if DOZ < |x| - rad
        RET
SI1:    OR A
        RET

; PROJPT: project the object's centre as vertex 31 -> A = its flag
; (1 in the window, 4 outside, 2 not projected); SXW and VYS+31 hold it
PROJPT: LD L,(IX+O_PX)
        LD H,(IX+O_PX+1)
        LD (CXW),HL
        LD L,(IX+O_PY)
        LD H,(IX+O_PY+1)
        LD (CYW),HL
        LD L,(IX+O_PZ)
        LD H,(IX+O_PZ+1)
        LD (CZW),HL
        LD A,31
        LD (CV),A
        LD A,2
        LD (VF+31),A
        CALL PROJC
        LD A,(VF+31)
        RET

; PLOT: the pixel at SXW, VYS+31 (in the window)
PLOT:   LD A,(SXW)
        LD (LX0),A
        LD C,A
        LD A,(VPG+96+31)
        LD (LY0),A
        CALL BBPT
        CALL PIXADDR
        LD A,(HL)
        OR C
        LD (HL),A
        RET

; DEBRIS: an exploding object: dots flying out from its centre
DEBRIS: INC (IX+O_EX)
        LD A,(IX+O_EX)
        CP 14
        JP NC,OBJFREE
        CALL PROJPT
        CP 1
        RET NZ
        LD A,(SXW)
        LD (DBX),A
        LD A,(VPG+96+31)
        LD (DBY),A
        LD L,(IX+O_RAD)         ; spread: rad * frame / 8, projected
        LD H,(IX+O_RAD+1)
        SRL H
        RR L
        SRL H
        RR L
        SRL H
        RR L
        LD A,(IX+O_EX)
        LD B,A
        EX DE,HL
        LD HL,0
DB1:    ADD HL,DE
        DJNZ DB1
        CALL PQ
        RET C
        LD A,H
        OR A
        JR NZ,DB2
        LD A,L
        CP 48
        JR C,DB3
DB2:    LD A,47
DB3:    INC A
        LD (DBR),A
        LD B,10
DB4:    PUSH BC
        CALL RND
        LD C,A
        LD A,(DBR)
        ADD A,A
        PUSH AF
        CALL UMUL               ; HL = rnd * 2r
        LD A,(DBR)
        LD C,A
        LD A,(DBX)
        ADD A,H
        SUB C
        JR C,DB5
        CP WINW*8
        JR NC,DB5
        LD (SXW),A
        CALL RND
        LD C,A
        POP AF
        PUSH AF
        CALL UMUL
        LD A,(DBR)
        LD C,A
        LD A,(DBY)
        ADD A,H
        SUB C
        JR C,DB5
        CP WINH*8
        JR NC,DB5
        LD (VPG+96+31),A
        CALL PLOT
DB5:    POP AF
        POP BC
        DJNZ DB4
        RET

; ---------------------------------------------------------------------------
; the flight screen: the window's frame and the dashboard's labels
STATIC: LD HL,SCR+(WINY-1)*32+WINX-1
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
        ; the scanner's frame: columns 18-30, rows 15-23
        LD HL,SCR+15*32+18
        LD B,13
ST5:    LD (HL),$A0
        PUSH HL
        LD DE,8*32
        ADD HL,DE
        LD (HL),$A0
        POP HL
        INC HL
        DJNZ ST5
        LD HL,SCR+16*32+18
        LD B,7
ST6:    LD (HL),$A0
        PUSH HL
        LD DE,12
        ADD HL,DE
        LD (HL),$A0
        POP HL
        LD DE,32
        ADD HL,DE
        DJNZ ST6
        LD HL,T_DASH
        JP TPAGE

        INCLUDE "fhfight.asm"
        INCLUDE "fhdock.asm"
        INCLUDE "fhtape.asm"
        INCLUDE "engine.asm"
        INCLUDE "models.asm"
        INCLUDE "gamepool.asm"

T_NEED32: DB "FARHAUL NEEDS THE 32K RAM PACK. "
SAVSP:  DW 0
REGSP:  DW 0

TAPEEND:
; ---------------------------------------------------------------------------
; RAM past the tape image, cleared by START
FRAMENO: DS 2
LASTT:  DS 2
DT:     DS 1
RACC:   DS 1
NSTEP:  DS 1
KROWS:  DS 8
KPREV:  DS 1
ENDF:   DS 1
DEAD:   DS 1
PSPD:   DS 1
MOVD:   DS 1
MOVN:   DS 1
DOZ:    DS 2
DBX:    DS 1
DBY:    DS 1
DBR:    DS 1
SEED:   DS 2
        INCLUDE "fhvars.asm"
OBJS:   DS MAXOBJ*OSZ
SCRSV:  DS 768
        INCLUDE "engvars.asm"
RAMEND:
