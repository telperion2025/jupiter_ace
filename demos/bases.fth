\ BASES - in-house demo for the Jupiter Ace.
\ Original work (MIT).  The numbers 0-15 in decimal, hex
\ and binary, then a counter that runs in all three bases
\ until a key is pressed.  Shows BASE and <# # #>.
\ Waits for ENTER to be let go first,
\ so the key that started it does not stop it.
\ Fits a stock 3K Ace.  Host comments start with a
\ backslash and are never sent.
0 VARIABLE N
: DEC 10 BASE C! ;
: PAD# 0 <# # # # # #> TYPE ;
: ROW DUP 3 + 4 AT
N ! N @ DEC 0 <# # # #> TYPE
3 SPACES N @ 16 BASE C!
0 <# # #> TYPE 3 SPACES
N @ 2 BASE C! PAD# DEC ;
: HEAD CLS 0 9 AT
." NUMBER BASES"
2 4 AT ." DEC  HEX  BIN" ;
: TABLE 16 0 DO I ROW LOOP ;
: SHOW 20 4 AT N @ DEC
0 <# # # # # # #> TYPE
2 SPACES N @ 16 BASE C!
0 <# # # # # #> TYPE 2 SPACES
N @ 255 AND 2 BASE C!
0 <# # # # # # # # # #> TYPE
DEC ;
: BASES BEGIN INKEY 0= UNTIL
HEAD TABLE
22 2 AT ." ANY KEY STOPS"
0 N ! BEGIN N @ 1+ DUP N !
DROP SHOW INKEY UNTIL
DEC 21 0 AT ;
