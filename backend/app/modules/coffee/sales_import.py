"""从销售出库单（销售单明细账）自动建立商品档案。

口径：
- 以「货品编号」为唯一键；同一编号下的多个货品名称，出现次数最多的作为主名称，其余进别名。
- 已存在的档案不覆盖主名称与规格，只补别名，避免导入冲掉人工维护的数据。
- 编号为空或编号不合法的行跳过并回报，不猜测、不自动编号。
"""
from __future__ import annotations

from collections import Counter, OrderedDict
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import warnings

from openpyxl import load_workbook

from app.modules.coffee import items, store

MAX_ROWS = 200_000

HEADER_KEYS = {
    "code": ("货品编号", "商品编号", "货号", "商品编码", "SKU"),
    "name": ("货品名称", "商品名称", "品名"),
    "spec": ("规格", "规格型号"),
    "barcode": ("货品条码", "商品条码", "条码", "条形码"),
}


def _as_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        # 编号列常见以数值存储，直接 str() 会变成 6.97e+12。
        return str(int(value))
    return str(value).strip()


def _locate_columns(header: list[str]) -> dict[str, int]:
    columns: dict[str, int] = {}
    normalized = [cell.replace(" ", "").replace("*", "") for cell in header]
    for key, aliases in HEADER_KEYS.items():
        for index, cell in enumerate(normalized):
            if cell in aliases:
                columns[key] = index
                break
    if "code" not in columns or "name" not in columns:
        raise ValueError("销售出库单缺少「货品编号」或「货品名称」列，请核对表头")
    return columns


def _cell(row: tuple, columns: dict[str, int], key: str) -> str:
    index = columns.get(key)
    if index is None or index >= len(row):
        return ""
    return _as_text(row[index])


def parse_workbook(data: bytes) -> list[dict]:
    """解析明细行，只保留建档案需要的字段。"""
    try:
        with warnings.catch_warnings():
            # 平台导出的工作簿常无默认样式，openpyxl 会告警但不影响取值。
            warnings.simplefilter("ignore", UserWarning)
            workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl 对损坏文件抛多种异常，统一转为可读提示
        raise ValueError("无法读取该文件，请确认是完整的 .xlsx 销售出库单") from exc
    try:
        sheet = workbook.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        header = next(rows, None)
        if not header:
            raise ValueError("销售出库单为空，未找到表头")
        columns = _locate_columns([_as_text(cell) for cell in header])
        records: list[dict] = []
        for row in rows:
            if row is None:
                continue
            code = _cell(row, columns, "code")
            name = _cell(row, columns, "name")
            if not code and not name:
                continue
            records.append({
                "code": code,
                "name": name,
                "spec": _cell(row, columns, "spec"),
                "barcode": _cell(row, columns, "barcode"),
            })
            if len(records) > MAX_ROWS:
                raise ValueError(f"明细行超过 {MAX_ROWS} 行，请拆分文件后再导入")
        return records
    finally:
        workbook.close()


def group_items(records: list[dict]) -> tuple[OrderedDict, list[dict]]:
    """按编号归组，统计名称、规格、条码出现次数。"""
    groups: OrderedDict[str, dict] = OrderedDict()
    skipped: list[dict] = []
    for record in records:
        raw_code = record["code"]
        name = record["name"]
        if not raw_code:
            skipped.append({"code": "", "name": name, "reason": "货品编号为空"})
            continue
        if not name:
            skipped.append({"code": raw_code, "name": "", "reason": "货品名称为空"})
            continue
        try:
            code = items.normalize_code(raw_code)
        except ValueError as exc:
            skipped.append({"code": raw_code, "name": name, "reason": str(exc)})
            continue
        group = groups.get(code.casefold())
        if group is None:
            group = {"code": code, "names": Counter(), "specs": Counter(), "barcodes": Counter()}
            groups[code.casefold()] = group
        group["names"][name] += 1
        if record["spec"]:
            group["specs"][record["spec"]] += 1
        if record["barcode"]:
            group["barcodes"][record["barcode"]] += 1
    return groups, skipped


def _primary(counter: Counter) -> str:
    """次数最多者优先；次数相同取先出现的，保证重复导入结果稳定。"""
    if not counter:
        return ""
    order = list(counter)
    return max(counter.items(), key=lambda item: (item[1], -order.index(item[0])))[0]


def _conflicts(groups: OrderedDict) -> list[dict]:
    """同名货品挂在不同编号下，导入后会出现两个同名档案，需要人工确认。"""
    index: dict[str, dict] = {}
    for group in groups.values():
        for name in group["names"]:
            entry = index.setdefault(name.casefold(), {"name": name, "codes": []})
            entry["codes"].append(group["code"])
    return [entry for entry in index.values() if len(entry["codes"]) > 1]


def import_items(data: bytes, base_dir: Path | None = None) -> dict:
    records = parse_workbook(data)
    groups, skipped = group_items(records)
    directory = items.items_dir(base_dir)
    existing = {str(item.get("code", "")).casefold(): item for item in store.read_records(directory)}

    created = aliased = unchanged = alias_added = 0
    with store.write_guard():
        for key, group in groups.items():
            primary = _primary(group["names"])
            others = [name for name in group["names"] if name != primary]
            current = existing.get(key)
            if current is None:
                now = datetime.now(timezone.utc).isoformat()
                record_id = str(uuid4())
                store.write_record(directory, record_id, {
                    "id": record_id,
                    "code": group["code"],
                    "name": primary,
                    "category": "",
                    "spec": items.clamp_text(_primary(group["specs"]), 80),
                    "uom": "盒",
                    "barcode": items.clamp_text(_primary(group["barcodes"]), 40),
                    "remark": "",
                    "aliases": items.normalize_aliases(others),
                    "source": items.SOURCE_SALES,
                    "status": items.STATUS_ACTIVE,
                    "created_at": now,
                    "updated_at": now,
                })
                created += 1
                continue

            merged = list(current.get("aliases") or [])
            known = {str(current.get("name", "")).casefold()} | {alias.casefold() for alias in merged}
            fresh = [name for name in others if name.casefold() not in known]
            if not fresh:
                unchanged += 1
                continue
            store.write_record(directory, str(current["id"]), {
                **current,
                "aliases": items.normalize_aliases(merged + fresh),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            })
            aliased += 1
            alias_added += len(fresh)

    return {
        "totalRows": len(records),
        "itemCount": len(groups),
        "created": created,
        "aliased": aliased,
        "aliasAdded": alias_added,
        "unchanged": unchanged,
        "skipped": skipped[:20],
        "skippedCount": len(skipped),
        "conflicts": _conflicts(groups),
    }
