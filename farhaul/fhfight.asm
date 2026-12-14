; ===========================================================================
; FHFIGHT - Farhaul on the Ace: combat, the other ships, arrivals, the
; dashboard and the scanner.  Included by farhaul.asm.  Original work (MIT).
;
; Steering works in the ship's own axes, as in Farhaul: with T the
; direction to the target, the ship rolls to bring T towards its roof and
; pitches its nose towards T, so it turns like a plane.
; ===========================================================================

; COMBAT: one frame of fighting
COMBAT: LD A,(LCOOL)            ; the laser cools down
        LD HL,DT
        SUB (HL)
        JR NC,CB1
        XOR A
CB1:    LD (LCOOL),A
        LD IX,OBJS
        LD B,MAXOBJ
CB2:    PUSH BC
        LD A,(IX+O_MDL+1)
        OR A
        JR Z,CB9
        LD A,(IX+O_EX)
        OR A
        JR NZ,CB9
        LD A,(IX+O_TM)          ; its laser timer, in ticks
        LD HL,DT
        SUB (HL)
        JR NC,CB3
        XOR A
CB3:    LD (IX+O_TM),A
        RES 0,(IX+O_FL)
        LD A,(IX+O_AI)
        CP AI_PIRATE
        CALL Z,AIPIR
        LD A,(IX+O_AI)
        CP AI_TRADER
        CALL Z,AITRAD
        LD A,(IX+O_AI)
        CP AI_POLICE
        CALL Z,AIPOL
        LD A,(IX+O_AI)
        CP AI_MISSILE
        CALL Z,AIMIS
        LD A,(IX+O_AI)
        CP AI_CAN
        CALL Z,AICAN
CB9:    LD DE,OSZ
        ADD IX,DE
        POP BC
        DJNZ CB2
        CALL RECHARGE
        JP SPAWN

; ---------------------------------------------------------------------------
; the player's laser: A held fires every 8 ticks and hits the nearest
; ship under the sights
PFIRE:  LD A,(LCOOL)
        OR A
        RET NZ
        LD A,8
        LD (LCOOL),A
        LD A,1
        LD (LFIRE),A
        CALL SND_LASER
        XOR A
        CALL SIGHT
        RET C
        LD A,(EQF)              ; 60 damage, 100 with the beam laser
        AND 2
        LD A,60
        JR Z,PF1
        LD A,100
PF1:    LD C,A
        LD A,(IX+O_EN)
        SUB C
        LD (IX+O_EN),A
        PUSH AF
        LD (IX+O_AG),1
        LD A,(IX+O_AI)
        CP AI_TRADER
        JR Z,PF2
        CP AI_POLICE
        JR NZ,PF3
PF2:    LD A,8
        CALL OFFEND
PF3:    POP AF
        JR C,PKILL
        RET NZ
        ; fall into PKILL

; PKILL: IX destroyed by the player: bounty or offence, the explosion,
; and perhaps a cargo canister
PKILL:  LD A,(IX+O_AI)
        CP AI_PIRATE
        JR NZ,PK2
        CALL RND                ; bounty: 30 to 61 credits
        AND 31
        ADD A,30
        PUSH AF
        LD E,A
        LD D,0
        CALL ADDCRED
        LD HL,(KILLS)
        INC HL
        LD (KILLS),HL
        LD HL,M_BOUNTY
        CALL MSG
        POP AF
        LD L,A
        LD H,0
        CALL TNUM
        JR PK3
PK2:    CP AI_TRADER
        JR Z,PK2A
        CP AI_POLICE
        JR NZ,PK3
PK2A:   LD A,32
        CALL OFFEND
PK3:    LD A,(IX+O_AI)
        PUSH AF
        CALL EXPLODE
        POP AF
        CP AI_PIRATE
        JR Z,PK4
        CP AI_TRADER
        RET NZ
PK4:    CALL RND
        AND 16
        RET Z
        ; a canister where the ship was
        PUSH IX
        POP HL
        LD DE,O_PX
        ADD HL,DE
        LD DE,TVW
        LD BC,6
        LDIR
        LD HL,M_CANISTER
        CALL OBJNEW
        RET C
        LD HL,TVW
        CALL SETPOS
        LD (IX+O_AI),AI_CAN
        LD (IX+O_ROT),3
        CALL RND                ; the good: 0-11
        AND 15
        CP 12
        JR C,PK5
        SUB 4
PK5:    LD (IX+O_CG),A
        RET

; OFFEND: A more on the player's legal record (to 255 at most)
OFFEND: LD HL,LEGAL
        ADD A,(HL)
        JR NC,OF1
        LD A,255
OF1:    LD (HL),A
        RET

; EXPLODE: IX starts to fly apart
EXPLODE:
        LD (IX+O_EX),1
        XOR A
        LD (IX+O_SPD),A
        LD (IX+O_ROT),A
        LD (IX+O_AI),A
        LD (IX+O_FL),A
        JP SND_BOOM

