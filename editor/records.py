"""Read the first table as text for PDF field mapping."""
import csv
from datetime import datetime,date,time
from io import BytesIO,StringIO
from zipfile import ZipFile,BadZipFile

MAX_ROWS=100


def cell_text(cell):
    value=cell.value
    if value is None:
        return ""
    if cell.data_type in ("f","e"):
        raise ValueError(f"第 {cell.row} 行 {cell.coordinate} 含公式或错误，请先粘贴为值")
    if isinstance(value,datetime) and value.time()==time.min:
        value=value.date()
    if isinstance(value,(date,time)):
        return value.isoformat()
    if type(value)==int and cell.number_format.strip("0")=="":
        return str(value).zfill(len(cell.number_format))
    return str(value)


def excel(data):
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    from lxml.etree import XMLSyntaxError
    try:
        with ZipFile(BytesIO(data)) as archive:
            if sum(entry.file_size for entry in archive.infolist())>40*1024**2:
                raise ValueError("工作簿过大，请仅保留需要填写的数据")
        book=load_workbook(BytesIO(data),read_only=True,keep_links=False)
        try:
            if not book.worksheets:
                raise ValueError("没有工作表")
            sheet=book.worksheets[0]
            sheet.reset_dimensions()
            for row in sheet.rows:
                yield [cell_text(cell) for cell in row]
        finally:
            book.close()
    except (BadZipFile,InvalidFileException,KeyError,IndexError,XMLSyntaxError) as exc:
        raise ValueError("无法读取工作簿，请另存为 .xlsx 或 CSV") from exc


def records(data):
    if data.startswith(b"PK\x03\x04"):
        rows=excel(data)
    else:
        try:
            text=data.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text=data.decode("gb18030")
            except UnicodeDecodeError:
                raise ValueError("请导入 UTF-8 CSV 或 .xlsx 文件") from None
        if "\0" in text:
            raise ValueError("请另存为 UTF-8 CSV 或 .xlsx 文件")
        rows=csv.reader(StringIO(text,newline=""),strict=True)
    headers=[]
    items=[]
    try:
        for line,row in enumerate(rows,1):
            if line>10000:
                raise ValueError("请清除多余的空行后重新导入")
            row=[s.replace("\r\n","\n").replace("\r","\n").replace("\t","    ") for s in row]
            while row and not row[-1].strip():
                row.pop()
            if not row:
                continue
            if not headers:
                headers=[s.strip() for s in row]
                if "" in headers or len(set(headers))!=len(headers) or len(headers)>64:
                    raise ValueError("首行请填写不重复的列名，不能留空，最多 64 列")
                continue
            if len(row)>len(headers):
                raise ValueError(f"第 {line} 行数据多于表头列数")
            if len(items)>=MAX_ROWS:
                raise ValueError(f"每批最多 {MAX_ROWS} 条，请分批导入")
            items.append(dict(line=line,values=row+[""]*(len(headers)-len(row))))
    except csv.Error as exc:
        raise ValueError("CSV 格式有误，请检查引号与分隔符") from exc
    if not items:
        raise ValueError("需要一行表头和至少一条数据")
    return dict(headers=headers,rows=items)
