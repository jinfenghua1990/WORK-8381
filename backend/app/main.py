from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.health import router as health_router
from app.modules.coffee.cost_router import router as coffee_cost_router
from app.modules.coffee.purchases_router import router as coffee_purchases_router
from app.modules.coffee.router import router as coffee_router
from app.modules.coffee.sales_router import router as coffee_sales_router
from app.modules.foundation.router import router as project_router
from app.modules.foundation.entity_router import router as entity_router
from app.modules.treasury.router import router as invoice_router

from app.modules.projects.invoice_router import router as project_invoice_router

app = FastAPI(title="Work-OS API", version="0.1.0")
app.include_router(health_router, prefix="/api")
app.include_router(project_router, prefix="/api")
app.include_router(entity_router, prefix="/api")
app.include_router(invoice_router, prefix="/api")
app.include_router(project_invoice_router, prefix="/api")
app.include_router(coffee_router, prefix="/api")
app.include_router(coffee_sales_router, prefix="/api")
app.include_router(coffee_purchases_router, prefix="/api")
app.include_router(coffee_cost_router, prefix="/api")

# API routes are registered first; the same server serves the built workspace.
frontend_dist = Path(__file__).resolve().parents[2] / "dist"
app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="workspace")