; SIGHT: A = 0 for the laser, 1 for a missile (allowance z / 4) -> IX =
; the nearest ship whose box the sights are on, carry if none
SIGHT:  LD (ALLOW),A
        LD HL,24000
        LD (BESTZ),HL
        LD HL,0
        LD (BEST),HL
        LD IX,OBJS+OSZ
        LD B,MAXOBJ-1
SG1:    PUSH BC
        LD A,(IX+O_MDL+1)
        OR A
        JR Z,SG9
        LD A,(IX+O_EX)
        OR A
        JR NZ,SG9
        LD L,(IX+O_PZ)
        LD H,(IX+O_PZ+1)
        LD DE,NEAR
        OR A
        SBC HL,DE
        JP M,SG9
        ADD HL,DE
        LD DE,(BESTZ)
        OR A
        SBC HL,DE
        JR NC,SG9               ; not nearer
        ADD HL,DE
        LD (SGZ),HL
        ; allowance: rad, plus z / 4 for a missile
        LD E,(IX+O_RAD)
        LD D,(IX+O_RAD+1)
        LD A,(ALLOW)
        OR A
        JR Z,SG2
        SRL H
        RR L
        SRL H
        RR L
        ADD HL,DE
        EX DE,HL
SG2:    LD (SGA),DE
        LD L,(IX+O_PX)
        LD H,(IX+O_PX+1)
        CALL ABSHL
        OR A
        SBC HL,DE
        JR NC,SG9
        LD L,(IX+O_PY)
        LD H,(IX+O_PY+1)
        CALL ABSHL
        LD DE,(SGA)
        OR A
        SBC HL,DE
        JR NC,SG9
        LD HL,(SGZ)
        LD (BESTZ),HL
        LD (BEST),IX
SG9:    LD DE,OSZ
        ADD IX,DE
        POP BC
        DJNZ SG1
        LD HL,(BEST)
        LD A,H
        OR L
        SCF
        RET Z
        PUSH HL
        POP IX
        OR A
        RET

; PMISSILE: M launches a missile at the ship nearest the sights
PMISSILE:
        PUSH BC
        CALL PMIS
        POP BC
        RET
PMIS:   LD A,(NMISS)
        OR A
        LD HL,M_NOMISS
        JP Z,MSG
        LD A,1
        CALL SIGHT
        LD HL,M_NOTGT
        JP C,MSG
        CALL SLOTNO
        LD (MTG),A
        LD HL,M_DART
        CALL OBJNEW
        RET C
        LD (IX+O_PY),$C4        ; y = -60
        LD (IX+O_PY+1),$FF
        LD (IX+O_PZ),120
        LD (IX+O_AI),AI_MISSILE
        LD A,(MTG)
        LD (IX+O_TG),A
        LD (IX+O_CG),1
        LD (IX+O_SPD),36
        LD HL,NMISS
        DEC (HL)
        CALL SND_MISS
        LD HL,M_AWAY
        JP MSG

; SLOTNO: IX -> A = its slot number
SLOTNO: PUSH IX
        POP HL
        LD DE,OBJS
        OR A
        SBC HL,DE
        LD DE,OSZ
        XOR A
SN1:    OR A
        SBC HL,DE
        RET C
        INC A
        JR SN1

; EMISSILE: IX launches a missile at the player
EMISSILE:
        PUSH IX
        PUSH IX
        POP HL
        LD DE,O_PX
        ADD HL,DE
        LD DE,TVW
        LD BC,24                ; position and axes
        LDIR
        LD HL,M_DART
        CALL OBJNEW
        JR C,EM9
        PUSH IX
        POP DE
        LD HL,O_PX
        ADD HL,DE
        EX DE,HL
        LD HL,TVW
        LD BC,24
        LDIR
        LD (IX+O_AI),AI_MISSILE
        LD (IX+O_TG),255
        LD (IX+O_SPD),29
        LD (IX+O_EN),1
        LD HL,M_INCOMING
        CALL MSG
EM9:    POP IX
        RET

; PECM: E blows up every missile aimed at the player
PECM:   PUSH BC
        CALL ECM
        POP BC
        RET
ECM:    LD A,(EQF)
        AND 8
        LD HL,M_NOECM
        JP Z,MSG
        LD A,(ENERGY)
        CP 40
        LD HL,M_LOWEN
        JP C,MSG
        SUB 32
        LD (ENERGY),A
        LD IX,OBJS
        LD B,MAXOBJ
EC1:    PUSH BC
        LD A,(IX+O_AI)
        CP AI_MISSILE
        JR NZ,EC2
        LD A,(IX+O_CG)
        OR A
        CALL Z,EXPLODE
EC2:    LD DE,OSZ
        ADD IX,DE
        POP BC
        DJNZ EC1
        CALL SND_ECM
        LD HL,M_ECM
        JP MSG

; HURT: A damage on the fore (C = 1) or aft (C = 0) shield; what the
; shield cannot take comes off the energy bank
HURT:   PUSH IX
        LD B,A
        LD HL,ASH
        DEC C
        JR NZ,HU1
        LD HL,FSH
