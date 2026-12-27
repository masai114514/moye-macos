"""Pen paths for operators. MathText supplies the position and size of each mark."""
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps

from ink import render
from letters import lean, offsets
from special import DOUBLE, SCRIPT

# Coordinates follow the writing direction, in hundredths of the symbol box.
H = [(0,54),(25,52),(70,47),(100,46)]
V = [(55,0),(52,32),(47,72),(47,100)]
PAREN = [(100,0),(63,11),(20,32),(4,48),(5,64),(24,82),(62,100)]
BRACKET = [(100,0),(12,2),(8,4),(0,96),(3,100),(96,97)]
WAVE = [(0,27),(18,8),(38,6),(68,20),(86,20),(100,10)]
BRACE = [(99,0),(56,2),(45,8),(47,33),(39,44),(2,50),
         (39,56),(46,67),(41,90),(56,98),(97,100)]
MEMBER = [[(99,0),(46,2),(14,16),(0,47),(8,78),(37,97),(100,96)],[(3,50),(89,49)]]
SIGNS = {
    '∈': MEMBER,
    '⊂': [MEMBER[0]],
    '⊃': [[(100-x,y) for x,y in MEMBER[0]]],
    '⊆': [[(x,.73*y) for x,y in MEMBER[0]],[(1,99),(57,96),(99,94)]],
    '⊇': [[(100-x,.73*y) for x,y in MEMBER[0]],[(1,99),(57,96),(99,94)]],
    '∉': MEMBER + [[(90,0),(45,50),(9,100)]],
    '∀': [[(1,1),(27,59),(47,100),(50,99),(98,0)],[(20,47),(74,45)]],
    '∃': [[(0,4),(99,0),(98,5),(95,95),(90,98),(0,100)],[(9,51),(96,48)]],
    '{': [BRACE],
    '}': [[(100-x,y) for x,y in BRACE]],
    '=': [[(6,16),(34,12),(73,8),(97,9)], [(0,92),(28,88),(69,84),(100,83)]],
    '+': [H, V],
    '−': [H],
    '±': [[(4,36),(43,32),(97,30)], [(54,0),(50,35),(47,67)], [(0,99),(42,95),(100,94)]],
    '×': [[(4,4),(48,51),(94,96)], [(97,0),(58,42),(27,73),(0,94)]],
    '÷': [H, [(55,0)], [(45,100)]],
    '≈': [WAVE, [(x,y+68) for x,y in WAVE]],
    '(': [PAREN],
    ')': [[(100-x,100-y) for x,y in reversed(PAREN)]],
    '[': [BRACKET],
    ']': [[(100-x,y) for x,y in BRACKET]],
    '∑': [[(95,0),(48,2),(7,4),(5,6),(27,27),(58,48),(57,50),
           (27,73),(0,98),(4,100),(48,96),(100,93)]],
    '∫': [[(100,7),(90,1),(74,2),(62,10),(55,28),(45,74),(36,94),(24,100),(9,98),(0,94)]],
    '√': [[(0,65),(15,61),(18,62),(34,83),(43,100),(45,98),(66,51),(84,8),(89,1),(92,0),(100,0)]],
    '\u0304': [H],  # combining macron in a mean value
    '⋅': [[(50,50)]],
    '.': [[(50,50)]],
}


# Operators for calculus, vectors and experimental results.
LESS = [(96,0),(53,22),(1,49),(2,51),(40,70),(98,98)]
RIGHT = [(65,1),(86,31),(100,48),(96,53),(62,99)]
LEFT = [(100-x,y) for x,y in RIGHT]
CIRCLE = [(56,1),(24,7),(5,34),(4,66),(24,94),(59,98),(89,80),(98,48),(90,17),(56,1),(36,3)]
PAIR = [[(0,36),(45,33),(100,30)],[(0,72),(56,69),(100,65)]]
SLASH = [(97,0),(55,46),(0,100)]


def dots(*points):
    return [[p,p] for p in points]


