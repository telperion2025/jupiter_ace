; ===========================================================================
; FHDOCK - Farhaul on the Ace: the galaxy, markets, the commander and the
; docked pages, and the text routines.  Included by farhaul.asm.
; Original work (MIT).  Galaxy, goods, equipment and rules: Farhaul.
;
; Each chart holds 64 systems made from a seed: a position, an economy, a
; government, a tech level and a name built from two or three syllables.
; Prices follow the economy, with a little chance on top.
; ===========================================================================

NSYS    EQU 64
NGOODS  EQU 12
MAXFUEL EQU 70

; ---------------------------------------------------------------------------
; text: TPOS is the screen address of the next character
TCH:    PUSH HL
        LD HL,TINV              ; $80 for inverse
        OR (HL)
        LD HL,(TPOS)
        LD (HL),A
        INC HL
        LD (TPOS),HL
        POP HL
        RET

TSTR:   LD A,(HL)
        OR A
        RET Z
        CALL TCH
        INC HL
        JR TSTR

; TXY: B = row, C = column
TXY:    PUSH AF
        PUSH HL
        LD L,B
        LD H,0
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD A,C
        OR L
        LD L,A
        LD A,H
        ADD A,SCR/256
        LD H,A
        LD (TPOS),HL
        POP HL
        POP AF
        RET

; TAT: TXY then the string HL
TAT:    CALL TXY
        JR TSTR

; TPAGE: records of row, column, string, 0; 255 ends
TPAGE:  LD A,(HL)
        CP 255
        RET Z
        LD B,A
        INC HL
        LD C,(HL)
        INC HL
        CALL TAT
        INC HL
        JR TPAGE

; TPAD: spaces up to column A
TPAD:   LD C,A
TPD1:   LD A,(TPOS)
        AND 31
        CP C
        RET NC
        LD A,' '
        CALL TCH
        JR TPD1

; TTITLE: row 0 in inverse: the string HL, then the system name of A
; (255 for none)
TTITLE: PUSH AF
        PUSH HL
        LD HL,SCR
        LD B,32
TT1:    LD (HL),$A0
        INC HL
        DJNZ TT1
        LD HL,SCR+1
        LD (TPOS),HL
        LD A,$80
        LD (TINV),A
        POP HL
        CALL TSTR
        POP AF
        CP 255
        CALL NZ,SYSNAME
        XOR A
        LD (TINV),A
        RET

; TNUM: HL unsigned, in decimal
TNUM:   LD (NUMV),HL
        XOR A
        LD (NUMV+2),A
; TNUMV: the 24-bit NUMV in decimal
TNUMV:  LD HL,P10
        LD B,8
        LD C,0                  ; 1 once a digit is shown
TV1:    PUSH BC
        LD E,'0'
TV2:    PUSH HL                 ; NUMV - power
        LD A,(NUMV)
        SUB (HL)
        LD C,A
        INC HL
        LD A,(NUMV+1)
        SBC A,(HL)
        LD B,A
        INC HL
        LD A,(NUMV+2)
        SBC A,(HL)
        POP HL
        JR C,TV3
        LD (NUMV+2),A
        LD (NUMV),BC
        INC E
        JR TV2
TV3:    POP BC
        LD A,E
        CP '0'
        JR NZ,TV4
        LD A,C
        OR A
        JR NZ,TV4
        LD A,B
        DEC A
        JR NZ,TV5               ; a leading zero
TV4:    LD C,1
        LD A,E
        CALL TCH
TV5:    INC HL
        INC HL
        INC HL
        DJNZ TV1
        RET
P10:    DB $80,$96,$98, $40,$42,$0F, $A0,$86,$01, $10,$27,$00
        DB $E8,$03,$00, $64,$00,$00, $0A,$00,$00, $01,$00,$00

; TFUEL: A tenths as n.n
TFUEL:  LD C,0
TF1:    SUB 10
        JR C,TF2
        INC C
        JR TF1
TF2:    ADD A,10+'0'
        PUSH AF
        LD L,C
        LD H,0
        CALL TNUM
        LD A,'.'
        CALL TCH
        POP AF
        JP TCH

; LISTSTR: HL = a list of strings, A = index -> HL = that string
LISTSTR:
        OR A
        RET Z
        LD B,A
LS1:    LD A,(HL)
        INC HL
        OR A
        JR NZ,LS1
        DJNZ LS1
        RET

; ---------------------------------------------------------------------------
; the galaxy.  GRND: HL = the chart's own xorshift, so a chart is the same
; every time
GRND:   LD HL,(GSEED)
        CALL XORSH
        LD (GSEED),HL
        RET

; GENCHART: the 64 systems of chart CHART
GENCHART:
        LD HL,$5A17             ; seed = chart * $3C91 + $5A17
        LD DE,$3C91
        LD A,(CHART)
        OR A
        JR Z,GC1
        LD B,A
