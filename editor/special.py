"""Handwritten forms of common set, expectation and calligraphic symbols."""
from functools import lru_cache

# The extra stroke is structural: keep it separated from the stem at script sizes.
STEMS = [[(5,1),(2,55),(0,99)],[(25,0),(22,57),(20,99)]]
BOWL = [(1,4),(57,0),(89,6),(98,19),(90,37),(62,50),(22,51)]
BARS = [[(1,5),(51,2),(100,0)],[(20,51),(82,48)],[(1,99),(60,97),(99,96)]]
DOUBLE = {
    "R": STEMS+[BOWL,[(42,51),(70,78),(98,100)]],
    "P": STEMS+[BOWL],
    "E": STEMS+BARS,
    "H": STEMS+[[(21,53),(93,49)],[(97,2),(94,47),(92,98)]],
    "N": [[(0,100),(3,3),(6,1),(75,98)],[(26,1),(94,96),(97,95),(100,0)]],
    "Z": [BARS[0],[(78,3),(2,96)],[(98,2),(21,96)],BARS[2]],
    "C": [[(99,14),(73,1),(36,4),(7,25),(1,54),(14,86),(42,99),(78,96),(99,82)],
          [(51,3),(31,21),(25,52),(31,81),(49,98)]],
    "Q": [[(51,2),(24,7),(4,30),(3,62),(19,84),(53,93),(82,83),(98,58),(96,28),(75,7),(48,2)],
          [(47,3),(28,26),(26,60),(45,92)],[(61,67),(99,100)]],
}
LOOP = [(5,18),(24,5),(79,3),(95,15),(87,31),(55,46),(29,48)]
TAIL = [(45,5),(36,37),(26,78),(9,97),(0,91)]
SCRIPT = {
    "L": [[(38,57),(71,29),(76,8),(64,1),(50,10),(38,39),(29,79),(7,95),
           (2,87),(18,81),(46,91),(77,98),(99,86)]],
    "F": [TAIL, [(2,22),(15,4),(55,6),(91,2),(96,13)],[(18,58),(42,53),(76,51)]],
    "A": [[(1,86),(7,96),(19,90),(59,12),(71,2),(73,8),(79,85),(87,96),(100,88)],
          [(20,63),(59,59),(91,56)]],
    "B": [TAIL, LOOP+[(67,45),(89,57),(87,75),(65,93),(35,96),(17,88)]],
    "C": [[(68,31),(94,17),(96,6),(80,1),(49,7),(19,27),(3,60),(10,85),
           (38,98),(78,91),(100,70)]],
    "N": [[(0,92),(14,96),(26,63),(38,4),(45,6),(70,89),(76,96),(89,10),(100,2)]],
    "P": [TAIL, LOOP],
    "H": [TAIL,[(67,9),(84,1),(88,9),(73,74),(76,97),(97,89)],[(24,56),(94,48)]],
}


@lru_cache(maxsize=1)
def special_faces():
    """Resolve STIX private glyph codes through the same installed MathText fonts."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.mathtext import MathTextParser

    parser = MathTextParser("path")
    prop = FontProperties(math_fontfamily="dejavusans")
    result = {}
    for style, paths in (("mathbb",DOUBLE),("mathcal",SCRIPT),("mathscr",SCRIPT)):
        expr = "$\\"+style+"{"+"".join(paths)+"}$"
        glyphs = parser.parse(expr,prop=prop).glyphs
        for letter,(font,_,code,_,_) in zip(paths,glyphs,strict=True):
            result[font.postscript_name,code] = ("bb" if style=="mathbb" else "cal")+letter
    return result
