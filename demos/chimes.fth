\ CHIMES - in-house demo for the Jupiter Ace.
\ Original work (MIT).  Eight tubular chimes hang from a
\ bar, longest (lowest) on the left.  The Ace first plays
\ a short phrase of its own, each chime lighting up as it
\ sounds; then keys 1-8 play the chimes and Q stops.
\ Shows BEEP, inverse video, character RAM and INKEY.
\ Waits for ENTER to be let go first,
\ so the key that started it does not stop it.
\ Fits a stock 3K Ace.
0 VARIABLE C
\ BEEP period of each chime (8 us units): a C major scale
CREATE P
477 , 425 , 379 , 358 ,
319 , 284 , 253 , 239 ,
\ the phrase: chime numbers 1-8, 0 ends
CREATE TUNE
1 C, 3 C, 5 C, 8 C, 6 C, 5 C,
3 C, 4 C, 6 C, 5 C, 2 C, 1 C,
0 C,
\ glyphs 1 tube left, 2 tube right, 3 bar
CREATE GL
27 C, 27 C, 27 C, 27 C,
27 C, 27 C, 27 C, 27 C,
248 C, 248 C, 248 C, 248 C,
248 C, 248 C, 248 C, 248 C,
0 C, 255 C, 255 C, 0 C,
36 C, 36 C, 36 C, 36 C,
: AD 32 * + 9216 + ;
: TUBE C ! DUP 4 * 2+ SWAP
16 SWAP - 3 DO 1 C @ OR OVER
I AD C! 2 C @ OR OVER 1+ I AD
C! LOOP DROP ;
: WAIT 0 DO 15403 C@ BEGIN DUP
15403 C@ - UNTIL DROP LOOP ;
: RING 1- DUP 128 TUBE DUP DUP
+ P + @ 150 BEEP 0 TUBE 3 WAIT ;
: SONG 0 BEGIN DUP TUNE + C@
DUP IF RING 1+ 0 ELSE DROP 1
THEN UNTIL DROP ;
: PLAY BEGIN INKEY DUP 48 > OVER
57 < AND IF DUP 48 - RING THEN
95 AND 81 = UNTIL ;
: CHIMES BEGIN INKEY 0= UNTIL
CLS 24 0 DO GL I +
C@ 11272 I + C! LOOP
32 0 DO 3 I 2 AD C! LOOP
8 0 DO I 0 TUBE LOOP 0 10 AT
." C H I M E S" 8 0 DO 17
I 4 * 2+ AT I 1+ . LOOP
SONG 20 2 AT
." KEYS 1-8 PLAY, Q STOPS"
PLAY CLS ;
