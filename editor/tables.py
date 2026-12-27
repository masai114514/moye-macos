"""Pipe tables. Keep inline mathematics intact, including absolute values."""
import re
from PIL import Image, ImageDraw

from mathlayout import ATOMS, WORDS
from write import wrap


def parse_table(lines):
    rows = []
    for line in lines:
        line = line.strip()
        if len(line)<2 or not line.startswith("|") or not line.endswith("|"):
            raise ValueError("表格每行首尾都要有 |")
        cells = [""]
        for c in ATOMS.findall(line[1:-1]):
            if c=="|":
                cells.append("")
            else:
                cells[-1] += c
        if rows and len(cells)!=len(rows[0]):
            raise ValueError("表格列数不一致")
        rows.append([s.strip() for s in cells])
    if len(rows)<2 or not all(rows[0]):
        raise ValueError("表格需要表头和数据")
    align = ["center"]*len(rows[0])
    if all(re.fullmatch(r":?-{2,}:?",s) for s in rows[1]):
        align = ["center" if s[0]==s[-1]==":" else "right" if s[-1]==":" else "left"
                 for s in rows.pop(1)]
    if len(rows)<2:
        raise ValueError("表格缺少数据行")
    return rows,align


def draw_table(lines, width, size, tools):
    """Return separate full-width strips so pagination never cuts a cell."""
    advance,measure,paint = tools
    rows,align = parse_table(lines)
    pad = max(5, size//3)
    gap = max(3, size//5)
    def length(s):
        return sum(advance(c) for c in ATOMS.findall(s))

    # Reserve space for the longest indivisible token, then share spare width.
    widths,needs = [],[]
    for col in zip(*rows):
        minimum = max(size, max((length(t) for c in col for t in WORDS.findall(c)), default=0))
        widths.append(minimum+2*pad)
        needs.append(max(0,max(map(length,col))-minimum))
    spare = width-sum(widths)
    if spare < 0:
        raise ValueError("表格太宽，请减少列数、缩短内容或减小字号")
    total = sum(needs)
    for i,n in enumerate(needs):
        widths[i] += spare*n//total if total>spare else n+(spare-total)//len(widths)
    widths[-1] += width-sum(widths)

    strips = []
    for r,row in enumerate(rows):
        cells = [list(wrap(c,advance,w-2*pad)) or [""] for c,w in zip(row,widths)]
        heights = [sum(measure(t)[1]+gap for t in cell)-gap for cell in cells]
        h = max(heights)+2*pad
        strip = Image.new("L",(width,h),255)
        draw = ImageDraw.Draw(strip)
        x = 0
        for cell,w,ch,mode in zip(cells,widths,heights,align):
            y = (h-ch)//2
            for t in cell:
                room = w-length(t)
                dx = room//2 if r==0 or mode=="center" else pad if mode=="left" else room-pad
                paint(strip,t,x+dx,y,0)
                y += measure(t)[1]+gap
            draw.line((x,0,x,h-1),fill=128,width=2)
            x += w
        draw.line((width-2,0,width-2,h-1),fill=128,width=2)
        draw.line((0,0,width-1,0),fill=128,width=1)
        draw.line((0,h-1,width-1,h-1),fill=100 if r==0 else 128,width=2 if r==0 else 1)
        strips.append(strip)
    return strips
