from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from app.modules.foundation.projects import create_project, list_projects

router = APIRouter(prefix="/projects", tags=["projects"])

class ProjectCreate(BaseModel):
    name: str
    business: str
    entity_id: str
    code: str

@router.get("")
def projects(business_line_id: str | None = None):
    records = list_projects()
    if business_line_id is not None:
        if business_line_id not in ("COFFEE", "BICYCLE", "EXHIBITION", "COMMON"):
            raise HTTPException(status_code=400, detail="业务线无效")
        records = [item for item in records if item.get("business_line_id", item["business"].upper()) == business_line_id]
    return records

@router.post("")
def add_project(payload: ProjectCreate, request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in ("http://127.0.0.1:8381", "http://localhost:8381"):
        raise HTTPException(status_code=403, detail="不允许来自其他网站的请求")
    try:
        return create_project(payload.name, payload.business, payload.entity_id, payload.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
