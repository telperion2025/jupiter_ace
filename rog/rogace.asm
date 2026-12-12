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
; Machine code, not Forth, for a 3K Ace with the 16 KB RAM pack. The tape
; (tools/build_rogace_tape.py -> build/rogace.tap) is an ordinary
; dictionary file: LOAD ROGACE, then ROGACE, which is : ROGACE <START>
; CALL ; - this code is the body of the second word, ROGCODE, at $3C74.
; At runtime the game is ROM-free: keyboard via the matrix ports, display
; via direct screen-RAM writes ($2000 CPU-priority store, rows 0-23 only),
; DI while it runs (turn-based play polls the matrix), own stack at
; $7F00. START saves the caller's registers, SP, interrupt state and
; screen; EXIT ('q' on the end screen) restores them and returns with
; JP (IY), the CALL convention of both the stock ROM and SYNTON. RAM cells
; past TAPEEND are not on the tape: the game sets each before use.
;
; A game: title page (a random dungeon number from the key-press timing,
; R and FRAMES, or one typed in), play, then the end row: n = new game,
; q = back to Forth. FSEED (pre-settable, tests) skips the title.
; Display: FRAME builds the playfield in DBUF (remembered terrain, then
; traps, gold, items, visible monsters, the player) and copies it out.
; Fog of war: the room holding the player (walls included) and the 8
; cells around the player are in view; SEEN remembers what was in view.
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
; Seed: the dungeon number (GSEED), 0 -> 1. Item appearance names for
; potions/scrolls/wands/rings come from GSEED without a PRNG draw, so the
; core-spec stream (and every map) is unchanged by identification.
; ===========================================================================

        ORG $3C74               ; the body of the ROGCODE word (tape
                                ; layout: tools/build_rogace_tape.py)

START:
        LD A,I                  ; P/V = IFF2: were interrupts on?
        DI                      ; no interrupt service: we poll
        LD (SAVSP),SP           ; the caller's stack (Forth CALL)
        LD SP,$7F00             ; ours: below the Forth return stack
        PUSH IX                 ; SYNTON keeps its IP in IX,
        PUSH IY                 ; the stock ROM its NEXT in IY
        PUSH BC
        PUSH DE
        PUSH HL
        EXX
        PUSH BC
        PUSH DE
        PUSH HL
        EXX
        LD (REGSP),SP           ; EXIT pops these back
        LD A,0
        JP PO,ST0               ; IFF2 was clear
        INC A
ST0:    LD (IEF),A
        LD HL,$2000             ; keep the caller's screen: the Forth
        LD DE,SCRSV             ; input line lives on its bottom row
        LD BC,768
        LDIR
        LD A,($3C2B)            ; FRAMES low byte: load-time entropy
        LD (FRM0),A
NEWG:   LD SP,(REGSP)           ; every new game starts clean
        CALL CLS
        LD HL,(FSEED)           ; fixed seed (test/dev hook): no title
        LD A,H
        OR L
        JR NZ,SPD0
        CALL TITLE              ; HL = the player's dungeon number
SPD0:   LD A,H
        OR L
        JR NZ,SPD1
        LD HL,1                 ; seed 0 -> 1 (core-spec 6)
SPD1:   LD (SEED),HL
        LD (GSEED),HL
        CALL CLS
        CALL IDINIT             ; per-game potion/scroll/wand/ring names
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
        ; Phase 3: pack, weapon, armour start empty; floor items all off
        LD A,255
        LD (WPN),A
        LD (ARMR),A
        LD HL,INVT
        LD B,8
SPIN1:  LD (HL),A
        INC HL
        DEC B
        JR NZ,SPIN1
        LD HL,ITMT
        LD B,18
SPIN2:  LD (HL),A               ; every byte 255: all floor slots off
        INC HL
        DEC B
        JR NZ,SPIN2
        LD (RING),A             ; phase 3b: worn ring (255 = none)
        LD HL,WAUX              ; phase 3b: wand charges per pack slot
        LD B,8
SPIN3:  LD (HL),A
        INC HL
        DEC B
        JR NZ,SPIN3
        XOR A
        LD (SLP),A              ; phase 3b: frozen-monster turns
        LD (TURN),A             ; phase 5: turn counter (regen)
        LD A,200
        LD (HUNG),A             ; phase 3b: hunger counter (0 = starving)
        XOR A
        LD (DFLG),A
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
        LD A,(DFLG)
        OR A
        JP NZ,DDEATH
        CALL WAITKEY            ; one action per press
        JR MAIN

; DISPATCH: A = key code. Movement tables, rest, quit.
DISPATCH:
        CP 'q'
        JR Z,DQUIT
        CP 'i'                  ; inventory (no turn)
        JP Z,DINV
        CP 'w'                  ; wield (letter selection)
        JP Z,DWIELD
        CP 'o'                  ; wear [Ace deviation: CP/M 'W']
        JP Z,DWEAR
        CP 'f'                  ; quaff [Ace deviation: CP/M 'q']
        JP Z,DQUAFF
        CP 'r'                  ; read a scroll
        JP Z,DREAD
        CP 'z'                  ; zap a wand
        JP Z,DZAP
        CP 'p'                  ; put on a ring
        JP Z,DRING
        CP 'e'                  ; eat food
        JP Z,DEAT
        CP 'g'                  ; descend [Ace deviation: CP/M '>']
        JP Z,DDESCEND
        CP 'a'                  ; ascend [Ace deviation: CP/M '<']
        JP Z,DASCEND
        CP ' '                  ; SPACE: rest (a turn)
        JR Z,DREST
        CP 's'                  ; search for traps (a turn)
        JP Z,DSEARCH
        CP 't'                  ; throw an item
        JP Z,DTHROW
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

DQUIT:                          ; 'q': confirm first (y quits)
        LD DE,M_REALLY
        CALL SETMSG
        CALL FRAME
        CALL WAITKEY            ; let the 'q' go
DQU1:   CALL GETK
        OR A
        JR Z,DQU1
        CP 'y'
        JR Z,DQU2
        LD DE,M_EMPTY           ; anything else: carry on, no turn
        CALL SETMSG
        RET
DQU2:   LD DE,M_QUIT
        CALL SETMSG
        LD A,3                  ; DFLG 3: quit (the DDEATH end screen)
        LD (DFLG),A
        RET

; DREST: '.' equivalent keys - pass a turn (monsters move).
DREST:
        CALL MTURN
        RET

; DDEATH: append the score line (core-spec 5), render, then the end
; row: 'n' starts a new game (a fresh random dungeon), 'q' returns to
; Forth with the caller's screen restored. Other keys are ignored.
DDEATH:
        LD DE,M_SCORE
        CALL APPSTR
        LD HL,(GOLDL)
        LD B,H
        LD C,L
        LD HL,MSG
DDT1:   LD A,(HL)
        CP '$'
        JR Z,DDT2
        INC HL
        JR DDT1
DDT2:   CALL PR16B
        LD (HL),'$'
        CALL FRAME
        LD HL,$22C0             ; row 22: dungeon number + the choices
        LD DE,M_DUNG
        CALL STRCP0
        LD BC,(GSEED)
        CALL PR16B
        LD DE,M_ENDK
        CALL STRCP0
        CALL WAITKEY            ; let the fatal key go first
ENDK:   CALL GETK
        CP 'n'
        JR Z,ENDN
        CP 'q'
        JR NZ,ENDK
        JP EXIT
ENDN:   CALL WAITKEY
        JP NEWG
ENDKX:                          ; harness boundary: [ENDK, ENDKX)

; EXIT: back to Forth. Screen, registers and the interrupt state are
; restored; JP (IY) is the CALL convention on both ROMs (the stock
; ROM's IY is its NEXT; SYNTON's CALL sets IY before entering us).
EXIT:   CALL WAITKEY
        LD HL,SCRSV
        LD DE,$2000
        LD BC,768
        LDIR
        LD SP,(REGSP)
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
        LD SP,(SAVSP)
        LD A,(IEF)
        OR A
        JR Z,EXI1
        EI
EXI1:   JP (IY)

; TITLE: title page and dungeon choice. Counts while it waits: the
; key-press timing, R and the FRAMES byte seen at load make the seed.
; Digits type a dungeon number (ENTER or any other key starts it).
; Returns HL = seed (0 is mapped to 1 by the caller).
TITLE:
        LD HL,TTAB
TT1:    LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL                  ; DE = screen address
        LD A,D
        OR E
        JR Z,TT2
        LD C,(HL)
        INC HL
        LD B,(HL)
        INC HL                  ; BC = text
        PUSH HL
        EX DE,HL
        LD D,B
        LD E,C
        CALL STRCP0
        POP HL
        JR TT1
TT2:    LD HL,0
        LD (TNUM),HL
TT3:    CALL TTICK              ; release guard (ENTER of "ROGACE")
        CALL GETK
        OR A
        JR NZ,TT3
TT4:    CALL TTICK
        CALL GETK
        OR A
        JR Z,TT4
        CP '0'
        JR C,TT6
        CP '9'+1
        JR NC,TT6
        SUB '0'                 ; TNUM = TNUM*10 + digit (mod 65536)
        LD C,A
        LD B,0
        LD HL,(TNUM)
        LD D,H
        LD E,L
        ADD HL,HL
        ADD HL,HL
        ADD HL,DE
        ADD HL,HL
        ADD HL,BC
        LD (TNUM),HL
        LD HL,$22A0             ; row 21: echo "dungeon n"
        LD DE,M_DUNG
        CALL STRCP0
        LD BC,(TNUM)
        CALL PR16B
        LD B,6
TT5:    LD (HL),' '
        INC HL
        DEC B
        JR NZ,TT5
        JR TT3
TT6:    CALL WAITKEY            ; the start key must not move the player
        LD HL,(TNUM)
        LD A,H
        OR L
        RET NZ                  ; a typed number wins
        LD HL,(TCNT)
        LD A,R
        XOR L
        LD L,A
        LD A,(FRM0)
        XOR H
        LD H,A
        RET

TTICK:  LD HL,(TCNT)
        INC HL
        LD (TCNT),HL
        RET

; DMOVE: step by (X1,Y1) = (dx,dy). Void/wall blocked, nothing
; happens. A monster on the target cell is bump-attacked (a turn).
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
        CALL MLOOK
        CP 255
        JR NZ,DMATT             ; monster there: attack (a turn)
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
        CALL TAKEITM
        CALL TRIG               ; phase 5: trap on this cell?
        OR A
        RET NZ                  ; trap door: new level, no monster turn
        CALL MTURN
        RET
DMATT:  CALL PATTACK
        RET

; ===========================================================================
; GENMAP: deterministic level generation (core-spec 2, Ace geometry)
; ===========================================================================
GENMAP:
        LD HL,MAP               ; clear the map and the fog memory
        LD BC,1260              ; (SEEN follows MAP)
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
        LD HL,TRAPT             ; phase 5: traps do not persist either
        LD B,32
GMT1:   LD (HL),255
        INC HL
        DEC B
        JR NZ,GMT1
        LD HL,ITMT              ; items do not persist across levels
        LD B,18
GMI:    LD (HL),255
        INC HL
        DEC B
        JR NZ,GMI
        XOR A
        LD (SLP),A              ; sleeping monsters stay on the old level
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
        LD A,(DEPTH)
        CP 26
        JR NZ,GMS2
; depth 26: the amulet of Yendor (type 19) lies here, no stairs.
; ITMT was cleared in the GENMAP head: the first free slot is used.
        XOR A
        LD (SCR3),A
GMA1:   LD A,(SCR3)
        CP 6
        JP NC,GMSG              ; no free slot (cannot happen here)
        LD A,(SCR3)
        CALL ITPTR
        LD A,19
        LD (HL),A               ; type
        INC HL
        LD A,(X1)
        LD (HL),A
        INC HL
        LD A,(Y1)
        LD (HL),A
        JP GMSG                 ; the cell stays floor: no stairs write
