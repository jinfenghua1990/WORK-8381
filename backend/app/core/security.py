"""本地工作台写操作的来源校验。"""
from fastapi import HTTPException, Request

ALLOWED_ORIGINS = {"http://127.0.0.1:8381", "http://localhost:8381"}


def ensure_local_origin(request: Request) -> None:
    """写操作只接受本工作台发起的请求，防止跨站直接改写数据。"""
    origin = request.headers.get("origin")
    if origin and origin not in ALLOWED_ORIGINS:
        raise HTTPException(status_code=403, detail="不允许来自其他网站的请求")
