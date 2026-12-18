from fastapi import APIRouter, Depends

from app.api.v1.endpoints import chat, claims, customers, documents, escalations, health, policies
from app.core.auth import verify_api_key

api_router = APIRouter()

# Public health endpoints (required by Render)
api_router.include_router(health.router)

# Protected business and AI endpoints
auth_deps = [Depends(verify_api_key)]
api_router.include_router(customers.router, dependencies=auth_deps)
api_router.include_router(policies.router, dependencies=auth_deps)
api_router.include_router(claims.router, dependencies=auth_deps)
api_router.include_router(escalations.router, dependencies=auth_deps)
api_router.include_router(documents.router, dependencies=auth_deps)
api_router.include_router(chat.router, dependencies=auth_deps)
