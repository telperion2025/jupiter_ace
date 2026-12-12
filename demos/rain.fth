\ RAIN - in-house demo for the Jupiter Ace.
\ Original work (MIT).  Eight raindrops fall at their own
\ speeds from a cloud into a pond; each one splashes,
\ drips a short note and starts again from a new spot.
\ A counter keeps the tally.  Any key stops.
\ Waits for ENTER to be let go first,
\ so the key that started it does not stop it.
\ Fits a stock 3K Ace.
0 VARIABLE SEED
0 VARIABLE N
0 VARIABLE K
\ per drop: column, row, speed
CREATE D 24 ALLOT
\ glyphs 1 drop, 2 splash, 3 cloud, 4 water
CREATE GL
0 C, 16 C, 16 C, 56 C,
124 C, 124 C, 56 C, 0 C,
0 C, 0 C, 0 C, 0 C,
68 C, 146 C, 40 C, 0 C,
60 C, 126 C, 255 C, 255 C,
255 C, 255 C, 126 C, 60 C,
0 C, 0 C, 102 C, 153 C,
0 C, 102 C, 153 C, 0 C,
: AD 32 * + 9216 + ;
: RAN SEED @ 31421 * 6927 +
DUP SEED ! 32767 AND 128 /
* 256 / ;
: X K @ 3 * D + ;
: NEW 30 RAN 1+ X C!
3 X 1+ C! 3 RAN 1+ X 2+ C! ;
: ROW 32 0 DO OVER OVER I
SWAP AD C! LOOP DROP DROP ;
: TALLY 0 0 AT ." RAIN  DROPS "
N @ . ;
: PUT X C@ SWAP AD C! ;
: FALL 32 X 1+ C@ PUT
X 1+ C@ X 2+ C@ + DUP X 1+ C!
DUP 19 < IF 1 SWAP PUT ELSE
DROP 2 19 PUT N @ 1+ N !
40 2 BEEP 32 19 PUT NEW THEN ;
: RAIN BEGIN INKEY 0= UNTIL CLS 32 0 DO GL I + C@
11272 I + C! LOOP 15403 @
SEED ! 0 N ! 3 1 ROW 3 2 ROW
4 20 ROW 4 21 ROW
8 0 DO I K ! NEW I 2 * 3 +
X 1+ C! LOOP BEGIN 8 0 DO
I K ! FALL LOOP TALLY
15403 C@ BEGIN DUP 15403 C@ -
UNTIL DROP INKEY UNTIL
22 0 AT ;
