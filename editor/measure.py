"""Create tables, substitutions and first-order propagation from one measurement CSV."""
import ast
import math
import operator
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

import sympy as sp

from chart import series
from uncertainty import MeasurementData, UncertaintyPropagator


def model(source,means):
    """Build symbolic arithmetic from a short expression, without evaluating Python."""
    if not isinstance(source,str) or not 1<=len(source)<=100:
        raise ValueError("请输入不超过 100 字符的计算式")
    def build(node):
        if isinstance(node,ast.Name) and node.id in means:
            return sp.Symbol(node.id)
        if isinstance(node,ast.Constant) and type(node.value) in (int,float) and abs(node.value)<=1e12:
            return sp.Rational(str(node.value))
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub):
            return -build(node.operand)
        if isinstance(node,ast.BinOp):
            a,b = build(node.left),build(node.right)
            if isinstance(node.op,ast.Pow):
                if b.is_Integer and -6<=b<=6 and not isinstance(node.left,ast.BinOp):
                    return a**b
                raise ValueError("幂仅支持单个变量的整数次方，范围 -6 至 6")
            if isinstance(node.op,ast.Div) and abs(float(b.subs(means)))==0:
                raise ValueError("在测量均值处分母为零")
            for kind,op in ((ast.Add,operator.add),(ast.Sub,operator.sub),
                            (ast.Mult,operator.mul),(ast.Div,operator.truediv)):
                if isinstance(node.op,kind):
                    return op(a,b)
        raise ValueError("请使用数据列名、数字、括号和 + - * / ^")
    try:
        expr=build(ast.parse(source.strip().replace("^","**"),mode="eval").body)
    except (SyntaxError,TypeError,ArithmeticError):
        raise ValueError("计算式无效或均值不在定义域内") from None
    if not expr.free_symbols or expr.has(sp.zoo,sp.nan):
        raise ValueError("计算式需要依赖至少一个测量变量")
    return expr


def rounded(value,u):
    # Two significant digits for uncertainty, shared decimal place for the estimate.
    if not u:
        return f"{value:.8g} ± 0"
    with localcontext() as ctx:
        ctx.prec=100
        uncertainty=Decimal(str(u))
        def step(n):
            return Decimal(1).scaleb(n.adjusted()-1)
        place=step(uncertainty.quantize(step(uncertainty),rounding=ROUND_HALF_UP))
        v,e=[Decimal(str(x)).quantize(place,rounding=ROUND_HALF_UP) for x in (value,u)]
        return f"{v:f} ± {e:f}"


def unit(text):
    if not isinstance(text,str) or not re.fullmatch(r"[a-zA-Z0-9%°℃*/^ .-]{0,16}",text):
        raise ValueError("单位请用简短符号，如 mm、mm^2 或 1/m")
    return text.strip()


def analyze(source,settings):
    headers,rows=series(source,"data.csv")
    names=headers[1:]
    if len(set(names))!=len(names) or not all(re.fullmatch("[a-eg-zA-Z]",v) for v in names):
        raise ValueError("首列是序号，测量列名需为不同的单个英文字母，保留 f 作为结果")
    if len(rows)>500 or len(set(r[0] for r in rows))!=len(rows):
        raise ValueError("请使用不重复的序号，最多 500 次测量")
    limits=settings.get("limits","").split(",")
    units=settings.get("units","").split(",") if settings.get("units") else [""]*len(names)
    if len(limits)!=len(names) or len(units)!=len(names):
        raise ValueError("每个测量列需对应一个误差限和单位，使用英文逗号分隔")
    stats={}
    labels=[headers[0]]
    values={}
    rowsummary=["| $x_i$ | $\\bar{x}_i$ | $u_A$ | $u_B$ | $u_c$ |"]
    for i,(name,err,raw) in enumerate(zip(names,limits,units),1):
        try:
            limit=float(err)
        except ValueError:
            raise ValueError("误差限应为正数") from None
        if not 0<limit<=1e12 or any(abs(row[i])>1e12 for row in rows):
            raise ValueError("误差限须为正，测量值和误差限绝对值不能超过 1e12")
        data=MeasurementData([r[i] for r in rows],limit)
        stats[name]=data
        label=(name+" "+unit(raw)).strip()
        labels.append(label)
        rowsummary.append("| "+label+" | "+" | ".join(f"{num:.5g}" for num in (data.mean,data.ua,data.ub,data.uc))+" |")
        values[name+".mean"]=f"{data.mean:.7g}"
        values[name+".result"]=(rounded(data.mean,data.uc)+" "+unit(raw)).strip()
    means={k:float(v.mean) for k,v in stats.items()}
    expr=model(settings["expression"],means)
    prop=UncertaintyPropagator(expr)
    points={sp.Symbol(k):v for k,v in means.items()}
    errors={sp.Symbol(k):d.uc for k,d in stats.items()}
    try:
        value,uc=prop.propagate_uncertainty(points,errors)
        partial=prop.evaluate_partials(points)
    except (TypeError,ArithmeticError):
        raise ValueError("均值处计算式或偏导数无效") from None
    if not all(math.isfinite(v) and abs(v)<1e32 and (v==0 or abs(v)>1e-30)
               for v in (value,uc,*partial.values())):
        raise ValueError("结果超出显示范围，请换算单位或检查计算式")
    values["f.result"]=(rounded(value,uc)+" "+unit(settings.get("unit",""))).strip()
    table=["| "+" | ".join(labels)+" |"]+["| "+" | ".join(format(n,".12g") for n in row)+" |" for row in rows]
    direct=[r"$$u_A=\frac{s}{\sqrt{n}},\quad u_B=\frac{\Delta}{\sqrt{3}},\quad u_c=\sqrt{u_A^2+u_B^2}$$"]
    for k,d in stats.items():
        direct.append(fr"$$u_{{{k}}}=\sqrt{{{d.ua:.5g}^2+({d.instrument_error:g}/\sqrt{{3}})^2}}\approx {d.uc:.5g}$$")
    steps=["$$f="+sp.latex(expr)+fr"\approx {value:.7g}$$"]
    terms=[]
    for k in sorted(partial,key=str):
        steps.append(fr"$$\frac{{\partial f}}{{\partial {k}}}="+sp.latex(prop.partials[k])+fr"\approx {partial[k]:.5g}$$")
        steps.append(fr"$$c_{{{k}}}\approx {partial[k]:.5g}\times {errors[k]:.5g}\approx {partial[k]*errors[k]:.5g}$$")
        terms.append(fr"c_{{{k}}}^2")
    steps.extend([r"$$u_c(f)=\sqrt{"+"+".join(terms)+fr"}}\approx {uc:.5g}$$",
                  "f = "+values["f.result"]])
    parts={"table":table,"direct":direct+[""]+rowsummary,"result":steps}
    return parts,values


def expand(text,source,settings):
    parts,values=analyze(source,settings)
    def block(match):
        key=match[1]
        if key not in parts:
            raise ValueError("未知计算段 "+key)
        return "\n".join(parts[key])
    text=re.sub(r"^@measure +(\w+) *$",block,text,flags=re.M)
    for key,value in values.items():
        text=text.replace("{{"+key+"}}",value)
    if re.search(r"\{\{\w+\.(mean|result)\}\}|^@measure\b",text,re.M):
        raise ValueError("请检查计算段和变量名")
    return text,values
