"""Coffee master data API. 本地阶段只读写外置数据目录，不接数据库。"""
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field

from app.core.security import ensure_local_origin
from app.modules.coffee import items, sales_import

router = APIRouter(prefix="/coffee/items", tags=["coffee"])

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class ItemInput(BaseModel):
    code: str = Field(default="", max_length=40)
    name: str = Field(default="", max_length=80)
    category: str = Field(default="", max_length=40)
    spec: str = Field(default="", max_length=80)
    uom: str = Field(default="盒", max_length=10)
    barcode: str = Field(default="", max_length=40)
    remark: str = Field(default="", max_length=200)


class StatusInput(BaseModel):
    status: str


def _run(action, *args):
    try:
        return action(*args)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_all(
    q: Annotated[str, Query(max_length=80)] = "",
    status: Annotated[str, Query(max_length=10)] = "",
):
    return _run(items.list_items, q, status)


@router.post("")
def create(payload: ItemInput, request: Request):
    ensure_local_origin(request)
    return _run(items.create_item, payload.model_dump())


@router.post("/import-sales")
async def import_from_sales(request: Request, file: Annotated[UploadFile, File()]):
    ensure_local_origin(request)
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="请上传 .xlsx 格式的销售出库单")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="文件超过 20 MB，请拆分后再导入")
    return _run(sales_import.import_items, data)


@router.put("/{item_id}")
def update(item_id: str, payload: ItemInput, request: Request):
    ensure_local_origin(request)
    return _run(items.update_item, item_id, payload.model_dump())


@router.patch("/{item_id}/status")
def change_status(item_id: str, payload: StatusInput, request: Request):
    ensure_local_origin(request)
    return _run(items.set_status, item_id, payload.status)
