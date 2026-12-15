; ---------------------------------------------------------------------------
; FHVARS - the game's RAM past the tape image (START clears it).
; Original work (MIT).

; the commander: saved to tape as it stands, CMDLEN bytes
CMDR:
CMAGIC: DS 2                    ; "FH"
CRED:   DS 3                    ; credits, 24 bits
CHART:  DS 1                    ; 0-3
CURSYS: DS 1                    ; the system we are at
SELSYS: DS 1                    ; the system chosen on the chart
FUEL:   DS 1                    ; tenths of a light year
CARGO:  DS 1                    ; tonnes held
HOLDCAP: DS 1                   ; 20, 35 with the large cargo bay
EQF:    DS 1                    ; fitted: 1 large cargo bay, 2 beam laser,
                                ; 4 energy unit, 8 ECM, 16 galactic drive
LEGAL:  DS 1                    ; 0-255: clean, offender (32), fugitive (96)
KILLS:  DS 2
NMISS:  DS 1
HELD:   DS 12                   ; tonnes of each good
CMDEND:
CMDLEN  EQU CMDEND-CMDR
SNAP:   DS CMDLEN               ; as last docked
TBUF:   DS CMDLEN               ; as read from tape

; the ship
FSH:    DS 1
ASH:    DS 1
ENERGY: DS 1
LCOOL:  DS 1
LFIRE:  DS 1
RCT:    DS 1
SPT:    DS 2
MSGT:   DS 1

; steering and combat scratch
TVW:    DS 24                   ; T, or a position and axes
T7:     DS 3
N7:     DS 3
S7:     DS 3
R7:     DS 3
TN:     DS 2
TS:     DS 2
TR:     DS 2
TDIST:  DS 2
THR:    DS 2
ALLOW:  DS 1
BEST:   DS 2
BESTZ:  DS 2
SGZ:    DS 2
SGA:    DS 2
MTG:    DS 1
SPAI:   DS 1

; the galaxy and the market
GSEED:  DS 2
GI:     DS 2
GR8:    DS 2
GJX:    DS 1
GJY:    DS 1
SYSX:   DS NSYS
SYSY:   DS NSYS
SYSE:   DS NSYS
SYSG:   DS NSYS
SYST:   DS NSYS
SYSN:   DS NSYS*4
MKE:    DS 1
PRICE:  DS NGOODS*2
STOCK:  DS NGOODS

; the docked pages and text
PAGE:   DS 1
GSEL:   DS 1
GMAX:   DS 1
NOTE:   DS 2
CKD:    DS 2
CKS:    DS 1
TPOS:   DS 2
TINV:   DS 1
NUMV:   DS 3

; tape
THDR:   DS 25
TLVL:   DS 1
TBYTE:  DS 1
TBITS:  DS 1
TSUM:   DS 1
TPREV:  DS 1