GMS2:   CALL MADDR
        LD (HL),5               ; stairs
GMSG:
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
        ; ---- monsters: n = 2+RAND(3), depth-eligible type pick, cell
        ; = interior of a random room, redrawn while on the player
        LD BC,3
        CALL RANDN
        ADD A,2
        LD (MNUM),A
        XOR A
        LD (SCR4),A             ; SCR4 = spawn counter (1-based)
GMMP:   LD A,(SCR4)
        INC A
        LD (SCR4),A
        LD B,A
        LD A,(MNUM)
        CP B                    ; n vs counter
        JP C,GMMX               ; counter > n: done
        ; count MTAB entries eligible at this depth (MSEL = index)
        XOR A
        LD (MCNT),A
        LD (MSEL),A
GMMC:   LD A,(MSEL)
        CP 26
        JR NC,GMMK
        CALL MTABIX
        LD A,(HL)               ; dmin
        LD B,A
        LD A,(DEPTH)
        CP B
        JR C,GMMN               ; depth < dmin: no
        INC HL
        LD A,(HL)               ; dmax
        LD B,A
        LD A,(DEPTH)
        CP B
        JR C,GMMY               ; depth < dmax: eligible
        JR Z,GMMY
        JR GMMN                 ; depth > dmax: no
GMMY:   LD A,(MCNT)
        INC A
        LD (MCNT),A
GMMN:   LD A,(MSEL)
        INC A
        LD (MSEL),A
        JR GMMC
GMMK:   LD A,(MCNT)             ; pick = RAND(MCNT); walk again
        LD C,A
        LD B,0
        CALL RANDN
        LD (T1),A               ; T1 = pick
        XOR A
        LD (MSEL),A
        LD (T2),A               ; T2 = eligible seen
GMME:   LD A,(MSEL)
        CP 26
        JP NC,GMMX              ; safety
        CALL MTABIX
        LD A,(HL)               ; dmin
        LD B,A
        LD A,(DEPTH)
        CP B
        JR C,GMMEN
        INC HL
        LD A,(HL)               ; dmax
        LD B,A
        LD A,(DEPTH)
        CP B
        JR C,GMMEL
        JR Z,GMMEL
        JR GMMEN
GMMEL:  LD A,(T1)
        LD B,A
        LD A,(T2)
        CP B                    ; the pick-th eligible?
        JR Z,GMMSEL
        LD A,(T2)
        INC A
        LD (T2),A
GMMEN:  LD A,(MSEL)
        INC A
        LD (MSEL),A
        JR GMME
GMMSEL:
        LD A,(SCR4)             ; store MONST[SCR4-1]
        DEC A
        LD E,A
        LD D,0
        CALL MPTR2              ; HL = &MONST[4*(SCR4-1)] from E
        PUSH HL                 ; save entry ptr
        LD A,(MSEL)
        LD (HL),A               ; type
        INC HL
        PUSH HL                 ; save hp slot ptr
        LD A,(MSEL)
        CALL MTABIX
        INC HL
        INC HL
        LD A,(HL)               ; MTAB.hp
        POP DE
        LD (DE),A               ; entry hp
GMMEC:  LD A,(RNUM)             ; cell: room RAND(RNUM), PIR
        LD C,A
        LD B,0
        CALL RANDN
        LD (KTH),A
        CALL KROOM
        CALL PIR
        LD A,(X1)
        LD B,A
        LD A,(PX)
        CP B
        JR NZ,GMMOK
        LD A,(Y1)
        LD B,A
        LD A,(PY)
        CP B
        JR Z,GMMEC              ; on the player: redraw
GMMOK:  POP HL                  ; entry ptr
        INC HL
        INC HL
        LD A,(X1)
        LD (HL),A               ; x
        INC HL
        LD A,(Y1)
        LD (HL),A               ; y
        JP GMMP
GMMX:
        ; ---- items: n = 1+RAND(3), type = RAND(12) (Phase 3: weapons,
        ; armour, potions), cell like gold, redrawn while on the player
        LD BC,3
        CALL RANDN
        ADD A,1
        LD (ICNT),A
        XOR A
        LD (SCR4),A             ; item counter (1-based)
GMIP:   LD A,(SCR4)
        INC A
        LD (SCR4),A
        LD B,A
        LD A,(ICNT)
        CP B
        JP C,GTRPB              ; done: fall into the trap section
        LD BC,19
        CALL RANDN
        LD (MSEL),A             ; item type (0..18; amulet never spawns)
        XOR A
        LD (ISLT),A             ; floor slot scan
GMIS:   LD A,(ISLT)
        CP 6
        JR NC,GMISK             ; no free floor slot: skip item
        LD A,(ISLT)
        CALL ITPTR
        INC HL
        LD A,(HL)               ; x
        CP 255
        JR Z,GMISC              ; free slot: draw a cell
        LD A,(ISLT)
        INC A
        LD (ISLT),A
        JP GMIS
GMISC:  LD A,(RNUM)
        LD C,A
        LD B,0
        CALL RANDN
        LD (KTH),A
        CALL KROOM
        CALL PIR                ; X1,Y1 = cell
        LD A,(X1)
        LD B,A
        LD A,(PX)
        CP B
        JR NZ,GMIOK
        LD A,(Y1)
        LD B,A
        LD A,(PY)
        CP B
        JR Z,GMISC              ; on the player: redraw
GMIOK:  LD A,(ISLT)
        CALL ITPTR
        LD A,(MSEL)
        LD (HL),A               ; type
        INC HL
        LD A,(X1)
        LD (HL),A
        INC HL
        LD A,(Y1)
        LD (HL),A
GMISK:  JP GMIP
; phase 5 traps (GMIX path, like CP/M: the item loop falls through):
GTRPB:                         ; n = 1+RAND(2) traps per level,
                                ; type = 1+RAND(2) (1 dart, 2 door),
; 2 trap door), first free of 8 slots, cell like the item spawn
; (PIR of room RAND(RNUM), redrawn while it lands on the player)
        LD BC,2
        CALL RANDN
        INC A
        LD (ICNT),A             ; trap count
        XOR A
        LD (SCR4),A
GTRP:   LD A,(SCR4)
        INC A
        LD (SCR4),A
        LD B,A
        LD A,(ICNT)
        CP B
        JP C,GMIX               ; counter > n: done
        LD BC,2
        CALL RANDN
        INC A
        LD (MSEL),A             ; trap type (1 dart, 2 door)
        XOR A
        LD (ISLT),A
GTR1:   LD A,(ISLT)
        CP 8
        JR NC,GTRK              ; no free slot: skip this trap
        LD A,(ISLT)
        CALL TRPTR
        LD A,(HL)               ; x (offset 0, unlike ITMT)
        CP 255
        JR Z,GTRC               ; free slot: draw a cell
        LD A,(ISLT)
        INC A
        LD (ISLT),A
        JP GTR1
GTRC:   LD A,(RNUM)
        LD C,A
        LD B,0
        CALL RANDN
        LD (KTH),A
        CALL KROOM
        CALL PIR                ; X1,Y1
        LD A,(X1)
        LD B,A
        LD A,(PX)
        CP B
        JR NZ,GTROK
        LD A,(Y1)
        LD B,A
        LD A,(PY)
        CP B
        JR Z,GTRC               ; on the player: redraw
GTROK:  LD A,(ISLT)
        CALL TRPTR
        LD A,(X1)
        LD (HL),A               ; row.x
        INC HL
        LD A,(Y1)
        LD (HL),A               ; row.y
        INC HL
        LD A,(MSEL)
        LD (HL),A               ; row.type
        INC HL
        XOR A
        LD (HL),A               ; row.found = 0
GTRK:   JP GTRP
GMIX:   RET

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
        CALL CURROOM            ; VRX..VRH = the lit room, if any
        CALL SEEMARK            ; fog of war: remember what is in view
; pass 1: remembered terrain into DBUF (unseen cells stay blank)
        LD HL,SEEN
        LD DE,DBUF
        LD BC,MAP
FRP1:   LD A,(HL)
        OR A
        JR Z,FRP2
        PUSH HL
        LD A,(BC)
        LD L,A
        LD H,0
        PUSH DE
        LD DE,GTAB
        ADD HL,DE
        POP DE
        LD A,(HL)
        POP HL
        JR FRP3
FRP2:   LD A,' '
FRP3:   LD (DE),A
        INC HL
        INC DE
        INC BC
        LD A,L
        CP SEEN+630 & 255
        JR NZ,FRP1
        LD A,H
        CP SEEN+630 >> 8
        JR NZ,FRP1
; pass 2: overlays, lowest priority first and each table from its
; last slot down, so the first slot wins a shared cell (as in the
; old per-cell scan): traps, gold, items (remembered cells), then
; monsters (only in view), then the player.
        LD B,8                  ; discovered traps '^'
FRT1:   LD A,B
        DEC A
        PUSH BC
        CALL TRPTR
        LD A,(HL)               ; x
        CP 255
        JR Z,FRT2
        LD (X1),A
        INC HL
        LD A,(HL)
        LD (Y1),A
        INC HL
        INC HL
        LD A,(HL)               ; found
        OR A
        JR Z,FRT2
        LD A,'^'
        CALL OVLAY
FRT2:   POP BC
        DJNZ FRT1
        LD B,10                 ; gold ','
FRG1:   LD A,B
        DEC A
        LD E,A
        ADD A,A
        ADD A,E                 ; 3*pile
        LD E,A
        LD D,0
        LD HL,GOLDT
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,FRG2
        LD (X1),A
        INC HL
        LD A,(HL)
        LD (Y1),A
        LD A,','
        PUSH BC
        CALL OVLAY
        POP BC
FRG2:   DJNZ FRG1
        LD B,6                  ; floor items by ITAB kind
FRI1:   LD A,B
        DEC A
        PUSH BC
        CALL ITPTR
        LD C,(HL)               ; type
        INC HL
        LD A,(HL)               ; x
        CP 255
        JR Z,FRI2
        LD (X1),A
        INC HL
        LD A,(HL)
        LD (Y1),A
        LD A,C
        CALL ITABIX
        LD A,(HL)               ; kind 1..8
        LD E,A
        LD D,0
        LD HL,GTABI-1
        ADD HL,DE
        LD A,(HL)
        CALL OVLAY
FRI2:   POP BC
        DJNZ FRI1
        LD A,(MNUM)             ; living monsters in view
        OR A
        JR Z,FRP
        LD B,A
FRM1:   LD A,B
        DEC A
        PUSH BC
        CALL MPTR
        LD C,(HL)               ; type
        INC HL
        LD A,(HL)               ; hp
        OR A
        JR Z,FRM2
        INC HL
        LD A,(HL)
        LD (X1),A
        INC HL
        LD A,(HL)
        LD (Y1),A
        CALL VISXY
        OR A
        JR Z,FRM2
        LD A,C
        ADD A,'a'
        CALL PUTDB
FRM2:   POP BC
        DJNZ FRM1
FRP:    LD A,(PX)
        LD (X1),A
        LD A,(PY)
        LD (Y1),A
        LD A,'@'
        CALL PUTDB
; DBUF rows -> screen rows 1-21, cols 1-30
        LD HL,DBUF
        LD DE,$2021
        LD A,21
FRC1:   LD BC,30
        LDIR
        INC DE
        INC DE                  ; skip cols 31 and 0
        DEC A
        JR NZ,FRC1
FR5:    LD HL,$2000              ; row 0: the message, padded with spaces
        LD DE,MSG
