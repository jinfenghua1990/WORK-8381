"""Local project registry, independent from invoice source snapshots."""
from datetime import datetime, timezone
import json
import re
from uuid import uuid4
from app.modules.treasury.invoice_import import DATA_ROOT
from app.modules.foundation.entities import MASTER_LOCK, list_entities, validate_code, validate_name

PROJECT_DIR = DATA_ROOT / "metadata" / "projects"
BUSINESS_TYPES = {"coffee", "exhibition", "bicycle", "common"}


def list_projects():
    if not PROJECT_DIR.exists(): return []
    records = [json.loads(path.read_text(encoding="utf-8")) for path in PROJECT_DIR.glob("*.json")]
    return sorted(records, key=lambda item: (item["business"], item["name"]))


def create_project(name, business, entity_id, code):
    name, code = validate_name(name), validate_code(code)
    if business not in BUSINESS_TYPES:
        raise ValueError("请选择有效的业务归属")
    with MASTER_LOCK:
        if not any(item["id"] == entity_id and item["status"] == "active" for item in list_entities()):
            raise ValueError("请选择已建立的有效经营主体")
        existing = list_projects()
        if any(item.get("code", "").casefold() == code.casefold() for item in existing):
            raise ValueError("项目编号已存在，项目编号须全局唯一")
        if any(item.get("entity_id") == entity_id and item["business"] == business and item["name"].casefold() == name.casefold() for item in existing):
            raise ValueError("该经营主体和业务下已有同名项目")
        record = {"id": str(uuid4()), "code": code, "name": name, "entity_id": entity_id,
                  "business": business, "business_line_id": business.upper(), "status":"active",
                  "created_at": datetime.now(timezone.utc).isoformat()}
        PROJECT_DIR.mkdir(parents=True, exist_ok=True)
        with (PROJECT_DIR / (record["id"] + ".json")).open("x", encoding="utf-8") as out:
            json.dump(record, out, ensure_ascii=False)
    return record


def is_project_id(value):
    return bool(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value))