HU1:    LD A,(HL)
        SUB B
        LD B,0
        JR NC,HU2
        NEG
        LD B,A
        XOR A
HU2:    LD (HL),A
        LD A,(ENERGY)
        SUB B
        JR C,HU3
        JR NZ,HU4
HU3:    XOR A
        LD HL,DEAD
        LD (HL),1
HU4:    LD (ENERGY),A
        CALL SND_HIT
        POP IX
        RET

; FOREAFT: C = 1 if IX is ahead (z >= 0), else 0
FOREAFT:
        LD C,1
        BIT 7,(IX+O_PZ+1)
        RET Z
        DEC C
        RET

; RECHARGE: energy a point every 7 ticks (3 with the energy unit), then
; the shields once the bank holds 32
RECHARGE:
        LD A,(DT)
        LD HL,RCT
        ADD A,(HL)
        LD (HL),A
        LD A,(EQF)
        AND 4
        LD C,7
        JR Z,RC1
        LD C,3
RC1:    LD A,(HL)
        SUB C
        RET C
        LD (HL),A
        LD A,(ENERGY)
        INC A
        JR Z,RC2
        LD (ENERGY),A
RC2:    LD A,(ENERGY)
        CP 32
        JR C,RC1
        LD A,(FSH)
        INC A
        JR Z,RC3
        LD (FSH),A
RC3:    LD A,(ASH)
        INC A
        JR Z,RC1
        LD (ASH),A
        JR RC1

; ---------------------------------------------------------------------------
; behaviours, IX = the ship

; pirates: close in, fire when lined up, now and then a missile
AIPIR:  CALL TPLAYER
        CALL STEER
        LD HL,(TDIST)
        LD DE,1400
        OR A
        SBC HL,DE
        LD A,19
        JR NC,AP1
        LD A,(IX+O_ROT)         ; too close: break away (pitch
        AND 9                   ; the other way)
        JR Z,AP0A
        LD A,(IX+O_ROT)
        XOR 9
        LD (IX+O_ROT),A
AP0A:   LD A,12
AP1:    LD (IX+O_SPD),A
        ; fire: ahead of it, within 8000, lined up to 1 in 8
        LD HL,(TN)
        BIT 7,H
        JR NZ,AP5
        LD A,H
        OR L
        JR Z,AP5
        LD HL,(TDIST)
        LD DE,8000
        OR A
        SBC HL,DE
        JR NC,AP5
        LD HL,(TN)
        CALL ASR3
        EX DE,HL                ; DE = tn / 8
        LD HL,(TS)
        CALL ABSHL
        OR A
        SBC HL,DE
        JR NC,AP5
        LD HL,(TR)
        CALL ABSHL
        OR A
        SBC HL,DE
        JR NC,AP5
        LD A,(IX+O_TM)
        OR A
        JR NZ,AP5
        LD (IX+O_TM),13         ; about 4 shots a second
        SET 0,(IX+O_FL)
        CALL FOREAFT
        LD A,16
        CALL HURT
AP5:    ; a missile, now and then, within 10000
        LD A,(IX+O_TG)
        OR A
        RET Z
        LD HL,(TDIST)
        LD DE,10000
        OR A
        SBC HL,DE
        RET NC
        CALL RND
        AND 127
        RET NZ
        DEC (IX+O_TG)
        JP EMISSILE

; traders keep going, unless the player has shot at them
AITRAD: LD A,(IX+O_AG)
        OR A
        JP NZ,AIPIR
        LD (IX+O_SPD),10
        LD (IX+O_ROT),0
        RET

; police leave the clean alone and hunt offenders
AIPOL:  LD A,(IX+O_AG)
        OR A
        JP NZ,AIPIR
        LD A,(LEGAL)
        CP 32
        JP NC,AIPIR
        LD (IX+O_SPD),12
        LD (IX+O_ROT),0
        RET

; missiles home on their target (O_TG = slot, 255 = the player)
AIMIS:  LD A,(IX+O_TG)
        CP 255
        JR Z,AM5
        LD HL,OBJS              ; the target's record
        LD DE,OSZ
        OR A
        JR Z,AM1
        LD B,A
AM0:    ADD HL,DE
        DJNZ AM0
AM1:    PUSH HL
        POP IY
        LD A,(IY+O_MDL+1)
        OR A
        JP Z,EXPLODE
        LD A,(IY+O_EX)
        OR A
        JP NZ,EXPLODE
        LD B,3                  ; T = target - missile
        LD HL,TVW
        PUSH IY
        PUSH IX