FRM:    LD A,L
        CP $20                  ; row 0 holds 32 columns: a longer
        JR Z,FRST               ; message is cut (Ace 32-col law)
        LD A,(DE)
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
        LD DE,M_STE             ; phase 5: E:exp on the status row
        CALL STRCP0
        LD (DSTE),HL            ; save the row cursor (PR16B-loads-HL)
        LD A,(EXPL)
        LD C,A
        LD A,(EXPL+1)
        LD B,A
        LD HL,(DSTE)
        CALL PR16B
        LD A,H                  ; overflow guard: past $2300 the row is
        CP $23                  ; full: never pad backwards into row 0
        JR Z,FRR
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

; CIDX: HL = Y1*30 + X1 (cell index into MAP/SEEN/DBUF).
CIDX:
        LD A,(Y1)
        LD L,A
        LD H,0
        ADD HL,HL               ; 2y
        LD D,H
        LD E,L
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL               ; 32y
        OR A
        SBC HL,DE               ; 30y
        LD A,(X1)
        LD E,A
        LD D,0
        ADD HL,DE
        RET

; OVLAY: A = glyph for (X1,Y1) if that cell has been seen.
OVLAY:
        PUSH AF
        CALL CIDX
        LD DE,SEEN
        ADD HL,DE
        LD A,(HL)
        OR A
        JR Z,OVL1
        POP AF
        JR PUTDB
OVL1:   POP AF
        RET

; PUTDB: DBUF[(X1,Y1)] = A.
PUTDB:
        PUSH AF
        CALL CIDX
        LD DE,DBUF
        ADD HL,DE
        POP AF
        LD (HL),A
        RET

; CURROOM: the room holding the player (walls and doors included) is
; lit: VRX,VRY,VRW,VRH = its rectangle, VRW = 0 when in a corridor.
CURROOM:
        XOR A
        LD (VRW),A
        LD (SCR3),A
CRM1:   LD A,(SCR3)
        CP 9
        RET NC
        CALL ROOMIX
        LD A,(HL)               ; rx
        LD (VRX),A
        INC HL
        LD A,(HL)               ; ry
        LD (VRY),A
        INC HL
        LD A,(HL)               ; rw
        LD (VRW),A
        INC HL
        LD A,(HL)               ; rh
        LD (VRH),A
        INC HL
        LD A,(HL)               ; present
        OR A
        JR Z,CRM2
        LD A,(PX)
        LD (X1),A
        LD A,(PY)
        LD (Y1),A
        CALL INROOM
        OR A
        RET NZ
CRM2:   XOR A
        LD (VRW),A
        LD A,(SCR3)
        INC A
        LD (SCR3),A
        JR CRM1

; INROOM: A = 1 if (X1,Y1) lies in the lit room rectangle, else 0.
INROOM:
        LD A,(VRW)
        OR A
        RET Z
        LD A,(VRX)
        LD B,A
        LD A,(X1)
        SUB B
        JR C,INR0               ; x < rx
        LD B,A
        LD A,(VRW)
        CP B
        JR C,INR0
        JR Z,INR0               ; x - rx >= rw
        LD A,(VRY)
        LD B,A
        LD A,(Y1)
        SUB B
        JR C,INR0
        LD B,A
        LD A,(VRH)
        CP B
        JR C,INR0
        JR Z,INR0
        LD A,1
        RET
INR0:   XOR A
        RET

; VISXY: A = 1 if (X1,Y1) is in view: next to the player, or in the
; lit room. Else 0.
VISXY:
        LD A,(PX)
        LD B,A
        LD A,(X1)
        SUB B
        INC A                   ; dx+1 in 0..2 when adjacent
        CP 3
        JR NC,VIS2
        LD A,(PY)
        LD B,A
        LD A,(Y1)
        SUB B
        INC A
        CP 3
        JR NC,VIS2
        LD A,1
        RET
VIS2:   JP INROOM

; SEEMARK: SEEN = 1 over the lit room and the player's 8 neighbours.
SEEMARK:
        LD A,(VRW)
        OR A
        JR Z,SMK3
        LD A,(VRY)
        LD (Y1),A
        LD A,(VRH)
        LD C,A
SMK1:   LD A,(VRX)
        LD (X1),A
        PUSH BC
        CALL CIDX
        LD DE,SEEN
        ADD HL,DE
        LD A,(VRW)
        LD B,A
SMK2:   LD (HL),1
        INC HL
        DJNZ SMK2
        POP BC
        LD A,(Y1)
        INC A
        LD (Y1),A
        DEC C
        JR NZ,SMK1
SMK3:   LD A,(PY)               ; the 3x3 block (the player is never on
        DEC A                   ; the map border: see GENMAP)
        LD (Y1),A
        LD A,(PX)
        DEC A
        LD (X1),A
        CALL CIDX
        LD DE,SEEN
        ADD HL,DE
        LD DE,28
        LD B,3
SMK4:   LD (HL),1
        INC HL
        LD (HL),1
        INC HL
        LD (HL),1
        ADD HL,DE
        DJNZ SMK4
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
WAITEND:                        ; harness boundary: [WAITKEY, WAITEND)

; ===========================================================================
; CLS: fill the screen store with spaces ($20).
; ===========================================================================
CLS:                            ; 24 rows only: $2300-$23FF ($2700 in
        LD HL,$2000             ; the video store) is ROM workspace (PAD,
        LD BC,$300              ; number buffer) and is left alone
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
; Phase 2: monsters
; ===========================================================================

; MTABIX: HL = &MTAB[8*A]  (A = monster type 0..25)
MTABIX:
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL               ; HL = 8*type
        LD DE,MTAB
        ADD HL,DE
        RET

; MPTR: HL = &MONST[4*A]  (A = monster slot 0..5)
MPTR:
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        ADD HL,HL
        ADD HL,HL               ; HL = 4*slot
        LD DE,MONST
        ADD HL,DE
        RET

; MPTR2: HL = &MONST[4*E]  (E = monster slot, index form)
MPTR2:
        LD D,0
        LD H,D
        LD L,E
        ADD HL,HL
        ADD HL,HL
        LD DE,MONST
        ADD HL,DE
        RET

; MLOOK: A = slot of living monster at (X1,Y1), or 255
MLOOK:
        XOR A
        LD (SCR3),A
ML1:    LD A,(MNUM)
        LD B,A
        LD A,(SCR3)
        CP B
        JP NC,ML9
        LD A,(SCR3)
        CALL MPTR
        INC HL
        LD A,(HL)               ; hp
        OR A
        JP Z,ML8
        INC HL
        LD A,(HL)               ; x
        LD B,A
        LD A,(X1)
        CP B
        JR NZ,ML8
        INC HL
        LD A,(HL)               ; y
        LD B,A
        LD A,(Y1)
        CP B
        JR NZ,ML8
        LD A,(SCR3)
        RET
ML8:    LD A,(SCR3)
        INC A
        LD (SCR3),A
        JP ML1
ML9:    LD A,255
        RET

; MFREE: A = 0 if (X1,Y1) is free for a monster, else 1
MFREE:
        CALL TERXY
        OR A
        JR Z,MF1                ; void
        CP 2
        JR Z,MF1                ; wall
        CALL MLOOK
        CP 255
        JR NZ,MF1               ; monster there
        LD A,(X1)
        LD B,A
        LD A,(PX)
        CP B
        JR NZ,MF2
        LD A,(Y1)
        LD B,A
        LD A,(PY)
        CP B
        JR NZ,MF2
MF1:    LD A,1
        RET
MF2:    XOR A
        RET

; APPSTR: append 0-terminated string at DE to MSG (replacing its '$')
APPSTR:
        LD HL,MSG
AS1:    LD A,(HL)
        CP '$'
        JR Z,AS2
        INC HL
        JR AS1
AS2:    LD A,(DE)
        OR A
        JR Z,AS3
        LD (HL),A
        INC HL
        INC DE
        JR AS2
AS3:    LD (HL),'$'
        RET

; APPNAME: append name of monster type A to MSG
APPNAME:
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        ADD HL,HL               ; HL = 2*type
        LD DE,NTAB
        ADD HL,DE               ; HL = &NTAB[2*type]
        LD E,(HL)
        INC HL
        LD D,(HL)               ; DE = name ptr
        JP APPSTR

; MTURN: one monster turn for every living monster. Sign deltas chase,
; adjacency (raw deltas -1..1) attacks, bats wander via W8 + COIN.
MTURN:
        XOR A
        LD (MIDX),A
; phase 5 regen: every 4th turn heal 1 hp (up to MAXHP); not when dead
        LD A,(TURN)
        INC A
        LD (TURN),A
        AND 3
        JR NZ,MTR1
        LD A,(DFLG)
        OR A
        JR NZ,MTR1
        LD A,(HP)
        LD B,A
        LD A,(MAXHP)
        CP B
        JR C,MTR1               ; MAXHP < HP: clamp already, no regen
        JR Z,MTR1               ; full
        LD A,(HP)
        INC A
        LD (HP),A
MTR1:
; hunger (phase 3b): tick HUNG each turn; at zero, starve
        LD A,(HUNG)
        OR A
        JR Z,MTSH
        DEC A
        LD (HUNG),A
; phase 5 hunger warnings at HUNG == 100 / 50
        CP 100
        JR NZ,MTHW1
        LD DE,M_HUNGRY
        CALL SETMSG
        JP MTSL
MTHW1:  CP 50
        JR NZ,MTSL
        LD DE,M_WEAK
        CALL SETMSG
        JP MTSL
MTSH:   LD A,(HP)               ; starving: 1 HP per turn
        DEC A
        LD (HP),A
        JR NZ,MTSF
        LD A,1                  ; starved to death
        LD (DFLG),A
        LD DE,M_YOUDIED
        CALL SETMSG
        JP MTSL
MTSF:   LD DE,M_FAINTE
        CALL SETMSG
; scroll of sleep: monsters freeze while SLP > 0
MTSL:   LD A,(SLP)
        OR A
        JR Z,MT1
        DEC A
        LD (SLP),A
        JP NZ,MTX               ; still asleep: monsters skip this turn
MT1:    LD A,(MNUM)
        LD B,A
        LD A,(MIDX)
        CP B                    ; carry iff MIDX < MNUM
        JP NC,MTX
        LD A,(MIDX)
        CALL MPTR
        INC HL
        LD A,(HL)               ; hp
        OR A
        JP Z,MT8
        INC HL
        LD A,(HL)               ; x
        LD (T1),A
        INC HL
        LD A,(HL)               ; y
        LD (T2),A
; dx = sign(PX - mx)
        LD A,(PX)
        LD B,A
        LD A,(T1)
        CP B                    ; A = mx, B = px
        JR Z,MTZ1
        JR C,MTDXP              ; mx < px
        LD A,$FF
        JR MTDYS
MTDXP:  LD A,1
        JR MTDYS
MTZ1:   XOR A
MTDYS:  LD (MDX),A
; dy = sign(PY - my)
        LD A,(PY)
        LD B,A
        LD A,(T2)
        CP B
        JR Z,MTZ2
        JR C,MTDYP
        LD A,$FF
        JR MTDY2
MTDYP:  LD A,1
        JR MTDY2
MTZ2:   XOR A
MTDY2:  LD (MDY),A
; adjacent? raw deltas 0/1/-1 on both axes
        LD A,(T1)
        LD B,A
        LD A,(PX)
        SUB B                   ; A = PX - mx
        JR Z,MTA1
        CP 1
        JR Z,MTA1
        CP $FF
        JR Z,MTA1
        JP MTMOV
MTA1:   LD A,(T2)
        LD B,A
        LD A,(PY)
        SUB B                   ; A = PY - my
        JR Z,MTA2
        CP 1
        JR Z,MTA2
        CP $FF
        JR Z,MTA2
        JP MTMOV
