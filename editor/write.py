"""Set UTF-8 text as A4 PNG pages using the 009 handwriting pipeline."""
import argparse
from tempfile import TemporaryDirectory
from pathlib import Path
import random
from math import sin, tau

from PIL import Image, ImageDraw, ImageFont, ImageChops
from optical import position, next_form, shape, rhythm as pen_rhythm

from tips import tips, vary, fit_variant
from letters import alphabet
from mathink import symbol
from greek import GREEK
from mathlayout import ATOMS, WORDS, typeset

import os
import sys
OUT = Path(os.environ["MOYE_CACHE"])
FONT = Path(sys.prefix)/"lib/python3.12/site-packages/matplotlib/mpl-data/fonts/ttf/DejaVuSans.ttf"
PAPER = (1240, 1754)  # A4, 150 dpi
SYMBOLS = str.maketrans("，；：！？（）【】《》", ",;:!?()[]<>")
OPEN = "（(【[《“‘"
CLOSE = "，。！？、；：）】》”’.,!?;:)]°%"


def han(c):
    return "\u4e00" <= c <= "\u9fff"


def glyph_file(folder, c):
    if folder.name == "sdt":
        custom = Path(__file__).with_name("sdt-glyphs") / (c + ".png")
        if custom.is_file():
            return custom
        generated = folder / (c + ".png")
        if generated.is_file():
            return generated
        fallback = Path(__file__).with_name("demo-glyphs") / (c + ".png")
        if fallback.is_file():
            return fallback
    if folder.name=="1241":
        demo = Path(__file__).with_name("demo-glyphs")/(c+".png")
        if demo.is_file():
            return demo
    return folder / (c+".png")


def prepare(text, writer):
    chars = "".join(dict.fromkeys(c for c in text if han(c)))
    bad = sorted({c for c in text if not (han(c) or c in GREEK or " " <= c <= "~" or
                  c in "\n　°±×÷—…℃" + OPEN + CLOSE)})
    if bad:
        raise ValueError(f"不支持的字符 {bad}")
    folder = OUT/"glyphs"/writer
    missing = [c for c in chars if not glyph_file(folder,c).exists()]
    if missing:
        from generate import build_glyphs
        build_glyphs(writer, missing, folder)
    print(f"汉字 {len(chars)} 个，新增 {len(missing)} 个，复用 {len(chars)-len(missing)} 个")
    return folder


def wrap(text, advance, width):
    """Preserve explicit lines. Keep short numbers, units and punctuation together."""
    for line in text.splitlines():
        if line.strip().startswith("$$"):
            yield line.strip()
            continue
        groups = []
        for token in WORDS.findall(line):
            if groups and (token in CLOSE or groups[-1][-1] in OPEN):
                groups[-1] += token
            else:
                groups.append(token)
        row, used = "", 0
        for group in groups:
            atoms = ATOMS.findall(group)
            size = sum(map(advance, atoms))
            for piece in (atoms if size > width else [group]):
                step = advance(piece) if size > width else size
                if row and used + step > width:
                    yield row
                    row, used = "", 0
                row += piece
                used += step
        yield row


