\ SPIRO - in-house demo for the Jupiter Ace.
\ Original work (MIT).  Draws rolling-circle figures with
\ PLOT: a point on a small circle that turns while it rides
\ round a big one.  Both circles are stepped with integer
\ shear rotations (x -= y/k, y += x/k), so there are no
\ tables and no floating point.  Each figure uses a new
\ speed ratio; any key stops.  Waits for ENTER to be let go first,
\ so the key that started it does not stop it.
\ Fits a stock 3K Ace.
0 VARIABLE BX
0 VARIABLE BY
0 VARIABLE SX
0 VARIABLE SY
0 VARIABLE K
0 VARIABLE F
: BIG BX @ BY @ 32 / -
DUP BX ! 32 / BY @ + BY ! ;
: SMALL SX @ SY @ K @ / -
DUP SX ! K @ / SY @ + SY ! ;
: DOT BX @ SX @ + 64 / 32 +
BY @ SY @ + 64 / 23 + 1 PLOT ;
: TITLE 0 0 AT ." SPIRO "
F @ . ." RATIO 32:" K @ . ;
: FIG CLS TITLE 832 BX !
0 BY ! 512 SX ! 0 SY !
201 0 DO BIG SMALL DOT
INKEY IF LEAVE THEN LOOP ;
: NEXT K @ 1- DUP 3 < IF
DROP 6 THEN K ! F @ 1+ F ! ;
: SPIRO BEGIN INKEY 0= UNTIL
6 K ! 1 F !
BEGIN FIG 100 0 DO
INKEY IF LEAVE THEN 15403 C@
BEGIN DUP 15403 C@ - UNTIL
DROP LOOP
NEXT INKEY UNTIL 21 0 AT ;
