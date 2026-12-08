"""CSV 导出工具。

后台多个页面都有“导出 CSV”按钮：指标、用户、分类、审计。
它们的数据来源不同，但响应格式完全一样，所以抽成一个函数。

为什么用 CSV 而不是 Excel：
- CSV 是纯文本，任何语言、任何系统都能读写；
- 不需要引入额外的 Excel 写入库；
- Excel 可以直接打开 CSV，运营的日常使用不受影响。

为什么要在开头写 BOM：
Windows 版 Excel 默认用本地编码打开 CSV。
如果文件里只有 UTF-8 而没有 BOM（字节顺序标记），中文会变成乱码。
写入 BOM 相当于告诉 Excel“这是 UTF-8”，中文就能正常显示。
"""

import csv
import io
from collections.abc import Iterable, Sequence

from fastapi.responses import StreamingResponse

from app.modules.admin_utils import csv_safe, disposition_header


def csv_response(
    *,
    filename: str,
    headers: Sequence[str],
    rows: Iterable[Sequence[object]],
) -> StreamingResponse:
    """把二维数据转成 CSV 下载响应。

    参数：
    - filename：浏览器保存时显示的文件名，可以是中文；
    - headers：表头，顺序决定列顺序；
    - rows：每一行的值，长度应与表头一致。

    实现细节：
    - StringIO 是内存里的文本缓冲区，不落磁盘，导出几万行也不会留下临时文件；
    - newline="" 是 csv 模块的要求，避免 Windows 下每行多出空行；
    - utf-8-sig 编码会自动在文件开头写入 BOM。
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([csv_safe(value) for value in row])

    content = buffer.getvalue().encode("utf-8-sig")
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": disposition_header(filename)},
    )
