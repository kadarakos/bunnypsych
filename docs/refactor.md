## nickname.py 
Seems to be hardcoding a bunch of shit in _PREFIX_RE and _DURATION_RE.
I don't think we want any kinda default "intelligent" parsing here and 
for now we are completely relying on user patterns. I think that's the main
design and this hardcoding is historical. name.py and nickname.py could
be folded into maybe like parsing.py and the hardcoded patterns could be
removed. Something like this. 