MTA2:   JP MTATT
MTMOV:  LD A,(MIDX)
        CALL MPTR
        LD A,(HL)               ; type
        CALL MTABIX
        LD (MTPTR),HL
        LD BC,7
        ADD HL,BC
        LD A,(HL)               ; special
        CP 3                    ; randwalk?
        JR NZ,MTCHASE
        CALL COIN
        OR A
        JR NZ,MTCHASE
; wander: step in direction RAND(8) from W8
        LD BC,8
        CALL RANDN
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        ADD HL,HL               ; HL = 2*dir
        LD DE,W8
        ADD HL,DE
        LD A,(HL)
        LD (MDX),A
        INC HL
        LD A,(HL)
        LD (MDY),A
        LD A,(MDX)
        LD B,A
        LD A,(T1)
        ADD A,B
        LD (X1),A
        LD A,(MDY)
        LD B,A
        LD A,(T2)
        ADD A,B
        LD (Y1),A
        CALL MFREE
        OR A
        JR NZ,MT8
        JR MTDOMOVE
MTCHASE:
        LD A,(MDX)
        LD B,A
        LD A,(T1)
        ADD A,B
        LD (X1),A
        LD A,(MDY)
        LD B,A
        LD A,(T2)
        ADD A,B
        LD (Y1),A
        CALL MFREE
        OR A
        JR Z,MTDOMOVE
        LD A,(MDX)
        LD B,A
        LD A,(T1)
        ADD A,B
        LD (X1),A
        LD A,(T2)
        LD (Y1),A
        CALL MFREE
        OR A
        JR Z,MTDOMOVE
        LD A,(T1)
        LD (X1),A
        LD A,(MDY)
        LD B,A
        LD A,(T2)
        ADD A,B
        LD (Y1),A
        CALL MFREE
        OR A
        JR NZ,MT8
MTDOMOVE:
        LD A,(MIDX)
        CALL MPTR
        INC HL
        INC HL
        LD A,(X1)
        LD (HL),A
        INC HL
        LD A,(Y1)
        LD (HL),A
MT8:    LD A,(MIDX)
        INC A
        LD (MIDX),A
        JP MT1
MTX:    RET

; MTATT: monster MIDX attacks the player (threshold 10+LVL+armour). Steal (special 1) zeroes gold and vanishes; drain (2) is
; one STRC. Hit rolls come from MTAB: hit at +4, dmg at +5, special +7.
MTATT:
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)               ; type
        CALL MTABIX
        LD (MTPTR),HL
        LD BC,20
        CALL RANDN
        INC A
        LD (T1),A               ; T1 = 1+RAND(20)
        LD HL,(MTPTR)
        LD BC,4
        ADD HL,BC
        LD A,(HL)               ; hit bonus (MTAB+4)
        LD B,A
        LD A,(T1)
        ADD A,B
        LD (T1),A               ; T1 = 1+RAND(20)+hit
        LD A,(LVL)
        ADD A,10
        LD (MDX),A               ; MDX free in MTATT: threshold base
        LD A,(ARMR)
        CP 255
        JR Z,MTAR
        CALL ITABIX
        INC HL
        LD A,(HL)               ; armour class (ITAB+1)
        LD B,A
        LD A,(MDX)
        ADD A,B
        LD (MDX),A
        LD A,(RING)             ; phase 3b: ring of protection, +1
        CP 255
        JR Z,MTAR
        CALL ITABIX
        LD A,(HL)               ; kind
        CP 6
        JR NZ,MTAR
        INC HL
        LD A,(HL)               ; code
        CP 1
        JR NZ,MTAR
        LD A,(MDX)
        INC A
        LD (MDX),A
MTAR:   LD A,(MDX)
        LD B,A
        LD A,(T1)
        CP B
        JP C,MTMISS
; hit: damage = 1+RAND(dmg)
        LD HL,(MTPTR)
        LD BC,5
        ADD HL,BC
        LD A,(HL)               ; dmg
        LD C,A
        LD B,0
        CALL RANDN
        INC A
        LD (T1),A               ; damage
        LD HL,(MTPTR)
        LD BC,7
        ADD HL,BC
        LD A,(HL)               ; special
        CP 1
        JR Z,MTSTEAL
        LD A,(T1)
        LD B,A
        LD A,(HP)
        SUB B
        JP C,MTDTH
        JP Z,MTDTH
        LD (HP),A
        LD HL,(MTPTR)
        LD BC,7
        ADD HL,BC
        LD A,(HL)               ; special
        CP 2
        JR NZ,MTHITMSG
        LD A,(STRC)
        CP 1
        JR Z,MTWEAK
        DEC A
        LD (STRC),A
MTWEAK: LD DE,M_WEAKER
        CALL SETMSG
        JP MT8
MTHITMSG:
        LD A,30
        CALL BEEP               ; crude hit cue
        LD DE,M_THE
        CALL SETMSG
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)
        CALL APPNAME
        LD DE,M_HITS
        CALL APPSTR
        JP MT8
MTMISS: LD DE,M_THE
        CALL SETMSG
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)
        CALL APPNAME
        LD DE,M_MISSES
        CALL APPSTR
        JP MT8
MTSTEAL:
        XOR A
        LD (GOLDL),A
        LD (GOLDL+1),A
        LD A,(MIDX)
        CALL MPTR
        INC HL
        LD (HL),0               ; monster vanishes
        LD DE,M_THE
        CALL SETMSG
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)
        CALL APPNAME
        LD DE,M_STOLE
        CALL APPSTR
        JP MT8
MTDTH:  LD A,1
        LD (DFLG),A
        LD DE,M_YOUDIED
        CALL SETMSG
        JP MT8

; PATTACK: player attacks monster slot A. Rolls are
; 1+RAND(20)+LVL+whit vs MTAB.arm, damage 1+RAND(STRC/2+wdmg).
PATTACK:
        LD (MIDX),A
        LD BC,20
        CALL RANDN
        INC A
        LD (T1),A               ; T1 = 1+RAND(20)
        LD A,(WPN)
        CP 255
        JR Z,PAW0
        CALL ITABIX
        INC HL
        LD A,(HL)               ; weapon hit bonus (ITAB+1)
        JR PAW1
PAW0:   XOR A
PAW1:   LD (MDX),A               ; MDX free in PATTACK
        LD A,(LVL)
        LD B,A
        LD A,(T1)
        ADD A,B
        LD B,A
        LD A,(MDX)
        ADD A,B
        LD (T1),A               ; +LVL+whit
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)               ; type
        CALL MTABIX
        LD (MTPTR),HL
        LD BC,3
        ADD HL,BC
        LD A,(HL)               ; arm
        LD B,A
        LD A,(T1)
        CP B
        JP C,PMISS
; hit: damage = 1+RAND(STRC/2 + weapon dmg bonus)
        LD A,30
        CALL BEEP               ; crude hit cue
        LD A,(WPN)
        CP 255
        JR Z,PAD0
        CALL ITABIX
        INC HL
        INC HL
        LD A,(HL)               ; weapon dmg bonus (ITAB+2)
        JR PAD1
PAD0:   XOR A
PAD1:   LD (MDX),A
        LD A,(RING)             ; phase 3b: ring of strength, +2
        CP 255
        JR Z,PAD2
        CALL ITABIX
        LD A,(HL)               ; kind
        CP 6
        JR NZ,PAD2
        INC HL
        LD A,(HL)               ; code
        CP 2
        JR NZ,PAD2
        LD A,(MDX)
        ADD A,2
        LD (MDX),A
PAD2:   LD A,(STRC)
        OR A
        RRA
        LD B,A
        LD A,(MDX)
        ADD A,B                 ; STRC/2 + wdmg
        LD C,A
        LD B,0
        CALL RANDN
        INC A
        LD (T1),A               ; damage
        LD A,(MIDX)
        CALL MPTR
        INC HL
        LD A,(T1)
        LD B,A
        LD A,(HL)               ; hp
        SUB B
        JP C,PKILL
        JR Z,PKILL
        LD (HL),A               ; store remaining hp
        LD DE,M_YHIT
        CALL SETMSG
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)
        CALL APPNAME
        CALL MTURN
        RET
PMISS:  LD DE,M_YMISS
        CALL SETMSG
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)
        CALL APPNAME
        CALL MTURN
        RET
PKILL:  LD DE,M_YKILL
        CALL KILLC
        CALL MTURN
        RET

; KILLC: shared kill epilogue. DE = message prefix, MIDX = slot.
; Marks the monster dead, adds MTAB exp, levels up at EXPL >= LVL*10.
; The caller calls MTURN afterwards.
KILLC:
        CALL SETMSG
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)
        CALL APPNAME
; exp += MTAB.exp (+6)
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)
        CALL MTABIX
        LD BC,6
        ADD HL,BC
        LD A,(HL)
        LD C,A
        LD B,0
        LD HL,(EXPL)
        ADD HL,BC
        LD (EXPL),HL
; level-up? EXPL >= LVL*10
        LD DE,10
        LD A,(LVL)
        LD C,A
        LD B,0
        CALL MUL16              ; HL = LVL*10
        LD B,H
        LD C,L                  ; BC = threshold
        LD HL,(EXPL)
        OR A
        SBC HL,BC
        JR C,KNOLEV
KLEV:   LD A,(LVL)
        INC A
        LD (LVL),A
        LD A,(MAXHP)
        ADD A,2
        LD (MAXHP),A
        LD (HP),A
        LD DE,M_STRONGER
        CALL SETMSG
KNOLEV: LD A,(MIDX)
        CALL MPTR
        INC HL
        LD (HL),0               ; monster dead
        RET

; BEEP: A = duration; crude $FE-port toggle buzz. The Ace has no sound
; chip: this is the documented simplified cue, pitch law is later polish.
BEEP:
        LD B,A
BEEP1:  IN A,($FE)
        OUT ($FE),A
        DEC B
        JR NZ,BEEP1
        RET


; ===========================================================================
; Phase 3: items
; ===========================================================================

; ITPTR: HL = &ITMT[3*A]  (A = floor slot 0..5; rows are type,x,y)
ITPTR:
        LD E,A
        LD D,0
        LD H,D
        LD L,D                ; HL = 0 (not E: rows are 3 bytes, not 4)
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE               ; HL = 3*slot
        LD DE,ITMT
        ADD HL,DE
        RET

; ITABIX: HL = &ITAB[4*A]  (A = item type 0..18)
ITABIX:
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        ADD HL,HL
        ADD HL,HL               ; HL = 4*type
        LD DE,ITAB
        ADD HL,DE
        RET

; APPINAME: append the name of item type A to MSG
APPINAME:
        CALL ITNAME
        LD DE,NBUF
        JP APPSTR

; ITNAME: NBUF = the name of item type A as the player knows it. Kinds
; 3-6 (potions, scrolls, wands, rings) go by this game's appearance
; names until used; NTYP keeps the type.
ITNAME:
        LD (NTYP),A
        LD E,A
        LD D,0
        LD HL,KNOWN
        ADD HL,DE
        LD A,(HL)
        OR A
        JR NZ,ITNR              ; identified
        LD A,(NTYP)
        CALL ITABIX
        LD A,(HL)               ; kind
        SUB 3
        CP 4
        JR NC,ITNR              ; kinds 1,2,7,8: always known
        LD C,A                  ; C = kind-3
        LD E,A
        LD D,0
        LD HL,KFIRST
        ADD HL,DE
        LD A,(NTYP)
        SUB (HL)
        LD B,A                  ; B = index within the kind
        LD HL,APPR
        ADD HL,DE
        LD A,(HL)
        ADD A,B
        CP 6
        JR C,ITN1
        SUB 6                   ; pool index = (offset + j) mod 6
