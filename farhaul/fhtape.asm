; ===========================================================================
; FHTAPE - Farhaul on the Ace: the commander on tape, and the beeper.
; Included by farhaul.asm.  Original work (MIT).
;
; The commander is saved as an ordinary Ace "bytes" file named FARHAUL
; (a 25-byte header block, then the data block), at the stock ROM's pulse
; timings, so it is a normal tape file.  The pulse code follows SYNTON's
; own tape routines (src/kernel.asm), which the 8K SYNTON ROM has no
; BSAVE for: the game writes and reads the file itself on both ROMs.
; ===========================================================================

PILOT_N EQU 75                  ; delay units (about 26 T each, plus about
SYNC1_N EQU 21                  ; 60 T a pulse): the stock durations are
SYNC2_N EQU 28                  ; 2011 / 601 / 791 / 801 / 1591 / 917 /
BIT0_N  EQU 28                  ; 1083 T
BIT1_N  EQU 59
TAIL_N  EQU 33
MARK_N  EQU 39
PILOT_MIN EQU 30                ; read side: loop units

; CSAVE: S on the status page writes the commander to tape
CSAVE:  PUSH AF
        LD BC,20*256+1
        LD HL,S_SAVING
        CALL TAT
        LD HL,THDR              ; the header: bytes file FARHAUL
        LD (HL),32
        INC HL
        LD DE,S_FNAME
        EX DE,HL
        LD BC,10
        LDIR
        EX DE,HL
        LD (HL),CMDLEN
        INC HL
        LD (HL),0
        INC HL
        LD (HL),CMDR%256
        INC HL
        LD (HL),CMDR/256
        INC HL
        LD B,10
CV1X:    LD (HL),' '
        INC HL
        DJNZ CV1X
        DI
        XOR A
        LD (TLVL),A
        LD HL,8192
        LD DE,THDR
        LD BC,25
        XOR A
        CALL TBLOCK
        LD HL,1024
        LD DE,CMDR
        LD BC,CMDLEN
        LD A,$FF
        CALL TBLOCK
        LD HL,TAIL_N
        CALL TPULSE
        LD HL,MARK_N
        CALL TPULSE
        EI
        LD A,N_SAVED-NOTES
        CALL SETNOTE
        POP AF
        RET

; TBLOCK: HL pilot pulses, then the marker A and BC bytes from DE with
; their XOR
TBLOCK: PUSH AF
        PUSH DE
        PUSH BC
TB1:    PUSH HL
        LD HL,PILOT_N
        CALL TPULSE
        POP HL
        DEC HL
        LD A,H
        OR L
        JR NZ,TB1
        LD HL,SYNC1_N
        CALL TPULSE
        LD HL,SYNC2_N
        CALL TPULSE
        POP BC
        POP HL
        POP AF
        PUSH HL
        PUSH BC
        CALL TWBYTE
        POP BC
        POP HL
        XOR A
        LD (TSUM),A
TB2:    LD A,B
        OR C
        JR Z,TB3
        LD A,(HL)
        PUSH HL
        PUSH BC
        LD D,A
        LD A,(TSUM)
        XOR D
        LD (TSUM),A
        LD A,D
        CALL TWBYTE
        POP BC
        POP HL
        INC HL
        DEC BC
        JR TB2
TB3:    LD A,(TSUM)
; TWBYTE: A, most significant bit first, two equal pulses a bit
TWBYTE: LD (TBYTE),A
        LD A,8
        LD (TBITS),A
TW1:    LD A,(TBYTE)
        SLA A
        LD (TBYTE),A
        LD HL,BIT0_N
        JR NC,TW2
        LD HL,BIT1_N
TW2:    PUSH HL
        CALL TPULSE
        POP HL
        ; the second half carries the loop's bookkeeping: trim it (more
        ; on the last bit, which carries the next byte's setup too)
        LD DE,2
        LD A,(TBITS)
        CP 1
        JR NZ,TW3
        LD DE,9
