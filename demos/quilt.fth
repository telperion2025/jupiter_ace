\ QUILT - in-house demo for the Jupiter Ace.
\ Original work (MIT).  Four new characters tile the
\ screen in a patchwork; then the demo rewrites their
\ bitmaps in character RAM every frame (two roll sideways,
\ two roll up), so the whole quilt shimmers while not one
\ screen cell changes.  Any key stops.  Waits for ENTER to be let go first,
\ so the key that started it does not stop it.
\ Fits a stock 3K Ace.
0 VARIABLE G
0 VARIABLE T
\ glyphs 1 stripes, 2 checks, 3 diamond, 4 wave
CREATE GL
1 C, 2 C, 4 C, 8 C,
16 C, 32 C, 64 C, 128 C,
204 C, 204 C, 51 C, 51 C,
204 C, 204 C, 51 C, 51 C,
24 C, 60 C, 126 C, 255 C,
126 C, 60 C, 24 C, 0 C,
0 C, 6 C, 9 C, 144 C,
96 C, 0 C, 0 C, 0 C,
: CH 8 * 11264 + ;
: GLY 32 0 DO GL I + C@
1 CH I + C! LOOP ;
: FILL 9216 22 0 DO 32 0 DO
I J XOR 3 AND 1+
OVER C! 1+ LOOP LOOP DROP ;
: ROLL DUP + DUP 255 > IF
255 AND 1+ THEN ;
: SIDE 8 0 DO DUP I + DUP C@
ROLL SWAP C! LOOP DROP ;
: UP DUP C@ G ! 7 0 DO DUP
I + DUP 1+ C@ SWAP C! LOOP
G @ SWAP 7 + C! ;
: WAIT 15403 C@ BEGIN DUP
15403 C@ - UNTIL DROP ;
: STEP 1 CH SIDE 4 CH SIDE
T @ 1+ DUP T ! 1 AND IF
2 CH UP 3 CH UP THEN ;
: BANNER 22 0 AT
."  QUILT  ANY KEY STOPS  " ;
: QUILT BEGIN INKEY 0= UNTIL
CLS GLY FILL BANNER
BEGIN WAIT STEP INKEY UNTIL
CLS ;
