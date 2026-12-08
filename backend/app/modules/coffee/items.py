"""咖啡商品档案（成品）主数据。

本阶段只保存档案本身，不含库存、成本与批次；价格类字段一律以十进制字符串保存，
禁止用 float 参与金额计算。
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
from uuid import uuid4

from app.modules.coffee import store

STATUS_ACTIVE = "active"
STATUS_INACTIVE = "inactive"
STATUS_LABELS = {STATUS_ACTIVE: "启用", STATUS_INACTIVE: "停用"}

SOURCE_MANUAL = "manual"
SOURCE_SALES = "sales-import"

# 商品编号允许字母、数字、点、下划线、短横线；不允许空格与中文，避免与外部 SKU 映射冲突。
CODE_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,40}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
MAX_ALIASES = 20


def items_dir(base_dir: Path | None = None) -> Path:
    return base_dir if base_dir is not None else store.coffee_dir("items")


def _text(value, field: str, max_length: int, required: bool) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValueError(f"{field}必须是文本")
    text = value.strip()
    if required and not text:
        raise ValueError(f"请填写{field}")
    if len(text) > max_length:
        raise ValueError(f"{field}不能超过 {max_length} 个字符")
    if _CONTROL.search(text):
        raise ValueError(f"{field}不能包含控制字符")
    return text


def normalize_code(value) -> str:
    code = _text(value, "商品编号", 40, True)
    if not CODE_PATTERN.fullmatch(code):
        raise ValueError("商品编号只能使用字母、数字、点、下划线或短横线，且不超过 40 位")
    return code


def normalize_barcode(value) -> str:
    return _text(value, "货品条码", 40, False)


def clamp_text(value, max_length: int) -> str:
    """导入场景用：超长截断而非报错，避免一行脏数据阻断整批建档。"""
    text = str(value or "").strip()
    if _CONTROL.search(text):
        text = _CONTROL.sub("", text)
    return text[:max_length]


def normalize_aliases(values) -> list[str]:
    """别名去重保序；超长或空值直接丢弃，不阻断导入。"""
    if not values:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value or "").strip()
        if not text or len(text) > 80 or _CONTROL.search(text):
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(text)
        if len(result) >= MAX_ALIASES:
            break
    return result


def list_items(query: str = "", status: str = "", base_dir: Path | None = None) -> list[dict]:
    records = store.read_records(items_dir(base_dir))
    keyword = (query or "").strip().casefold()
    if status:
        if status not in STATUS_LABELS:
            raise ValueError("状态只能是启用或停用")
        records = [item for item in records if item.get("status") == status]
    if keyword:
        records = [
            item for item in records
            if keyword in str(item.get("code", "")).casefold()
            or keyword in str(item.get("name", "")).casefold()
            or keyword in str(item.get("category", "")).casefold()
            or keyword in str(item.get("barcode", "")).casefold()
            or any(keyword in str(alias).casefold() for alias in item.get("aliases") or [])
        ]
    return sorted(records, key=lambda item: (item.get("code", ""), item.get("name", "")))


def _payload(source: dict) -> dict:
    category = _text(source.get("category"), "商品分类", 40, False)
    remark = _text(source.get("remark"), "备注", 200, False)
    uom = _text(source.get("uom") or "盒", "计量单位", 10, True)
    return {
        "code": normalize_code(source.get("code")),
        "name": _text(source.get("name"), "商品名称", 80, True),
        "category": category,
        "spec": _text(source.get("spec"), "规格", 80, False),
        "uom": uom,
        "barcode": normalize_barcode(source.get("barcode")),
        "remark": remark,
    }


def _code_conflict(code: str, exclude_id: str | None = None):
    def check(existing: list[dict]) -> str | None:
        for item in existing:
            if item.get("id") == exclude_id:
                continue
            if str(item.get("code", "")).casefold() == code.casefold():
                return "该商品编号已存在"
        return None

    return check


def create_item(source: dict, base_dir: Path | None = None) -> dict:
    directory = items_dir(base_dir)
    now = datetime.now(timezone.utc).isoformat()
    fields = _payload(source)
    record = {
        "id": str(uuid4()),
        **fields,
        "aliases": normalize_aliases(source.get("aliases")),
        "source": SOURCE_MANUAL,
        "status": STATUS_ACTIVE,
        "created_at": now,
        "updated_at": now,
    }
    return store.insert_unique(directory, record, _code_conflict(record["code"]))


def update_item(item_id: str, source: dict, base_dir: Path | None = None) -> dict:
    directory = items_dir(base_dir)
    fields = _payload(source)
    # 前端表单未提交条码时保留原值，避免编辑名称把导入得到的条码清空。
    if "barcode" not in source:
        fields.pop("barcode", None)

    def mutate(current: dict) -> dict:
        return {
            **current,
            **fields,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    return store.update_unique(directory, item_id, mutate, _code_conflict(fields["code"], item_id))


def set_status(item_id: str, status: str, base_dir: Path | None = None) -> dict:
    if status not in STATUS_LABELS:
        raise ValueError("状态只能是启用或停用")
    directory = items_dir(base_dir)

    def mutate(current: dict) -> dict:
        return {**current, "status": status, "updated_at": datetime.now(timezone.utc).isoformat()}

    return store.update_unique(directory, item_id, mutate, lambda existing: None)
