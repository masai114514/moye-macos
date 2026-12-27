"""Place handwritten glyphs on MathText baselines and retain math rules and symbols."""
from dataclasses import dataclass
import re

from PIL import Image, ImageFilter

from letters import alphabet
from mathink import SIGNS, symbol
from special import special_faces

# Common TeX spellings not recognized by MathText 3.9.
ALIASES = {r"\le":r"\leq", r"\ge":r"\geq", r"\iff":r"\Leftrightarrow",
           r"\implies":r"\Rightarrow", r"\impliedby":r"\Leftarrow", r"\omicron":"ο",
           r"\lVert":r"\Vert", r"\rVert":r"\Vert", r"\lvert":"|", r"\rvert":"|"}

# A whole expression (or an escaped dollar sign) moves as a single unit.
MATH = re.compile(r'\\\$|\$\$[^$\n]+\$\$|\$[^$\n]+\$|\$')
ATOMS = re.compile(MATH.pattern + r"|.")
WORDS = re.compile(MATH.pattern + r"|\d+(?:\.\d+)?[°%℃]?|[A-Za-z]+|.")


@dataclass
class Formula:
    mask: Image.Image
    ascent: int
    display: bool


def rasterize(layout, pen, base_size):
    """MathText fixes the baselines and rules. Use sampled strokes in Latin slots."""
    import numpy as np
    from matplotlib.ft2font import FT2Image, LOAD_NO_HINTING

    pad = round(max((sz for _,sz,*_ in layout.glyphs), default=4)) + 2
    baseline = pad + round(layout.height - layout.depth)
    surface = FT2Image(round(layout.width)+2*pad, round(layout.height)+2*pad)
    pixels = np.asarray(surface)
    def place(mask, left, top):
        part = pixels[top:top+mask.height, left:left+mask.width]
        np.maximum(part, np.asarray(mask), out=part)

    occurrences = {}
    for font, size, code, x, y in layout.glyphs:
        font.set_size(size, 144)
        glyph = font.load_char(code, flags=LOAD_NO_HINTING)
        left = pad + round(x)
        top = baseline - round(y + glyph.horiBearingY/64)
        c = chr(code)
        face = font.postscript_name
        if face in ("STIXGeneral-Italic", "STIXNonUnicode-Italic"):
            c = special_faces().get((face,code), c)
        bold = face in ("DejaVuSans-Bold", "DejaVuSans-BoldOblique")
        if c in pen.paths and (bold or face in ("DejaVuSans", "DejaVuSans-Oblique")):
            advance = glyph.linearHoriAdvance/65536
            # Keep repeated letters distinct without moving baselines or script boxes.
            variant = occurrences.get(c,0)
            occurrences[c] = (variant+1) % 4
            mask = pen.glyph(c, advance, glyph.height/64, variant)
            if bold:
                mask = mask.filter(ImageFilter.MaxFilter(2*max(1,round(size*.04))+1))
            left += round((advance-mask.width)/2)
            place(mask, left, top)
        elif c in SIGNS and (face in ("DejaVuSans", "DejaVuSansDisplay", "STIXGeneral-Regular")
                             or face.startswith("STIXSize") or c.startswith(("bb","cal"))):
            nib = max(2., pen.width*size)
            left = pad + round(x + glyph.horiBearingX/64)
            w, h = max(1,round(glyph.width/64)), max(1,round(glyph.height/64))
            if c in "[](){}" and h > 2*size:
                nib = max(nib, .02*h)
            if c in "|‖":
                # Stretch determinant bars vertically without scaling the nib.
                nib = min(nib, max(2.,base_size*pen.width))
                bar = min(w,round(nib*(1.28 if c=="|" else 4.2)))
                left += (w-bar)//2
                w = bar
            if c == "√":
                # The roof starts at the advance, even for extended STIX radicals.
                edge = x + glyph.linearHoriAdvance/65536
                for rx, ry, _, rh in layout.rects:
                    if abs(rx-edge) < 1 and abs(ry+rh-y-glyph.horiBearingY/64) < 2:
                        nib = max(2., rh*8*pen.width)
                        top = baseline - round(ry+rh)
                        w = pad + round(rx + 1.6*nib) - left
                        break
            place(symbol(c, w, h, nib, pen.slant), left, top)
        else:
            font.draw_glyph_to_bitmap(surface, left, top, glyph, antialiased=True)

    for x, y, w, h in layout.rects:
        left = pad + round(x)
        top = baseline - round(y+h)
        # Fraction bars, overlines and radical roofs have separate MathText boxes.
        place(symbol("−", max(1,round(w)), max(1,round(h)), max(2.,h*8*pen.width)), left, top)

    mask = Image.fromarray(pixels)
    bounds = mask.getbbox()
    if not bounds:
        raise ValueError("公式没有可显示的内容")
    mask = mask.crop(bounds)
    mask = mask.resize(((mask.width+1)//2, (mask.height+1)//2), Image.Resampling.LANCZOS)
    return mask, round((baseline-bounds[1])/2)


def typeset(text, size, width, gap, writer="1241"):
    """Validate all expressions before the first page is written."""
    formulas = {}
    if "$" not in text:
        return formulas
    from matplotlib.font_manager import FontProperties
    from matplotlib.mathtext import MathTextParser

    parser = MathTextParser("path")
    grids = None
    pen = alphabet(writer)
    for number, line in enumerate(text.splitlines(), 1):
        for token in MATH.findall(line):
            if token == r"\$":
                continue
            display = token.startswith("$$")
            n = 2 if display else 1
            expr = token[n:-n].strip()
            where = f"第 {number} 行"
            if token == "$" or not expr:
                raise ValueError(f"{where} 公式为空或 $ 未配对，正文的美元符号请写成 \\$")
            if display and line.strip() != token:
                raise ValueError(f"{where} 独立公式 $$...$$ 需要单独占一行")
            if re.search(r"[\u3400-\u9fff]", expr):
                raise ValueError(f"{where} 请将中文放在公式外")
            if token in formulas:
                continue
            # Supersample before scaling back to the text's pixel size.
            prop = FontProperties(size=size*(.93 if display else .78), math_fontfamily="dejavusans")
            try:
                source = re.sub(r"\\[a-zA-Z]+", lambda m: ALIASES.get(m[0], m[0]), expr)
                if r"\begin" in source or r"\end" in source:
                    from grids import GridParser
                    if grids is None:
                        grids = GridParser()
                    result = grids.layout(source, prop)
                else:
                    result = parser.parse("$" + source + "$", dpi=144, prop=prop)
                mask, ascent = rasterize(result, pen, prop.get_size_in_points())
            except ValueError as error:
                raise ValueError(f"{where} 公式 {token} 无法排版，{error}") from error
            if mask.width + (0 if display else gap) > width:
                raise ValueError(f"{where} 公式超过正文宽度，请拆分公式或减小 --size")
            formulas[token] = Formula(mask, ascent, display)
    return formulas