GC0:    ADD HL,DE
        DJNZ GC0
GC1:    LD (GSEED),HL
        XOR A
        LD (GI),A
GC2:    LD DE,(GI)              ; E = i
        LD D,0
        CALL GRND               ; position
        PUSH HL
        LD HL,SYSX
        ADD HL,DE
        POP BC
        LD (HL),C
        LD HL,SYSY
        ADD HL,DE
        LD A,B
        AND 127
        LD (HL),A
        CALL GRND               ; economy, government, tech
        LD (GR8),HL
        LD A,L
        AND 7
        LD C,A                  ; economy
        LD HL,SYSE
        ADD HL,DE
        LD (HL),C
        LD A,(GR8)
        RRCA
        RRCA
        RRCA
        AND 7
        LD HL,SYSG
        ADD HL,DE
        LD (HL),A
        LD HL,(GR8)             ; tech: (r >> 6) & 7, + 1, + (7 - e) / 2
        ADD HL,HL
        ADD HL,HL
        LD A,H
        AND 7
        INC A
        LD B,A
        LD A,7
        SUB C
        SRL A
        ADD A,B
        LD HL,SYST
        ADD HL,DE
        LD (HL),A
        CALL GRND               ; name: two syllables, or three when bit 9
        LD B,H                  ; of the last number is set
        LD C,L
        LD HL,SYSN
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE
        LD A,C
        AND 31
        LD (HL),A
        INC HL
        PUSH HL
        LD H,B
        LD L,C
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL               ; (r >> 5) & 31 = high byte of r << 3
        LD A,H
        AND 31
        POP HL
        LD (HL),A
        INC HL
        LD A,B
        RRCA
        RRCA
        AND 31                  ; (r >> 10) & 31
        LD C,A
        LD A,(GR8+1)
        AND 2
        LD A,C
        JR NZ,GC3
        LD A,255
GC3:    LD (HL),A
        LD A,(GI)
        INC A
        LD (GI),A
        CP NSYS
        JP C,GC2
        RET

; SYSNAME: the name of system A
SYSNAME:
        LD L,A
        LD H,0
        ADD HL,HL
        ADD HL,HL
        LD DE,SYSN
        ADD HL,DE
        LD B,3
SY1:    LD A,(HL)
        CP 255
        RET Z
        PUSH HL
        LD L,A
        LD H,0
        ADD HL,HL
        LD DE,SYLT
        ADD HL,DE
        LD A,(HL)
        CALL TCH
        INC HL
        LD A,(HL)
        CALL TCH
        POP HL
        INC HL
        DJNZ SY1
        RET

; SDIST: A = a system -> A = its distance from CURSYS in tenths of a light
; year (255 at most).  Chart units are 0.2 ly; max + 3/8 min is within 7%
; of the truth.
SDIST:  LD E,A
        LD D,0
        LD A,(CURSYS)
        LD C,A
        LD B,0
        LD HL,SYSX
        CALL SDD
        PUSH AF
        LD HL,SYSY
        CALL SDD
        POP BC                  ; B = dx, A = dy
        CP B
        JR C,SD1
        LD C,B                  ; A = the larger, C = the smaller
        LD B,A
        LD A,C
SD1:    LD C,A
        ADD A,A
        ADD A,C                 ; 3 * min (at most 381: in HL)
        LD L,A
        LD H,0
        JR NC,SD2
        INC H
SD2:    SRL H
        RR L
        SRL H
        RR L
        SRL H
        RR L
        LD C,B
        LD B,0
        ADD HL,BC
        ADD HL,HL
        LD A,H
        OR A
        LD A,L
        RET Z
        LD A,255
        RET
; SDD: |table[E] - table[C]|
SDD:    PUSH HL
        ADD HL,DE
        LD A,(HL)
        POP HL
        ADD HL,BC
        SUB (HL)
        RET NC
        NEG
        RET

; GALNEXT: the next chart, at the system nearest the same place
GALNEXT:
        LD A,(CURSYS)
        LD E,A
        LD D,0
        LD HL,SYSX
        ADD HL,DE
        LD A,(HL)
        LD (GJX),A
        LD HL,SYSY
        ADD HL,DE
        LD A,(HL)
        LD (GJY),A
        LD A,(CHART)
        INC A
        AND 3
        LD (CHART),A
        CALL GENCHART
        LD HL,$FFFF
        LD (BEST),HL
        LD C,0
GN1:    LD B,0
        LD HL,SYSX
        ADD HL,BC
        LD A,(GJX)
        SUB (HL)
        JR NC,GN2
        NEG
GN2:    LD E,A
        LD D,0
        LD HL,SYSY
        ADD HL,BC
        LD A,(GJY)
        SUB (HL)
        JR NC,GN3
        NEG
