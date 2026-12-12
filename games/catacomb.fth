\ CATACOMB - in-house first-person maze for the Jupiter Ace.
\ Original work (MIT).  You are lost in the catacombs under
\ the old abbey.  Find the stair out in the far corner.  The
\ passages are new every game.  P shows a map, but costs
\ ten steps.  K = forward, M = back, Z/X = turn left/right.
\ CMV is LDIR on MS MD MN, used to clear the view quickly.
0 VARIABLE SEED 0 VARIABLE PX 0 VARIABLE PY 0 VARIABLE DIR
0 VARIABLE STEPS 0 VARIABLE CX 0 VARIABLE CY 0 VARIABLE SP
0 VARIABLE MS 0 VARIABLE MD 0 VARIABLE MN
0 VARIABLE EC 0 VARIABLE EK 0 VARIABLE ED 0 VARIABLE ET
0 VARIABLE EB 0 VARIABLE G1 0 VARIABLE G2 0 VARIABLE DD
DEFINER CODE DOES> CALL ;
CODE CMV 42 C, MS , 237 C, 91 C, MD , 237 C, 75 C, MN ,
237 C, 176 C, 253 C, 233 C,
: MOVE MN ! MD ! MS ! CMV ;
CREATE MZ 225 ALLOT CREATE STK 120 ALLOT
CREATE WT 11 C, 8 C, 5 C, 2 C,
CREATE HT 8 C, 5 C, 2 C, 0 C,
\ directions 0-3 = N E S W, stored as d+1
CREATE DXT 1 C, 2 C, 1 C, 0 C,
CREATE DYT 0 C, 1 C, 2 C, 1 C,
CREATE NAMES 78 C, 69 C, 83 C, 87 C,
\ glyphs 1/2/7/8 wall edges, 3 side wall, 4 end wall,
\ 5 stair, 6 you (map)
CREATE GL
128 C, 192 C, 224 C, 240 C, 248 C, 252 C, 254 C, 255 C,
1 C, 3 C, 7 C, 15 C, 31 C, 63 C, 127 C, 255 C,
255 C, 136 C, 255 C, 34 C, 255 C, 136 C, 255 C, 34 C,
255 C, 129 C, 129 C, 255 C, 255 C, 129 C, 129 C, 255 C,
3 C, 3 C, 15 C, 15 C, 63 C, 63 C, 255 C, 255 C,
0 C, 24 C, 60 C, 126 C, 126 C, 60 C, 24 C, 0 C,
255 C, 254 C, 252 C, 248 C, 240 C, 224 C, 192 C, 128 C,
255 C, 127 C, 63 C, 31 C, 15 C, 7 C, 3 C, 1 C,
: GLY GL 11272 64 MOVE ;
: AD 32 * + 9216 + ;
: RND SEED @ 31421 * 6927 + DUP SEED ! ;
: RAN RND 32767 AND 128 / * 256 / ;
: KEY? BEGIN INKEY ?DUP UNTIL 223 AND BEGIN INKEY 0= UNTIL ;
: M@ ( x y -- a ) 15 * + MZ + ;
: WALL? ( x y -- f ) OVER 0< OVER 0< OR OVER 14 > OR OVER 14 > OR
IF DROP DROP 1 ELSE M@ C@ 1 = THEN ;
: DX@ DXT + C@ 1- ; : DY@ DYT + C@ 1- ;
\ carve the maze: rooms at odd squares, random depth-first
: PUSH ( x y -- ) SP @ STK + C! SP @ STK + 1+ C! SP @ 2+ SP ! ;
: TOP ( -- x y ) SP @ 2- STK + DUP 1+ C@ SWAP C@ ;
: OK? ( x y -- f ) OVER 1 < OVER 1 < OR >R OVER 13 > OVER 13 >
OR R> OR IF DROP DROP 0 ELSE WALL? THEN ;
: CARVE 225 0 DO 1 MZ I + C! LOOP 0 1 1 M@ C! 0 SP ! 1 1 PUSH
BEGIN SP @ WHILE TOP CY ! CX ! 0 4 RAN 4 0 DO DUP I + 3 AND DUP
DX@ 2 * CX @ + OVER DY@ 2 * CY @ + OVER OVER OK? IF OVER OVER M@
0 SWAP C! PUSH DUP DX@ CX @ + SWAP DY@ CY @ + M@ 0 SWAP C! SWAP
DROP 1 SWAP LEAVE ELSE DROP DROP DROP THEN LOOP DROP 0= IF SP @
2- SP ! THEN REPEAT 5 13 13 M@ C! ;
\ drawing the view
: W@ WT + C@ ; : H@ HT + C@ ;
: CLEAR 20 3 DO 32 5 I AD C! 5 I AD DUP 1+ 21 MOVE LOOP ;
: VCOL ( g c top bot -- ) OVER OVER > IF DROP DROP DROP DROP ELSE
1+ SWAP DO OVER OVER I AD C! LOOP DROP DROP THEN ;
: EDGE ( c k d g1 g2 -- ) G2 ! G1 ! ED ! EK ! EC ! 11 ED @ H@ -
EK @ + ET ! 11 ED @ H@ + EK @ - EB ! G1 @ EC @ ET @ AD C! G2 @ EC
@ EB @ AD C! 3 EC @ ET @ 1+ EB @ 1- VCOL ;
: LWALL ( d -- ) DD ! 3 0 DO 16 DD @ W@ - I + I DD @ 1 7 EDGE
LOOP ;
: RWALL ( d -- ) DD ! 3 0 DO 15 DD @ W@ + I - I DD @ 2 8 EDGE
LOOP ;
: FACE ( c d -- ) G1 ! 4 SWAP 11 G1 @ H@ - 11 G1 @ H@ + VCOL ;
: LOPEN ( d -- ) 1+ DD ! 3 0 DO 16 DD @ W@ - I 1+ - DD @ FACE
LOOP ;
: ROPEN ( d -- ) 1+ DD ! 3 0 DO 15 DD @ W@ + I + 1+ DD @ FACE
LOOP ;
: FRONT ( d -- ) DD ! DD @ W@ 2 * 0 DO 16 DD @ W@ - I + DD @ FACE
LOOP ;
: LX DIR @ 3 + 3 AND ; : RX DIR @ 1+ 3 AND ;
: SIDE? ( d s -- f ) G2 ! DIR @ DX@ OVER * PX @ + G2 @ DX@ + SWAP
DIR @ DY@ * PY @ + G2 @ DY@ + WALL? ;
: AHEAD? ( d -- f ) DIR @ DX@ OVER * PX @ + SWAP DIR @ DY@ * PY @
+ WALL? ;
: VIEW CLEAR 3 0 DO I LX SIDE? IF I LWALL ELSE I LOPEN THEN I RX
SIDE? IF I RWALL ELSE I ROPEN THEN I 1+ AHEAD? IF I 1+ FRONT
LEAVE THEN LOOP ;
: STAT 0 1 AT ." CATACOMB" 0 12 AT ." FACING " NAMES DIR @ + C@
EMIT 0 22 AT ." STEPS " STEPS @ . ;
: MAP CLS 15 0 DO 15 0 DO MZ J 15 * I + + C@ DUP 1 = IF DROP 3
THEN DUP 0= IF DROP 32 THEN I 8 + J 4 + AD C! LOOP LOOP 6 PX @
8 + PY @ 4 + AD C! 21 1 AT ." PRESS A KEY" KEY? DROP STEPS @ 10 +
STEPS ! CLS ;
: STEP ( s -- ) DIR @ DX@ OVER * PX @ + SWAP DIR @ DY@ * PY @ +
OVER OVER WALL? IF DROP DROP 200 5 BEEP ELSE PY ! PX ! STEPS @ 1+
STEPS ! THEN ;
: TURN KEY? DUP 75 = IF 1 STEP THEN DUP 77 = IF -1 STEP THEN DUP
90 = IF DIR @ 3 + 3 AND DIR ! THEN DUP 88 = IF DIR @ 1+ 3 AND DIR
! THEN 80 = IF MAP THEN ;
: OUT? PX @ 13 = PY @ 13 = AND ;
: RUN FAST GLY 15403 @ SEED ! CLS 10 6 AT ." DIGGING THE TUNNELS"
CARVE 1 PX ! 1 PY ! 2 DIR ! 0 STEPS ! CLS BEGIN STAT VIEW 21 1
AT ." K M MOVE  Z X TURN  P MAP" TURN OUT? UNTIL CLS 8 4 AT
." DAYLIGHT!  YOU CLIMB OUT" 10 4 AT ." AFTER " STEPS @ .
." STEPS." 22 0 AT SLOW ;
