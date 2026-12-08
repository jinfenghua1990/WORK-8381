"""咖啡采购入库 API。成本唯一来源：这里的入库单价。"""
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile

from app.core.security import ensure_local_origin
from app.modules.coffee import purchases

router = APIRouter(prefix="/coffee/purchases", tags=["coffee"])

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def _run(action, *args, **kwargs):
    try:
        return action(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_purchases(
    q: Annotated[str, Query(max_length=80)] = "",
    date_from: Annotated[str, Query(max_length=10)] = "",
    date_to: Annotated[str, Query(max_length=10)] = "",
    code: Annotated[str, Query(max_length=40)] = "",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
    missing_price: Annotated[bool, Query()] = False,
):
    return _run(purchases.query_rows, q, date_from, date_to, code, page, page_size,
                missing_price_only=missing_price)


@router.get("/batches")
def list_batches():
    return purchases.list_batches()


@router.post("/import")
async def import_purchases(request: Request, file: Annotated[UploadFile, File()]):
    ensure_local_origin(request)
    filename = file.filename or ""
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="请上传 .xlsx 格式的采购入库单")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="文件超过 20 MB，请拆分后再导入")
    return _run(purchases.import_workbook, data, filename)
