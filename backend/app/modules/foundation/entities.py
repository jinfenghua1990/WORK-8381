"""Local-only entity registry; no production authentication or database."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from threading import RLock
from uuid import uuid4
from app.modules.treasury.invoice_import import DATA_ROOT

MASTER_LOCK = RLock()
ENTITY_DIR = DATA_ROOT / "metadata" / "entities"
CODE_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}\Z")

def validate_code(code):
    code = code.strip().upper()
    if not CODE_PATTERN.fullmatch(code):
        raise ValueError("编号须为 1 至 40 位字母、数字、点、下划线或连字符，且以字母或数字开头")
    return code

def validate_name(name):
    name = name.strip()
    if not name or len(name) > 80 or any(ord(ch) < 32 for ch in name):
        raise ValueError("名称须为 1 至 80 个字符且不能包含控制字符")
    return name

def list_entities():
    if not ENTITY_DIR.exists(): return []
    return sorted((json.loads(path.read_text(encoding="utf-8")) for path in ENTITY_DIR.glob("*.json")),key=lambda item:item["code"])

def create_entity(code, name):
    code, name = validate_code(code), validate_name(name)
    with MASTER_LOCK:
        if any(item["code"].casefold() == code.casefold() for item in list_entities()):
            raise ValueError("经营主体编号已存在")
        record={"id":str(uuid4()), "code":code, "name":name, "status":"active", "created_at":datetime.now(timezone.utc).isoformat()}
        ENTITY_DIR.mkdir(parents=True, exist_ok=True)
        path=ENTITY_DIR/(record["id"]+".json")
        with path.open("x",encoding="utf-8") as file: json.dump(record,file,ensure_ascii=False)
    return record
