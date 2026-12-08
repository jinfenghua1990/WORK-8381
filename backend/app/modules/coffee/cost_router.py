"""咖啡成本 API：FIFO 结转后的收入、成本、毛利。"""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.modules.coffee import costing

router = APIRouter(prefix="/coffee/cost", tags=["coffee"])


@router.get("/fifo")
def fifo_cost(code: Annotated[str, Query(max_length=40)] = ""):
    try:
        return costing.compute(code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