ITN1:   LD B,A
        LD A,C
        ADD A,A
        ADD A,C
        ADD A,A                 ; 6*(kind-3)
        ADD A,B
        ADD A,A
        LD E,A
        LD D,0
        LD HL,APOOL
        ADD HL,DE
        LD E,(HL)
        INC HL
        LD D,(HL)               ; DE = the appearance word
        LD HL,NBUF
        LD A,C
        CP 1
        JR NZ,ITN2
        PUSH DE                 ; scroll 'word'
        LD DE,M_SCROLLQ
        CALL STRCP0
        POP DE
        CALL STRCP0
        LD (HL),39
        INC HL
        LD (HL),0
        RET
ITN2:   CALL STRCP0             ; word + " potion"/" wand"/" ring"
        LD A,C
        ADD A,A
        LD E,A
        LD D,0
        PUSH HL
        LD HL,KSUF
        ADD HL,DE
        LD E,(HL)
        INC HL
        LD D,(HL)
        POP HL
        CALL STRCP0
        LD (HL),0
        RET
ITNR:   LD A,(NTYP)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        ADD HL,HL               ; HL = 2*type
        LD DE,ITN
        ADD HL,DE
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD HL,NBUF
        CALL STRCP0
        LD (HL),0
        RET

; KNOWIT: the item type in BITEM is identified (used up or worn).
KNOWIT:
        LD A,(BITEM)
        LD E,A
        LD D,0
        LD HL,KNOWN
        ADD HL,DE
        LD (HL),1
        RET

; TAKEITM: pick up the floor item at (PX,PY), if any
TAKEITM:
        XOR A
        LD (SCR4),A
TI1:    LD A,(SCR4)
        CP 6
        JP NC,TIX
        LD A,(SCR4)
        CALL ITPTR
        LD C,(HL)               ; type
        INC HL
        LD A,(HL)               ; x
        CP 255
        JP Z,TI2
        LD B,A
        LD A,(PX)
        CP B
        JP NZ,TI2
        INC HL
        LD A,(HL)               ; y
        LD B,A
        LD A,(PY)
        CP B
        JP NZ,TI2
; item here: find a free pack slot
        XOR A
        LD (SCR3),A
TI3:    LD A,(SCR3)
        CP 8
        JR NC,TIFULL
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,TIADD
        LD A,(SCR3)
        INC A
        LD (SCR3),A
        JP TI3
TIADD:  LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD (HL),C               ; pack gets the type
        LD A,C
        LD (BITEM),A            ; keep the type in scratch
        LD A,C
        CALL ITABIX
        LD A,(HL)               ; kind
        CP 5
        JR NZ,TINOW
        LD BC,5                 ; wand: charges = 4+RAND(5)
        CALL RANDN
        ADD A,4
        LD B,A
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,WAUX
        ADD HL,DE
        LD (HL),B               ; WAUX[pack slot] = charges
TINOW:  LD A,(SCR4)
        CALL ITPTR
        INC HL
        LD (HL),255             ; remove from the floor
        LD DE,M_FOUNDA
        CALL SETMSG
        LD A,(BITEM)
        CALL APPINAME
        JP TIX
TIFULL: LD DE,M_PACKFULL
        CALL SETMSG
        JP TIX
TI2:    LD A,(SCR4)
        INC A
        LD (SCR4),A
        JP TI1
TIX:    RET

; GETITEM: B = wanted ITAB kind (255 = any). Waits for a pack letter
; a..h; empty slot or wrong kind is ignored; 'x' cancels (Ace
; deviation: no ESC key). Returns A = slot index, or 255 = cancelled.
GETITEM:
        LD A,B
        LD (BITEM),A            ; the kind must survive GETK polls
GI0:    CALL GETK               ; release guard: wait for all keys up
        OR A                    ; (else a held 'f' would pick slot f)
        JR NZ,GI0
GI1:    CALL GETK
        OR A
        JR Z,GI1
        CP 'x'
        JR Z,GIESC
        CP 'a'
        JR C,GI1
        CP 'i'
        JR NC,GI1
        SUB 'a'
        LD (SCR4),A             ; candidate slot
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,GI1                ; empty slot: ignore
        LD (MDX),A              ; save the type
        LD A,(BITEM)
        CP 255
        JR Z,GIOK               ; any kind accepted
        LD B,A
        LD A,(MDX)
        CALL ITABIX
        LD A,(HL)               ; kind
        CP B
        JR NZ,GI1
GIOK:   LD A,(SCR4)
        RET
GIESC:  LD A,255
        RET

; DNEVER: selection cancelled: "never mind", no turn
DNEVER:
        LD DE,M_NEVER
        CALL SETMSG
        RET

; DWIELD: 'w' - wield a weapon (letter selection)
DWIELD:
        LD A,255
        LD (BITEM),A
        XOR A
        LD (BSTAT),A
        LD (SCR3),A
DW1:    LD A,(SCR3)
        CP 8
        JR NC,DW2
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,DW3
        CALL ITABIX
        LD A,(HL)               ; kind
        CP 1
        JR NZ,DW3
        INC HL
        INC HL
        LD A,(HL)               ; dmg bonus
        LD B,A
        LD A,(BSTAT)
        CP B                    ; carry iff BSTAT < bonus
        JR NC,DW3
        LD A,B
        LD (BSTAT),A
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        LD (BITEM),A
DW3:    LD A,(SCR3)
        INC A
        LD (SCR3),A
        JP DW1
DW2:    LD A,(BITEM)
        CP 255
        JR NZ,DW4I
        LD DE,M_NOWEAPON
        CALL SETMSG
        RET                     ; no weapon: no turn
DW4I:   LD B,1                  ; letter selection (kind 1)
        CALL GETITEM
        CP 255
        JP Z,DNEVER
        LD (SCR3),A
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        LD (BITEM),A
DW4:    LD A,(BITEM)
        LD (WPN),A
        LD DE,M_WIELD
        CALL SETMSG
        LD A,(BITEM)
        CALL APPINAME
        CALL MTURN
        RET

; DWEAR: 'o' - wear armour (letter selection) [Ace deviation: CP/M 'W']
DWEAR:
        LD A,255
        LD (BITEM),A
        XOR A
        LD (BSTAT),A
        LD (SCR3),A
DW5:    LD A,(SCR3)
        CP 8
        JR NC,DW6
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,DW7
        CALL ITABIX
        LD A,(HL)               ; kind
        CP 2
        JR NZ,DW7
        INC HL
        LD A,(HL)               ; armour class
        LD B,A
        LD A,(BSTAT)
        CP B
        JR NC,DW7
        LD A,B
        LD (BSTAT),A
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        LD (BITEM),A
DW7:    LD A,(SCR3)
        INC A
        LD (SCR3),A
        JP DW5
DW6:    LD A,(BITEM)
        CP 255
        JR NZ,DW8I
        LD DE,M_NOARMOUR
        CALL SETMSG
        RET                     ; no armour: no turn
DW8I:   LD B,2                  ; letter selection (kind 2)
        CALL GETITEM
        CP 255
        JP Z,DNEVER
        LD (SCR3),A
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        LD (BITEM),A
DW8:    LD A,(BITEM)
        LD (ARMR),A
        LD DE,M_WEAR
        CALL SETMSG
        LD A,(BITEM)
        CALL APPINAME
        CALL MTURN
        RET

; DQUAFF: 'f' - quaff a potion [Ace deviation: CP/M 'q'; 'q' quits].
; Potion codes: 1 heal, 2 extra heal (MAXHP+1), 3 strength.
DQUAFF:
        XOR A
        LD (SCR3),A
DQ1:    LD A,(SCR3)
        CP 8
        JP NC,DQNP
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,DQ2
        CALL ITABIX
        LD A,(HL)               ; kind
        CP 3
        JR Z,DQ3
DQ2:    LD A,(SCR3)
        INC A
        LD (SCR3),A
        JP DQ1
DQ3:    LD B,3                  ; letter selection (kind 3)
        CALL GETITEM
        CP 255
        JP Z,DNEVER
        LD (SCR3),A
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)               ; type
        LD (BITEM),A
        CALL KNOWIT             ; quaffed: identified
        LD A,(BITEM)
        CALL ITABIX
        INC HL
        LD A,(HL)               ; potion code
        LD (BSTAT),A
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD (HL),255             ; remove from the pack
        LD A,(BSTAT)
        CP 2
        JR Z,DQXH
        CP 3
        JR Z,DQST
; code 1: heal 1+RAND(8), clamp to MAXHP
        LD BC,8
        CALL RANDN
        INC A
        LD (MDX),A
        LD A,(HP)
        LD B,A
        LD A,(MDX)
        ADD A,B
        LD B,A                   ; B = HP + heal
        LD A,(MAXHP)
        CP B
        JR C,DQH1
        LD A,B
        LD (HP),A
        JR DQH2
DQH1:   LD A,(MAXHP)
        LD (HP),A
DQH2:   LD DE,M_HEAL
        CALL SETMSG
        JP DQ9
DQXH:   ; code 2: extra heal 1+RAND(16), MAXHP+1, clamp
        LD BC,16
        CALL RANDN
        INC A
        LD (MDX),A
        LD A,(MAXHP)
        ADD A,1
        LD (MAXHP),A
        LD A,(HP)
        LD B,A
        LD A,(MDX)
        ADD A,B
        LD B,A
        LD A,(MAXHP)
        CP B
        JR C,DQX1
        LD A,B
        LD (HP),A
        JR DQX2
DQX1:   LD A,(MAXHP)
        LD (HP),A
DQX2:   LD DE,M_XHEAL
        CALL SETMSG
        JP DQ9
DQST:   LD A,(STRC)
        ADD A,1
        LD (STRC),A
        LD DE,M_STRONGP
        CALL SETMSG
DQ9:    CALL MTURN
        RET
DQNP:   LD DE,M_NOPOTION
        CALL SETMSG
        RET

; DINV: 'i' - show the pack on screen rows; the next key dismisses
; it (no turn). The whole screen is blanked first; MAIN's next FRAME redraws.
DINV:
        CALL CLS
        LD HL,$2000
        LD DE,M_INVHDR
        CALL STRCP0             ; row 0: "inventory:"
        XOR A
        LD (SCR3),A
IV1:    LD A,(SCR3)
        CP 8
        JR NC,IV9
; name ptr of INVT[SCR3] -> BC
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE               ; HL = &INVT[SCR3]
        LD A,(HL)
        CP 255
        JR Z,IV2
        CALL ITNAME             ; NBUF = the name as the player knows it
; screen row = $2000 + 32*(SCR3+1)
        LD A,(SCR3)
        INC A
        LD L,A
        LD H,0
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL               ; 32*(slot+1)
        LD DE,$2000
        ADD HL,DE
        INC HL                  ; start at col 1: MAIN FRAME redraws
        LD A,(SCR3)             ; cols 1..30 only (col 0 would linger)
        ADD A,'a'
        LD (HL),A               ; slot letter
        INC HL
        LD (HL),')'
        INC HL
        LD (HL),' '
        INC HL
        LD DE,NBUF
        CALL STRCP0
        LD A,(NTYP)             ; the wielded weapon / worn armour
        LD B,A
        LD DE,M_INHAND
        LD A,(WPN)
        CP B
        JR Z,IV3
        LD DE,M_WORN
        LD A,(ARMR)
        CP B
        JR NZ,IV2
IV3:    CALL STRCP0
IV2:    LD A,(SCR3)
        INC A
        LD (SCR3),A
        JP IV1
IV9:    CALL WAITKEY            ; let the 'i' go: the pack stays up
IV10:   CALL GETK               ; until the next key, which only
        OR A                    ; dismisses it
        JR Z,IV10
        RET

; DREAD: 'r' - read a scroll (letter selection; no turn if none).
; Code 1: teleport to a random room cell free of a living monster.
; Code 2: freeze all monsters for 3+RAND(3) turns.
DREAD:
        XOR A
        LD (SCR3),A
