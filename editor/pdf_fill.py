"""Add transparent ink to fixed-layout PDF pages. Boxes use the visible page."""
import argparse
import json
from pathlib import Path

import pypdfium2 as pdf
from PIL import Image,ImageOps

from write import prepare,line_tools,wrap,drift_room,ATOMS

SCALE=150/72
COLORS={"blue":(25,43,70),"black":(20,21,22),"navy":(25,55,132)}


def geometry(doc):
    if pdf.raw.FPDF_GetSignatureCount(doc)>0:
        raise ValueError("请使用未签署的空白模板，修改会影响原有数字签名")
    if doc.get_formtype():
        raise ValueError("目前支持普通固定版式 PDF，请先另存静态空白副本，保留原始交互表单")
    sizes=[]
    for i in range(len(doc)):
        page=doc[i]
        try:
            w,h=page.get_size()
            if not (1<=w<=4000 and 1<=h<=4000):
                raise ValueError("页面尺寸无效或超出可渲染范围")
            sizes.append([round(w*SCALE),round(h*SCALE)])
        finally:
            page.close()
    if not sizes:
        raise ValueError("PDF 没有页面")
    return sizes


def matrix(page,rect):
    # Map visual top-left coordinates back into the rotated PDF crop box.
    l,b,r,t=page.get_bbox()
    x,y,u,v=rect
    w,h=r-l,t-b
    a,c=(u-x)*w,(v-y)*h
    return {0:pdf.PdfMatrix(a,0,0,c,l+x*w,t-v*h),
            90:pdf.PdfMatrix(0,(u-x)*h,-(v-y)*w,0,l+v*w,b+x*h),
            180:pdf.PdfMatrix(-a,0,0,-c,r-x*w,b+v*h),
            270:pdf.PdfMatrix(0,-(u-x)*h,(v-y)*w,0,r-v*w,t-x*h)}[page.get_rotation()]


def validate(fields,sizes):
    if not isinstance(fields,list):
        raise ValueError("请检查填写区域列表")
    for n,f in enumerate(fields,1):
        if not isinstance(f,dict) or type(f.get("page"))!=int or not 1<=f["page"]<=len(sizes):
            raise ValueError(f"区域 {n} 的页码无效")
        rect=f.get("rect")
        if not isinstance(rect,list) or len(rect)!=4 or not all(type(v) in (int,float) and 0<=v<=1 for v in rect):
            raise ValueError(f"区域 {n} 超出纸面")
        x,y,r,b=rect
        if x>=r or y>=b or not isinstance(f.get("text",""),str):
            raise ValueError(f"区域 {n} 坐标或文字不正确")
        for k,lo,hi in (("size",8,180),("gap",0,60),("leading",0,150)):
            if type(f.get(k))!=int or not lo<=f[k]<=hi:
                raise ValueError(f"区域 {n} 字号或间距无效")
        if f.get("align") not in ("left","center","right") or f.get("color") not in COLORS:
            raise ValueError(f"区域 {n} 的墨色或对齐方式无效")
