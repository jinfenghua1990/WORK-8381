"""Local JSON document store for coffee master data.

一个单据一个文件，写入走临时文件 + os.replace，避免半截文件。
本阶段仍不引入数据库，落盘位置由 app.core.paths.DATA_ROOT 决定。
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import threading

from app.core.paths import DATA_ROOT

_WRITE_LOCK = threading.Lock()


def coffee_dir(*parts: str) -> Path:
    """咖啡域数据目录：<DATA_ROOT>/metadata/coffee/<parts...>"""
    return DATA_ROOT.joinpath("metadata", "coffee", *parts)


def read_records(directory: Path) -> list[dict]:
    """读取目录下全部 JSON 记录；目录不存在时返回空列表。"""
    if not directory.exists():
        return []
    records: list[dict] = []
    for path in directory.glob("*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            # 单个损坏文件不应拖垮整张列表，跳过由上层核对。
            continue
        if isinstance(payload, dict):
            records.append(payload)
    return records


def read_record(directory: Path, record_id: str) -> dict | None:
    path = directory / f"{record_id}.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


@contextmanager
def write_guard():
    """批量写入时占住写锁，避免与其他写操作交错。"""
    with _WRITE_LOCK:
        yield


def write_record(directory: Path, record_id: str, payload: dict) -> dict:
    """原子写入一条记录。"""
    directory.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(payload, out, ensure_ascii=False, indent=2)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp_name, directory / f"{record_id}.json")
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return payload


def insert_unique(directory: Path, record: dict, conflict_checks) -> dict:
    """在锁内完成唯一性校验后写入，避免并发下产生重复主数据。

    conflict_checks: 接收已存在记录列表，返回冲突说明字符串；返回 None 表示无冲突。
    """
    with write_guard():
        existing = read_records(directory)
        conflict = conflict_checks(existing)
        if conflict:
            raise ValueError(conflict)
        return write_record(directory, record["id"], record)


def update_unique(directory: Path, record_id: str, mutate, conflict_checks) -> dict:
    """在锁内读取、校验、改字段后写回。mutate 返回新的完整记录。"""
    with write_guard():
        current = read_record(directory, record_id)
        if current is None:
            raise LookupError("未找到该记录")
        existing = read_records(directory)
        conflict = conflict_checks(existing)
        if conflict:
            raise ValueError(conflict)
        return write_record(directory, record_id, mutate(current))