DRE1:   LD A,(SCR3)
        CP 8
        JP NC,DRENP
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,DRE2
        CALL ITABIX
        LD A,(HL)               ; kind
        CP 4
        JR Z,DRE3
DRE2:   LD A,(SCR3)
        INC A
        LD (SCR3),A
        JP DRE1
DRE3:   LD B,4                  ; letter selection (kind 4)
        CALL GETITEM
        CP 255
        JP Z,DNEVER
        LD (SCR3),A
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)               ; type
        LD (BITEM),A
        LD (HL),255             ; remove from the pack
        CALL KNOWIT             ; read: identified
        LD A,(BITEM)
        CALL ITABIX
        INC HL
        LD A,(HL)               ; scroll code
        CP 2
        JR Z,DRES
; code 1: teleport to a free random room cell
DRE4:   LD A,(RNUM)
        LD C,A
        LD B,0
        CALL RANDN
        LD (KTH),A
        CALL KROOM
        CALL PIR
        CALL MLOOK
        CP 255
        JR NZ,DRE4              ; a living monster is there: redraw
        LD A,(X1)
        LD (PX),A
        LD A,(Y1)
        LD (PY),A
        LD DE,M_TELE
        CALL SETMSG
        JP DRE9
DRES:   LD BC,3                 ; code 2: monsters fall asleep
        CALL RANDN
        ADD A,3
        LD (SLP),A
        LD DE,M_SLEEP
        CALL SETMSG
DRE9:   CALL MTURN
        RET
DRENP:  LD DE,M_NOSCROLL
        CALL SETMSG
        RET

; DZAP: 'z' - zap a wand (letter selection) at the nearest living
; monster (manhattan distance, first slot wins ties; no RNG for target).
; Drain: 1+RAND(8), fire: 2+RAND(16). A fizzle still consumes the
; turn. An empty wand is removed from the pack.
DZAP:
        XOR A
        LD (SCR3),A
DZ1:    LD A,(SCR3)
        CP 8
        JP NC,DZNP
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,DZ2
        CALL ITABIX
        LD A,(HL)               ; kind
        CP 5
        JR Z,DZ3
DZ2:    LD A,(SCR3)
        INC A
        LD (SCR3),A
        JP DZ1
DZ3:    LD B,5                  ; letter selection (kind 5)
        CALL GETITEM
        CP 255
        JP Z,DNEVER
        LD (SCR3),A
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)               ; type
        LD (BITEM),A
; nearest living monster: SCR4 = scan slot, T2 = best dist, MIDX = slot
        LD A,255
        LD (T2),A
        LD (MIDX),A
        XOR A
        LD (SCR4),A
DZ4:    LD A,(MNUM)
        LD B,A
        LD A,(SCR4)
        CP B
        JP NC,DZ5
        LD A,(SCR4)
        CALL MPTR
        INC HL
        LD A,(HL)               ; hp
        OR A
        JR Z,DZ45
        INC HL
        LD C,(HL)               ; C = mx
        INC HL
        LD A,(HL)
        LD B,A                  ; B = my
        LD A,(PX)
        LD E,A
        LD A,C
        SUB E
        JR NC,DZ43
        LD A,E
        SUB C
DZ43:   LD (MDX),A              ; MDX = |dx|
        LD A,(PY)
        LD E,A
        LD A,B
        SUB E
        JR NC,DZ44
        LD A,E
        SUB B
DZ44:   LD B,A                  ; B = |dy|
        LD A,(MDX)
        ADD A,B                 ; A = |dx|+|dy|
        LD B,A
        LD A,(T2)
        CP B
        JR C,DZ45
        JR Z,DZ45               ; tie: first slot wins
        LD A,B
        LD (T2),A
        LD A,(SCR4)
        LD (MIDX),A
DZ45:   LD A,(SCR4)
        INC A
        LD (SCR4),A
        JP DZ4
DZ5:    LD A,(MIDX)
        CP 255
        JR NZ,DZ6
        LD DE,M_FIZZLE
        CALL SETMSG
        JP DZ9                  ; no target: turn still consumed
DZ6:    CALL KNOWIT             ; zapped at something: identified
        ; spend one charge
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,WAUX
        ADD HL,DE
        LD A,(HL)
        DEC A
        LD (HL),A
        ; damage by wand code
        LD A,(BITEM)
        CALL ITABIX
        INC HL
        LD A,(HL)               ; code
        CP 2
        JR Z,DZF
        LD BC,8
        CALL RANDN
        INC A
        JP DZDMG
DZF:    LD BC,16
        CALL RANDN
        ADD A,2
DZDMG:  LD (T1),A               ; damage
        LD A,(MIDX)
        CALL MPTR
        INC HL
        LD A,(HL)               ; hp
        LD B,A
        LD A,(T1)
        LD C,A
        LD A,B
        SUB C
        JP C,DZKIL
        JR Z,DZKIL
        LD (HL),A
        LD DE,M_ZHIT
        CALL SETMSG
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)
        CALL APPNAME
        JP DZ7
DZKIL:  LD DE,M_ZKILL
        CALL KILLC
DZ7:    ; empty wand: remove it from the pack
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,WAUX
        ADD HL,DE
        LD A,(HL)
        OR A
        JR NZ,DZ9
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD (HL),255
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,WAUX
        ADD HL,DE
        LD (HL),255
DZ9:    CALL MTURN
        RET
DZNP:   LD DE,M_NOWAND
        CALL SETMSG
        RET

; DRING: 'p' - put on a ring (letter selection; replaces the worn
; ring; the old one is lost). No turn if none.
DRING:
        XOR A
        LD (SCR3),A
DRG1:   LD A,(SCR3)
        CP 8
        JP NC,DRGNP
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,DRG2
        CALL ITABIX
        LD A,(HL)               ; kind
        CP 6
        JR Z,DRG3
DRG2:   LD A,(SCR3)
        INC A
        LD (SCR3),A
        JP DRG1
DRG3:   LD B,6                  ; letter selection (kind 6)
        CALL GETITEM
        CP 255
        JP Z,DNEVER
        LD (SCR3),A
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)               ; type
        LD (BITEM),A
        LD (HL),255             ; remove from the pack
        LD A,(BITEM)
        LD (RING),A
        CALL KNOWIT             ; worn: identified
        LD DE,M_PUTON
        CALL SETMSG
        LD A,(BITEM)
        CALL APPINAME
        CALL MTURN
        RET
DRGNP:  LD DE,M_NORING
        CALL SETMSG
        RET

; DEAT: 'e' - eat a food ration (letter selection): HUNG+150
; (clamped to 255). No turn if none.
DEAT:
        XOR A
        LD (SCR3),A
DE1:    LD A,(SCR3)
        CP 8
        JP NC,DENP
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD A,(HL)
        CP 255
        JR Z,DE2
        CALL ITABIX
        LD A,(HL)               ; kind
        CP 7
        JR Z,DE3
DE2:    LD A,(SCR3)
        INC A
        LD (SCR3),A
        JP DE1
DE3:    LD B,7                  ; letter selection (kind 7)
        CALL GETITEM
        CP 255
        JP Z,DNEVER
        LD (SCR3),A
        LD A,(SCR3)
        LD E,A
        LD D,0
        LD H,D
        LD L,E
        LD DE,INVT
        ADD HL,DE
        LD (HL),255             ; remove from the pack
        LD A,(HUNG)
        ADD A,150
        JR NC,DE4
        LD A,255
DE4:    LD (HUNG),A
        LD DE,M_EAT
        CALL SETMSG
        CALL MTURN
        RET
DENP:   LD DE,M_NOFOOD
        CALL SETMSG
        RET

; DDESCEND: 'g' - descend if standing on the stairs (terrain 5)
; [Ace deviation: CP/M '>']. DEPTH+1, GENMAP regenerates the level from
; the continuing PRNG stream; stats, gold, pack, weapon, armour, ring,
; wand charges and hunger persist. No monster turn.
DDESCEND:
        LD A,(PX)
        LD (X1),A
        LD A,(PY)
        LD (Y1),A
        CALL TERXY
        CP 5
        JR NZ,DNOSTAIRS         ; not on the stairs
        LD A,(DEPTH)
        INC A
        LD (DEPTH),A
        CALL GENMAP
        CALL WELC
        RET
DNOSTAIRS:
        LD DE,M_NOSTAIRS
        CALL SETMSG
        RET

; DASCEND: 'a' - ascend from the stairs [Ace deviation: CP/M '<'].
; From depth 1: WIN with the amulet in the pack (DFLG=2, the DDEATH
; path renders the win frame + score line); without it "there is
; nothing up there". Deeper: DEPTH-1, GENMAP, welcome message.
DASCEND:
        LD A,(PX)
        LD (X1),A
        LD A,(PY)
        LD (Y1),A
        CALL TERXY
        CP 5
        JR NZ,DNOSTAIRS
        LD A,(DEPTH)
        CP 1
        JR NZ,DAS2
        CALL HASAMU
        OR A
        JR Z,DAS3
        LD DE,M_WIN             ; carrying the amulet: victory
        CALL SETMSG
        LD A,2
        LD (DFLG),A
        RET
DAS3:   LD DE,M_NOWUP
        CALL SETMSG
        RET
DAS2:   LD A,(DEPTH)
        DEC A
        LD (DEPTH),A
        CALL GENMAP
        CALL WELC
        RET

; HASAMU: A = 1 if the pack holds the amulet (item type 19).
HASAMU:
        LD HL,INVT
        LD B,8
HA1:    LD A,(HL)
        CP 19
        JR Z,HA2
        INC HL
        DEC B
        JR NZ,HA1
        XOR A
        RET
HA2:    LD A,1
        RET

; WELC: "welcome to level " + DEPTH (decimal), into MSG.
WELC:
        LD DE,M_WELC2
        CALL SETMSG
        LD HL,MSG
WELC1:  LD A,(HL)
        CP '$'
        JR Z,WELC2
        INC HL
        JR WELC1
WELC2:  LD A,(DEPTH)
        LD C,A
        LD B,0
        CALL PR16B
        LD (HL),'$'
        RET

; TRIG (phase 5): fire the trap on (PX,PY) if any. Dart: 1+RAND(6)
; damage (death via the DFLG path, hp clamped to 0). Trap door:
; DEPTH+1 and GENMAP, no monster turn (like descending). Returns A = 1
; when the level was regenerated, else 0.
TRIG:
        XOR A
        LD (MCNT),A
TRI1:   LD A,(MCNT)
        CP 8
        JR NC,TRI9
        LD A,(MCNT)
        CALL TRPTR
        LD A,(HL)               ; x
        CP 255
        JR Z,TRI2
        LD B,A
        LD A,(PX)
        CP B
        JR NZ,TRI2
        INC HL
        LD A,(HL)               ; y
        LD B,A
        LD A,(PY)
        CP B
        JR NZ,TRI2
        INC HL
        LD A,(HL)               ; type
        LD (T1),A
        INC HL
        LD (HL),1               ; mark discovered
        LD A,(T1)
        CP 2
        JR Z,TRID
        LD BC,6                 ; dart
        CALL RANDN
        INC A
        LD B,A                  ; B = damage
        LD A,(HP)
        SUB B
        JR C,TRITH
        JR Z,TRITH
        LD (HP),A
        LD DE,M_DART
        CALL SETMSG
        XOR A
        RET
TRITH:  XOR A
        LD (HP),A               ; hp = 0
        LD A,1
        LD (DFLG),A
        LD DE,M_YOUDIED
        CALL SETMSG
        XOR A
        RET
TRID:   LD A,(DEPTH)
        INC A
        LD (DEPTH),A
        CALL GENMAP
        LD DE,M_TRAPDOOR
        CALL SETMSG
        LD A,1
        RET
TRI2:   LD A,(MCNT)
        INC A
        LD (MCNT),A
        JP TRI1
