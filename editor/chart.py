"""CSV line plots with the report's handwritten labels and numerical ticks."""
import csv
from math import isfinite

from PIL import Image,ImageDraw
from mathlayout import ATOMS


def series(source,name):
    path = (source/name).resolve()
    if not path.is_relative_to(source.resolve()) or path.suffix.lower()!=".csv":
        raise ValueError("曲线数据应为报告目录内的 CSV 文件")
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader = csv.reader(f)
        labels = [s.strip() for s in next(reader,[])]
        if not 2<=len(labels)<=5 or any(not s or "$" in s or "\n" in s for s in labels):
            raise ValueError("CSV 首行应提供横轴名称和 1 至 4 条曲线的名称")
        rows = []
        for i,row in enumerate(reader,2):
            if not row:
                continue
            try:
                data = list(map(float,row))
                if len(data)!=len(labels) or not all(isfinite(v) and abs(v)<=1e100 for v in data):
                    raise ValueError
            except ValueError:
                raise ValueError(f"CSV 第 {i} 行缺列或含无效数值") from None
            rows.append(data)
    if len(rows)<2 or len({r[0] for r in rows})<2:
        raise ValueError("曲线至少需要两个不同的横坐标")
    return labels,sorted(rows,key=lambda row:row[0])


def plot(labels,rows,width,px,tools):
    advance,measure,paint = tools
    def span(s):
        return sum(advance(c) for c in ATOMS.findall(s))
    def ticks(lo,hi):
        if lo==hi:
            lo,hi = lo-max(1,abs(lo)*.1),hi+max(1,abs(hi)*.1)
        vals = [lo+(hi-lo)*i/4 for i in range(5)]
        for precision in (3,5,8,12,17):
            text = [f"{v:.{precision}g}" for v in vals]
            if len(set(text))==5:
                return lo,hi,text
        raise ValueError("CSV 数值间隔过小，请先换算单位")
    xs = [r[0] for r in rows]
    ys = [y for r in rows for y in r[1:]]
    x0,x1,xt = ticks(min(xs),max(xs))
    y0,y1,yt = ticks(min(ys),max(ys))
    left = max(max(map(span,yt))+px,span(xt[0])//2+px)
    right = width-span(xt[-1])//2-px
    step = (right-left)/4
    if max(map(span,xt))+px>step or span(labels[0])>width:
        raise ValueError("横轴标注过长，请缩短名称或调整数值单位")
    top = 2*px
    bottom = top+max(8*px,round((right-left)*.39))
    image = Image.new("L",(width,bottom+4*px),255)
    draw = ImageDraw.Draw(image)
    def mark(x,y,j):
        r = max(4,px//5)
        rect = (x-r,y-r,x+r,y+r)
        if j==0:
            draw.ellipse(rect,fill=56)
        elif j==1:
            draw.rectangle(rect,fill=255,outline=64,width=2)
        elif j==2:
            draw.polygon([(x,y-r),(x+r,y+r),(x-r,y+r)],fill=80)
        else:
            draw.ellipse(rect,fill=255,outline=72,width=2)
    for i in range(5):
        x = round(left+step*i)
        y = round(bottom-(bottom-top)*i/4)
        draw.line((left-6,y,right,y),fill=216,width=1)
        draw.line((x,bottom,x,bottom+6),fill=80,width=2)
        paint(image,xt[i],x-span(xt[i])//2,bottom+10,0)
        paint(image,yt[i],left-12-span(yt[i]),y-px//2,0)
    draw.line((left,top,left,bottom,right,bottom),fill=68,width=2)
    paint(image,labels[0],(width-span(labels[0]))//2,bottom+2*px+8,0)
    total = sum(span(s)+3*px for s in labels[1:])
    if total>width:
        raise ValueError("曲线图例过长，请缩短列名")
    pos = (width-total)//2
    for j,label in enumerate(labels[1:]):
        path = [(round(left+(right-left)*(row[0]-x0)/(x1-x0)),
                 round(bottom-(bottom-top)*(row[j+1]-y0)/(y1-y0))) for row in rows]
        draw.line(path,fill=52+j*25,width=3)
        for x,y in path:
            mark(x,y,j)
        draw.line((pos,px//2,pos+px,px//2),fill=52+j*25,width=3)
        mark(pos+px//2,px//2,j)
        paint(image,label,pos+px+10,0,0)
        pos += span(label)+3*px
    return image
