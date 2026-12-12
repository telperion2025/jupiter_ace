\ STACKUP - in-house falling-blocks puzzle for the Jupiter Ace.
\ Original work (MIT).  Shapes of four blocks drop into the
\ well.  Slide and turn them so they fill whole rows; full
\ rows vanish.  The drop speeds up every ten rows.
\ Z/X = left/right, K = turn, M = drop faster.
\ CMVD is LDDR on MS MD MN: one call closes up a cleared row.
0 VARIABLE SEED 0 VARIABLE T 0 VARIABLE DL
0 VARIABLE SC 0 VARIABLE HI 0 VARIABLE ROWS 0 VARIABLE G
0 VARIABLE PC 0 VARIABLE RT 0 VARIABLE PX 0 VARIABLE PY
0 VARIABLE MC 0 VARIABLE OVER?
0 VARIABLE MS 0 VARIABLE MD 0 VARIABLE MN
DEFINER CODE DOES> CALL ;
CODE CMVD 42 C, MS , 237 C, 91 C, MD , 237 C, 75 C, MN ,
237 C, 184 C, 253 C, 233 C,
: MOVED MN ! MD ! MS ! CMVD ;
\ seven shapes x four turns x four blocks, each 4*dy+dx
CREATE PT
4 C, 5 C, 6 C, 7 C, 2 C, 6 C, 10 C, 14 C, 11 C, 10 C, 9 C, 8 C,
13 C, 9 C, 5 C, 1 C, 1 C, 2 C, 5 C, 6 C, 1 C, 2 C, 5 C, 6 C,
1 C, 2 C, 5 C, 6 C, 1 C, 2 C, 5 C, 6 C, 1 C, 4 C, 5 C, 6 C,
6 C, 1 C, 5 C, 9 C, 9 C, 6 C, 5 C, 4 C, 4 C, 9 C, 5 C, 1 C,
1 C, 2 C, 4 C, 5 C, 6 C, 10 C, 1 C, 5 C, 9 C, 8 C, 6 C, 5 C,
4 C, 0 C, 9 C, 5 C, 0 C, 1 C, 5 C, 6 C, 2 C, 6 C, 5 C, 9 C,
10 C, 9 C, 5 C, 4 C, 8 C, 4 C, 5 C, 1 C, 0 C, 4 C, 5 C, 6 C,
2 C, 1 C, 5 C, 9 C, 10 C, 6 C, 5 C, 4 C, 8 C, 9 C, 5 C, 1 C,
2 C, 4 C, 5 C, 6 C, 10 C, 1 C, 5 C, 9 C, 8 C, 6 C, 5 C, 4 C,
0 C, 9 C, 5 C, 1 C,
\ glyphs 1 falling block, 2 settled block, 3 well wall
CREATE GL
255 C, 129 C, 189 C, 165 C, 165 C, 189 C, 129 C, 255 C,
255 C, 255 C, 195 C, 195 C, 195 C, 195 C, 255 C, 255 C,
170 C, 85 C, 170 C, 85 C, 170 C, 85 C, 170 C, 85 C,
: GLY 24 0 DO GL I + C@ 11272 I + C! LOOP ;
: AD 32 * + 9216 + ;
: RND SEED @ 31421 * 6927 + DUP SEED ! ;
: RAN RND 32767 AND 128 / * 256 / ;
: SYNC BEGIN 15403 C@ T @ - 255 AND DL @ < 0= UNTIL
15403 C@ T ! ;
: STAT 0 0 AT ." SCORE " SC @ . 0 12 AT ." ROWS " ROWS @ . 0
22 AT ." BEST " HI @ . ;
: CELLS ( -- a ) PC @ 16 * RT @ 4 * + PT + ;
: OFFA ( b -- a ) 4 /MOD PY @ + SWAP PX @ + SWAP AD ;
: DRAWP ( g -- ) 4 0 DO DUP CELLS I + C@ OFFA C! LOOP DROP ;
: FITS? ( -- f ) 1 4 0 DO CELLS I + C@ OFFA C@ DUP 32 = SWAP 1
= OR AND LOOP ;
: TRY ( dx dy dr -- f ) RT @ DUP >R + 3 AND RT ! PY @ DUP >R + PY
! PX @ DUP >R + PX ! FITS? IF PX @ PY @ RT @ R> PX ! R> PY ! R>
RT ! 32 DRAWP RT ! PY ! PX ! 1 DRAWP 1 ELSE R> PX ! R> PY ! R>
RT ! 0 THEN ;
: FULL? ( r -- f ) 1 21 11 DO OVER I SWAP AD C@ 32 = IF DROP 0
LEAVE THEN LOOP SWAP DROP ;
: KILL ( r -- ) DUP 1 > IF DUP 1- 32 * >R 31 OVER 1- AD SWAP 31
SWAP AD R> MOVED THEN 21 11 DO 32 I 1 AD C! LOOP ;
: CLEAR ( -- n ) 0 20 BEGIN DUP 0 > WHILE DUP FULL? IF DUP KILL
SWAP 1+ SWAP 60 5 BEEP ELSE 1- THEN REPEAT DROP ;
: NEWP 7 RAN PC ! 0 RT ! 13 PX ! 1 PY ! FITS? 0= IF 1 OVER? !
THEN 1 DRAWP ;
: LAND 2 DRAWP CLEAR ?DUP IF DUP DUP * 10 * SC @ + SC ! ROWS @
SWAP OVER + DUP ROWS ! 10 / SWAP 10 / - IF G @ 1- 2 MAX G !
THEN STAT THEN NEWP ;
: KEYS INKEY 223 AND DUP 90 = IF -1 0 0 TRY DROP THEN DUP 88 =
IF 1 0 0 TRY DROP THEN DUP 75 = IF 0 0 1 TRY DROP THEN 77 = IF
0 1 0 TRY 0= IF LAND THEN THEN ;
: TICK KEYS MC @ 1+ DUP MC ! G @ MOD 0= IF 0 1 0 TRY 0= IF LAND
THEN THEN SYNC ;
: WELL CLS 21 1 DO 3 10 I AD C! 3 21 I AD C! LOOP 22 10 DO 3 I 21
AD C! LOOP ;
: SPEED CLS 10 7 AT ." SPEED 1-9 ?" BEGIN INKEY DUP 48 >
OVER 58 < AND 0= WHILE DROP REPEAT 48 - 12 SWAP - G ! BEGIN
INKEY 0= UNTIL ;
: INIT SPEED WELL GLY 15403 @ SEED ! 0 SC ! 0 ROWS ! 0 OVER? !
0 MC ! 2 DL ! STAT NEWP 15403 C@ T ! ;
: RUN FAST INIT BEGIN TICK OVER? @ UNTIL SC @ HI @ MAX HI ! STAT
11 2 AT ." GAME" 12 2 AT ." OVER" 22 0 AT SLOW ;
