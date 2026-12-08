"""Single-process local preview: confirmed invoice references and project-owned items.
No posting, payment, tax, or production authentication is performed here.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from threading import RLock
from uuid import uuid4

from app.core.paths import DATA_ROOT
from app.modules.foundation import entities, projects
from app.modules.treasury import invoice_enrichment

ROOT = DATA_ROOT / "metadata" / "project-invoice-inbox"
LOCK = RLock()

def now():
    return datetime.now(timezone.utc).isoformat()

def read_all(kind):
    folder = ROOT / kind
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]

def write_atomic(kind, key, data):
    folder = ROOT / kind
    folder.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, ensure_ascii=False)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, folder / (key + ".json"))
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def project_record(project_id):
    selected = next((p for p in projects.list_projects() if p["id"] == project_id), None)
    if not selected or not selected.get("entity_id") or not selected.get("code") or selected.get("status") != "active":
        raise ValueError("请选择资料完整且有效的项目")
    return selected

def money(value):
    try:
        number = Decimal(str(value))
        if not number.is_finite() or number != number.quantize(Decimal("0.01")):
            raise ValueError
        return number
    except (InvalidOperation, ValueError):
        raise ValueError("发票金额无效或精度超限，请先核对原件")

def _prepare(batch_id, row, project_id):
    with LOCK:
        project = project_record(project_id)
        entity = next((e for e in entities.list_entities() if e["id"] == project["entity_id"] and e["status"] == "active"), None)
        if not entity:
            raise ValueError("项目经营主体不存在或已停用")
        batch, record = invoice_enrichment.get_record(batch_id, row)
        direction = batch["direction"]
        if direction not in ("input", "output"):
            raise ValueError("发票方向无效")
        # Do not infer legal identity from the chosen project. Verify against original.
        source = invoice_enrichment.preview(batch_id, row)
        original = source["record"]
        own = original["buyer"] if direction == "input" else original["seller"]
        if own.strip() != entity["name"].strip():
            raise ValueError("发票本方名称与项目经营主体不一致，请先复核发票方向及主体档案")
        net, tax, gross = (money(original[k]) for k in ("net", "tax", "total"))
        if net + tax != gross:
            raise ValueError("原票价税合计不平，请先复核")
        number = original["number"].strip()
        code = original["code"].strip()
        if not number:
            raise ValueError("发票号码缺失")
        # Same invoice must never be counted once per source row/batch.
        key = sha256(json.dumps([direction, entity["id"], code, number], ensure_ascii=False).encode()).hexdigest()
        saved = {"id": key, "batch_id": batch_id, "row": row, "project_id": project_id,
                 "entity_id": entity["id"], "business_line_id": project["business_line_id"],
                 "direction": direction, "number": number, "code": code, "date": original["date"],
                 "counterparty": original["seller"] if direction == "input" else original["buyer"],
                 "net": format(net, ".2f"), "tax": format(tax, ".2f"), "gross": format(gross, ".2f"),
                 "source": batch["filename"], "confirmed_at": now(), "status": "confirmed_local",
                 "posting_status": "not_posted", "currency": "CNY"}
        return saved

def legacy_records():
    return {a["id"]: a for a in read_all("confirmed")}

def revision_records():
    return {a["id"]: a for a in read_all("revisions")}

def confirm(batch_id, row, project_id):
    with LOCK:
        saved = _prepare(batch_id, row, project_id)
        key = saved["id"]
        if key in revision_records() or any(a["batch_id"] == batch_id and a["row"] == row for a in revision_records().values()):
            raise ValueError("请使用新版归属分配入口")
        existing = legacy_records().get(key)
        if existing:
            if existing["batch_id"] == batch_id and existing["row"] == row and existing["project_id"] == project_id:
                return existing
            raise ValueError("此发票已确认归属，不能重复分配或覆盖；另行核对重复来源")
        if any(a["batch_id"] == batch_id and a["row"] == row for a in legacy_records().values()):
            raise ValueError("此来源已确认归属，不允许覆盖")
        write_atomic("confirmed", key, saved)
        return saved

def effective_records():
    revisions = revision_records()
    return [a for k, a in legacy_records().items() if k not in revisions] + [
        a for doc in revisions.values() for a in doc["versions"][-1]["allocations"]]

def confirmations():
    with LOCK:
        revisions = revision_records()
        result = {f"{a['batch_id']}:{a['row']}": a for k, a in legacy_records().items() if k not in revisions}
        for doc in revisions.values():
            version = doc["versions"][-1]
            allocations = version["allocations"]
            result[f"{doc['batch_id']}:{doc['row']}"] = {
                "revision": version["revision"], "allocations": allocations,
                "project_id": allocations[0]["project_id"] if len(allocations) == 1 else None,
                "reason": version["reason"]}
        return result

def allocate(batch_id, row, shares, expected_revision, reason):
    """Whole-invoice management allocation only, not a tax-rate or ledger allocation."""
    with LOCK:
        if len(shares) > 30:
            raise ValueError("最多拆分至30个项目")
        legacy, revisions = legacy_records(), revision_records()
        old = next((d for d in revisions.values() if d["batch_id"] == batch_id and d["row"] == row), None)
        prior = next((d for d in legacy.values() if d["batch_id"] == batch_id and d["row"] == row), None)
        if not shares and not (old or prior):
            raise ValueError("尚未确认归属，无需撤回")
        if shares:
            base = _prepare(batch_id, row, shares[0]["project_id"])
        else:
            # Revocation does not require the old project to remain active.
            base = old or prior
            invoice_enrichment.preview(batch_id, row)
        key = base["id"]
        if (old and old["id"] != key) or (prior and prior["id"] != key):
            raise ValueError("不允许更改原票经营主体")
        existing = revisions.get(key) or legacy.get(key)
        if existing and (existing["batch_id"], existing["row"]) != (batch_id, row):
            raise ValueError("重复导入的发票，请使用原已归属记录")
        versions = list(old["versions"]) if old else ([{"revision":1,"reason":"原确认归属","created_at":prior["confirmed_at"],"allocations":[prior]}] if prior else [])
        current = versions[-1]["revision"] if versions else 0
        if expected_revision != current:
            raise ValueError("归属已变更，请刷新后重试")
        reason = reason.strip()
        if current and not reason:
            raise ValueError("更正或撤回必须填写原因")
        if len(reason) > 500:
            raise ValueError("原因最多500字")
        new = []
        if shares:
            net, tax = money(base["net"]), money(base["tax"])
            seen = set()
            for share in shares:
                pid = share["project_id"]
                project = project_record(pid)
                if pid in seen or project["entity_id"] != base["entity_id"]:
                    raise ValueError("项目不得重复且必须属于原票经营主体")
                seen.add(pid)
                n, t = money(share["net"]), money(share["tax"])
                if any(not min(0,total) <= part <= max(0,total) for part,total in ((n,net),(t,tax))):
                    raise ValueError("分配金额符号或范围与原票不一致")
                if len(shares)>1 and n == t == 0:
                    raise ValueError("拆分项目不能为零金额")
                new.append({**base,"id":f"{key}-{current+1}-{len(new)}","invoice_id":key,
                            "project_id":pid,"business_line_id":project["business_line_id"],
                            "net":format(n,".2f"),"tax":format(t,".2f"),"gross":format(n+t,".2f"),
                            "allocation_count":len(shares)})
            if sum(money(a["net"]) for a in new)!=net or sum(money(a["tax"]) for a in new)!=tax:
                raise ValueError("未税金额、税额必须分别与整票完全一致")
        versions.append({"revision":current+1,"reason":reason,"created_at":now(),"allocations":new})
        write_atomic("revisions",key,{"id":key,"batch_id":batch_id,"row":row,"versions":versions})
        return confirmations()[f"{batch_id}:{row}"]

def history(batch_id, row):
    with LOCK:
        doc = next((a for a in revision_records().values() if (a["batch_id"],a["row"])==(batch_id,row)),None)
        if doc:
            return doc["versions"]
        entry = next((a for a in legacy_records().values() if (a["batch_id"],a["row"])==(batch_id,row)),None)
        return [{"revision":1,"reason":"原确认归属","created_at":entry["confirmed_at"],"allocations":[entry]}] if entry else []

def create_item(project_id, name):
    with LOCK:
        project_record(project_id)
        name = entities.validate_name(name)
        if any(i["project_id"] == project_id and i["name"].casefold() == name.casefold() for i in read_all("items")):
            raise ValueError("本项目已存在同名事项")
        item = {"id": str(uuid4()), "project_id": project_id, "name": name, "created_at": now()}
        write_atomic("items", item["id"], item)
        return item

def inbox(project_id):
    project_record(project_id)
    items = [i for i in read_all("items") if i["project_id"] == project_id]
    assignments = {}
    for event in sorted(read_all("item-events"), key=lambda e: (e["created_at"], e["id"])):
        if event["project_id"] == project_id:
            assignments[event["allocation_id"]] = event["item_id"]
    invoices = [{**a, "item_id": assignments.get(a["id"])} for a in effective_records() if a["project_id"] == project_id]
    return {"items": items, "invoices": invoices}

def classify(project_id, allocation_id, item_id):
    with LOCK:
        state = inbox(project_id)
        invoice = next((a for a in state["invoices"] if a["id"] == allocation_id), None)
        if not invoice:
            raise ValueError("此发票未确认归属于本项目")
        if item_id is not None and not any(i["id"] == item_id for i in state["items"]):
            raise ValueError("事项不属于本项目")
        if invoice["item_id"] == item_id:
            return invoice
        event = {"id": str(uuid4()), "project_id": project_id, "allocation_id": allocation_id,
                 "previous_item_id": invoice["item_id"], "item_id": item_id, "created_at": now()}
        write_atomic("item-events", event["id"], event)
        return {**invoice, "item_id": item_id}
