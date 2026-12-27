"""Template coordinates are pixels on the 1240 x 1754 page."""
import json

from write import PAPER


def layout(path, margin):
    data = json.loads(path.read_text(encoding="utf-8-sig")) if path else {}
    width,height = PAPER
    if not isinstance(data,dict) or set(data)-{"box","title_size","section_size","footer","fields"}:
        raise ValueError("不支持的模板格式")
    box = data.setdefault("box",[margin,margin,width-margin,height-margin])
    if not isinstance(box,list) or len(box)!=4 or not all(type(v)==int for v in box):
        raise ValueError("正文框需给出左、上、右、下四个坐标")
    x,y,r,b = box
    if not (0<=x<r<=width and 0<=y<b<=height):
        raise ValueError("正文框超过纸面或宽高无效")
    if type(data.get("footer",True))!=bool or not isinstance(data.get("fields",[]),list):
        raise ValueError("请检查页码和页眉格式")
    for key in ("title_size","section_size"):
        if key in data and (type(data[key])!=int or not 8<=data[key]<=180):
            raise ValueError("标题字号范围为 8 至 180")
    for f in data.get("fields",[]):
        if (not isinstance(f,dict) or set(f)!={"x","y","text","size"}
            or not isinstance(f["text"],str) or not f["text"].strip()
            or any(c in f["text"] for c in "\r\n$") or len(f["text"])>120
            or not all(type(f[k])==int for k in ("x","y","size"))
            or not 8<=f["size"]<=180 or not 0<=f["x"]<width or not 0<=f["y"]<height):
            raise ValueError("页眉需要有效的坐标、字号与单行文字")
    return data
