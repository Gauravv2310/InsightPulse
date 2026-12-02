"""Route aggregation for API version 1."""

from fastapi import APIRouter

from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.analysis import router as analysis_router
from app.api.v1.endpoints.analytics import router as analytics_router
from app.api.v1.endpoints.datasets import router as datasets_router
from app.api.v1.endpoints.assistant import router as assistant_router
from app.api.v1.endpoints.exports import router as exports_router
from app.api.v1.endpoints.workspaces import router as workspaces_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(analysis_router)
api_router.include_router(analytics_router)
api_router.include_router(assistant_router)
api_router.include_router(exports_router)
api_router.include_router(datasets_router)
api_router.include_router(workspaces_router)
