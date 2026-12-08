"""咖啡采购入库：来自入库单导出（吉客云《入库申请单 / 采购入库单》）。

口径：
- 成本唯一来源是这里的入库单价。单价 = 采购金额 ÷ 入库数量（保留 6 位小数）。
- 采购金额为 0 或缺失的行，`unit_price` 为空、`price_missing = True`，数量照常计入库存，
  但**不计成本**；FIFO 结转时这部分会进 `cost_missing_qty`，页面必须可见。
- 金额一律十进制字符串，禁止 float。
- 幂等：整行 13 个原始字段完全一致才判重复并丢弃，其余行保留。
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from uuid import uuid4
import warnings

from openpyxl import load_workbook

from app.modules.coffee import store

MAX_ROWS = 100_000
MAX_REPORTED = 200

HEADER_MAP = {
    "doc_no": ("申请单号", "入库单号", "采购入库单号", "单据编号"),
    "inbound_type": ("入库类型", "业务类型"),
    "audit_status": ("审核状态", "单据状态"),
    "supplier": ("往来单位", "供应商", "供货单位"),
    "reason": ("入库原因", "入库事由"),
    "occurred_at": ("创建时间", "入库日期", "单据日期", "入库时间"),
    "code": ("货品编号", "商品编号", "货品编码", "SKU"),
    "name": ("货品名称", "商品名称", "货品名"),
    "quantity": ("入库数量", "数量", "入库件数"),
    "amount": ("采购总金额", "采购金额", "金额", "价税合计"),
    "purchase_order": ("1688采购订单", "采购订单号", "关联订单号"),
    "warehouse": ("仓库", "入库仓库", "收货仓库"),
    "close_status": ("关闭状态", "关单状态"),
}

REQUIRED_COLUMNS = ("doc_no", "occurred_at", "code", "quantity")
UNIT_PRICE_PLACES = Decimal("0.000001")
MONEY_PLACES = Decimal("0.01")
NOT_PURCHASE_TYPES = ("组装拆卸入库", "调拨入库", "其他入库", "退货入库")


def purchases_dir(base_dir: Path | None = None) -> Path:
    return base_dir if base_dir is not None else store.coffee_dir("purchases")


def batches_dir(base_dir: Path | None = None) -> Path:
    return purchases_dir(base_dir) / "batches"


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    try:
        return Decimal(str(value).strip().replace(",", ""))
    except (InvalidOperation, ValueError):
        return None


def _money(value: Decimal) -> str:
    return str(value.quantize(MONEY_PLACES, rounding=ROUND_HALF_UP))


def _price(value: Decimal) -> str:
    return str(value.quantize(UNIT_PRICE_PLACES, rounding=ROUND_HALF_UP))


def _qty(value: Decimal) -> str:
    """数量转文本：绝不输出 1E+2 这种科学计数法。"""
    return format(value.normalize(), "f")


def _locate_columns(header: list[str]) -> dict[str, int]:
    normalized = [cell.replace(" ", "").replace("*", "").replace("（", "(").replace("）", ")") for cell in header]
    columns: dict[str, int] = {}
    for key, aliases in HEADER_MAP.items():
        for index, cell in enumerate(normalized):
            if cell in aliases:
                columns[key] = index
                break
    missing = [key for key in REQUIRED_COLUMNS if key not in columns]
    if missing:
        raise ValueError("采购入库单缺少必要列：" + "、".join(HEADER_MAP[key][0] for key in missing))
    return columns


def _row_key(row: dict) -> str:
    payload = "|".join(f"{key}={row.get(key, '')}" for key in HEADER_MAP)
    return sha256(payload.encode("utf-8")).hexdigest()


def parse_workbook(data: bytes) -> list[dict]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("无法读取该文件，请确认是完整的 .xlsx 采购入库单") from exc
    try:
        sheet = workbook.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        header = next(rows, None)
        if not header:
            raise ValueError("采购入库单为空，未找到表头")
        columns = _locate_columns([_text(cell) for cell in header])
        records: list[dict] = []
        for raw in rows:
            if raw is None:
                continue

            def pick(key: str):
                index = columns.get(key)
                return raw[index] if index is not None and index < len(raw) else None

            code = _text(pick("code"))
            quantity = _decimal(pick("quantity"))
            if not code or quantity is None:
                continue
            amount = _decimal(pick("amount"))
            has_amount = amount is not None and amount > 0 and quantity > 0
            record = {
                "doc_no": _text(pick("doc_no")),
                "inbound_type": _text(pick("inbound_type")),
                "audit_status": _text(pick("audit_status")),
                "supplier": _text(pick("supplier")),
                "reason": _text(pick("reason")),
                "occurred_at": _text(pick("occurred_at"))[:16],
                "warehouse": _text(pick("warehouse")),
                "purchase_order": _text(pick("purchase_order")),
                "close_status": _text(pick("close_status")),
                "code": code,
                "name": _text(pick("name")),
                "quantity": _qty(quantity),
                "amount": _money(amount) if amount is not None else "",
                "unit_price": _price(amount / quantity) if has_amount else "",
                "price_missing": not has_amount,
                "cost_eligible": _text(pick("inbound_type")) not in NOT_PURCHASE_TYPES,
            }
            record["key"] = _row_key(record)
            records.append(record)
            if len(records) > MAX_ROWS:
                raise ValueError(f"明细行超过 {MAX_ROWS} 行，请拆分文件后再导入")
        return records
    finally:
        workbook.close()


def _load_batches(base_dir: Path | None = None) -> list[dict]:
    directory = batches_dir(base_dir)
    if not directory.exists():
        return []
    batches: list[dict] = []
    for path in sorted(directory.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict) and isinstance(payload.get("rows"), list):
            batches.append(payload)
    return batches


def all_rows(base_dir: Path | None = None) -> list[dict]:
    rows: list[dict] = []
    for batch in _load_batches(base_dir):
        rows.extend(batch["rows"])
    return rows


def list_batches(base_dir: Path | None = None) -> list[dict]:
    return [
        {
            "id": batch.get("id"),
            "filename": batch.get("filename"),
            "imported_at": batch.get("imported_at"),
            "rowCount": len(batch["rows"]),
            "sha256": batch.get("sha256"),
        }
        for batch in sorted(_load_batches(base_dir), key=lambda item: item.get("imported_at", ""), reverse=True)
    ]


def _suspicious_docs(records: list[dict]) -> list[dict]:
    """同一单据多行金额完全相同且货品不同 —— 可能是「单据级金额」被当行级用了，需要人工看一眼。

    金额为 0 的不算：那是缺价，另有专门统计。
    """
    grouped: dict[str, list[dict]] = {}
    for row in records:
        if row["amount"] and Decimal(row["amount"]) > 0:
            grouped.setdefault(row["doc_no"], []).append(row)
    suspicious = []
    for doc_no, rows in grouped.items():
        if len(rows) < 2:
            continue
        codes = {row["code"] for row in rows}
        if len(codes) < 2:
            continue
        if len({row["amount"] for row in rows}) == 1:
            suspicious.append({"doc_no": doc_no, "rows": len(rows), "amount": rows[0]["amount"]})
    return suspicious


def import_workbook(data: bytes, filename: str = "", base_dir: Path | None = None) -> dict:
    records = parse_workbook(data)
    digest = sha256(data).hexdigest()
    existing = {row["key"] for row in all_rows(base_dir)}
    fresh: list[dict] = []
    duplicates = 0
    seen: set[str] = set()
    for record in records:
        key = record["key"]
        if key in existing or key in seen:
            duplicates += 1
            continue
        seen.add(key)
        fresh.append(record)

    if fresh:
        batch_id = str(uuid4())
        payload = {
            "id": batch_id,
            "filename": filename,
            "sha256": digest,
            "imported_at": datetime.now(timezone.utc).isoformat(),
            "rows": fresh,
        }
        with store.write_guard():
            directory = batches_dir(base_dir)
            directory.mkdir(parents=True, exist_ok=True)
            store.write_record(directory, batch_id, payload)
    else:
        batch_id = None

    missing = [row for row in fresh if row["price_missing"]]
    amounts = [Decimal(row["amount"]) for row in fresh if row["amount"]]
    quantities = [Decimal(row["quantity"]) for row in fresh]
    suspicious = _suspicious_docs(fresh)
    return {
        "batchId": batch_id,
        "filename": filename,
        "totalRows": len(records),
        "imported": len(fresh),
        "duplicates": duplicates,
        "docs": len({row["doc_no"] for row in fresh}),
        "codes": len({row["code"] for row in fresh}),
        "quantityTotal": _qty(sum(quantities, Decimal(0))) if quantities else "0",
        "amountTotal": _money(sum(amounts, Decimal(0))),
        "missingPriceRows": len(missing),
        "missingPriceQuantity": _qty(sum((Decimal(row["quantity"]) for row in missing), Decimal(0)))
        if missing else "0",
        "missingPriceSamples": missing[:MAX_REPORTED],
        "missingPriceTruncated": len(missing) > MAX_REPORTED,
        "suspiciousDocCount": len(suspicious),
        "suspiciousDocs": suspicious[:MAX_REPORTED],
    }


def query_rows(query: str = "", date_from: str = "", date_to: str = "", code: str = "",
               page: int = 1, page_size: int = 50, base_dir: Path | None = None,
               missing_price_only: bool = False) -> dict:
    rows = all_rows(base_dir)
    missing_rows = sum(1 for row in rows if row["price_missing"])
    keyword = (query or "").strip().casefold()
    if keyword:
        rows = [
            row for row in rows
            if keyword in row.get("doc_no", "").casefold()
            or keyword in row.get("code", "").casefold()
            or keyword in row.get("name", "").casefold()
            or keyword in row.get("supplier", "").casefold()
            or keyword in row.get("purchase_order", "").casefold()
        ]
    if code:
        rows = [row for row in rows if row.get("code") == code]
    if date_from:
        rows = [row for row in rows if row.get("occurred_at", "")[:10] >= date_from]
    if date_to:
        rows = [row for row in rows if row.get("occurred_at", "")[:10] <= date_to]
    if missing_price_only:
        rows = [row for row in rows if row["price_missing"]]

    rows.sort(key=lambda row: (row.get("occurred_at", ""), row.get("doc_no", "")), reverse=True)
    total = len(rows)
    page = max(1, page)
    page_size = min(max(1, page_size), 500)
    start = (page - 1) * page_size
    sliced = rows[start:start + page_size]
    amounts = sum((Decimal(row["amount"]) for row in rows if row["amount"]), Decimal(0))
    quantities = sum((Decimal(row["quantity"]) for row in rows), Decimal(0))
    return {
        "total": total,
        "page": page,
        "pageSize": page_size,
        "rows": sliced,
        "summary": {
            "amount": _money(amounts),
            "quantity": _qty(quantities) if quantities else "0",
            "docs": len({row["doc_no"] for row in rows}),
            "missingPriceRows": missing_rows,
            "missingPriceQuantity": _qty(
                sum((Decimal(row["quantity"]) for row in rows if row["price_missing"]), Decimal(0))
            ) if missing_rows else "0",
        },
    }


def fifo_inbound(base_dir: Path | None = None, cost_eligible_only: bool = True) -> list[dict]:
    """给 FIFO 用的入库批次行。只取采购口径（组装拆卸等不入成本）。"""
    rows = []
    for row in all_rows(base_dir):
        if cost_eligible_only and not row.get("cost_eligible"):
            continue
        if Decimal(row.get("quantity") or "0") <= 0:
            continue
        rows.append({
            "doc_no": row["doc_no"],
            "code": row["code"],
            "occurred_at": row["occurred_at"],
            "quantity": row["quantity"],
            "unit_price": row["unit_price"] or None,
        })
    return rows