AM2:    LD E,(IY+O_PX)
        LD D,(IY+O_PX+1)
        LD A,E
        SUB (IX+O_PX)
        LD (HL),A
        INC HL
        LD A,D
        SBC A,(IX+O_PX+1)
        LD (HL),A
        INC HL
        INC IX
        INC IX
        INC IY
        INC IY
        DJNZ AM2
        POP IX
        POP IY
        PUSH IY
        CALL STEER
        POP IY
        LD L,(IY+O_RAD)         ; hit within its radius + 80
        LD H,(IY+O_RAD+1)
        LD DE,80
        ADD HL,DE
        LD DE,(TDIST)
        OR A
        SBC HL,DE
        RET C
        ; the target goes too
        LD A,(IX+O_CG)
        PUSH IX
        PUSH IY
        POP IX
        OR A
        JR Z,AM3
        CALL PKILL
        JR AM4
AM3:    CALL EXPLODE
AM4:    POP IX
        JP EXPLODE
AM5:    CALL TPLAYER
        CALL STEER
        LD HL,(TDIST)
        LD DE,160
        OR A
        SBC HL,DE
        RET NC
        CALL FOREAFT
        LD A,100
        CALL HURT
        JP EXPLODE

; canisters: scooped by flying into them, nose first
AICAN:  LD L,(IX+O_PZ)
        LD H,(IX+O_PZ+1)
        BIT 7,H
        RET NZ
        LD DE,300
        OR A
        SBC HL,DE
        RET NC
        LD L,(IX+O_PX)
        LD H,(IX+O_PX+1)
        CALL ABSHL
        LD DE,200
        OR A
        SBC HL,DE
        RET NC
        LD L,(IX+O_PY)
        LD H,(IX+O_PY+1)
        CALL ABSHL
        OR A
        SBC HL,DE
        RET NC
        LD A,(HOLDCAP)
        LD HL,CARGO
        CP (HL)
        JR Z,AC1
        JR C,AC1
        INC (HL)
        LD E,(IX+O_CG)
        LD D,0
        LD HL,HELD
        ADD HL,DE
        INC (HL)
        CALL SND_SCOOP
        LD HL,M_SCOOP
        CALL MSG
        JP OBJFREE
AC1:    LD HL,M_FULL
        CALL MSG
        JP OBJFREE

; ---------------------------------------------------------------------------
; steering

; TPLAYER: TVW = the direction from IX to the player (-position)
TPLAYER:
        LD HL,TVW
        LD B,3
        PUSH IX
TP1:    XOR A
        SUB (IX+O_PX)
        LD (HL),A
        INC HL
        LD A,0
        SBC A,(IX+O_PX+1)
        LD (HL),A
        INC HL
        INC IX
        INC IX
        DJNZ TP1
        POP IX
        RET

; STEER: turn IX towards TVW.  Leaves TDIST (the largest of |T|), TN, TS,
; TR (T along the nose, side and roof, 64 * |T7|) and O_ROT.
STEER:  ; T7 = TVW scaled to within +-63; TDIST = the largest |T|
        LD HL,0
        LD (TDIST),HL
        LD HL,TVW
        LD B,3
        LD DE,0                 ; OR of the sizes
ST7A:   PUSH BC
        LD A,(HL)
        INC HL
        PUSH HL
        LD H,(HL)
        LD L,A
        CALL ABSHL
        LD A,E
        OR L
        LD E,A
        LD A,D
        OR H
        LD D,A
        PUSH DE
        LD DE,(TDIST)
        OR A
        SBC HL,DE
        ADD HL,DE
        JR C,ST7B
        LD (TDIST),HL
ST7B:   POP DE
        POP HL
        INC HL
        POP BC
        DJNZ ST7A
        EX DE,HL
        CALL SHCOUNT            ; A = shifts
        LD (TSH),A
        LD HL,TVW
        LD DE,T7
        LD B,3
ST7C:   PUSH BC
        LD A,(HL)
        INC HL
        PUSH HL
        LD H,(HL)
        LD L,A
        LD A,(TSH)
        CALL SHN                ; (DE) = HL >> A, DE + 1
        POP HL
        INC HL
        POP BC
        DJNZ ST7C
        LD HL,(TDIST)           ; THR = 4 * the largest |T7|
        LD A,(TSH)
        OR A
        JR Z,ST7E
        LD B,A
ST7D:   SRL H
        RR L
        DJNZ ST7D
ST7E:   ADD HL,HL
        ADD HL,HL
        LD (THR),HL
        ; the ship's axes, 1.0 = 64
        LD BC,O_N
        LD DE,N7
        CALL GETV7
        LD BC,O_S
        LD DE,S7
        CALL GETV7
        LD BC,O_R
        LD DE,R7
        CALL GETV7
        LD HL,T7
        LD IY,N7
        CALL DOT3
        LD (TN),HL
        LD HL,T7
        LD IY,S7
        CALL DOT3
        LD (TS),HL
        LD HL,T7
        LD IY,R7
        CALL DOT3
        LD (TR),HL
        ; roll the roof towards the target
        LD C,0
        LD HL,(TS)
        CALL OVERTHR
        JR NC,SR1
        LD C,2
        LD A,(TS+1)
        BIT 7,A
        JR NZ,SR1
        LD C,16