GN3:    LD L,A
        LD H,0
        ADD HL,DE
        LD DE,(BEST)
        OR A
        SBC HL,DE
        JR NC,GN4
        ADD HL,DE
        LD (BEST),HL
        LD A,C
        LD (CURSYS),A
GN4:    INC C
        LD A,C
        CP NSYS
        JR C,GN1
        LD A,(CURSYS)
        LD (SELSYS),A
        RET

; ---------------------------------------------------------------------------
; MKMARKET: today's prices and stock at CURSYS
MKMARKET:
        LD A,(CURSYS)
        LD E,A
        LD D,0
        LD HL,SYSE
        ADD HL,DE
        LD A,(HL)
        LD (MKE),A
        LD IY,GTAB
        LD HL,PRICE
        LD DE,STOCK
        LD B,NGOODS
MK1:    PUSH BC
        PUSH DE
        PUSH HL
        LD L,(IY+0)             ; base + change * economy
        LD H,0
        LD A,(MKE)
        OR A
        JR Z,MK3
        LD B,A
        LD E,(IY+1)
        LD D,0
        BIT 7,E
        JR Z,MK2
        DEC D
MK2:    ADD HL,DE
        DJNZ MK2
MK3:    CALL RND                ; + a little chance
        AND (IY+2)
        LD E,A
        LD D,0
        ADD HL,DE
        BIT 7,H
        JR NZ,MK4
        LD A,H
        OR L
        JR NZ,MK5
MK4:    LD HL,1
MK5:    EX DE,HL                ; DE = price
        POP HL
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        EX (SP),HL              ; HL = &stock
        CALL RND                ; stock: 2-17, 12 more when cheap
        AND 15
        ADD A,2
        LD C,A
        LD A,D
        OR A
        JR NZ,MK6
        LD A,E
        CP (IY+0)
        JR NC,MK6
        LD A,C
        ADD A,12
        LD C,A
MK6:    LD (HL),C
        INC HL
        EX (SP),HL
        POP DE
        INC IY
        INC IY
        INC IY
        POP BC
        DJNZ MK1
        RET

; ---------------------------------------------------------------------------
; the commander.  TINIT: a new one, docked at system 0 of chart 0
TINIT:  LD HL,CMDR
        LD B,CMDLEN
TI0:    LD (HL),0
        INC HL
        DJNZ TI0
        LD HL,'F'+256*'H'
        LD (CMAGIC),HL
        LD A,100
        LD (CRED),A
        LD A,MAXFUEL
        LD (FUEL),A
        LD A,20
        LD (HOLDCAP),A
        LD A,3
        LD (NMISS),A
        JP GENCHART

; REFIT: what a station does for you on docking
REFIT:  LD A,255
        LD (FSH),A
        LD (ASH),A
        LD (ENERGY),A
        RET

SNAPSHOT:
        LD HL,CMDR
        LD DE,SNAP
        LD BC,CMDLEN
        LDIR
        RET

RESTORE:
        LD HL,SNAP
        LD DE,CMDR
        LD BC,CMDLEN
        LDIR
        JP GENCHART

; ADDCRED: credits += DE
ADDCRED:
        LD HL,(CRED)
        ADD HL,DE
        LD (CRED),HL
        RET NC
        LD HL,CRED+2
        INC (HL)
        RET

; SUBCRED: credits -= DE, carry (and no change) if there are not enough
SUBCRED:
        LD HL,(CRED)
        OR A
        SBC HL,DE
        LD A,(CRED+2)
        SBC A,0
        RET C
        LD (CRED),HL
        LD (CRED+2),A
        RET

; CREDNUM: the credits in decimal, then " CR"
CREDNUM:
        LD HL,(CRED)
        LD (NUMV),HL
        LD A,(CRED+2)
        LD (NUMV+2),A
        CALL TNUMV
        LD HL,S_CR
        JP TSTR

; ---------------------------------------------------------------------------
; DOCKED: the station's pages, until L (launch, no carry) or Q (carry)
DOCKED: XOR A
        LD (PAGE),A
        LD (GSEL),A
        LD H,A
        LD L,A
        LD (NOTE),HL
        LD A,(SELSYS)           ; nothing chosen: the nearest other system
        LD HL,CURSYS
        CP (HL)
        JR NZ,DD1
        LD A,255
        LD (BEST),A
        LD C,0
DD0:    LD A,(CURSYS)
        CP C
        JR Z,DD0A
        LD A,C
        PUSH BC
        CALL SDIST
        POP BC
        LD HL,BEST
        CP (HL)
        JR NC,DD0A
        LD (HL),A
        LD A,C
        LD (SELSYS),A
DD0A:   INC C
        LD A,C
        CP NSYS
        JR C,DD0
