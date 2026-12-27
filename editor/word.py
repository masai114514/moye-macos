"""Convert a Word document to the report dialect, retaining content order."""
from zipfile import BadZipFile,ZipFile

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from lxml.etree import QName,XMLSyntaxError


def math(node):
    tag = QName(node).localname
    children = {QName(c).localname:c for c in node}
    if tag.endswith("Pr") or tag=="ctrlPr":
        return ""
    if tag=="t":
        return (node.text or "").replace("−","-").replace("×",r"\times ").replace("≤",r"\leq ")
    if tag in ("oMath","r","e","num","den","sup","sub","deg"):
        return "".join(map(math,node))
    if tag=="f":
        return r"\frac{"+math(children["num"])+"}{"+math(children["den"])+"}"
    if tag in ("sSup","sSub","sSubSup"):
        return "{"+math(children["e"])+"}"+"".join(
            mark+"{"+math(children[k])+"}" for k,mark in (("sub","_"),("sup","^")) if k in children)
    if tag=="rad":
        degree = math(children["deg"]) if "deg" in children else ""
        return r"\sqrt"+("["+degree+"]" if degree else "")+"{"+math(children["e"])+"}"
    raise ValueError("该 Word 公式含未支持结构 "+tag+"，请改用 $...$ 或 $$...$$")


def read_word(path, assets):
    try:
        with ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist())>64*1024*1024:
                raise ValueError("Word 文件展开后超过 64 MB")
            if "word/document.xml" not in archive.namelist():
                raise ValueError("缺少 Word 正文")
        doc = Document(path)
        return convert(doc,assets)
    except (KeyError, BadZipFile, XMLSyntaxError, RuntimeError, IndexError) as exc:
        raise ValueError("无法读取 Word 结构，请使用未加密的 .docx 文件") from exc


def convert(doc,assets):
    assets.mkdir(exist_ok=True,parents=True)
    pictures = {}
    def content(node):
        tag = QName(node).localname
        if tag=="t":
            return node.text or ""
        if tag=="tab":
            return "    "
        if tag in ("br","cr"):
            return "\n---\n" if node.get(qn("w:type"))=="page" else "\n"
        if tag=="oMath":
            return "$"+math(node)+"$"
        if tag=="oMathPara":
            return "\n"+"\n".join("$$"+math(c)+"$$" for c in node if c.tag==qn("m:oMath"))+"\n"
        if tag in ("object","pict","chart","altChunk"):
            raise ValueError("请将嵌入对象或图表改为 PNG 或 JPEG 后导入")
        if tag=="drawing":
            images = list(node.iter(qn("a:blip")))
            if len(images)!=1 or not images[0].get(qn("r:embed")):
                raise ValueError("只支持内嵌 PNG 或 JPEG 图片，无法导入链接图片、图表或组合对象")
            rid = images[0].get(qn("r:embed"))
            if rid not in pictures:
                part = doc.part.related_parts[rid]
                ext = {"image/png":"png","image/jpeg":"jpg"}.get(part.content_type)
                if not ext:
                    raise ValueError("请将 Word 图片转为 PNG 或 JPEG")
                pictures[rid] = f"word-{len(pictures)+1}.{ext}"
                (assets/pictures[rid]).write_bytes(part.blob)
            return "\n![]("+pictures[rid]+")\n"
        if tag in ("pPr","rPr","del","moveFrom","instrText"):
            return ""
        return "".join(map(content,node))

    lines = []
    titled = any(p.style.name in ("Title","标题") for p in doc.paragraphs)
    for item in doc.iter_inner_content():
        if isinstance(item,Table):
            if item._tbl.xpath(".//w:gridSpan|.//w:vMerge|.//w:tbl"):
                raise ValueError("暂不支持合并单元格或嵌套表格，请先拆分")
            for row in item.rows:
                cells = [" ".join(content(p._p).strip() for p in cell.paragraphs) for cell in row.cells]
                if any("\n" in s or "|" in s or "![](" in s for s in cells):
                    raise ValueError("表格单元格需单行文字，不能含竖线或图片")
                lines.append("| "+" | ".join(cells)+" |")
            lines.append("")
            continue
        style = item.style.name
        prefix = ""
        if style in ("Title","标题") or (style in ("Heading 1","标题 1") and not titled):
            prefix = "# "
        elif style.startswith(("Heading ","标题 ")):
            prefix = "## "
        elif item.alignment in (1,2):
            prefix = "@center " if item.alignment==1 else "@right "
        if item.paragraph_format.page_break_before:
            lines.append("---")
        for line in content(item._p).strip("\n").splitlines() or [""]:
            raw = not line.strip() or line.startswith(("![","---","$$","@plot "))
            lines.append(("" if raw else prefix)+line)
    return "\n".join(lines).strip("\n")
