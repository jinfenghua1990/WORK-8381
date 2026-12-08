"""咖啡销售台账：来自平台《销售单明细账》出库口径导出。

口径说明：
- 本表只含已发货/已出库明细（导出阶段已过滤取消单），不含退货退款冲红行。
- 平台导出的「货品成本 / 毛利 / 毛利率 / 未税毛利 / 未税毛利率」**原样保存**，
  字段统一以 `platform_` 前缀命名，仅作原始记录与对照，**不参与任何成本或利润计算**；
  正式销售成本与毛利只由采购入库单 + FIFO 结转生成。
- 金额一律以十进制字符串存储，禁止 float 参与计算。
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

MAX_ROWS = 200_000
# 导入回执里的疑似重复清单最多返回多少条；超出只给计数并提示，避免回执过大。
MAX_REPORTED_DUPLICATES = 200

HEADER_MAP = {
    "ordered_at": ("下单时间",),
    "order_no": ("订单编号",),
    "shop_order_no": ("网店订单号",),
    "channel": ("销售渠道",),
    "logistics": ("物流公司",),
    "tracking_no": ("物流单号",),
    "warehouse": ("发货仓库",),
    "customer_no": ("客户编号",),
    "customer": ("客户名称",),
    "customer_account": ("客户账号",),
    "receiver": ("收货人",),
    "address": ("地址",),
    "code": ("货品编号",),
    "name": ("货品名称",),
    "spec": ("规格",),
    "barcode": ("货品条码",),
    "quantity": ("数量",),
    "price": ("单价",),
    "discount_amount": ("优惠",),
    "discount_rate": ("折扣",),
    "amount": ("金额",),
    "allocated_price": ("分摊后单价",),
    "allocated_amount": ("分摊金额",),
    "allocated_total": ("分摊后金额",),
    "cost_share": ("费用分摊",),
    "shipped_at": ("货品级发货时间",),
    # 平台参考值：只存不算，禁止用于成本、毛利与利润
    "platform_cost": ("货品成本",),
    "platform_gross_profit": ("毛利",),
    "platform_gross_rate": ("毛利率",),
    "platform_untaxed_profit": ("未税毛利",),
    "platform_untaxed_rate": ("未税毛利率(%)",),
}

# 供后续核算代码显式排除，避免误用平台参考值
REFERENCE_ONLY_FIELDS = (
    "platform_cost",
    "platform_gross_profit",
    "platform_gross_rate",
    "platform_untaxed_profit",
    "platform_untaxed_rate",
)

MONEY_PLACES = {"price": 6, "allocated_price": 6, "discount_rate": 6}
DEFAULT_MONEY_PLACES = 2
REQUIRED_COLUMNS = ("order_no", "code", "name", "quantity", "amount")

# 台账号与导入批次分目录保存
def sales_dir(base_dir: Path | None = None) -> Path:
    return base_dir if base_dir is not None else store.coffee_dir("sales")


def batches_dir(base_dir: Path | None = None) -> Path:
    return sales_dir(base_dir) / "batches"


def _as_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    return str(value).strip()


def _as_decimal(value, places: int) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return ""
    try:
        number = Decimal(str(value).strip().replace(",", ""))
    except (InvalidOperation, ValueError):
        return ""
    return str(number.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def _locate_columns(header: list[str]) -> dict[str, int]:
    normalized = [cell.replace(" ", "").replace("*", "") for cell in header]
    columns: dict[str, int] = {}
    for key, aliases in HEADER_MAP.items():
        for index, cell in enumerate(normalized):
            if cell in aliases:
                columns[key] = index
                break
    missing = [key for key in REQUIRED_COLUMNS if key not in columns]
    if missing:
        labels = "、".join(HEADER_MAP[key][0] for key in missing)
        raise ValueError(f"销售出库单缺少必要列：{labels}")
    return columns


def _row_key(row: dict) -> str:
    """整行去重键：31 个原始字段完全一致才判为重复。

    不做「订单+货品+数量+单价+金额」式宽松去重：同一订单同货品同价可能出现合法的多行
    （分批出库、不同优惠分摊），宽松去重会静默丢掉真实销售。
    """
    payload = "|".join(f"{key}={row.get(key, '')}" for key in HEADER_MAP)
    return sha256(payload.encode("utf-8")).hexdigest()


def _business_key(row: dict) -> str:
    """业务匹配键：用于提示「疑似重复」，只报警不删除。"""
    parts = [row["order_no"], row["code"], row["spec"], row["quantity"], row["price"], row["amount"]]
    return sha256("|".join(parts).encode("utf-8")).hexdigest()


def _business_key_of(row: dict) -> str:
    return row.get("businessKey") or _business_key(row)


def annotate_duplicates(rows: list[dict]) -> tuple[list[dict], dict[str, int]]:
    """给每行标出是否为「疑似重复」，返回 (行, 每组命中次数)。

    疑似重复 = 同订单、同货品、同规格、同数量、同单价、同金额，但整行其余字段不同
    （例如物流单号、发货时间、收货人不同）。这类行一律**保留入账**，只做标记与提示，
    绝不静默删除——宁可留着报警，不能把真实销售丢掉。
    """
    counts: dict[str, int] = {}
    for row in rows:
        key = _business_key_of(row)
        counts[key] = counts.get(key, 0) + 1
    flagged: list[dict] = []
    for row in rows:
        key = _business_key_of(row)
        hit = counts[key] > 1
        item = dict(row)
        item["possible_duplicate"] = hit
        item["duplicate_group"] = key[:12] if hit else ""
        flagged.append(item)
    return flagged, counts


def duplicate_groups(rows: list[dict]) -> list[dict]:
    """按业务键聚合疑似重复组，供页面常驻提示与核对清单使用。"""
    annotated, _ = annotate_duplicates(rows)
    groups: dict[str, list[dict]] = {}
    for row in annotated:
        if not row["possible_duplicate"]:
            continue
        groups.setdefault(row["duplicate_group"], []).append(row)
    result: list[dict] = []
    for group_key, members in groups.items():
        members.sort(key=lambda row: (row.get("ordered_at", ""), row.get("order_no", "")))
        head = members[0]
        result.append({
            "groupKey": group_key,
            "order_no": head["order_no"],
            "code": head["code"],
            "name": head["name"],
            "spec": head["spec"],
            "quantity": head["quantity"],
            "price": head["price"],
            "amount": head["amount"],
            "rows": len(members),
            "totalQuantity": sum(int(row["quantity"] or 0) for row in members),
            "totalAmount": str(sum((Decimal(row["amount"] or "0") for row in members), Decimal(0))
                               .quantize(Decimal("0.01"))),
            "members": [
                {
                    "key": row["key"],
                    "ordered_at": row.get("ordered_at", ""),
                    "order_no": row.get("order_no", ""),
                    "shop_order_no": row.get("shop_order_no", ""),
                    "logistics": row.get("logistics", ""),
                    "tracking_no": row.get("tracking_no", ""),
                    "receiver": row.get("receiver", ""),
                    "shipped_at": row.get("shipped_at", ""),
                    "quantity": row.get("quantity", ""),
                    "amount": row.get("amount", ""),
                }
                for row in members
            ],
        })
    result.sort(key=lambda item: (item["totalAmount"], item["order_no"]), reverse=True)
    return result


def parse_workbook(data: bytes) -> list[dict]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("无法读取该文件，请确认是完整的 .xlsx 销售出库单") from exc
    try:
        sheet = workbook.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        header = next(rows, None)
        if not header:
            raise ValueError("销售出库单为空，未找到表头")
        columns = _locate_columns([_as_text(cell) for cell in header])
        records: list[dict] = []
        for raw in rows:
            if raw is None:
                continue

            def pick(key: str):
                index = columns.get(key)
                return raw[index] if index is not None and index < len(raw) else None

            order_no = _as_text(pick("order_no"))
            code = _as_text(pick("code"))
            name = _as_text(pick("name"))
            if not order_no and not code and not name:
                continue
            record: dict = {}
            for key in HEADER_MAP:
                if key == "quantity":
                    record[key] = _as_text(pick(key))
                elif key in MONEY_PLACES:
                    record[key] = _as_decimal(pick(key), MONEY_PLACES[key])
                elif key in ("amount", "discount_amount", "allocated_amount",
                             "allocated_total", "cost_share",
                             "platform_cost", "platform_gross_profit", "platform_untaxed_profit"):
                    record[key] = _as_decimal(pick(key), DEFAULT_MONEY_PLACES)
                elif key in ("platform_gross_rate", "platform_untaxed_rate"):
                    record[key] = _as_decimal(pick(key), 4)
                else:
                    record[key] = _as_text(pick(key))
            record["amount_zero"] = _is_zero(record["amount"])
            record["key"] = _row_key(record)
            record["businessKey"] = _business_key(record)
            records.append(record)
            if len(records) > MAX_ROWS:
                raise ValueError(f"明细行超过 {MAX_ROWS} 行，请拆分文件后再导入")
        return records
    finally:
        workbook.close()


def _is_zero(value: str) -> bool:
    try:
        return Decimal(value or "0") == 0
    except InvalidOperation:
        return False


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


def import_workbook(data: bytes, filename: str = "", base_dir: Path | None = None) -> dict:
    records = parse_workbook(data)
    digest = sha256(data).hexdigest()
    existing_rows = all_rows(base_dir)
    existing = {row["key"] for row in existing_rows}
    business_seen = {row.get("businessKey") or _business_key(row) for row in existing_rows}

    fresh: list[dict] = []
    duplicates = 0
    possible: list[dict] = []
    seen_in_file: set[str] = set()
    for record in records:
        key = record["key"]
        if key in existing or key in seen_in_file:
            duplicates += 1
            continue
        seen_in_file.add(key)
        business_key = record["businessKey"]
        if business_key in business_seen:
            # 同订单同货品同规格同数量同单价同金额，但不是整行一致：保留入账，同时提示核对。
            possible.append({
                "key": record["key"],
                "groupKey": business_key[:12],
                "order_no": record["order_no"],
                "code": record["code"],
                "name": record["name"],
                "quantity": record["quantity"],
                "price": record["price"],
                "amount": record["amount"],
                "ordered_at": record["ordered_at"],
            })
        business_seen.add(business_key)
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

    orders = {row["order_no"] for row in fresh}
    amounts = [Decimal(row["amount"] or "0") for row in fresh]
    # 导入后再按全表口径统计一次：回执要同时说清「本次新增几行疑似」和「台账累计几组」
    ledger_groups = duplicate_groups(all_rows(base_dir)) if fresh else []
    return {
        "batchId": batch_id,
        "filename": filename,
        "totalRows": len(records),
        "imported": len(fresh),
        "duplicates": duplicates,
        # 疑似重复清单全量返回，不截断：改完数据后必须能逐条看到，不能只剩一个数字。
        "possibleDuplicates": possible[:MAX_REPORTED_DUPLICATES],
        "possibleDuplicateCount": len(possible),
        "possibleDuplicatesTruncated": len(possible) > MAX_REPORTED_DUPLICATES,
        "ledgerDuplicateGroups": len(ledger_groups),
        "ledgerDuplicateRows": sum(item["rows"] for item in ledger_groups),
        "giftRows": sum(1 for row in fresh if row["amount_zero"]),
        "orders": len(orders),
        "amountTotal": str(sum(amounts, Decimal(0)).quantize(Decimal("0.01"))),
        "quantityTotal": sum(int(row["quantity"] or 0) for row in fresh),
    }


def query_rows(query: str = "", date_from: str = "", date_to: str = "",
               code: str = "", page: int = 1, page_size: int = 50,
               base_dir: Path | None = None, duplicates_only: bool = False) -> dict:
    rows = annotate_duplicates(all_rows(base_dir))[0]
    duplicate_rows = sum(1 for row in rows if row["possible_duplicate"])
    duplicate_group_total = len({row["duplicate_group"] for row in rows if row["possible_duplicate"]})
    keyword = (query or "").strip().casefold()
    if keyword:
        rows = [
            row for row in rows
            if keyword in row.get("order_no", "").casefold()
            or keyword in row.get("shop_order_no", "").casefold()
            or keyword in row.get("code", "").casefold()
            or keyword in row.get("name", "").casefold()
            or keyword in row.get("customer", "").casefold()
            or keyword in row.get("channel", "").casefold()
        ]
    if code:
        rows = [row for row in rows if row.get("code") == code]
    if date_from:
        rows = [row for row in rows if row.get("ordered_at", "")[:10] >= date_from]
    if date_to:
        rows = [row for row in rows if row.get("ordered_at", "")[:10] <= date_to]
    if duplicates_only:
        rows = [row for row in rows if row["possible_duplicate"]]

    rows.sort(key=lambda row: (row.get("ordered_at", ""), row.get("order_no", "")), reverse=True)
    total = len(rows)
    page = max(1, page)
    page_size = min(max(1, page_size), 500)
    start = (page - 1) * page_size
    sliced = rows[start:start + page_size]

    amounts = sum((Decimal(row["amount"] or "0") for row in rows), Decimal(0))
    quantities = sum(int(row["quantity"] or 0) for row in rows)
    return {
        "total": total,
        "page": page,
        "pageSize": page_size,
        "rows": sliced,
        "summary": {
            "amount": str(amounts.quantize(Decimal("0.01"))),
            "quantity": quantities,
            "orders": len({row["order_no"] for row in rows}),
            "giftRows": sum(1 for row in rows if row.get("amount_zero")),
            # 全表口径，不受筛选影响，便于页面常驻提示「共多少组疑似重复」
            "duplicateRows": duplicate_rows,
            "duplicateGroups": duplicate_group_total,
        },
    }


def list_duplicates(base_dir: Path | None = None) -> dict:
    """全量疑似重复清单（按业务键分组），供页面核对。只读，不改台账。"""
    groups = duplicate_groups(all_rows(base_dir))
    return {
        "groupCount": len(groups),
        "rowCount": sum(item["rows"] for item in groups),
        "amountTotal": str(sum((Decimal(item["totalAmount"]) for item in groups), Decimal(0))
                           .quantize(Decimal("0.01"))),
        "groups": groups,
    }