SR1:    ; pitch the nose towards it (always up when it is behind)
        LD A,(TN+1)
        BIT 7,A
        JR NZ,SR2
        LD HL,(TR)
        CALL OVERTHR
        JR NC,SR3
        LD A,(TR+1)
        BIT 7,A
        JR Z,SR2
        SET 3,C
        JR SR3
SR2:    SET 0,C
SR3:    LD (IX+O_ROT),C
        RET

; OVERTHR: carry if |HL| > THR
OVERTHR:
        CALL ABSHL
        EX DE,HL
        LD HL,(THR)
        OR A
        SBC HL,DE
        RET

; GETV7: IX's vector at offset BC -> 3 bytes at DE, 1.0 = 64
GETV7:  PUSH IX
        POP HL
        ADD HL,BC
        LD B,3
GV1:    PUSH BC
        LD A,(HL)
        INC HL
        PUSH HL
        LD H,(HL)
        LD L,A
        PUSH DE
        CALL CVT7
        POP DE
        LD (DE),A
        INC DE
        POP HL
        INC HL
        POP BC
        DJNZ GV1
        RET

; ---------------------------------------------------------------------------
; SPAWN: now and then pirates (more where the law is weak) or a trader
SPAWN:  LD HL,(SPT)
        LD A,(DT)
        LD E,A
        LD D,0
        OR A
        SBC HL,DE
        LD (SPT),HL
        RET NC
SP0:    CALL RND
        LD L,A
        LD H,1
        LD DE,144
        ADD HL,DE               ; 400 to 655 ticks
        LD (SPT),HL
        ; no more than three pirates about
        LD IX,OBJS
        LD BC,MAXOBJ*256
SP1:    LD A,(IX+O_AI)
        CP AI_PIRATE
        JR NZ,SP2
        INC C
SP2:    LD DE,OSZ
        ADD IX,DE
        DJNZ SP1
        LD A,C
        CP 3
        JR NC,SP5
        LD A,(CURSYS)           ; pirates when rnd & 7 >= government
        LD E,A
        LD D,0
        LD HL,SYSG
        ADD HL,DE
        LD C,(HL)
        CALL RND
        AND 7
        CP C
        JR C,SP5
        CALL RND                ; one or two
        AND 1
        INC A
        LD B,A
SP3:    PUSH BC
        CALL RND
        AND 3
        ADD A,A
        LD E,A
        LD D,0
        LD HL,PTYPES
        ADD HL,DE
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        LD A,AI_PIRATE
        CALL SPAWNAT
        POP BC
        DJNZ SP3
        RET
SP5:    CALL RND
        AND 3
        RET NZ
        LD HL,M_MULE
        LD A,AI_TRADER
        JR SPAWNAT
PTYPES: DW M_WASP,M_CORSAIR,M_KESTREL,M_WASP

; SPAWNAT: a new ship, model HL, behaviour A, 14000-18000 ahead or behind
SPAWNAT:
        LD (SPAI),A
        CALL OBJNEW
        RET C
        LD A,(SPAI)
        LD (IX+O_AI),A
        LD (IX+O_EN),120
        LD (IX+O_SPD),12
        CP AI_PIRATE
        JR NZ,SA1
        CALL RND
        AND 1
        LD (IX+O_TG),A
SA1:    CALL RND                ; x: -8192 to 8191
        LD (IX+O_PX),A
        CALL RND
        AND 63
        SUB 32
        LD (IX+O_PX+1),A
        CALL RND                ; y: -4096 to 4095
        LD (IX+O_PY),A
        CALL RND
        AND 31
        SUB 16
        LD (IX+O_PY+1),A
        CALL RND                ; z: 14000 + 0-4095, ahead or behind
        LD L,A
        CALL RND
        LD C,A
        AND 15
        LD H,A
        LD DE,14000
        ADD HL,DE
        BIT 7,C
        CALL NZ,NEGHL
        LD (IX+O_PZ),L
        LD (IX+O_PZ+1),H
        RET

; OBJNEW: a ship of model HL in a free slot 1-5 -> IX, carry if none.
; Facing ahead (the identity), at rest at the player.
OBJNEW: LD IX,OBJS+OSZ
        LD B,MAXOBJ-1
ON1:    LD A,(IX+O_MDL+1)
        OR A
        JR Z,ON2
        LD DE,OSZ
        ADD IX,DE
        DJNZ ON1
        SCF
        RET
ON2:    PUSH HL
        CALL OBJFREE
        POP HL
OBJSET: LD (IX+O_MDL),L         ; IX = a clear record
        LD (IX+O_MDL+1),H
        INC HL
        INC HL
        INC HL
        INC HL
        LD L,(HL)               ; radius in 16s
        LD H,0
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD (IX+O_RAD),L
        LD (IX+O_RAD+1),H
        LD (IX+O_S+1),$40       ; identity, 1.0 = $4000
        LD (IX+O_R+3),$40
        LD (IX+O_N+5),$40
        OR A
        RET

