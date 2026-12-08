from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from app.modules.foundation.entities import list_entities, create_entity

router=APIRouter(prefix="/entities", tags=["entities"])
class EntityCreate(BaseModel):
    code: str
    name: str

@router.get("")
def entities(): return list_entities()

@router.post("")
def add_entity(payload: EntityCreate, request: Request):
    origin=request.headers.get("origin")
    if origin and origin not in ("http://127.0.0.1:8381","http://localhost:8381"):
        raise HTTPException(status_code=403, detail="不允许来自其他网站的请求")
    try: return create_entity(payload.code,payload.name)
    except ValueError as exc: raise HTTPException(status_code=400,detail=str(exc)) from exc