TRI9:   XOR A
        RET

; TRPTR: HL = &TRAPT[4*A]  (A = trap slot 0..7)
TRPTR:
        LD E,A
        LD D,0
        LD HL,0
        ADD HL,DE
        ADD HL,HL
        ADD HL,HL
        LD DE,TRAPT
        ADD HL,DE
        RET

; IDINIT: forget every identification and pick this game's appearance
; names from the dungeon number (no PRNG draw: the core-spec stream
; stays as it was): offset k = (GSEED / 6^k) mod 6 for potions,
; scrolls, wands and rings.
IDINIT:
        LD HL,KNOWN
        LD B,20
IDI1:   LD (HL),0
        INC HL
        DJNZ IDI1
        LD HL,(GSEED)
        LD IX,APPR
        LD A,4
IDI2:   PUSH AF
        LD BC,6
        CALL MOD16              ; HL = HL/6, DE = remainder
        LD (IX+0),E
        INC IX
        POP AF
        DEC A
        JR NZ,IDI2
        RET

; DSEARCH: 's' - search: each hidden trap next to the player (slot
; order) is found when RAND(2) = 0. A turn passes.
DSEARCH:
        XOR A
        LD (MCNT),A
        LD (SRCHF),A
DSR1:   LD A,(MCNT)
        CP 8
        JR NC,DSR9
        CALL TRPTR
        LD A,(HL)               ; x
        CP 255
        JR Z,DSR2
        LD B,A
        LD A,(PX)
        SUB B
        INC A
        CP 3
        JR NC,DSR2              ; not next to the player
        INC HL
        LD B,(HL)               ; y
        LD A,(PY)
        SUB B
        INC A
        CP 3
        JR NC,DSR2
        INC HL
        INC HL
        LD A,(HL)               ; found already?
        OR A
        JR NZ,DSR2
        PUSH HL
        LD BC,2
        CALL RANDN
        POP HL
        OR A
        JR NZ,DSR2
        LD (HL),1
        LD (SRCHF),A            ; A = 0 here: mark with the 1 below
        LD A,1
        LD (SRCHF),A
DSR2:   LD A,(MCNT)
        INC A
        LD (MCNT),A
        JR DSR1
DSR9:   LD A,(SRCHF)
        OR A
        JR Z,DSR10
        LD DE,M_FTRAP
        CALL SETMSG
DSR10:  CALL MTURN
        RET

; DTHROW: 't' - throw a pack item (letter, then a direction key; x
; cancels either). It flies up to 10 cells until a wall or a monster:
; the hit roll is 1+RAND(20)+LVL (+the weapon's hit bonus), damage
; 1+RAND(STRC/2 + its damage bonus) for a weapon, 1+RAND(2) for
; anything else. It lands where it stopped (first free floor slot; lost
; if there is none). Throwing your last wielded weapon or worn armour
; of that type takes it off. A turn passes.
DTHROW:
        LD HL,INVT
        LD B,8
DTH0:   LD A,(HL)
        CP 255
        JR NZ,DTH1
        INC HL
        DJNZ DTH0
        LD DE,M_NOTHROW
        CALL SETMSG
        RET                     ; empty pack: no turn
DTH1:   LD B,255                ; any kind
        CALL GETITEM
        CP 255
        JP Z,DNEVER
        LD (TSLOT),A
        LD DE,M_WHICHDIR
        CALL SETMSG
        CALL FRAME
        CALL WAITKEY            ; let the letter go
DTH2:   CALL GETK
        OR A
        JR Z,DTH2
        CP 'x'
        JP Z,DNEVER
        LD HL,MVT
        LD B,8
DTH3:   CP (HL)
        JR Z,DTH4
        INC HL
        INC HL
        INC HL
        DJNZ DTH3
        JR DTH2                 ; not a direction: keep waiting
DTH4:   INC HL
        LD A,(HL)
        LD (TDX),A
        INC HL
        LD A,(HL)
        LD (TDY),A
; out of the pack (a wand loses its charges)
        LD A,(TSLOT)
        LD E,A
        LD D,0
        LD HL,INVT
        ADD HL,DE
        LD A,(HL)
        LD (BITEM),A
        LD (HL),255
        LD HL,WAUX
        ADD HL,DE
        LD (HL),255
        LD A,(BITEM)            ; unwield / take off the last of a type
        CALL PACKHAS
        OR A
        JR NZ,DTH5
        LD A,(BITEM)
        LD B,A
        LD A,(WPN)
        CP B
        JR NZ,DTH4A
        LD A,255
        LD (WPN),A
DTH4A:  LD A,(ARMR)
        CP B
        JR NZ,DTH5
        LD A,255
        LD (ARMR),A
DTH5:   LD DE,M_EMPTY
        CALL SETMSG
        LD A,(PX)
        LD (TX),A
        LD A,(PY)
        LD (TY),A
        LD A,10
        LD (TRNG),A
DTH6:   LD A,(TDX)              ; next cell
        LD B,A
        LD A,(TX)
        ADD A,B
        LD (X1),A
        LD A,(TDY)
        LD B,A
        LD A,(TY)
        ADD A,B
        LD (Y1),A
        CALL TERXY
        OR A
        JP Z,DTH9               ; void: lands short
        CP 2
        JP Z,DTH9               ; wall: lands short
        LD A,(X1)
        LD (TX),A
        LD A,(Y1)
        LD (TY),A
        CALL MLOOK
        CP 255
        JR NZ,DTHHIT
        LD A,(TRNG)
        DEC A
        LD (TRNG),A
        JR NZ,DTH6
        JP DTH9
DTHHIT: LD (MIDX),A
        LD A,(BITEM)
        CALL ITABIX
        LD A,(HL)
        LD (TKND),A             ; kind
        INC HL
        LD A,(HL)
        LD (TP1),A              ; hit bonus (weapons)
        INC HL
        LD A,(HL)
        LD (TP2),A              ; damage bonus (weapons)
        LD BC,20
        CALL RANDN
        INC A
        LD B,A
        LD A,(LVL)
        ADD A,B
        LD B,A
        LD A,(TKND)
        CP 1
        JR NZ,DTH7
        LD A,(TP1)
        ADD A,B
        LD B,A
DTH7:   LD A,B
        LD (T1),A               ; the roll
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)
        CALL MTABIX
        LD BC,3
        ADD HL,BC
        LD A,(HL)               ; arm
        LD B,A
        LD A,(T1)
        CP B
        JR C,DTHMISS
        LD BC,2                 ; damage roll range
        LD A,(TKND)
        CP 1
        JR NZ,DTH8
        LD A,(STRC)
        OR A
        RRA
        LD B,A
        LD A,(TP2)
        ADD A,B
        LD C,A
        LD B,0
DTH8:   CALL RANDN
        INC A
        LD B,A                  ; damage
        LD A,(MIDX)
        CALL MPTR
        INC HL
        LD A,(HL)
        SUB B
        JR C,DTHKILL
        JR Z,DTHKILL
        LD (HL),A
        LD DE,M_YHIT
        JR DTHMSG
DTHKILL:
        LD DE,M_YKILL
        CALL KILLC
        JR DTH9
DTHMISS:
        LD DE,M_YMISS
DTHMSG: CALL SETMSG
        LD A,(MIDX)
        CALL MPTR
        LD A,(HL)
        CALL APPNAME
; land at (TX,TY): first free floor slot
DTH9:   XOR A
        LD (ISLT),A
DTHL1:  LD A,(ISLT)
        CP 6
        JR NC,DTHX              ; no free slot: it is lost
        CALL ITPTR
        INC HL
        LD A,(HL)
        CP 255
        JR Z,DTHL2
        LD A,(ISLT)
        INC A
        LD (ISLT),A
        JR DTHL1
DTHL2:  LD A,(TX)
        LD (HL),A
        INC HL
        LD A,(TY)
        LD (HL),A
        DEC HL
        DEC HL
        LD A,(BITEM)
        LD (HL),A
DTHX:   CALL MTURN
        RET

; PACKHAS: A = 1 if the pack still holds an item of type A.
PACKHAS:
        LD B,A
        LD HL,INVT
        LD C,8
PKH1:   LD A,(HL)
        CP B
        JR Z,PKH2
        INC HL
        DEC C
        JR NZ,PKH1
        XOR A
        RET
PKH2:   LD A,1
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
        DB 13,'l','k','j','h'  ; ENTER = 13 (title)
        DB ' ','m','n','b','v'

TTAB:   DW $204A,T_1
        DW $2086,T_2
        DW $20E0,T_3
        DW $2100,T_4
        DW $2120,T_5
        DW $2140,T_6
        DW $2160,T_7
        DW $2180,T_8
        DW $21A0,T_9
        DW $21E0,T_10
        DW $2240,T_11
        DW $2260,T_12
        DW 0
T_1:    DB "R O G A C E",0
T_2:    DB "a rogue for the ace",0
T_3:    DB "hjkl yubn  move and fight",0
T_4:    DB "space rest      s search",0
T_5:    DB "g go down       a go up",0
T_6:    DB "i inventory     t throw",0
T_7:    DB "w wield  o wear  p put on ring",0
T_8:    DB "f quaff  r read  z zap  e eat",0
T_9:    DB "x cancel        q quit",0
T_10:   DB "find the amulet on level 26!",0
T_11:   DB "press a key for a new dungeon,",0
T_12:   DB "or type its number and enter",0
M_DUNG: DB "dungeon ",0
M_ENDK: DB "  n:new game q:quit",0
M_REALLY:
        DB "really quit? (y/n)",0
M_QUIT: DB "you quit",0
M_EMPTY:
        DB 0
M_INHAND:
        DB " (in hand)",0
M_WORN: DB " (worn)",0
M_FTRAP:
        DB "you found a trap",0
M_NOTHROW:
        DB "you have nothing to throw",0
M_WHICHDIR:
        DB "which direction?",0
M_SCROLLQ:
        DB "scroll ",39,0
KFIRST: DB 9,12,14,16           ; first item type of kinds 3..6
KSUF:   DW S_POT,S_SCR,S_WAN,S_RIN
S_POT:  DB " potion",0
S_SCR:  DB 0
S_WAN:  DB " wand",0
S_RIN:  DB " ring",0
APOOL:  DW A_P0,A_P1,A_P2,A_P3,A_P4,A_P5
        DW A_S0,A_S1,A_S2,A_S3,A_S4,A_S5
        DW A_W0,A_W1,A_W2,A_W3,A_W4,A_W5
        DW A_R0,A_R1,A_R2,A_R3,A_R4,A_R5
A_P0:   DB "red",0
A_P1:   DB "blue",0
A_P2:   DB "green",0
A_P3:   DB "pink",0
A_P4:   DB "grey",0
A_P5:   DB "amber",0
A_S0:   DB "zok",0
A_S1:   DB "abra",0
A_S2:   DB "xyzzy",0
A_S3:   DB "nitro",0
A_S4:   DB "fubar",0
A_S5:   DB "elbib",0
A_W0:   DB "oak",0
A_W1:   DB "bone",0
A_W2:   DB "iron",0
A_W3:   DB "brass",0
A_W4:   DB "maple",0
A_W5:   DB "ivory",0
A_R0:   DB "ruby",0
A_R1:   DB "jade",0
A_R2:   DB "opal",0
A_R3:   DB "onyx",0
A_R4:   DB "pearl",0
A_R5:   DB "topaz",0
M_WELCOME:
        DB "welcome to the dungeons of doom!",0
M_FOUNDA:
        DB "you found a ",0
M_PACKFULL:
        DB "your pack is full",0
M_NOWEAPON:
        DB "you have no weapon",0
M_NOARMOUR:
        DB "you have no armour",0
M_NOPOTION:
        DB "you have no potion",0
M_WIELD:
        DB "you are wielding the ",0