; OBJFREE: IX's slot is empty
OBJFREE:
        PUSH IX
        POP HL
        LD B,OSZ
OF2:    LD (HL),0
        INC HL
        DJNZ OF2
        RET

; SETPOS: IX's position = the 3 words at HL
SETPOS: PUSH IX
        POP DE
        INC DE
        INC DE
        LD BC,6
        LDIR
        RET

; ---------------------------------------------------------------------------
; scenes.  LAUNCHSC: just out of the slot, the station behind, a police
; ship ahead
LAUNCHSC:
        LD IX,OBJS
        LD HL,M_HUB
        CALL OBJSET
        LD (IX+O_AI),AI_STATION
        LD (IX+O_ROT),2
        LD (IX+O_FL),2
        LD (IX+O_PZ),$6C        ; z = -660
        LD (IX+O_PZ+1),$FD
        LD HL,PL_LAUNCH
        LD A,10
        JR SCENE
; ARRIVESC: out of the jump with the station ahead, its slot towards us
ARRIVESC:
        LD IX,OBJS
        LD HL,M_HUB
        CALL OBJSET
        LD (IX+O_AI),AI_STATION
        LD (IX+O_ROT),2
        LD (IX+O_FL),2
        LD HL,P_STATION
        CALL SETPOS
        LD (IX+O_S+1),$C0       ; turned round: side -x, nose -z
        LD (IX+O_N+5),$C0
        LD HL,M_MULE
        LD A,AI_TRADER
        CALL SPAWNAT
        JR C,AR1
        LD HL,P_TRADER
        CALL SETPOS
        LD (IX+O_SPD),10
AR1:    LD HL,PL_ARRIVE
        LD A,14
SCENE:  LD (PSPD),A
        PUSH HL
        LD HL,M_LANCER
        LD A,AI_POLICE
        CALL SPAWNAT
        POP HL
        RET C
        CALL SETPOS
        LD (IX+O_TG),0
        RET
P_STATION: DW 4000,-1600,20000
P_TRADER:  DW -3000,1200,18000
PL_ARRIVE: DW 5200,-1000,26000
PL_LAUNCH: DW 1800,400,5000

; ---------------------------------------------------------------------------
; DOCKCHK: dock when just inside the slot, near its centre, heading in,
; with the slot level; bounce off when inside the drum otherwise
DOCKCHK:
        LD IX,OBJS
        LD A,(IX+O_AI)
        CP AI_STATION
        RET NZ
        LD DE,600               ; near the centre at all?
        LD L,(IX+O_PX)
        LD H,(IX+O_PX+1)
        CALL DKNEAR
        RET NC
        LD L,(IX+O_PY)
        LD H,(IX+O_PY+1)
        CALL DKNEAR
        RET NC
        LD L,(IX+O_PZ)
        LD H,(IX+O_PZ+1)
        CALL DKNEAR
        RET NC
        ; P / 16, and a, s, r: from the station to the player along its
        ; nose, side and roof (-P . axis)
        LD HL,TVW
        LD B,3
        PUSH IX
DK1:    LD E,(IX+O_PX)
        LD D,(IX+O_PX+1)
        EX DE,HL
        CALL ASR2
        CALL ASR2
        LD A,L
        LD (DE),A
        EX DE,HL
        INC HL
        INC IX
        INC IX
        DJNZ DK1
        POP IX
        LD BC,O_N
        LD DE,N7
        CALL GETV7
        LD BC,O_S
        LD DE,S7
        CALL GETV7
        LD BC,O_R
        LD DE,R7
        CALL GETV7
        LD IY,N7
        CALL DKDOT
        LD (TN),HL              ; a
        LD IY,S7
        CALL DKDOT
        LD (TS),HL              ; s
        LD IY,R7
        CALL DKDOT
        LD (TR),HL              ; r
        ; lined up: 0 < a < 340, |s|, |r| < 140, facing us, level
        LD HL,(TN)
        BIT 7,H
        JR NZ,DK8
        LD A,H
        OR L
        JR Z,DK8
        LD DE,340
        OR A
        SBC HL,DE
        JR NC,DK8
        LD HL,(TS)
        CALL ABSHL
        LD DE,140
        OR A
        SBC HL,DE
        JR NC,DK8
        LD HL,(TR)
        CALL ABSHL
        OR A
        SBC HL,DE
        JR NC,DK8
        LD A,(N7+2)             ; nose z < -0.79
        CP -50
        JP P,DK8
        LD A,(S7+1)             ; side y within 0.27
        BIT 7,A
        JR Z,DK2
        NEG
DK2:    CP 18
        JR NC,DK8
        LD A,1                  ; docked
        LD (ENDF),A
        XOR A
        LD (PSPD),A
        JP SND_DOCK