SIGNS.update({
    '∂': [[(18,12),(43,2),(72,9),(90,27),(93,49),(80,76),(56,95),(28,98),
           (8,84),(10,64),(26,48),(51,42),(76,50),(88,63)]],
    '∇': [[(0,6),(45,4),(97,0),(99,3),(68,58),(47,100),(44,98),(18,42),(0,6)]],
    '∞': [[(51,50),(30,9),(13,5),(1,43),(8,83),(23,94),(42,69),(63,24),(80,2),
           (94,9),(100,47),(91,85),(75,90),(51,50)]],
    '∝': [[(99,5),(72,15),(49,56),(32,88),(13,93),(1,61),(6,18),(23,5),
           (39,22),(66,78),(81,93),(100,88)]],
    '∼': [[(x,4*y) for x,y in WAVE]],
    '<': [LESS], '>': [[(100-x,y) for x,y in LESS]],
    '≤': [[(x,.68*y) for x,y in LESS], [(3,100),(53,97),(97,93)]],
    '≥': [[(100-x,.68*y) for x,y in LESS], [(1,100),(51,96),(94,95)]],
    '≠': PAIR + [SLASH],
    '≡': [[(1,6),(53,2),(96,1)],H,[(1,99),(49,95),(100,94)]],
    '∓': [[(x,100-y) for x,y in p] for p in SIGNS['±']],
    '∴': dots((50,0),(0,100),(100,100)),
    '∵': dots((0,1),(100,1),(49,99)),
    '→': [H, RIGHT], '←': [H, LEFT], '↔': [H, LEFT, RIGHT],
    '⇒': [[(.85*x,y) for x,y in p] for p in PAIR] + [RIGHT],
    '⇐': [[(16+.84*x,y) for x,y in p] for p in PAIR] + [LEFT],
    '⇔': [[(15+.70*x,y) for x,y in p] for p in PAIR] + [LEFT,RIGHT],
    '\u20d7': [H, RIGHT], '\u0302': [[(1,100),(52,1),(56,2),(100,89)]],
    '\u0303': [[(x,4*y) for x,y in WAVE]], '\u0307': dots((50,50)), '\u0308': dots((0,50),(100,50)),
    '∘': [CIRCLE], '⟂': [[(52,0),(49,52),(46,96)],[(0,100),(54,96),(99,96)]],
    '∥': [[(5,0),(2,52),(0,99)], [(100,2),(96,55),(95,97)]],
    '|': [V], '∠': [[(93,0),(48,45),(1,98),(3,100),(57,96),(100,95)]],
    '⟨': [LESS], '⟩': [[(100-x,y) for x,y in LESS]],
    '/': [SLASH], ',': [[(88,2),(97,15),(87,45),(50,82),(1,100)]],
    ':': dots((55,0),(46,100)), '…': dots((0,52),(49,50),(100,47)),
})
SIGNS['⋯'] = SIGNS['…']
SIGNS['‖'] = SIGNS['∥']

# Parallel integral strokes share the same direction. Only closed integrals get a loop.
for count, (plain, closed) in enumerate(zip('∫∬∭','∮∯∰'), 1):
    paths = [[((x+70*i)/(1+.7*(count-1)),y) for x,y in SIGNS['∫'][0]] for i in range(count)]
    SIGNS[plain] = paths
    SIGNS[closed] = paths + [[(8+.84*x,35+.3*y) for x,y in CIRCLE]]


SIGNS.update({"bb"+c:path for c,path in DOUBLE.items()})
SIGNS.update({"cal"+c:path for c,path in SCRIPT.items()})


@lru_cache(maxsize=256)
def symbol(c, width, height, nib, slant=0.):
    """Fit a stroke to its ink bounds, keeping the nib independent of line length."""
    if c.startswith("bb"):
        nib = min(nib, width*.115)
    if c in "∴∵":
        nib *= 1.5
    if c == "=":
        # Keep the two rules distinct in limits and subscripts.
        nib = min(nib, .21*height)
    if c in '−\u0304':
        # A long rule must not get thicker as the numerator grows.
        width_units = min(width, 16*nib)
        paths = [[(0,.4*nib),(.23*width_units,.23*nib),(.6*width_units,0),
                  (.85*width_units,-.06*nib),(width_units,.03*nib)]]
    else:
        box = np.maximum(1, np.array([width,height])-nib)
        paths = [np.array(path)*box/100 for path in SIGNS[c]]
        if c not in "√=±÷[]()|‖{}":  # preserve joins and small gaps in the original rules
            paths = lean(paths, slant)
    span = max(np.ptp(np.vstack(paths),axis=0).max(), nib*2)
    mask = ImageOps.invert(render(offsets(paths), (nib/span,.96)))
    return mask.crop(mask.getbbox()).resize((width,height), Image.Resampling.LANCZOS)