DD1:    CALL CLS
        LD A,(PAGE)
        OR A
        CALL Z,PSTATUS
        LD A,(PAGE)
        DEC A
        CALL Z,PMARKET
        LD A,(PAGE)
        CP 2
        CALL Z,PCHART
        LD A,(PAGE)
        CP 3
        CALL Z,PEQUIP
        LD HL,(NOTE)
        LD A,H
        OR L
        JR Z,DD2
        LD BC,20*256+1
        CALL TAT
DD2:    CALL WAITKEY
DD3:    CALL GETK
        OR A
        JR Z,DD3
        LD HL,0
        LD (NOTE),HL
        CP 'l'
        RET Z                   ; (no carry: CP of equal)
        CP 'q'
        SCF
        RET Z
        LD C,A
        SUB '1'
        CP 4
        JR NC,DD4
        LD (PAGE),A
        XOR A
        LD (GSEL),A
        JR DD1
DD4:    LD A,(PAGE)
        LD B,A
        LD A,C
        DEC B
        JP M,DD5
        CALL Z,MKEY
        DEC B
        CALL Z,CKEY
        DEC B
        CALL Z,EKEY
        JR DD1
DD5:    CP 'f'
        CALL Z,REFUEL
        CP 's'
        CALL Z,CSAVE
        JR DD1

; MKEY, CKEY, EKEY are called with A = the key, B = 0; they keep B

; ---------------------------------------------------------------------------
; status page
PSTATUS:
        LD HL,S_DOCK
        LD A,(CURSYS)
        CALL TTITLE
        LD A,(CURSYS)
        LD B,2
        CALL SYSINFO
        LD HL,T_STATUS
        CALL TPAGE
        LD BC,6*256+12
        CALL TXY
        CALL CREDNUM
        LD BC,7*256+12
        CALL TXY
        LD A,(FUEL)
        CALL TFUEL
        LD HL,S_LY
        CALL TSTR
        LD BC,8*256+12
        CALL TXY
        CALL TCARGO
        LD BC,9*256+12          ; rank: by kills
        CALL TXY
        LD DE,RKMIN
        LD C,0
PS1:    LD A,(DE)
        LD L,A
        INC DE
        LD A,(DE)
        LD H,A
        INC DE
        PUSH DE
        EX DE,HL                ; DE = the kills this rank needs
        LD HL,(KILLS)
        OR A
        SBC HL,DE
        POP DE
        JR C,PS2
        INC C
        LD A,C
        CP 5
        JR C,PS1
PS2:    LD A,C
        LD HL,RANKS
        CALL LISTSTR
        CALL TSTR
        LD BC,10*256+12
        CALL TXY
        LD HL,(KILLS)
        CALL TNUM
        LD BC,11*256+12
        CALL TXY
        CALL LEGALSTR
        CALL TSTR
        LD BC,12*256+12
        CALL TXY
        LD A,(NMISS)
        LD L,A
        LD H,0
        CALL TNUM
        LD B,13                 ; fitted: one a row
        LD C,1
PS3:    LD A,(EQF)
        AND C
        JR Z,PS4
        PUSH BC
        LD C,12
        CALL TXY
        POP BC
        PUSH BC
        LD A,C                  ; bit -> its equipment number (1-5)
        LD B,0
PS3A:   INC B
        RRCA
        JR NC,PS3A
        LD A,B
        LD HL,EQNAMES
        CALL LISTSTR
        CALL TSTR
        POP BC
        INC B
PS4:    SLA C
        LD A,C
        CP 32
        JR C,PS3
        LD A,B
        CP 13
        RET NZ
        LD C,12
        LD HL,S_NONE
        JP TAT

; TCARGO: "n OF cap T"
TCARGO: LD A,(CARGO)
        LD L,A
        LD H,0
        CALL TNUM
        LD HL,S_OF
        CALL TSTR
        LD A,(HOLDCAP)
        LD L,A
        LD H,0
        CALL TNUM
        LD HL,S_T
        JP TSTR

; SYSINFO: economy, government and tech of system A from row B
SYSINFO:
        PUSH AF
        LD C,1
        LD HL,S_ECON
        CALL TAT
        POP AF
        LD E,A
        LD D,0
        PUSH DE
        PUSH BC
        LD HL,SYSE
        ADD HL,DE
        LD A,(HL)
        LD HL,NAMES
        CALL LISTSTR
        CALL TSTR
        POP BC
        INC B
        PUSH BC
        LD HL,S_GOV
        CALL TAT
        POP BC
        POP DE
        PUSH DE
        PUSH BC
        LD HL,SYSG
        ADD HL,DE
        LD A,(HL)
        ADD A,8
        LD HL,NAMES
        CALL LISTSTR
        CALL TSTR
        POP BC
        INC B
        LD HL,S_TECH
        CALL TAT
        POP DE
        LD HL,SYST
        ADD HL,DE
        LD L,(HL)
        LD H,0
        JP TNUM