DK8:    ; not lined up: a hit if inside the drum
        LD HL,(TN)
        CALL ABSHL
        LD DE,200
        OR A
        SBC HL,DE
        RET NC
        LD HL,(TS)
        CALL ABSHL
        PUSH HL
        LD HL,(TR)
        CALL ABSHL
        POP DE
        ADD HL,DE
        LD DE,600
        OR A
        SBC HL,DE
        RET NC
        XOR A
        LD (PSPD),A
        LD HL,M_HIT
        CALL MSG
        CALL SND_HIT
        ; the station half as far away again
        LD B,3
        PUSH IX
DK9:    LD L,(IX+O_PX)
        LD H,(IX+O_PX+1)
        LD D,H
        LD E,L
        SRA D
        RR E
        ADD HL,DE
        LD (IX+O_PX),L
        LD (IX+O_PX+1),H
        INC IX
        INC IX
        DJNZ DK9
        POP IX
        RET

; DKNEAR: carry if |HL| < DE (keeps DE)
DKNEAR: CALL ABSHL
        OR A
        SBC HL,DE
        RET

; DKDOT: HL = -(TVW bytes . IY) / 4: the player along the axis at IY,
; world units
DKDOT:  LD HL,TVW
        CALL DOT3
        CALL NEGHL
        SRA H
        RR L
        SRA H
        RR L
        RET

; ---------------------------------------------------------------------------
; HYPER: H jumps to the system chosen on the chart
HYPER:  PUSH BC
        CALL HYP
        POP BC
        RET
HYP:    LD A,(SELSYS)
        LD HL,CURSYS
        CP (HL)
        LD HL,M_CHOOSE
        JP Z,MSG
        CALL SDIST              ; A = distance, tenths of a light year
        LD HL,FUEL
        CP (HL)
        JR Z,HY1
        LD HL,M_RANGE
        JP NC,MSG
HY1:    LD B,A
        LD A,(FUEL)
        SUB B
        LD (FUEL),A
        LD A,(SELSYS)
        LD (CURSYS),A
ARRIVE: CALL SND_HYPER
        LD HL,OBJS
        LD (HL),0
        LD DE,OBJS+1
        LD BC,MAXOBJ*OSZ-1
        LDIR
        CALL ARRIVESC
        LD HL,M_ARRIVE
        JP MSG

; GALJUMP: G uses the galactic drive: the next chart, arriving at the
; system nearest the same place
GALJUMP:
        PUSH BC
        CALL GJ
        POP BC
        RET
GJ:     LD A,(EQF)
        AND 16
        LD HL,M_NOTFIT
        JP Z,MSG
        LD A,(EQF)
        AND $EF
        LD (EQF),A
        CALL GALNEXT
        CALL ARRIVE
        LD HL,M_CHART
        CALL MSG
        LD A,(CHART)
        INC A
        LD L,A
        LD H,0
        JP TNUM

; ---------------------------------------------------------------------------
; the dashboard: bars of inverse spaces (8 cells), missiles, fuel, legal
DASH:   LD A,(PSPD)             ; speed / 6
        LD C,0
DS1:    SUB 6
        JR C,DS2
        INC C
        JR DS1
DS2:    LD A,C
        LD HL,SCR+16*32+8
        CALL BAR8
        LD A,(FSH)
        LD HL,SCR+17*32+8
        CALL BAR
        LD A,(ASH)
        LD HL,SCR+18*32+8
        CALL BAR
        LD A,(ENERGY)
        LD HL,SCR+19*32+8
        CALL BAR
        LD HL,SCR+21*32+10
        LD (TPOS),HL
        LD A,(NMISS)
        ADD A,'0'
        CALL TCH
        LD HL,SCR+22*32+6
        LD (TPOS),HL
        LD A,(FUEL)
        CALL TFUEL
        LD A,' '
        CALL TCH
        LD HL,SCR+23*32+1
        LD (TPOS),HL
        CALL LEGALSTR
        CALL TSTR
        LD A,' '
        CALL TCH
        JP TCH

; BAR: A = 0-255 as up to 8 cells at HL; BAR8: A = cells
BAR:    ADD A,31
        RRA                     ; (carry in: 0-286 / 32)
        RRCA
        RRCA
        RRCA
        RRCA
        AND $0F
BAR8:   LD B,8
BA1:    LD (HL),' '
        OR A
        JR Z,BA2
        LD (HL),$A0
        DEC A
BA2:    INC HL
        DJNZ BA1
        RET

; LEGALSTR: HL = CLEAN, OFFENDER or FUGITIVE
LEGALSTR:
        LD A,(LEGAL)
        LD HL,S_CLEAN
        CP 32
        RET C
        LD HL,S_OFFEND
        CP 96
        RET C
        LD HL,S_FUGIT
        RET

; ---------------------------------------------------------------------------
; SCANNER: a plan view of everything within about 11000 units, ahead up
; the screen: the station S, missiles M, canisters C, ships *
SCANNER:
        LD HL,SCR+16*32+19
        LD C,7
SC1:    LD B,11
SC2:    LD (HL),' '
        INC HL
        DJNZ SC2
        LD DE,21
        ADD HL,DE
        DEC C
        JR NZ,SC1
        LD A,'+'
        LD (SCR+19*32+24),A
        LD IX,OBJS
        LD B,MAXOBJ
