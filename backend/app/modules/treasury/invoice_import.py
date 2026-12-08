"""Local invoice workbook intake. These are unposted source snapshots."""
from datetime import date, datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile
import warnings

from openpyxl import load_workbook

from app.core.paths import DATA_ROOT

MAX_BYTES = 20 * 1024 * 1024


def as_text(value):
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    return str(value)


def parse_workbook(data):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("无法读取 Excel 文件，请选择有效的 .xlsx 文件") from exc
    try:
        if "发票基础信息" not in workbook.sheetnames or "信息汇总表" not in workbook.sheetnames:
            raise ValueError("未找到发票基础信息和信息汇总表，暂不支持此格式")
        sheet = workbook["发票基础信息"]
        rows = sheet.iter_rows(values_only=True)
        header = next(rows, ())
        required = {"发票号码", "数电发票号码", "开票日期", "金额", "税额", "价税合计", "是否正数发票"}
        if not required.issubset(set(header)):
            raise ValueError("发票基础信息缺少必要字段")
        records = []
        for row_number, row in enumerate(rows, start=2):
            item = dict(zip(header, row))
            electronic = as_text(item.get("数电发票号码")).strip()
            number = as_text(item.get("发票号码")).strip()
            if not electronic and not number:
                continue  # e.g. exported totals; source workbook remains available
            records.append({
                "row": row_number, "number": electronic or number,
                "code": as_text(item.get("发票代码")),
                "date": as_text(item.get("开票日期")),
                "seller": as_text(item.get("销方名称")),
                "buyer": as_text(item.get("购买方名称")),
                "net": as_text(item.get("金额")), "tax": as_text(item.get("税额")),
                "total": as_text(item.get("价税合计")),
                "positive": as_text(item.get("是否正数发票")),
                "invoice_status": as_text(item.get("发票状态")),
                "type": as_text(item.get("发票票种")),
            })
        if not records:
            raise ValueError("没有找到带发票号码的记录")
        return records, workbook.sheetnames
    finally:
        workbook.close()


def import_invoice(data, filename, direction):
    if direction not in ("input", "output"):
        raise ValueError("请选择取得或开具发票")
    if not filename.lower().endswith(".xlsx") or not data or len(data) > MAX_BYTES:
        raise ValueError("请选择不超过 20 MB 的 .xlsx 文件")
    digest = sha256(data).hexdigest()
    records, sheets = parse_workbook(data)
    object_dir = DATA_ROOT / "originals" / "invoices" / digest[:2]
    batch_dir = DATA_ROOT / "imports" / "invoice-batches"
    object_dir.mkdir(parents=True, exist_ok=True)
    batch_dir.mkdir(parents=True, exist_ok=True)
    obj = object_dir / (digest + ".xlsx")
    batch = batch_dir / (direction + "-" + digest + ".json")
    if batch.exists():
        old = json.loads(batch.read_text(encoding="utf-8"))
        if not obj.is_file() or sha256(obj.read_bytes()).hexdigest() != digest:
            raise ValueError("已归档原件缺失或校验失败，请检查本地存储")
        return {**old, "duplicate": True}
    try:
        with obj.open("xb") as out:
            out.write(data)
    except FileExistsError:
        pass
    if sha256(obj.read_bytes()).hexdigest() != digest:
        raise ValueError("原件校验失败，请检查本地存储")
    result = {
        "id": direction + "-" + digest, "filename": Path(filename).name,
        "direction": direction, "sha256": digest, "imported_at": datetime.now(timezone.utc).isoformat(),
        "status": "待复核", "sheets": sheets, "records": records,
    }
    # Create metadata atomically; a repeated identical upload cannot overwrite a batch.
    try:
        with batch.open("x", encoding="utf-8") as out:
            json.dump(result, out, ensure_ascii=False)
    except FileExistsError:
        return {**json.loads(batch.read_text(encoding="utf-8")), "duplicate": True}
    return {**result, "duplicate": False}


def list_batches():
    folder = DATA_ROOT / "imports" / "invoice-batches"
    if not folder.exists():
        return []
    return sorted((json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json")),
                  key=lambda x: x["imported_at"], reverse=True)
