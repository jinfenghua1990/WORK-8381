from typing import Annotated
from pydantic import BaseModel
from app.modules.treasury import invoice_enrichment, invoice_source_rows
from hashlib import sha256
from io import BytesIO
import re
from urllib.parse import quote

from fastapi.responses import StreamingResponse
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.modules.treasury.invoice_import import DATA_ROOT, MAX_BYTES, import_invoice, list_batches

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get("/batches")
def batches():
    return list_batches()


@router.post("/import")
async def upload_invoice(request: Request, direction: Annotated[str, Form()], file: Annotated[UploadFile, File()]):
    origin = request.headers.get("origin")
    if origin and origin not in ("http://127.0.0.1:8381", "http://localhost:8381"):
        raise HTTPException(status_code=403, detail="不允许来自其他网站的导入请求")
    data = await file.read(MAX_BYTES + 1)
    try:
        return import_invoice(data, file.filename or "", direction)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/originals/{batch_id}")
def invoice_original(batch_id: str):
    if not re.fullmatch(r"(?:input|output)-[a-f0-9]{64}", batch_id):
        raise HTTPException(status_code=404, detail="未找到原始文件")
    batch = next((item for item in list_batches() if item["id"] == batch_id), None)
    if not batch:
        raise HTTPException(status_code=404, detail="未找到原始文件")
    digest = batch["sha256"]
    if digest != batch_id.split("-", 1)[1]:
        raise HTTPException(status_code=409, detail="原件索引校验失败")
    path = DATA_ROOT / "originals" / "invoices" / digest[:2] / (digest + ".xlsx")
    try:
        content = path.read_bytes()
    except OSError as exc:
        raise HTTPException(status_code=404, detail="本地原件不存在") from exc
    if sha256(content).hexdigest() != digest:
        raise HTTPException(status_code=409, detail="原件完整性校验失败")
    filename = quote(batch["filename"], safe="")
    return StreamingResponse(BytesIO(content), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f"attachment; filename*=UTF-8\'\'{filename}", "Cache-Control": "no-store"})


class ProjectInput(BaseModel):
    project: str
    business_line_id: str | None = None


@router.get("/projects")
def project_annotations():
    return invoice_enrichment.list_projects()


@router.put("/projects/{batch_id}/{row}")
def set_project(batch_id: str, row: int, payload: ProjectInput, request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in ("http://127.0.0.1:8381", "http://localhost:8381"):
        raise HTTPException(status_code=403, detail="不允许来自其他网站的请求")
    from app.modules.projects import invoice_inbox
    with invoice_inbox.LOCK:
        if f"{batch_id}:{row}" in invoice_inbox.confirmations():
            raise HTTPException(status_code=409, detail="已确认归属，不可修改草稿")
        try:
            return {"project": invoice_enrichment.save_project(batch_id, row, payload.project, payload.business_line_id)}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/preview/{batch_id}/{row}")
def invoice_preview(batch_id: str, row: int):
    try:
        return invoice_enrichment.preview(batch_id, row)
    except (LookupError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="未找到发票或原件") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/source-rows/{direction}")
def original_invoice_rows(direction: str):
    try:
        return invoice_source_rows.source_rows(direction)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=404, detail="原始文件不可读取") from exc
