\ LOCKPICK - in-house code-breaking game for the Jupiter Ace.
\ Original work (MIT).  The safe has a four-digit code made
\ of the digits 1 to 6 (they can repeat).  After each try a
\ solid pin means right digit, right place; a hollow pin
\ means right digit, wrong place.  Ten tries.
\ Type four digits 1-6.
0 VARIABLE SEED 0 VARIABLE TRY 0 VARIABLE HIT 0 VARIABLE NEAR
0 VARIABLE WINS 0 VARIABLE GAMES
CREATE CODE 4 ALLOT CREATE GS 4 ALLOT CREATE CU 4 ALLOT
CREATE GU 4 ALLOT
\ glyphs 1 solid pin, 2 hollow pin
CREATE GL
0 C, 60 C, 126 C, 126 C, 126 C, 126 C, 60 C, 0 C,
0 C, 60 C, 66 C, 66 C, 66 C, 66 C, 60 C, 0 C,
: GLY 16 0 DO GL I + C@ 11272 I + C! LOOP ;
: RND SEED @ 31421 * 6927 + DUP SEED ! ;
: RAN RND 32767 AND 128 / * 256 / ;
: KEY? BEGIN INKEY ?DUP UNTIL BEGIN INKEY 0= UNTIL ;
: CLR ( arr -- ) 4 0 DO 0 OVER I + C! LOOP DROP ;
: SCORE 0 HIT ! 0 NEAR ! CU CLR GU CLR 4 0 DO CODE I + C@ GS I +
C@ = IF HIT @ 1+ HIT ! 1 CU I + C! 1 GU I + C! THEN LOOP 4 0 DO
GU I + C@ 0= IF 4 0 DO CU I + C@ 0= GS J + C@ CODE I + C@ = AND
IF NEAR @ 1+ NEAR ! 1 CU I + C! 1 GU J + C! LEAVE THEN LOOP THEN
LOOP ;
: PINS ( row -- ) 16 AT HIT @ 0 DO 1 EMIT LOOP NEAR @ 0 DO 2
EMIT LOOP ;
: GET ( row -- ) 4 0 DO DUP I 2 * 6 + AT BEGIN KEY? DUP 48 > OVER
55 < AND 0= WHILE DROP REPEAT DUP EMIT 48 - GS I + C! 30 2 BEEP
LOOP DROP ;
: SCREEN CLS 0 1 AT ." LOCKPICK" 0 14 AT ." SAFES " WINS @ . ." OF "
GAMES @ . 21 1 AT ." TYPE FOUR DIGITS 1-6" ;
: REVEAL 19 1 AT ." CODE WAS " 4 0 DO CODE I + C@ 48 + EMIT 32
EMIT LOOP ;
: ROUND GAMES @ 1+ GAMES ! SCREEN 4 0 DO 6 RAN 1+ CODE I + C! LOOP
0 TRY ! BEGIN TRY @ 2 + DUP 1 AT TRY @ 1+ . DUP GET SCORE PINS
TRY @ 1+ TRY ! HIT @ 4 = TRY @ 9 > OR UNTIL HIT @ 4 = IF WINS @ 1+
WINS ! 19 1 AT ." CLICK!  THE SAFE OPENS." 50 0 DO 30 I + 3 BEEP
LOOP ELSE REVEAL 200 40 BEEP THEN ;
: RUN GLY 15403 @ SEED ! 0 WINS ! 0 GAMES ! BEGIN ROUND 21 1 AT
." ANOTHER SAFE? Y/N      " KEY? 223 AND 89 = 0= UNTIL CLS 10 6
AT ." YOU OPENED " WINS @ . ." OF " GAMES @ . 22 0 AT ;