; REFUEL: fill the tank at 1 credit a tenth of a light year
REFUEL: PUSH AF
        LD A,(FUEL)
        LD C,A
        LD A,MAXFUEL
        SUB C
        JR Z,RF9
        LD E,A                  ; as much as the credits buy
        LD D,0
RF1:    PUSH DE
        CALL SUBCRED
        POP DE
        JR NC,RF2
        DEC E
        JR NZ,RF1
        JR RF9
RF2:    LD A,(FUEL)
        ADD A,E
        LD (FUEL),A
RF9:    POP AF
        RET

; ---------------------------------------------------------------------------
; market page
PMARKET:
        LD A,NGOODS
        LD (GMAX),A
        LD HL,S_MKT
        LD A,(CURSYS)
        CALL TTITLE
        LD HL,T_MARKET
        CALL TPAGE
        LD B,3
        LD C,0                  ; good
PM1:    PUSH BC
        LD HL,GSEL
        LD A,C
        CP (HL)
        LD A,' '
        JR NZ,PM2
        LD A,'>'
PM2:    LD C,0
        CALL TXY
        CALL TCH
        LD A,' '
        CALL TCH
        POP BC
        PUSH BC
        LD A,C
        LD HL,GNAMES
        CALL LISTSTR
        CALL TSTR
        LD A,15
        CALL TPAD
        POP BC
        PUSH BC
        LD L,C
        LD H,0
        ADD HL,HL
        LD DE,PRICE
        ADD HL,DE
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        CALL TNUM
        LD A,21
        CALL TPAD
        POP BC
        PUSH BC
        LD HL,STOCK
        CALL TBYTEAT
        LD A,27
        CALL TPAD
        POP BC
        PUSH BC
        LD HL,HELD
        CALL TBYTEAT
        POP BC
        INC B
        INC C
        LD A,C
        CP NGOODS
        JR C,PM1
        LD BC,16*256+1
        LD HL,S_CRED
        CALL TAT
        CALL CREDNUM
        LD BC,17*256+1
        LD HL,S_CARGO
        CALL TAT
        JP TCARGO

; TBYTEAT: the byte at HL + C in decimal
TBYTEAT:  LD B,0
        ADD HL,BC
        LD L,(HL)
        LD H,0
        JP TNUM

; MKEY: S X choose, B buy, N sell
MKEY:   PUSH BC
        CALL MK
        POP BC
        RET
MK:     CALL SELKEY
        RET Z
        LD C,A
        LD A,(GSEL)
        LD E,A
        LD D,0
        LD HL,PRICE
        ADD HL,DE
        ADD HL,DE
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        LD A,C
        PUSH HL
        LD HL,STOCK
        ADD HL,DE
        PUSH HL
        LD HL,HELD
        ADD HL,DE
        POP BC                  ; BC = &stock, HL = &held
        POP DE                  ; DE = price
        CP 'b'
        JR NZ,MK8
        ; buy one tonne
        LD A,(BC)
        OR A
        RET Z
        LD A,(HOLDCAP)
        PUSH HL
        LD HL,CARGO
        CP (HL)
        POP HL
        RET Z
        RET C
        PUSH HL
        PUSH BC
        CALL SUBCRED
        POP BC
        POP HL
        LD A,N_CASH-NOTES
        JP C,SETNOTE
        LD A,(BC)
        DEC A
        LD (BC),A
        INC (HL)
        LD HL,CARGO
        INC (HL)
        RET
MK8:    CP 'n'
        RET NZ
        ; sell one tonne
        LD A,(HL)
        OR A
        RET Z
        DEC (HL)
        LD A,(BC)
        INC A
        LD (BC),A
        LD HL,CARGO
        DEC (HL)
        JP ADDCRED

; SELKEY: A = key: S and X move GSEL within 0 to the page's count - 1
; (GMAX); Z if it was one of them
SELKEY: CP 's'
        JR NZ,SK1
        LD A,(GSEL)
        OR A
        JR Z,SK0
        DEC A
        LD (GSEL),A
SK0:    XOR A
        RET
SK1:    CP 'x'
        RET NZ
        LD A,(GSEL)
        INC A
        LD HL,GMAX
        CP (HL)
        JR NC,SK0
        LD (GSEL),A
        XOR A
        RET

; SETNOTE: A = offset of a note in NOTES: shown under the page
SETNOTE:
        LD E,A
        LD D,0
        LD HL,NOTES
        ADD HL,DE
        LD (NOTE),HL
        RET

