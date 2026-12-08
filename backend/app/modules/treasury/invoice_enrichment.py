"""Independent project annotations and read-only reconstruction of invoice details."""
from hashlib import sha256
from io import BytesIO
import json
import os
import re
import tempfile
import warnings

from openpyxl import load_workbook
from app.modules.treasury.invoice_import import DATA_ROOT, as_text, list_batches
from app.modules.foundation.projects import is_project_id, list_projects as project_registry

ANNOTATIONS = DATA_ROOT / "metadata" / "invoice-projects"


def get_record(batch_id, row):
    if not re.fullmatch(r"(?:input|output)-[a-f0-9]{64}", batch_id) or row < 2:
        raise LookupError("未找到取得发票")
    batch = next((item for item in list_batches() if item["id"] == batch_id), None)
    record = next((item for item in batch["records"] if item["row"] == row), None) if batch else None
    if not record:
        raise LookupError("未找到取得发票")
    return batch, record


def entry_key(batch_id, row):
    return batch_id + ":" + str(row)


def annotation_path(batch_id, row):
    # Only validated identifiers are accepted; no source file or snapshot is overwritten.
    return ANNOTATIONS / (sha256(entry_key(batch_id, row).encode()).hexdigest() + ".json")


def list_projects():
    if not ANNOTATIONS.exists():
        return {}
    values = {}
    for path in ANNOTATIONS.glob("*.json"):
        entry = json.loads(path.read_text(encoding="utf-8"))
        values[entry_key(entry["batch_id"], entry["row"])] = entry["project"]
    return values


def save_project(batch_id, row, project, business_line_id=None):
    get_record(batch_id, row)
    project = project.strip()
    if project:
        if business_line_id not in ("COFFEE", "BICYCLE", "EXHIBITION", "COMMON"):
            raise ValueError("请选择有效业务归属")
        chosen = next((item for item in project_registry() if item["id"] == project), None)
        if not is_project_id(project) or not chosen or not chosen.get("code") or not chosen.get("entity_id"):
            raise ValueError("请选择资料完整的项目")
        if chosen.get("business_line_id") != business_line_id:
            raise ValueError("项目不属于所选业务归属")
    elif business_line_id:
        raise ValueError("清除项目时不能保留业务归属")
    ANNOTATIONS.mkdir(parents=True, exist_ok=True)
    dest = annotation_path(batch_id, row)
    fd, name = tempfile.mkstemp(dir=ANNOTATIONS, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump({"batch_id": batch_id, "row": row, "project": project, "business_line_id": business_line_id or ""}, file, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, dest)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return project


def preview(batch_id, row):
    batch, record = get_record(batch_id, row)
    digest = batch["sha256"]
    if digest != batch_id.split("-", 1)[1]:
        raise ValueError("原始文件索引校验失败")
    path = DATA_ROOT / "originals" / "invoices" / digest[:2] / (digest + ".xlsx")
    content = path.read_bytes()
    if sha256(content).hexdigest() != digest:
        raise ValueError("原始文件完整性校验失败")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    try:
        sheet = workbook["信息汇总表"]
        rows = sheet.iter_rows(values_only=True)
        header = next(rows)
        lines = []
        for values in rows:
            item = dict(zip(header, values))
            number = as_text(item.get("数电发票号码")).strip() or as_text(item.get("发票号码")).strip()
            code = as_text(item.get("发票代码"))
            if number != record["number"] or code != record["code"]:
                continue
            lines.append({"name": as_text(item.get("货物或应税劳务名称")), "spec": as_text(item.get("规格型号")),
                          "unit": as_text(item.get("单位")), "quantity": as_text(item.get("数量")),
                          "price": as_text(item.get("单价")), "amount": as_text(item.get("金额")),
                          "rate": as_text(item.get("税率")), "tax": as_text(item.get("税额"))})
        base_sheet = workbook["发票基础信息"]
        base_rows = base_sheet.iter_rows(values_only=True)
        base_header = next(base_rows, ())
        base_values = next(base_sheet.iter_rows(min_row=row, max_row=row, values_only=True), ())
        base = dict(zip(base_header, base_values))
        extra = {"buyer_tax_id": as_text(base.get("购方识别号")),
                 "seller_tax_id": as_text(base.get("销方识别号")),
                 "issuer": as_text(base.get("开票人")), "remark": as_text(base.get("备注"))}
        return {"record": record, "lines": lines, "source": batch["filename"], "extra": extra}
    finally:
        workbook.close()