def textbox(f,page_size,writer,folder,seed,natural):
    x,y,r,b=f["rect"]
    w,h=round((r-x)*page_size[0]),round((b-y)*page_size[1])
    size,gap,leading=f["size"],f["gap"],f["leading"]
    advance,measure,paint=line_tools(folder,size,gap,leading,seed,{},writer)
    label=f"第 {f['page']} 页「{str(f.get('name','文字'))[:36]}」"
    rows=[]
    for line in wrap(f["text"].replace("\t","    "),advance,w):
        span=sum(advance(c) for c in ATOMS.findall(line))
        if span>w:
            raise ValueError(label+"太窄，请拉宽区域或缩小字号")
        rows.append((line,{"left":0,"center":(w-span)//2,"right":w-span}[f["align"]]))
    height=len(rows)*(size+leading)-leading
    if height>h:
        raise ValueError(f"{label} 需要 {len(rows)} 行，高度还差 {height-h} 像素，请扩大区域或调小字号")
    pad=min(drift_room(size,leading),(h-height)//2) if natural else 0
    ink=Image.new("L",(w,h),255)
    start=(h-height)//2 if len(rows)==1 else pad
    for i,(line,offset) in enumerate(rows):
        strip=Image.new("L",(w,size+2*pad),255)
        paint(strip,line,offset,pad,0,pad)
        ink.paste(strip,(0,start-pad+i*(size+leading)))
    rgba=Image.new("RGBA",ink.size,COLORS[f["color"]])
    rgba.putalpha(ImageOps.invert(ink))
    return rgba


def overlay(doc,sizes,fields,writer,natural,seed):
    validate(fields,sizes)
    items=[f for f in fields if f.get("text","").strip()]
    if not items:
        raise ValueError("请在至少一个区域输入内容")
    text="\n".join(f["text"] for f in items)
    if "$" in text:
        raise ValueError("PDF 填写支持普通文字，请移除公式定界符")
    folder=prepare(text,writer)
    for n,sz in enumerate(sizes,1):
        group=[f for f in items if f["page"]==n]
        if not group:
            continue
        page=doc[n-1]
        keep=[]
        try:
            for i,f in enumerate(group):
                rgba=textbox(f,sz,writer,folder,seed+i,natural)
                bmp=pdf.PdfBitmap.from_pil(rgba)
                obj=pdf.PdfImage.new(doc)
                obj.set_bitmap(bmp)
                obj.set_matrix(matrix(page,f["rect"]))
                page.insert_obj(obj)
                keep.append((obj,bmp))
            page.gen_content()
        finally:
            page.close()

def export_batch(source,out,config,writer,natural,seed):
    from io import BytesIO
    from zipfile import ZipFile,ZIP_DEFLATED
    from records import MAX_ROWS
    from write import han

    rows,fields=config["rows"],config["fields"]
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS:
        raise ValueError(f"每批需要 1 至 {MAX_ROWS} 条数据")
    with pdf.PdfDocument(source) as doc:
        sizes=geometry(doc)
    if config["sizes"]!=sizes:
        raise ValueError("模板与 PDF 的页数、方向或纸张尺寸不符")
    validate(fields,sizes)
    last=0
    for row in rows:
        line,values=row["line"],row["values"]
        if type(line)!=int or not last<line<=10000:
            raise ValueError("请检查表格行号")
        last=line
        if (not isinstance(values,list) or len(values)!=len(fields) or
                not all(isinstance(v,str) for v in values) or sum(map(len,values))>18000):
            raise ValueError(f"第 {line} 行数据与区域不匹配或超过 18000 字符")
        if not any(v.strip() for v in values):
            raise ValueError(f"第 {line} 行没有可填写的内容")
    # Generate missing glyphs together so the model loads once for the batch.
    chars=dict.fromkeys(c for row in rows for v in row["values"] for c in v if han(c))
    if chars:
        prepare("".join(chars),writer)
    out.mkdir(parents=True)
    with ZipFile(out/"batch.zip","x",compression=ZIP_DEFLATED) as archive:
        for row in rows:
            line=row["line"]
            boxes=[dict(f,text=v) for f,v in zip(fields,row["values"])]
            with pdf.PdfDocument(source) as doc, BytesIO() as stream:
                try:
                    overlay(doc,sizes,boxes,writer,natural,seed)
                except ValueError as exc:
                    raise ValueError(f"第 {line} 行 · {exc}") from exc
                doc.save(stream)
                archive.writestr(f"row-{line:04d}.pdf",stream.getvalue())


def export(source,out,config=None,writer="1241",natural=True,seed=1):
    if out.exists():
        raise ValueError("输出目录已存在，请换一个新目录")
    if config is not None and 'rows' in config:
        return export_batch(source,out,config,writer,natural,seed)
    with pdf.PdfDocument(source) as doc:
        sizes=geometry(doc)
        if config is not None:
            if config.get("sizes")!=sizes:
                raise ValueError("模板与 PDF 的页数、方向或纸张尺寸不符")
            overlay(doc,sizes,config["fields"],writer,natural,seed)
        out.mkdir(parents=True)
        if config is not None:
            doc.save(out/"report.pdf")
    with pdf.PdfDocument(source if config is None else out/"report.pdf") as doc:
        for i,(w,h) in enumerate(sizes):
            page=doc[i]
            try:
                pic=page.render(scale=SCALE*min(1,2400/max(w,h))).to_pil()
                pic.save(out/f"page-{i+1:03}.png")
            finally:
                page.close()
    (out/"sizes.json").write_text(json.dumps(sizes))


if __name__=="__main__":
    from writers import available
    p=argparse.ArgumentParser(description="预览 PDF 或叠印手写字段")
    p.add_argument("pdf",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--config",type=Path)
    p.add_argument("--writer",choices=available(),default="1241")
    p.add_argument("--fixed",action="store_true")
    p.add_argument("--seed",type=int,default=1)
    args=p.parse_args()
    try:
        config=json.loads(args.config.read_text()) if args.config else None
        export(args.pdf,args.out,config,args.writer,not args.fixed,args.seed)
    except (ValueError,KeyError,TypeError,AttributeError,pdf.PdfiumError,OSError) as exc:
        p.error(str(exc))
