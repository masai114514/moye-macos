import re
from mathlayout import MATH

def visible(text, report, source=None):
    if report:
        if source and "@plot " in text:
            from chart import series
            def labels(match):
                return " ".join(series(source,match[1].strip())[0])
            text = re.sub(r"^@plot (.+)$",labels,text,flags=re.M)
        text = re.sub(r"^!\[(.*?)\]\([^()\n]+\)[ \t]*$",r"\1",text,flags=re.M)
    return MATH.sub("",text)


