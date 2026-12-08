"""Read original invoice detail rows without modifying source workbooks."""
from hashlib import sha256
from io import BytesIO
import warnings
from openpyxl import load_workbook
from app.modules.treasury.invoice_import import DATA_ROOT, as_text, list_batches

FIELDS = ("序号", "发票代码", "发票号码", "数电发票号码", "销方识别号", "销方名称", "购方识别号", "购买方名称", "开票日期", "税收分类编码", "特定业务类型", "货物或应税劳务名称", "规格型号", "单位", "数量", "单价", "金额", "税率", "税额", "价税合计", "发票来源", "发票票种", "发票状态", "是否正数发票", "发票风险等级", "开票人", "备注")

def source_rows(direction):
    if direction not in ("input", "output"):
        raise ValueError("发票方向无效")
    result=[]
    for batch in (item for item in list_batches() if item["direction"] == direction):
        digest=batch["sha256"]
        if batch["id"] != direction + "-" + digest:
            raise ValueError("文件索引校验失败")
        path=DATA_ROOT/"originals"/"invoices"/digest[:2]/(digest+".xlsx")
        data=path.read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError("原件校验失败")
        mapping={}
        for invoice in batch["records"]:
            key=(invoice["code"].strip(), invoice["number"].strip())
            mapping.setdefault(key, []).append(invoice["row"])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore",UserWarning)
            workbook=load_workbook(BytesIO(data), read_only=True, data_only=True)
        try:
            if "信息汇总表" not in workbook.sheetnames:
                raise ValueError("原件缺少信息汇总表")
            rows=workbook["信息汇总表"].iter_rows(values_only=True)
            header=next(rows, ())
            if not set(FIELDS).issubset(set(header)):
                raise ValueError("原件缺少预期字段")
            for source_row,values in enumerate(rows,start=2):
                if not any(value is not None and value != "" for value in values):
                    continue
                raw=dict(zip(header,values))
                fields={name:as_text(raw.get(name)) for name in FIELDS}
                number=fields["数电发票号码"].strip() or fields["发票号码"].strip()
                matches=mapping.get((fields["发票代码"].strip(),number),[]) if number else []
                result.append({"batch_id":batch["id"], "filename":batch["filename"], "source_row":source_row,
                               "invoice_row":matches[0] if len(matches)==1 else None, "fields":fields})
        finally:
            workbook.close()
    return result