SC3:    PUSH BC
        LD A,(IX+O_MDL+1)
        OR A
        JR Z,SC9
        LD A,(IX+O_EX)
        OR A
        JR NZ,SC9
        LD L,(IX+O_PX)          ; column: (x + 1024) >> 11, within 5
        LD H,(IX+O_PX+1)
        LD DE,1024
        ADD HL,DE
        LD A,H
        SRA A
        SRA A
        SRA A
        ADD A,5
        CP 11
        JR NC,SC9
        LD C,A
        LD L,(IX+O_PZ)          ; row: (z + 2048) >> 12, within 3
        LD H,(IX+O_PZ+1)
        LD DE,2048
        ADD HL,DE
        LD A,H
        SRA A
        SRA A
        SRA A
        SRA A
        NEG
        ADD A,3
        CP 7
        JR NC,SC9
        LD L,A                  ; SCR + (16 + row) * 32 + 19 + column
        LD H,0
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD B,0
        ADD HL,BC
        LD DE,SCR+16*32+19
        ADD HL,DE
        LD A,(IX+O_AI)
        LD C,'S'
        CP AI_STATION
        JR Z,SC4
        LD C,'M'
        CP AI_MISSILE
        JR Z,SC4
        LD C,'C'
        CP AI_CAN
        JR Z,SC4
        LD C,'*'
SC4:    LD (HL),C
SC9:    LD DE,OSZ
        ADD IX,DE
        POP BC
        DJNZ SC3
        RET

; ---------------------------------------------------------------------------
; MSG: the string HL on the message line (row 0) for 3 seconds; TPOS is
; left after it for a number
MSG:    PUSH HL
        LD HL,SCR
        LD B,32
MS1:    LD (HL),' '
        INC HL
        DJNZ MS1
        LD HL,SCR+1
        LD (TPOS),HL
        POP HL
        CALL TSTR
        LD A,150
        LD (MSGT),A
        RET

; MSGTICK: clear the message line when its time is up
MSGTICK:
        LD A,(MSGT)
        OR A
        RET Z
        LD HL,DT
        SUB (HL)
        JR Z,MG1
        JR NC,MG2
MG1:    XOR A
        LD HL,SCR
        LD B,32
MG3:    LD (HL),' '
        INC HL
        DJNZ MG3
MG2:    LD (MSGT),A
        RET

; RND: A = the next random byte (Farhaul's xorshift; HL kept)
RND:    PUSH HL
        PUSH BC
        LD HL,(SEED)
        CALL XORSH
        LD (SEED),HL
        LD A,L
        POP BC
        POP HL
        RET

; XORSH: HL = x ^= x << 7, x ^= x >> 9, x ^= x << 8 (B kept)
XORSH:  LD A,H
        RRA                     ; carry = bit 0 of H
        LD A,L
        RRA                     ; A = high byte of x << 7, carry = bit 0 of L
        LD C,A
        LD A,0
        RRA                     ; low byte of x << 7
        XOR L
        LD L,A
        LD A,C
        XOR H
        LD H,A
        LD A,H                  ; x >> 9
        SRL A
        XOR L
        LD L,A
        XOR H                   ; x << 8
        LD H,A
        RET

; flight text: only the characters kept while flying (KEEP_GAME in
; mkmodels.py): space, digits, . * + and ABCDEFGHILMNOPRSTUVY
; FLIGHT-TEXT-BEGIN
M_LAUNCH:   DB "LAUNCHED",0
M_ARRIVE:   DB "THE STATION IS AHEAD",0
M_HIT:      DB "HIT THE STATION",0
M_CHOOSE:   DB "CHOOSE A SYSTEM ON THE CHART",0
M_RANGE:    DB "OUT OF RANGE",0
M_NOTFIT:   DB "NOT FITTED",0
M_CHART:    DB "REACHED CHART ",0
M_BOUNTY:   DB "BOUNTY ",0
M_NOECM:    DB "NO ECM",0
M_LOWEN:    DB "NOT ENOUGH ENERGY",0
M_ECM:      DB "ECM FIRED",0
M_AWAY:     DB "MISSILE LAUNCHED",0
M_INCOMING: DB "INCOMING MISSILE",0
M_NOTGT:    DB "NO TARGET",0
M_NOMISS:   DB "NO MISSILES",0
M_SCOOP:    DB "CANISTER SCOOPED",0
M_FULL:     DB "HOLD FULL",0
S_CLEAN:    DB "CLEAN    ",0
S_OFFEND:   DB "OFFENDER ",0
S_FUGIT:    DB "FUGITIVE ",0
T_DASH:     DB 16,1,"SPEED",0
            DB 17,1,"FORE",0
            DB 18,1,"AFT",0
            DB 19,1,"ENERGY",0
            DB 21,1,"MISSILES",0
            DB 22,1,"FUEL",0
            DB 255
; FLIGHT-TEXT-END