TW3:    OR A
        SBC HL,DE
        CALL TPULSE
        LD A,(TBITS)
        DEC A
        LD (TBITS),A
        JR NZ,TW1
        RET

; TPULSE: HL = delay units: toggle the tape output and hold it
TPULSE: LD A,(TLVL)
        XOR $08
        LD (TLVL),A
        LD B,A
        LD C,$FE
        OUT (C),A
TQ1:    DEC HL
        LD A,H
        OR L
        JR NZ,TQ1
        RET

; ---------------------------------------------------------------------------
; CLOAD: read a FARHAUL commander from tape; carry if stopped (SPACE)
CLOAD:  CALL CLS
        LD HL,T_LOAD
        CALL TPAGE
        CALL WAITKEY
CLD1:    EI
        LD A,$7F                ; SPACE stops
        IN A,($FE)
        RRA
        JR C,CLK1
        SCF
        RET
CLK1:   DI
        CALL TBLKSTART
        JR C,CLD1                ; no tape yet
        CALL TRBYTE
        OR A
        JR NZ,CLD1               ; not a header
        LD HL,THDR
        LD BC,25
        CALL TRPAY
        JR NZ,CLD1
        LD HL,THDR              ; a bytes file called FARHAUL?
        LD A,(HL)
        CP 32
        JR NZ,CLD1
        INC HL
        LD DE,S_FNAME
        LD B,10
CLD2:    LD A,(DE)
        CP (HL)
        JR NZ,CLD1
        INC HL
        INC DE
        DJNZ CLD2
        LD A,(HL)
        CP CMDLEN
        JR NZ,CLD1
        CALL TBLKSTART
        JR C,CLD9
        CALL TRBYTE
        INC A
        JR NZ,CLD9               ; not a data block
        LD HL,TBUF
        LD BC,CMDLEN
        CALL TRPAY
        JR NZ,CLD9
        LD HL,(TBUF)
        LD DE,'F'+256*'H'
        OR A
        SBC HL,DE
        JR NZ,CLD9
        EI
        LD HL,TBUF
        LD DE,CMDR
        LD BC,CMDLEN
        LDIR
        LD A,(CHART)            ; keep it in range
        AND 3
        LD (CHART),A
        LD A,(CURSYS)
        AND NSYS-1
        LD (CURSYS),A
        LD A,(SELSYS)
        AND NSYS-1
        LD (SELSYS),A
        CALL GENCHART
        OR A
        RET
CLD9:    EI
        LD BC,20*256+3
        LD HL,S_TAPEERR
        CALL TAT
        JP CLD1

; TRPAY: BC bytes to HL, then the XOR: Z if it matches
TRPAY:  XOR A
        LD (TSUM),A
TRP1:   PUSH HL
        PUSH BC
        CALL TRBYTE
        POP BC
        POP HL
        LD (HL),A
        INC HL
        LD D,A
        LD A,(TSUM)
        XOR D
        LD (TSUM),A
        DEC BC
        LD A,B
        OR C
        JR NZ,TRP1
        CALL TRBYTE
        LD D,A
        LD A,(TSUM)
        CP D
        RET

; TBLKSTART: wait out a leader and its two sync pulses; carry if no tape
TBLKSTART:
        LD BC,$7FFE
        IN A,(C)
        AND $20
        LD (TPREV),A
        CALL TEDGE
        RET C
TK1:    CALL TMEAS
        LD A,H
        OR L
        SCF
        RET Z
        LD A,H
        OR A
        JR NZ,TK2               ; > 255 units: a leader pulse
        LD A,L
        CP PILOT_MIN
        JR C,TK1
TK2:    CALL TMEAS
        LD A,H
        OR A
        JR NZ,TK2
        LD A,L
        CP PILOT_MIN
        JR NC,TK2
        CALL TMEAS              ; that was sync 1: now sync 2
        OR A
        RET

