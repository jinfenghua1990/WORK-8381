from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from app.core.security import ensure_local_origin
from app.modules.projects import invoice_inbox as service

router = APIRouter(tags=["local-project-invoice-inbox"])

class ConfirmInput(BaseModel):
    project_id: str

class ItemInput(BaseModel):
    name: str

class ClassificationInput(BaseModel):
    item_id: str | None = None

def run(action, *args):
    try:
        return action(*args)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, str(exc)) from exc

@router.get("/invoices/confirmed-projects")
def confirmations():
    return service.confirmations()

@router.post("/invoices/{batch_id}/{row}/confirm-project")
def confirm(batch_id: str, row: int, payload: ConfirmInput, request: Request):
    ensure_local_origin(request)
    return run(service.confirm, batch_id, row, payload.project_id)

@router.get("/projects/{project_id}/invoice-inbox")
def inbox(project_id: str):
    return run(service.inbox, project_id)

@router.post("/projects/{project_id}/items")
def create_item(project_id: str, payload: ItemInput, request: Request):
    ensure_local_origin(request)
    return run(service.create_item, project_id, payload.name)

@router.put("/projects/{project_id}/invoice-inbox/{allocation_id}/item")
def classify(project_id: str, allocation_id: str, payload: ClassificationInput, request: Request):
    ensure_local_origin(request)
    return run(service.classify, project_id, allocation_id, payload.item_id)

class ShareInput(BaseModel):
    project_id: str
    net: str
    tax: str

class AllocationInput(BaseModel):
    allocations: list[ShareInput]
    expected_revision: int = 0
    reason: str = ""

@router.put("/invoices/{batch_id}/{row}/allocation")
def allocate(batch_id: str, row: int, payload: AllocationInput, request: Request):
    ensure_local_origin(request)
    return run(service.allocate, batch_id, row, [a.model_dump() for a in payload.allocations], payload.expected_revision, payload.reason)

@router.get("/invoices/{batch_id}/{row}/allocation-history")
def history(batch_id: str, row: int):
    return run(service.history, batch_id, row)