; ---------------------------------------------------------------------------
; chart page: the systems on a grid of 32 x 16 cells (8 chart units each):
; + in range, . out of range, * here; the chosen system in inverse
PCHART: LD HL,S_CHART
        LD A,255
        CALL TTITLE
        LD A,(CHART)
        INC A
        LD L,A
        LD H,0
        LD A,$80
        LD (TINV),A
        CALL TNUM
        XOR A
        LD (TINV),A
        LD C,0
PC1:    PUSH BC
        LD A,C
        CALL SDIST
        LD HL,FUEL
        CP (HL)
        LD D,'+'
        JR C,PC2
        JR Z,PC2
        LD D,'.'
PC2:    POP BC
        PUSH BC
        LD A,(CURSYS)
        CP C
        JR NZ,PC3
        LD D,'*'
PC3:    LD A,(SELSYS)
        CP C
        JR NZ,PC4
        SET 7,D
PC4:    LD B,0
        LD HL,SYSY
        ADD HL,BC
        LD A,(HL)
        RRCA
        RRCA
        RRCA
        AND 15
        INC A
        PUSH AF
        LD HL,SYSX
        ADD HL,BC
        LD A,(HL)
        RRCA
        RRCA
        RRCA
        AND 31
        LD C,A
        POP AF
        LD B,A
        CALL TXY
        LD HL,(TPOS)
        LD A,(HL)
        CP '*'                  ; here wins a shared cell, then chosen
        JR Z,PC5
        BIT 7,A
        JR NZ,PC5
        LD (HL),D
PC5:    POP BC
        INC C
        LD A,C
        CP NSYS
        JR C,PC1
        LD HL,T_CHART
        CALL TPAGE
        LD BC,18*256+11
        CALL TXY
        LD A,(SELSYS)
        CALL SYSNAME
        LD BC,19*256+11
        CALL TXY
        LD A,(SELSYS)
        CALL SDIST
        PUSH AF
        CALL TFUEL
        LD HL,S_LY
        CALL TSTR
        POP AF
        LD HL,FUEL
        CP (HL)
        JR Z,PC6
        JR C,PC6
        LD HL,S_OUT
        CALL TSTR
PC6:    LD A,(SELSYS)
        LD B,20
        JP SYSINFO

; CKEY: 5 6 7 8 move the choice to the nearest system that way
CKEY:   PUSH BC
        CALL CK
        POP BC
        RET
CK:     LD BC,$FF00             ; B = dx, C = dy
        CP '5'
        JR Z,CK1
        LD B,1
        CP '8'
        JR Z,CK1
        LD BC,$0001
        CP '6'
        JR Z,CK1
        LD C,$FF
        CP '7'
        RET NZ
CK1:    LD (CKD),BC
        LD HL,$7FFF
        LD (BEST),HL
        LD A,(SELSYS)
        LD (CKS),A
        LD C,0
CK2:    PUSH BC
        LD A,(CKS)              ; DE = x - xsel, HL = y - ysel
        LD HL,SYSX
        CALL CKDIFF
        PUSH DE
        LD A,(CKS)
        LD HL,SYSY
        CALL CKDIFF
        EX DE,HL
        POP DE
        LD A,(CKD+1)            ; along the way: HL, across: DE
        OR A
        JR Z,CK3
        EX DE,HL
        BIT 7,A
        CALL NZ,NEGHL
        JR CK4
CK3:    LD A,(CKD)
        BIT 7,A
        CALL NZ,NEGHL
CK4:    BIT 7,H
        JR NZ,CK9
        LD A,H
        OR L
        JR Z,CK9
        EX DE,HL                ; score: along + 2 * |across|
        CALL ABSHL
        ADD HL,HL
        ADD HL,DE
        LD DE,(BEST)
        OR A
        SBC HL,DE
        JR NC,CK9
        ADD HL,DE
        LD (BEST),HL
        POP BC
        PUSH BC
        LD A,C
        LD (SELSYS),A
CK9:    POP BC
        INC C
        LD A,C
        CP NSYS
        JR C,CK2
        RET
; CKDIFF: DE = table[C] - table[A]
CKDIFF: PUSH HL
        LD E,A
        LD D,0
        ADD HL,DE
        LD E,(HL)
        POP HL
        LD B,0
        ADD HL,BC
        LD A,(HL)
        SUB E
        LD E,A
        SBC A,A
        LD D,A
        RET

; ---------------------------------------------------------------------------
; equipment page: what this station sells, by its tech level
PEQUIP: LD A,6
        LD (GMAX),A
        LD HL,S_EQAT
        LD A,(CURSYS)
        CALL TTITLE
        LD HL,T_EQUIP
        CALL TPAGE
        LD BC,1*256+12
        CALL TXY
        CALL TECHHERE
        LD L,A
        LD H,0
        CALL TNUM
        LD B,3
        LD C,0