; TEDGE: wait for the next edge (carry if none for a 16-bit count)
TEDGE:  LD A,(TPREV)
        LD D,A
        LD BC,$7FFE
        LD HL,0
TX1:    INC HL
        LD A,H
        OR L
        SCF
        RET Z
        IN A,(C)
        AND $20
        CP D
        JR Z,TX1
        LD (TPREV),A
        OR A
        RET

; TMEAS: HL = the length of the pulse from the last edge, in loop units
; (0 if none)
TMEAS:  LD A,(TPREV)
        LD D,A
        LD BC,$7FFE
        LD HL,0
TW9:    INC HL
        LD A,H
        OR L
        RET Z
        IN A,(C)
        AND $20
        CP D
        JR Z,TW9
        LD (TPREV),A
        RET

; TRBYTE: A = a byte; each bit is two pulses, measured in one go
TRBYTE: LD E,8
TY1:    PUSH DE
        LD A,(TPREV)
        LD D,A
        LD BC,$7FFE
        LD HL,0
        LD E,2
TY2:    INC HL
        IN A,(C)
        AND $20
        CP D
        JR Z,TY2
        LD (TPREV),A
        LD D,A
        DEC E
        JR NZ,TY2
        POP DE
        LD A,H                  ; short (0) about 28 units, long about 54
        OR A
        SCF
        JR NZ,TY3
        LD A,L
        CP 41
        CCF
TY3:    LD A,(TBYTE)
        RLA
        LD (TBYTE),A
        DEC E
        JR NZ,TY1
        RET

; ---------------------------------------------------------------------------
; the beeper: every IN from port $FE pushes the speaker in, every OUT
; pushes it out.  TONE: C = half period (loop count), DE = half cycles.
TONE:   IN A,($FE)
        LD B,C
TZ1:    DJNZ TZ1
        OUT ($FE),A
        LD B,C
TZ2:    DJNZ TZ2
        DEC DE
        LD A,D
        OR E
        JR NZ,TONE
        RET

; SWEEP: C = first half period, B = steps, H = half cycles a step,
; L = added to the half period each step
SWEEP:  PUSH BC
        PUSH HL
        LD E,H
        LD D,0
        CALL TONE
        POP HL
        POP BC
        LD A,C
        ADD A,L
        LD C,A
        DJNZ SWEEP
        RET

SND_LASER:
        LD BC,8*256+16
        LD HL,8*256+6
        JR SWEEP
SND_MISS:
        LD BC,10*256+90
        LD HL,6*256+248
        JR SWEEP
SND_SCOOP:
        LD BC,6*256+60
        LD HL,8*256+248
        JR SWEEP
SND_HYPER:
        LD BC,60*256+130
        LD HL,12*256+254
        JR SWEEP
SND_DOCK:
        LD C,80
        LD DE,60
        CALL TONE
        LD C,50
        LD DE,90
        JR TONE
SND_ECM:
        LD B,12
SE3:    PUSH BC
        LD C,30
        LD DE,8
        CALL TONE
        LD C,70
        LD DE,4
        CALL TONE
        POP BC
        DJNZ SE3
        RET
SND_HIT:
        LD C,140
        LD DE,24
        JR TONE
; SND_BOOM: noise: random half periods
SND_BOOM:
        LD B,200
SB1:    PUSH BC
        CALL RND
        AND 127
        ADD A,20
        LD C,A
        LD DE,1
        CALL TONE
        POP BC
        DJNZ SB1
        RET

S_FNAME: DB "FARHAUL   "
S_SAVING: DB "SAVING...",0
S_TAPEERR: DB "TAPE ERROR: PLAY IT AGAIN",0
T_LOAD: DB 8,3,"LOAD A COMMANDER",0
        DB 10,3,"PLAY THE TAPE WITH THE",0
        DB 11,3,"FARHAUL FILE ON IT.",0
        DB 14,3,"SPACE  BACK TO THE TITLE",0
        DB 255
