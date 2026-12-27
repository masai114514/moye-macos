"""Single-user loopback editor. Mac offline edition."""
import base64
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Lock

from writers import available
OUT = Path(os.environ["MOYE_CACHE"])

HERE = Path(__file__).resolve().parent
PORT = 0
PUBLIC = available()
LOCK = Lock()
active = None
TYPES = {".html":"text/html; charset=utf-8",".css":"text/css",".js":"text/javascript",
         ".png":"image/png",".pdf":"application/pdf",".zip":"application/zip"}
DEMO = {"text":(HERE/"example.md").read_text(),"csv":(HERE/"data.csv").read_text(),"writers":PUBLIC}


def put_file(file,body):
    if not isinstance(body,str):
        raise ValueError("文件内容无效")
    file.write_bytes(base64.b64decode(body,validate=True))


def render(request,work):
    text = request["text"]
    if not isinstance(text,str) or len(text)>18000 or not text.strip():
        raise ValueError("请输入 1 至 18000 个字符")
    source = work/"draft.md"
    source.write_text(text)
    (work/"data.csv").write_text(request.get("csv",""))
    for name,content in request.get("images",{}).items():
        if not re.fullmatch(r"(?:word|img)-[0-9]+\.(?:png|jpg|jpeg)",name):
            raise ValueError("图片名无效")
        put_file(work/name,content)
    target = work/"export"
    args = [sys.executable,"-BEs","-X","utf8",str(HERE/"write.py"),str(source),"--out",str(target)]
    writer = request.get("writer",PUBLIC[0])
    if writer in PUBLIC:
        args += ["--writer",writer]
    else:
        raise ValueError("未找到所选笔迹")
    if request.get("analysis"):
        config = work/"analysis.json"
        config.write_text(json.dumps(request["analysis"]))
        args += ["--analysis",str(config)]
    if request.get("natural"):
        args += ["--natural"]
    for key,lo,hi in [("size",12,100),("leading",0,120),("gap",0,60),("margin",0,490),("seed",0,999999)]:
        val = request[key]
        if type(val)!=int or not lo<=val<=hi:
            raise ValueError(f"{key} 允许范围为 {lo} 至 {hi}")
        args += ["--"+key,str(val)]
    paper = request.get("paper","white")
    if paper=="custom":
        if not request.get("background"):
            raise ValueError("请先选择底图")
        put_file(work/"paper.png",request["background"])
        args += ["--background",str(work/"paper.png")]
    elif paper in ("grid","ruled","white"):
        args += ["--paper",paper]
    else:
        raise ValueError("无效的纸张")
    if request.get("template"):
        template = work/"layout.json"
        template.write_text(json.dumps(request["template"]))
        args += ["--template",str(template)]
    return submit(args,target/"draft",work)


def form(request,work):
    pdf_path=work/"blank.pdf"
    put_file(pdf_path,request["pdf"])
    args=[sys.executable,"-BEs","-X","utf8",str(HERE/"pdf_fill.py"),str(pdf_path),"--out",str(work/"pages")]
    if "fields" in request:
        config=work/"fill.json"
        payload=dict(sizes=request["sizes"],fields=request["fields"])
        if "rows" in request:
            payload["rows"]=request["rows"]
        config.write_text(json.dumps(payload))
        writer=request["writer"]
        if writer not in PUBLIC:
            raise ValueError("未知笔迹")
        args+=["--config",str(config),"--writer",writer]
    return submit(args,work/"pages",work)


def submit(args,source,work):
    global active
    with LOCK:
        with subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True) as run:
            active = run
            try:
                _, err = run.communicate(timeout=900)
            except subprocess.TimeoutExpired:
                run.kill()
                raise
            finally:
                active = None
    if run.returncode:
        error = err.strip().splitlines()
        raise ValueError(error[-1].split("error: ")[-1].replace(str(work),"") if error else "生成中断，请缩短内容")
    uid = secrets.token_hex(16)
    folder = session/uid
    folder.parent.mkdir(parents=True,exist_ok=True)
    shutil.move(str(source),folder)
    if (folder/"batch.zip").is_file():
        return {"id":uid}
    info = folder/"results.json"
    sizefile = folder/"sizes.json"
    return {"sizes":json.loads(sizefile.read_text()) if sizefile.exists() else None,"id":uid,"pages":len(list(folder.glob("page-*.png"))),
            "values":json.loads(info.read_text()) if info.exists() else {}}


class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        host = self.headers.get("Host")
        return host in (f"127.0.0.1:{PORT}",f"localhost:{PORT}") and self.headers.get("Origin","http://"+host)=="http://"+host

    def reply(self,code,data,kind="application/json"):
        if kind=="application/json":
            data = json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path=="/form-example":
            return self.reply(200,dict(pdf=base64.b64encode((HERE/"form.pdf").read_bytes()).decode()))
        if self.path=="/measurement":
            base=HERE/"measure-example"
            return self.reply(200,dict(text=(base/"measurement.md").read_text(),
                                       csv=(base/"data.csv").read_text()))
        if self.path=="/example":
            return self.reply(200,DEMO)
        if self.path in ("/","/app.js","/app.css","/form.js"):
            path = HERE/(self.path[1:] or "app.html")
        elif re.fullmatch(r"/file/[0-9a-f]{32}/(page-\d{3,}\.png|report\.pdf|batch\.zip)",self.path):
            path = session/self.path[6:]
        else:
            return self.send_error(404)
        if not path.is_file():
            return self.send_error(404)
        if path.suffix==".zip":
            self.send_response(200)
            self.send_header("Content-Type",TYPES[path.suffix])
            self.send_header("Content-Length",str(path.stat().st_size))
            self.send_header("Content-Disposition","attachment")
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            with path.open("rb") as stream:
                shutil.copyfileobj(stream,self.wfile)
            return
        self.reply(200,path.read_bytes(),TYPES[path.suffix])

    def do_POST(self):
        if not self.allowed() or self.headers.get("X-Editor")!="1":
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length","0"))
            if not 0<size<=32*1024*1024:
                raise ValueError("请求为空或超过 32 MB")
            data = self.rfile.read(size)
            with TemporaryDirectory() as tmp:
                work = Path(tmp)
                if self.path=="/records":
                    from records import records
                    if size>20*1024*1024:
                        raise ValueError("表格文件请控制在 20 MB 以内")
                    return self.reply(200,records(data))
                if self.path=="/word":
                    from word import read_word
                    file = work/"upload.docx"
                    file.write_bytes(data)
                    text = read_word(file,work)
                    images = {p.name:base64.b64encode(p.read_bytes()).decode() for p in work.glob("word-*")}
                    return self.reply(200,dict(text=text,images=images))
                if self.path=="/pdf":
                    return self.reply(200,form(json.loads(data),work))
                if self.path=="/render":
                    return self.reply(200,render(json.loads(data),work))
                self.send_error(404)
        except (ValueError,TypeError,KeyError,AttributeError,OSError,subprocess.TimeoutExpired) as exc:
            self.reply(400,{"error":str(exc)[:400]})


if __name__=="__main__":
    os.umask(0o077)
    from threading import Thread
    with TemporaryDirectory(prefix="moye-") as tmp, ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        session = Path(tmp)
        PORT = server.server_port
        print(PORT, session.name, flush=True)
        def monitor():
            sys.stdin.buffer.read()
            task = active
            if task is not None:
                task.terminate()
            server.shutdown()
        Thread(target=monitor,daemon=True).start()
        server.serve_forever()