PE1:    PUSH BC
        LD HL,GSEL
        LD A,C
        CP (HL)
        LD A,' '
        JR NZ,PE2
        LD A,'>'
PE2:    LD C,0
        CALL TXY
        CALL TCH
        LD A,' '
        CALL TCH
        POP BC
        PUSH BC
        LD A,C
        LD HL,EQNAMES
        CALL LISTSTR
        CALL TSTR
        LD A,18
        CALL TPAD
        POP BC
        PUSH BC
        CALL EQPTR
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        CALL TNUM
        LD A,24
        CALL TPAD
        POP BC
        PUSH BC
        LD A,C
        OR A
        JR NZ,PE3
        LD HL,S_HAVE            ; missiles: how many
        CALL TSTR
        LD A,(NMISS)
        LD L,A
        LD H,0
        CALL TNUM
        JR PE5
PE3:    CALL EQBIT
        LD HL,EQF
        AND (HL)
        LD HL,S_FITTED
        JR NZ,PE4
        POP BC
        PUSH BC
        CALL EQPTR
        INC HL
        INC HL
        CALL TECHHERE
        CP (HL)
        JR NC,PE5
        LD A,(HL)
        PUSH AF
        LD HL,S_NEEDS
        CALL TSTR
        POP AF
        LD L,A
        LD H,0
        CALL TNUM
        JR PE5
PE4:    CALL TSTR
PE5:    POP BC
        INC B
        INC C
        LD A,C
        CP 6
        JP C,PE1
        LD BC,10*256+1
        LD HL,S_CRED
        CALL TAT
        JP CREDNUM

; EQPTR: C = equipment number -> HL = its EQTAB entry (price, tech)
EQPTR:  LD L,C
        LD H,0
        ADD HL,HL
        ADD HL,HL
        LD DE,EQTAB
        ADD HL,DE
        RET

; EQBIT: C = equipment number 1-5 -> A = its bit in EQF
EQBIT:  LD B,C
        LD A,1
EB1:    DEC B
        RET Z
        ADD A,A
        JR EB1

; TECHHERE: A = the tech level of CURSYS
TECHHERE:
        PUSH HL
        PUSH DE
        LD A,(CURSYS)
        LD E,A
        LD D,0
        LD HL,SYST
        ADD HL,DE
        LD A,(HL)
        POP DE
        POP HL
        RET

; EKEY: S X choose, B buy
EKEY:   PUSH BC
        CALL EK
        POP BC
        RET
EK:     CALL SELKEY
        RET Z
        CP 'b'
        RET NZ
        LD A,(GSEL)
        LD C,A
        CALL EQPTR
        LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL
        CALL TECHHERE
        CP (HL)
        LD A,N_TECH-NOTES
        JP C,SETNOTE
        LD A,C
        OR A
        JR NZ,EK2
        LD A,(NMISS)            ; missiles: four at most
        CP 4
        LD A,N_RACK-NOTES
        JP NC,SETNOTE
        JR EK3
EK2:    CALL EQBIT
        LD HL,EQF
        AND (HL)
        LD A,N_HAVE-NOTES
        JP NZ,SETNOTE
EK3:    PUSH BC
        CALL SUBCRED
        POP BC
        LD A,N_CASH-NOTES
        JP C,SETNOTE
        LD A,C
        OR A
        JR NZ,EK4
        LD HL,NMISS
        INC (HL)
        JR EK9
EK4:    CALL EQBIT
        LD HL,EQF
        OR (HL)
        LD (HL),A
        LD A,C
        CP 1
        JR NZ,EK9
        LD A,35                 ; the large cargo bay
        LD (HOLDCAP),A
EK9:    LD A,N_FIT-NOTES
        JP SETNOTE

; ---------------------------------------------------------------------------
SYLT:   DB "KAVEORANTILUMOSEDARIONELBAZUNOFIARISTEYA"
        DB "HONEUSRAMEOLKIPAENSAUREX"
; goods: base price, change per economy step, chance mask
GTAB:   DB 20,-2,3, 34,-3,7, 26,-1,7, 48,-3,15, 22,-2,3, 70,5,15
        DB 30,-2,7, 44,3,7, 84,6,15, 110,8,15, 96,6,31, 180,-8,63
GNAMES: DB "GRAIN",0,"FRUIT",0,"TEXTILES",0,"SPIRITS",0,"TIMBER",0
        DB "MEDICINE",0,"ORE",0,"ALLOYS",0,"MACHINERY",0,"ELECTRONICS",0
        DB "WEAPONS",0,"GEMSTONES",0
; economies 0-7 (industry to farming) then governments 0-7
NAMES:  DB "FORGE WORLD",0,"FACTORY WORLD",0,"MINING WORLD",0
        DB "MIXED ECONOMY",0,"TRADE HUB",0,"FRONTIER",0,"FARM WORLD",0
        DB "GARDEN WORLD",0
        DB "LAWLESS",0,"CLAN RULE",0,"CARTEL",0,"JUNTA",0,"THEOCRACY",0
        DB "GUILD COUNCIL",0,"REPUBLIC",0,"FEDERATION",0