def line_tools(folder, size, gap, leading, seed, formulas, writer):
    """Use the same glyph metrics and drawing code for pages, headings and cells."""
    rng = random.Random(seed)
    font = ImageFont.truetype(str(FONT), round(size*.78))

    pen = alphabet(writer)

    def advance(c):
        if c in formulas:
            return formulas[c].mask.width + gap
        if c == r"\$":
            c = "$"
        if c in "，。；：、！？”°":
            return size//2 + gap
        if c in pen.paths:
            return max(size//3, round(font.getlength(c))) + gap//2
        if han(c) or c == "　":
            return size + gap
        if c in "，。；：、":
            return size//2 + gap
        return max(size//3, round(font.getlength(c.translate(SYMBOLS)))) + gap

    counts = {}
    baseline = round(.82*size)

    def measure(line):
        atoms = ATOMS.findall(line)
        above, below = baseline, size-baseline
        for c in atoms:
            if c in formulas:
                f = formulas[c]
                above = max(above, f.ascent)
                below = max(below, f.mask.height-f.ascent)
        row_height = above + below
        return above, row_height

    motion = random.Random(seed)
    forms = random.Random(seed)
    pace = random.Random(seed+1)
    orders = {}
    ends = {}
    stroke_rng = random.Random(seed+2)
    latin_rng = random.Random(seed+3)
    latin_orders = {}
    latin_last = {}

    def latin_variant(c):
        """Cycle through seeded pen-motion variants without adjacent repeats."""
        order = latin_orders.get(c)
        if order is None or not order:
            order = list(range(7))
            latin_rng.shuffle(order)
            previous = latin_last.get(c)
            if previous is not None and order[-1] == previous:
                order[0], order[-1] = order[-1], order[0]
            latin_orders[c] = order
        value = latin_orders[c].pop()
        latin_last[c] = value
        return value

    def paint(page, line, x, y, margin, drift=0):
        width, height = page.size
        draw = ImageDraw.Draw(page)
        atoms = ATOMS.findall(line)
        above, _ = measure(line)
        origin = y + above - baseline
        previous = None
        if drift:
            flow = pen_rhythm(pace)
            phase = motion.uniform(0,tau)
            period = motion.uniform(13,25)
        latin_run = None
        latin_run_index = 0
        for i,c in enumerate(atoms):
            is_latin = c.isascii() and c.isalnum()
            next_is_latin = (i + 1 < len(atoms) and atoms[i + 1].isascii()
                             and atoms[i + 1].isalnum())
            if drift and is_latin:
                if latin_run is None:
                    latin_run = {
                        "spacing": latin_rng.choice((-1, 0, 0, 1)),
                        "shear": latin_rng.uniform(-0.018, 0.018),
                        "scale": latin_rng.uniform(0.985, 1.015),
                        "digit_scale": latin_rng.uniform(0.965, 1.025),
                        "digit_lift": latin_rng.choice((-1, 0, 0, 1)),
                        "jitter": random.Random(seed + i * 29 + len(line) * 7),
                    }
                    latin_run_index = 0
                run = latin_run
            else:
                run = None
                latin_run = None
            y = origin
            if not han(c):
                previous = None
            if drift:
                y += round(.72*drift*sin(phase+tau*i/period))
            step = advance(c)
            if run is not None and next_is_latin:
                # Keep spacing variation coherent within a word and slightly
                # irregular between words without changing line wrapping much.
                step += run["spacing"] + run["jitter"].choice((-1, 0, 0, 1))
            if c == r"\$":
                c = "$"
            if c in formulas:
                f = formulas[c]
                left = (width-f.mask.width)//2 if f.display else x
                top = y + baseline - f.ascent
                page.paste(pen.ink, (left, top, left+f.mask.width, top+f.mask.height), f.mask)
            elif han(c):
                with Image.open(glyph_file(folder,c)) as strip:
                    n = strip.width//strip.height
                    if drift:
                        index = next_form(orders,c,n,forms)
                    else:
                        index = counts.get(c, 0) % n
                        counts[c] = index + 1
                    left = index * strip.height
                    glyph = strip.crop((left, 0, left+strip.height, strip.height))
                side = size - rng.randint(0, size//18)
                dx = min(gap//2, size//24)
                dy = min(leading//2, size//16)
                if drift:
                    scale,shift,lift = next(flow)
                    h = min(size,max(1,round(side*(1+.05*scale))))
                    w = min(size,max(1,round(size*(.985+.035*scale+pace.uniform(-.035,.035)))))
                    tile = shape(glyph,w,h,shift)
                    dx,bias,previous = position(tile,step,previous,.038*size*shift)
                    px = max(margin,min(width-margin-w,x+dx))
                    key = c,index
                    if key not in ends:
                        ends[key] = None
                    else:
                        if ends[key] is None:
                            ends[key] = tips(glyph)
                        candidate = vary(glyph,ends[key],stroke_rng)
                        if candidate is not glyph:
                            alt = shape(candidate,w,h,shift)
                            tile = fit_variant(tile,alt,x-px,x+step-px)
                    py = y+(size-h)//2+bias+round(.35*drift*lift)
                    py = max(margin,min(height-margin-h,py))
                    # Faint tile edges must not erase a neighbour.
                    back = page.crop((px,py,px+w,py+h))
                    page.paste(ImageChops.darker(back,tile),(px,py))
                    x += step
                    continue
                else:
                    dx = rng.randint(-dx, dx)
                px = x + (size-side)//2 + dx
                py = y + (size-side)//2 + rng.randint(-dy, dy)
                px = max(margin, min(width-margin-side, px))
                py = max(margin, min(height-margin-side, py))
                page.paste(glyph.resize((side,side), Image.Resampling.LANCZOS), (px,py))
            elif c in pen.paths:
                _, top, _, bottom = font.getbbox(c, anchor="ls")
                advance_px = step-gap//2
                variant = latin_variant(c) if drift else 0
                tiny_symbol = c in pen.TINY_SYMBOLS
                glyph_height = (size if tiny_symbol else
                                max(bottom-top, round(size*.62)) if c == "*" else
                                max(bottom-top, round(size*.38)) if c == "°" else bottom-top)
                digit_lift = 0
                if run is not None and c.isdigit():
                    digit_lift = run["digit_lift"]
                mask = pen.glyph(c, advance_px, glyph_height, variant=variant)
                if run is not None and c.isdigit():
                    mask = mask.resize((max(1, round(mask.width * run["digit_scale"])),
                                        max(1, round(mask.height * run["digit_scale"]))),
                                       Image.Resampling.LANCZOS)
                if run is not None and (abs(run["shear"]) > 1e-4 or abs(run["scale"]-1) > 1e-4):
                    mw, mh = mask.size
                    scale = run["scale"]
                    sh = run["shear"]
                    cx, cy = (mw-1)/2, (mh-1)/2
                    # Shared word-level slant and size make adjacent letters
                    # feel written in one motion while retaining glyph variety.
                    coeffs = (1/scale, -sh/scale, cx-(cx-sh*cy)/scale,
                              0, 1/scale, cy-cy/scale)
                    mask = mask.transform(mask.size, Image.Transform.AFFINE, coeffs,
                                          resample=Image.Resampling.BICUBIC, fillcolor=0)
                latin_run_index += int(run is not None)
                left = x + (advance_px-mask.width)//2
                if tiny_symbol:
                    top = y + baseline - round(mask.height * .82)
                elif c in ("*", "°"):
                    top = y + baseline + bottom - mask.height
                elif c.isdigit() and run is not None:
                    top = y + baseline + bottom - mask.height - digit_lift
                else:
                    top += y + baseline
                page.paste(pen.ink, (left, top, left+mask.width, top+mask.height), mask)
            elif c in "=+±×÷":
                # Measurement lines such as U = 3 V also occur outside math mode.
                a, b, r, d = font.getmask(c).getbbox()
                left, top = x+a, y+baseline+font.getbbox(c, anchor="ls")[1]+b
                mask = symbol(c, r-a, d-b, max(1., pen.width*font.size/2), pen.slant)
                page.paste(pen.ink, (left,top,left+mask.width,top+mask.height), mask)
            elif c == "、":
                draw.line((x, y+size*.68, x+size*.17, y+size*.85),
                          fill=85, width=max(1,size//14))
            elif c == "。":
                r = max(2, size//6)
                draw.ellipse((x, y+size-r, x+r, y+size-1), outline=85, width=max(1,size//20))
            elif not c.isspace():
                draw.text((x, y+baseline), c.translate(SYMBOLS),
                          font=font, fill=85, anchor="ls")
            x += step

    return advance, measure, paint


def drift_room(size, leading):
    return min(size//11, leading//5)


def line_gap(leading, drift, rng):
    # Remove the two padding bands, then vary the remaining whitespace.
    return leading-2*drift+(rng.randint(-drift,drift) if drift else 0)


def pages(text, folder, size, gap, leading, margin, seed, formulas=None, writer="1241", paper=None, natural=False):
    width, height = PAPER
    usable = width - 2*margin
    if formulas is None:
        formulas = typeset(text, size, usable, gap, writer)
    if height - 2*margin < size or usable < size + gap:
        raise ValueError("纸面不足以容纳一个字，请调小字号或页边距")
    advance, measure, paint = line_tools(folder,size,gap,leading,seed,formulas,writer)
    page = None
    clear = []
    rhythm = random.Random(seed)
    y = margin
    for line in wrap(text, advance, usable):
        above, row_height = measure(line)
        display = line.startswith("$$")
        drift = drift_room(size,leading) if natural and not display else 0
        row_height += 2*drift
        if paper and not display:
            y = margin+paper.snap(y-margin,row_height)
        if row_height > height - 2*margin:
            raise ValueError("公式超出可用页高，请减小字号")
        if page is None or y + row_height > height - margin:
            if page is not None:
                yield paper.compose(page,clear) if paper else page
                clear.clear()
            page = Image.new("L", PAPER, 255)
            y = margin
        if drift:
            strip = Image.new("L",(usable,row_height),255)
            paint(strip,line,0,drift,0,drift)
            page.paste(strip,(margin,y))
        else:
            paint(page,line,margin,y,margin)
        if paper and paper.lined and not paper.grid and (display or paper.tall(row_height)):
            clear.append((margin,y,width-margin,y+row_height))
        y += row_height + (leading if paper and paper.lined else line_gap(leading,drift,rhythm))
    if page is not None:
        yield paper.compose(page,clear) if paper else page


def main():
    from writers import available
    parser = argparse.ArgumentParser(description="UTF-8 TXT 转 A4 手写 PNG，.md 和 .docx 报告另含 PDF，行内 $...$、独立行 $$...$$，长度单位为像素")
    parser.add_argument("files", nargs="+", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--writer", choices=available(), default="1241")
    parser.add_argument("--size", type=int, default=36, help="汉字大小")
    parser.add_argument("--gap", type=int, default=4, help="字间空隙")
    parser.add_argument("--leading", type=int, default=20, help="行间空隙")
    parser.add_argument("--margin", type=int, default=90, help="四边页边距")
    parser.add_argument("--analysis",type=Path,help="测量模型 JSON，使用 Markdown 同目录的 data.csv")
    parser.add_argument("--template", type=Path, help="正文框、标题字号和页眉字段 JSON")
    sheet = parser.add_mutually_exclusive_group()
    sheet.add_argument("--paper", choices=("white","ruled","grid"), default="white",
                       help="白纸、横线纸、方格纸")
    sheet.add_argument("--background", type=Path, help="自定义竖版 A4 PNG 或 JPEG 底图")
    parser.add_argument("--natural", action="store_true", help="按种子轻微改变正文基线、字距和行距")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=OUT/"pages")
    args = parser.parse_args()
    if args.size < 8 or min(args.margin, args.leading, args.gap) < 0:
        parser.error("字号至少 8 像素，间距和页边距不能为负")
    if args.size + args.gap + 2*args.margin > PAPER[0]:
        parser.error("纸面不足以容纳一个字，请调小字号或页边距")
    if len({p.stem for p in args.files}) != len(args.files):
        parser.error("同一批次的输入文件名不能重复")
    temp = TemporaryDirectory()
    try:
        from template import layout
        settings = layout(args.template,args.margin)
        x,y,r,b = settings["box"]
        if args.template and any(f.suffix.lower()==".txt" for f in args.files):
            raise ValueError("模板用于报告，请将 TXT 正文另存为 .md")
        paper = None
        if args.paper != "white" or args.background:
            from paper import Paper
            paper = Paper(args.paper,args.background,PAPER,args.size,args.leading,args.margin,settings["box"])
        docs,reports = {},{}
        for p in args.files:
            if p.suffix.lower()==".docx":
                from word import read_word
                reports[p.stem] = Path(temp.name)/p.stem
                docs[p.stem] = read_word(p,reports[p.stem])
            else:
                docs[p.stem] = p.read_text(encoding="utf-8-sig").expandtabs(4)
                if p.suffix.lower()==".md":
                    reports[p.stem] = p.parent
        results = {}
        if not args.analysis and any("@measure " in d for d in docs.values()):
            raise ValueError("计算段需要 --analysis 配置")
        if args.analysis:
            from measure import expand
            import json
            settings_model = json.loads(args.analysis.read_text(encoding="utf-8-sig"))
            for name,text in docs.items():
                if name not in reports:
                    raise ValueError("计算段需要 Markdown 正文")
                docs[name],results[name] = expand(text,reports[name],settings_model)
        formulas = {}
        for name, text in docs.items():
            if not text.strip():
                raise ValueError(f"{name} 没有正文")
            if any((args.out/name).glob("page-*.png")) or (args.out/name/"report.pdf").exists():
                raise ValueError(f"{args.out/name} 已有页面，请换一个 --out 目录")
            try:
                formulas[name] = typeset(text, args.size, r-x, args.gap, args.writer)
            except ValueError as error:
                raise ValueError(f"{name} {error}") from error
        from usage import visible
        bodies = {key:visible(value,key in reports,reports.get(key)) for key,value in docs.items()}
        fields = "\n".join(f["text"] for f in settings.get("fields",[]))
        folder = prepare("\n".join([*bodies.values(),fields]),args.writer)
        for name, text in docs.items():
            target = args.out/name
            target.mkdir(parents=True, exist_ok=True)
            params = (text,folder,args.size,args.gap,args.leading,args.margin,args.seed,formulas[name],args.writer)
            if name in reports:
                from report import report_pages, save_pdf
                images = list(report_pages(*params,source=reports[name],paper=paper,natural=args.natural,layout=settings))
                save_pdf(images,target/"report.pdf")
                print(target/"report.pdf")
            else:
                images = pages(*params,paper=paper,natural=args.natural)
            for number, page in enumerate(images, 1):
                filename = target/f"page-{number:03}.png"
                page.save(filename, dpi=(150,150))
                print(filename)
            if name in results:
                (target/"results.json").write_text(json.dumps(results[name],ensure_ascii=False,indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    finally:
        temp.cleanup()


if __name__ == "__main__":
    main()
