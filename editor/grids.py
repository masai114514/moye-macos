"""MathText 3.9 adapter for rows of handwritten math, without replacing its global parser."""
import re

from matplotlib import _mathtext as mt
from matplotlib.ft2font import LOAD_NO_HINTING

FENCES = {"cases": (r"\{","."), "aligned": (".","."),
          "matrix": (".","."), "pmatrix": ("(",")"), "bmatrix": ("[","]"),
          "vmatrix": ("|","|"), "Vmatrix": (r"\Vert",r"\Vert")}
ENV = re.compile(r"\\begin\{([A-Za-z]+)\}((?:(?!\\(?:begin|end)\{).)*)\\end\{([A-Za-z]+)\}")


class GridParser(mt.Parser):
    def layout(self, expr, prop):
        if re.search(r"[\ue000-\uf8ff]", expr):
            raise ValueError("矩阵不支持私用区字符")
        self.blocks = {}
        font = mt.DejaVuSansFonts(prop, LOAD_NO_HINTING)

        def parse(s):
            return self.parse("$"+s+"$", font, prop.get_size_in_points(), 144)

        # Replace each innermost environment by one math atom. Its cells have
        # already been parsed before the surrounding fraction or script shrinks it.
        while match := ENV.search(expr):
            name, body, end = match.groups()
            if name != end or name not in FENCES:
                raise ValueError(f"不支持或不匹配的环境 {name} / {end}")
            lines = body.strip().split(r"\\")
            if len(lines)>1 and not lines[-1].strip():
                lines.pop()
            rows = [[c.strip() for c in line.split("&")] for line in lines]
            if any(len(row)!=len(rows[0]) or not all(row) for row in rows):
                raise ValueError(f"{name} 各行列数须一致且单元格不能为空")
            if name in ("cases","aligned") and len(rows[0]) > 2:
                raise ValueError(f"{name} 最多两列")
            cells = [[parse(c) for c in row] for row in rows]
            marker = chr(0xe000+len(self.blocks))
            self.blocks[marker] = (name,cells)
            expr = expr[:match.start()] + marker + expr[match.end():]
        if r"\begin" in expr or r"\end" in expr:
            raise ValueError("公式环境缺少配对的 begin 或 end")
        return mt.ship(parse(expr)).to_vector()

    def symbol(self, s, loc, toks):
        key = toks["sym"]
        if key not in self.blocks:
            return super().symbol(s,loc,toks)
        name, cells = self.blocks[key]
        state = self.get_state()
        em = state.fontsize*state.dpi/72
        widths = [max(c.width for c in col) for col in zip(*cells)]
        lines = [mt.Vbox(0,.11*em)]
        for row in cells:
            parts = [mt.Hbox(.12*em)]
            for i,cell in enumerate(row):
                if i:
                    parts.append(mt.Hbox((.06 if name=="aligned" else .55)*em))
                space = widths[i]-cell.width
                if name=="aligned" and i==0:
                    left = space
                elif name in ("cases","aligned"):
                    left = 0
                else:
                    left = space/2
                parts.extend([mt.Hbox(left), cell, mt.Hbox(space-left)])
            parts.append(mt.Hbox(.12*em))
            lines.extend([mt.Hlist(parts), mt.Vbox(0,.26*em)])
        lines[-1] = mt.Vbox(0,.11*em)
        block = mt.Vlist(lines)
        eq = mt.Char("=", state)
        block.shift_amount = (block.height-block.depth-eq.height+eq.depth)/2
        left, right = FENCES[name]
        return [self._auto_sized_delimiter(left,[mt.Hlist([block])],right)]