M_WEAR: DB "you are wearing the ",0
M_HEAL: DB "you feel better now",0
M_XHEAL:
        DB "you feel much better now",0
M_STRONGP:
        DB "you feel strong",0
M_NEVER:
        DB "never mind",0
M_INVHDR:
        DB "inventory:",0
M_NOSCROLL:
        DB "you have no scroll",0
M_NOWAND:
        DB "you have no wand",0
M_NORING:
        DB "you have no ring",0
M_NOFOOD:
        DB "you have no food",0
M_TELE:
        DB "you feel a wrenching sensation",0
M_SLEEP:
        DB "the monsters fall asleep",0
M_ZHIT:
        DB "your wand hits the ",0
M_ZKILL:
        DB "you destroyed the ",0
M_FIZZLE:
        DB "your wand fizzles",0
M_PUTON:
        DB "you put on the ",0
M_EAT:
        DB "that tasted delicious",0
M_FAINTE:
        DB "you faint from hunger",0
M_NOSTAIRS:
        DB "you see no stairs here",0
M_WELC2:
        DB "welcome to level ",0
M_NOWUP:
        DB "there is nothing up there",0
M_WIN:
        DB "you escaped with the amulet of yendor",0
M_TRAPDOOR:
        DB "you fell through a trap door",0
M_DART: DB "a dart hits you",0
M_HUNGRY:
        DB "you are starting to feel hungry",0
M_WEAK: DB "you feel weak with hunger",0
; item glyph by ITAB kind 1..8: ) [ ! ? / = % "
GTABI:  DB ')','[','!',63,47,61,37,34  ; kind 1..8: ) [ ! ? / = % "
ITAB:   DB 1,0,1,0             ; mace
        DB 1,1,3,0             ; long sword
        DB 1,2,5,0             ; two-handed sword
        DB 2,2,0,0             ; leather armour
        DB 2,3,0,0             ; ring mail
        DB 2,4,0,0             ; scale mail
        DB 2,5,0,0             ; chain mail
        DB 2,6,0,0             ; banded mail
        DB 2,7,0,0             ; plate mail
        DB 3,1,0,0             ; potion of healing
        DB 3,2,0,0             ; potion of extra healing
        DB 3,3,0,0             ; potion of strength
        DB 4,1,0,0             ; scroll of teleportation
        DB 4,2,0,0             ; scroll of sleep
        DB 5,1,0,0             ; wand of drain life
        DB 5,2,0,0             ; wand of fire bolts
        DB 6,1,0,0             ; ring of protection
        DB 6,2,0,0             ; ring of strength
        DB 7,1,0,0             ; food ration
        DB 8,0,0,0             ; amulet of yendor (phase 4)
ITN:    DW I_MAC,I_LSW,I_2SW,I_LEA,I_RIN,I_SCA,I_CHA,I_BAN,I_PLA
        DW I_PHE,I_PXH,I_PST
        DW I_SCT,I_SCS,I_WDR,I_WFI,I_RPR,I_RST,I_FOO
        DW I_AMU
I_MAC:  DB "mace",0
I_LSW:  DB "long sword",0
I_2SW:  DB "two-handed sword",0
I_LEA:  DB "leather armour",0
I_RIN:  DB "ring mail",0
I_SCA:  DB "scale mail",0
I_CHA:  DB "chain mail",0
I_BAN:  DB "banded mail",0
I_PLA:  DB "plate mail",0
I_PHE:  DB "potion of healing",0
I_PXH:  DB "potion of extra healing",0
I_PST:  DB "potion of strength",0
I_SCT:  DB "scroll of teleportation",0
I_SCS:  DB "scroll of sleep",0
I_WDR:  DB "wand of drain life",0
I_WFI:  DB "wand of fire bolts",0
I_RPR:  DB "ring of protection",0
I_RST:  DB "ring of strength",0
I_FOO:  DB "food ration",0
I_AMU:  DB "amulet of yendor",0

M_FOUND:
        DB "you found ",0
M_GOLDSUF:
        DB " gold",0
M_STF:  DB "F:",0
M_STH:  DB " H:",0
M_STSLASH:
        DB "/",0
M_STS:  DB " S:",0
M_STG:  DB " G:",0
M_STL:  DB " L:",0
M_STE:  DB " E:",0

M_THE:  DB "the ",0
M_HITS: DB " hits",0
M_MISSES:
        DB " misses",0
M_YHIT: DB "you hit the ",0
M_YMISS:
        DB "you miss the ",0
M_YKILL:
        DB "you killed the ",0
M_STRONGER:
        DB "you feel stronger now",0
M_WEAKER:
        DB "you feel weaker now",0
M_STOLE:
        DB " stole your gold",0
M_YOUDIED:
        DB "you died",0
M_SCORE:
        DB " score: ",0
MTAB:   DB 4,7,8,13,1,3,4,0    ; a aquator
        DB 1,4,2,12,0,2,1,3    ; b bat (randwalk)
        DB 5,12,10,13,2,5,6,0  ; c centaur
        DB 22,26,30,18,6,14,40,0
                                ; d dragon
        DB 1,3,2,9,0,2,1,0     ; e emu
        DB 7,13,12,14,2,6,7,0  ; f flytrap
        DB 16,26,25,17,5,12,22,0
                                ; g griffin
        DB 1,5,5,10,1,4,2,0    ; h hobgoblin
        DB 18,26,24,17,5,11,20,0
                                ; i stalker
        DB 1,3,2,8,0,2,1,0     ; j jackal
        DB 1,3,4,8,0,3,1,0     ; k kobold
        DB 3,8,3,12,0,1,3,1    ; l leprechaun (steal)
        DB 4,9,6,13,1,3,4,0    ; m mimic
        DB 5,10,5,12,1,3,5,1   ; n nymph (steal)
        DB 1,4,5,9,1,4,2,0     ; o orc
        DB 10,16,12,14,2,6,8,0 ; p phantom
        DB 8,14,10,14,2,6,8,0  ; q quasit
        DB 6,12,8,13,2,5,5,2   ; r rattlesnake (drain)
        DB 1,6,3,10,0,3,1,0    ; s snake
        DB 8,16,15,14,3,7,9,0  ; t troll
        DB 12,20,18,15,3,8,12,0
                                ; u umber hulk
        DB 14,22,20,16,4,9,15,0
                                ; v vampire
        DB 14,22,14,15,3,7,11,0
                                ; w wraith
        DB 16,26,22,16,4,10,18,0
                                ; x xorn
        DB 10,18,16,15,3,8,12,0
                                ; y yeti
        DB 2,8,8,11,1,5,4,0    ; z zombie
W8:     DB $FF,0,1,0,$FF,$FF,1,$FF,$FF,1,1,1,0,$FF,0,1
NTAB:   DW N_AQU,N_BAT,N_CEN,N_DRA,N_EMU,N_FLY,N_GRI,N_HOB
        DW N_STA,N_JAC,N_KOB,N_LEP,N_MIM,N_NYM,N_ORC,N_PHA
        DW N_QUA,N_RAT,N_SNA,N_TRO,N_UMB,N_VAM,N_WRA,N_XOR
        DW N_YET,N_ZOM
N_AQU:  DB "aquator",0
N_BAT:  DB "bat",0
N_CEN:  DB "centaur",0
N_DRA:  DB "dragon",0
N_EMU:  DB "emu",0
N_FLY:  DB "flytrap",0
N_GRI:  DB "griffin",0
N_HOB:  DB "hobgoblin",0
N_STA:  DB "stalker",0
N_JAC:  DB "jackal",0
N_KOB:  DB "kobold",0
N_LEP:  DB "leprechaun",0
N_MIM:  DB "mimic",0
N_NYM:  DB "nymph",0
N_ORC:  DB "orc",0
N_PHA:  DB "phantom",0
N_QUA:  DB "quasit",0
N_RAT:  DB "rattlesnake",0
N_SNA:  DB "snake",0
N_TRO:  DB "troll",0
N_UMB:  DB "umber hulk",0
N_VAM:  DB "vampire",0
N_WRA:  DB "wraith",0
N_XOR:  DB "xorn",0
N_YET:  DB "yeti",0
N_ZOM:  DB "zombie",0

; ===========================================================================
; RAM cells (tests resolve these via the assembler symbol table)
; ===========================================================================
FSEED:  DW 0                    ; fixed seed (tests/dev): skips the title
TAPEEND:                        ; the tape image ends here: every cell
                                ; below is set by the game before use
                                ; (they lie past the saved dictionary)
SEED:   DS 2                    ; PRNG state
GSEED:  DS 2                    ; this game's dungeon number (start seed)
TCNT:   DS 2                    ; title wait counter (entropy)
TNUM:   DS 2                    ; typed dungeon number
FRM0:   DS 1                    ; FRAMES low byte at entry
IEF:    DS 1                    ; interrupts were enabled at entry
SAVSP:  DS 2                    ; the caller's SP
REGSP:  DS 2                    ; our SP after the register saves
SCRSV:  DS 768                  ; the caller's screen (restored on exit)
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
MONST:  DS 24                   ; 6 slots x (type,hp,x,y); hp 0 = dead
MIDX:   DS 1                    ; monster loop/attack slot index
MDX:    DS 1                    ; current monster sign dx
MDY:    DS 1                    ; current monster sign dy
MNUM:   DS 1                    ; monsters on this level
MCNT:   DS 1                    ; spawn: eligible type count
MSEL:   DS 1                    ; spawn: table scan index
MTPTR:  DS 2                    ; current MTAB row
DFLG:   DS 1                    ; death flag (1 -> death screen)
WPN:    DS 1                    ; wielded item type (255 = none)
ARMR:   DS 1                    ; worn item type (255 = none)
RING:   DS 1                    ; worn ring type (255 = none)
ITMT:   DS 18                   ; 6 floor items x (type,x,y); x=255 off
INVT:   DS 8                    ; pack: 8 item types, 255 = empty
ICNT:   DS 1                    ; item spawn count
TURN:   DS 1                    ; turn counter (phase 5 regen)
TRAPT:  DS 32                   ; 8 traps x (x,y,type,found); x=255 off
ISLT:   DS 1                    ; item spawn floor-slot scan
BITEM:  DS 1                    ; scratch: selected/working item type
BSTAT:  DS 1                    ; scratch: best-stat scan / potion code
HUNG:   DS 1                    ; hunger counter (0 = starving)
SLP:    DS 1                    ; frozen-monster turns (scroll of sleep)
WAUX:   DS 8                    ; wand charges per pack slot (255 = none)
MAP:    DS 630                  ; 21 rows x 30 cols terrain
SEEN:   DS 630                  ; fog of war: 1 = cell has been seen
DBUF:   DS 630                  ; FRAME's off-screen playfield
KNOWN:  DS 20                   ; identified item types (1 = known)
APPR:   DS 4                    ; appearance offsets: potion, scroll,
                                ; wand, ring (IDINIT)
NBUF:   DS 28                   ; ITNAME's name buffer
NTYP:   DS 1                    ; ITNAME's item type
SRCHF:  DS 1                    ; DSEARCH found something
TSLOT:  DS 1                    ; DTHROW: pack slot, direction,
TDX:    DS 1                    ; flight cell, range left and the
TDY:    DS 1                    ; item's ITAB kind/bonuses
TX:     DS 1
TY:     DS 1
TRNG:   DS 1
TKND:   DS 1
TP1:    DS 1
TP2:    DS 1
VRX:    DS 1                    ; lit room (CURROOM): x, y, w, h;
VRY:    DS 1                    ; VRW = 0 when the player is outside
VRW:    DS 1                    ; every room (corridor)
VRH:    DS 1
MSG:    DS 52                   ; message buffer ('$'-terminated; 52
                                ; holds the 37-char win msg + score)

        END
