"""Small report markup over the existing handwritten text and formula renderer."""
from itertools import groupby
import re
import random

from PIL import Image

from mathlayout import ATOMS
from tables import draw_table
from write import PAPER, drift_room, line_gap, line_tools, wrap


def report_pages(text, folder, size, gap, leading, margin, seed, forms, writer, source=None, paper=None, natural=False, layout=None):
    width, height = PAPER
    layout = layout or {}
    left,origin,right,bottom = layout.get("box",(margin,margin,width-margin,height-margin))
    usable = right-left
    caption = max(10,round(.74*size))
    capacity = bottom-origin-(caption+size if layout.get("footer",True) else 0)
    if capacity < size or usable < size+gap:
        raise ValueError("纸面空间不足")
    tools = {}
    def style(px):
        if px not in tools:
            tools[px] = line_tools(folder,px,gap,leading,seed,forms,writer)
        return tools[px]

    rhythm = random.Random(seed)
    drift = drift_room(size,leading) if natural else 0

    def rows(line, px, align, pad=0):
        advance,measure,paint = style(px)
        for part in wrap(line,advance,usable):
            span = sum(advance(t) for t in ATOMS.findall(part))
            if span>usable and not part.startswith("$$"):
                raise ValueError("内容超过行宽")
            offset = {"center":(usable-span)//2,"right":usable-span,"left":0}[align]
            strip = Image.new("L",(usable,measure(part)[1]+2*pad),255)
            paint(strip,part,offset,pad,0,pad)
            yield strip

    # A block is a single text line, or a list of table rows starting with its header.
    blocks = []
    extra = 0
    for table,group in groupby(text.splitlines(),lambda s:s.strip().startswith("|")):
        if table:
            px = max(8,round(.88*size))
            strips = draw_table(list(group),usable,px,style(px))
            blocks.append(("table",strips,extra))
            extra = 0
            continue
        for raw in group:
            line = raw.rstrip()
            if not line:
                extra = leading//2
                continue
            if line.startswith("@plot "):
                from chart import series,plot
                labels,data = series(source,line[6:].strip())
                px = max(12,round(.7*size))
                chart = plot(labels,data,usable,px,style(px))
                if chart.height>capacity:
                    raise ValueError("曲线图超过可写高度")
                blocks.append(("image",[chart],extra))
                extra = 0
                continue
            if line.startswith("!["):
                figure = re.fullmatch(r"!\[(.*?)\]\(([^()]+)\)",line)
                if not figure or source is None:
                    raise ValueError("插图格式应为 ![图注](文件名.png)")
                title,name = figure.groups()
                image = (source/name).resolve()
                if not image.is_relative_to(source.resolve()) or image.suffix.lower() not in (".png",".jpg",".jpeg"):
                    raise ValueError("插图必须是报告目录内的 PNG 或 JPEG")
                captions = list(rows(title,round(.85*size),"center")) if title else []
                label_h = sum(c.height+gap for c in captions)
                if label_h>=capacity:
                    raise ValueError("图注超过可用高度")
                with Image.open(image) as src:
                    photo = src.convert("L")
                photo.thumbnail((usable,capacity-label_h),Image.Resampling.LANCZOS)
                strip = Image.new("L",(usable,photo.height+label_h),255)
                strip.paste(photo,((usable-photo.width)//2,0))
                y = photo.height
                for caption_row in captions:
                    strip.paste(caption_row,(0,y+gap))
                    y += gap+caption_row.height
                blocks.append(("image",[strip],extra))
                extra = 0
                continue
            if line=="---":
                blocks.append(("break",[],0))
                extra = 0
                continue
            align,px,kind = "left",size,"text"
            for prefix,mode,factor in (("# ","center",1.42),("## ","left",1.14),
                                       ("@center ","center",1),("@right ","right",1)):
                if line.startswith(prefix):
                    line = line[len(prefix):].strip()
                    if not line:
                        raise ValueError("标题或对齐行不能为空")
                    align,px = mode,round(size*factor)
                    if prefix.startswith("#"):
                        kind = "heading"
                        px = layout.get("title_size" if prefix=="# " else "section_size",px)
                        extra = max(extra,leading//2)
                    break
            if line.strip().startswith("$$"):
                kind = "formula"
            elif kind == "text" and align != "left":
                kind = "label"
            for strip in rows(line,px,align,drift if kind=="text" else 0):
                blocks.append((kind,[strip],extra))
                extra = 0

    headers = []
    boxes = [(left,origin,right,bottom)]
    for f in layout.get("fields",[]):
        x,top,px,label = f["x"],f["y"],f["size"],f["text"]
        advance,measure,paint = style(px)
        span = sum(advance(c) for c in ATOMS.findall(label))
        r,b = x+span,top+px
        if r>width or b>height or any(x<u and r>a and top<v and b>t for a,t,u,v in boxes):
            raise ValueError("页眉超出纸面或与其他区域重叠，请调整位置或字号")
        field = Image.new("L",(span,px),255)
        paint(field,label,0,0,0)
        boxes.append((x,top,r,b))
        headers.append((field,(x,top)))

    page = Image.new("L",PAPER,255)
    clear = []
    y,number = 0,1
    def finish():
        for field,xy in headers:
            page.paste(field,xy)
        if layout.get("footer",True):
            lines = list(rows(f"- {number} -", caption,"center"))
            if len(lines)!=1:
                raise ValueError("正文框太窄，请增大宽度或关闭页码")
            footer, = lines
            page.paste(footer,(left,bottom-footer.height))
            if paper and paper.lined:
                clear.append((left,bottom-footer.height,right,bottom))
        result = paper.compose(page,clear) if paper else page
        clear.clear()
        return result

    def place(strip, top, kind):
        page.paste(strip,(left,top))
        if paper and (kind in ("image","table") or
                      (paper.lined and not paper.grid and (kind=="formula" or paper.tall(strip.height)))):
            clear.append((left,top,right,top+strip.height))

    def start(cursor, kind, parts, before):
        if paper and kind in ("text","heading","label"):
            return paper.snap(cursor,parts[0].height,before)
        return cursor+before if cursor else 0

    for i,(kind,parts,before) in enumerate(blocks):
        if kind=="break":
            if y:
                yield finish()
                page = Image.new("L",PAPER,255)
                y,number = 0,number+1
            continue
        first = sum(s.height for s in parts[:2])
        if first>capacity:
            raise ValueError("单行公式或表头和数据行超出页高")
        # Keep consecutive headings with the beginning of the following content.
        top = start(y,kind,parts,before)
        end = top+first
        if kind=="heading":
            for k,p,b in blocks[i+1:]:
                if k=="break":
                    break
                end = start(end+leading,k,p,b)+sum(s.height for s in p[:2])
                if k!="heading":
                    break
        if y and end>capacity:
            yield finish()
            page = Image.new("L",PAPER,255)
            y,number = 0,number+1
        else:
            y = top
        for strip in parts:
            if y+strip.height>capacity:
                if parts[0].height+strip.height>capacity:
                    raise ValueError("表格行过高，无法与表头同页")
                yield finish()
                page = Image.new("L",PAPER,255)
                number += 1
                place(parts[0],origin,kind)
                y = parts[0].height
            place(strip,origin+y,kind)
            y += strip.height
        free = kind=="text" and not (paper and paper.lined)
        y += line_gap(leading,drift if free else 0,rhythm)
    if y:
        yield finish()
    elif number==1:
        raise ValueError("报告没有正文")


def save_pdf(pages, path):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen.canvas import Canvas

    pdf = Canvas(str(path),pagesize=A4)
    for page in pages:
        pdf.drawImage(ImageReader(page),0,0,*A4)
        pdf.showPage()
    pdf.save()