RANKS:  DB "ROOKIE",0,"PILOT",0,"HUNTER",0,"VETERAN",0,"ACE",0,"LEGEND",0
RKMIN:  DW 4,16,48,128,512
; equipment: price, tech level
EQTAB:  DW 30,1, 400,2, 1000,5, 1500,6, 600,4, 5000,7
EQNAMES: DB "MISSILE",0,"LARGE CARGO BAY",0,"BEAM LASER",0
        DB "ENERGY UNIT",0,"ECM SYSTEM",0,"GALACTIC DRIVE",0
S_DOCK: DB "DOCKED AT ",0
S_MKT:  DB "MARKET AT ",0
S_EQAT: DB "EQUIPMENT AT ",0
S_CHART: DB "CHART ",0
S_ECON: DB "ECONOMY    ",0
S_GOV:  DB "GOVERNMENT ",0
S_TECH: DB "TECH LEVEL ",0
S_CRED: DB "CREDITS  ",0
S_CARGO: DB "CARGO    ",0
S_CR:   DB " CR",0
S_LY:   DB " LY",0
S_OF:   DB " OF ",0
S_T:    DB " T",0
S_NONE: DB "NOTHING EXTRA",0
S_HAVE: DB "HAVE ",0
S_FITTED: DB "FITTED",0
S_NEEDS: DB "TECH ",0
S_OUT:  DB "  OUT OF RANGE",0
NOTES:
N_TECH: DB "NOT SOLD AT THIS TECH LEVEL",0
N_RACK: DB "THE MISSILE RACK IS FULL",0
N_HAVE: DB "ALREADY FITTED",0
N_CASH: DB "NOT ENOUGH CREDITS",0
N_FIT:  DB "FITTED",0
N_SAVED: DB "COMMANDER SAVED TO TAPE",0
T_STATUS:
        DB 6,1,"CREDITS",0
        DB 7,1,"FUEL",0
        DB 8,1,"CARGO",0
        DB 9,1,"RANK",0
        DB 10,1,"KILLS",0
        DB 11,1,"LEGAL",0
        DB 12,1,"MISSILES",0
        DB 13,1,"FITTED",0
        DB 21,0,"1 STATUS  2 MARKET  3 CHART",0
        DB 22,0,"4 EQUIP   F REFUEL  S SAVE",0
        DB 23,0,"L LAUNCH  Q QUIT",0
        DB 255
T_MARKET:
        DB 2,2,"GOODS",0
        DB 2,15,"PRICE",0
        DB 2,21,"STOCK",0
        DB 2,27,"HELD",0
        DB 22,0,"S X CHOOSE  B BUY  N SELL",0
T_PAGES:
        DB 23,0,"1 2 3 4 PAGES   L LAUNCH",0
        DB 255
T_CHART:
        DB 18,1,"CHOSEN",0
        DB 19,1,"DISTANCE",0
        DB 17,0,"5 6 7 8 CHOOSE   H JUMPS THERE",0
        DB 23,0,"1 2 3 4 PAGES   L LAUNCH",0
        DB 255
T_EQUIP:
        DB 1,1,"TECH LEVEL",0
        DB 22,0,"S X CHOOSE  B BUY",0
        DB 23,0,"1 2 3 4 PAGES   L LAUNCH",0
        DB 255
T_TITLE:
        DB 2,9,"F A R H A U L",0
        DB 4,1,"TRADING AND COMBAT AMONG THE",0
        DB 5,13,"STARS",0
        DB 8,3,"N  NEW COMMANDER",0
        DB 9,3,"L  LOAD A COMMANDER FROM TAPE",0
        DB 10,3,"Q  BACK TO FORTH",0
        DB 13,1,"FLYING",0
        DB 14,2,"K L  ROLL     S X  PITCH",0
        DB 15,2,"SPACE FASTER  V  SLOWER",0
        DB 16,2,"A  FIRE  M  MISSILE  E  ECM",0
        DB 17,2,"H  JUMP  G  GALACTIC JUMP",0
        DB 18,2,"SHIFT AND Q  BACK TO FORTH",0
        DB 20,1,"DOCK BY FLYING INTO THE SLOT,",0
        DB 21,1,"NOSE FIRST, WITH THE SLOT LEVEL",0
        DB 255
T_DEAD: DB 8,2,"YOUR SHIP HAS BEEN DESTROYED",0
        DB 11,2,"PRESS A KEY. THE COMMANDER",0
        DB 12,2,"FLIES AGAIN AS LAST DOCKED.",0
        DB 255
