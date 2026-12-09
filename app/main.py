from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "AI-powered insurance claims "
        "and policy intelligence copilot."
    ),
    version="1.0.0"
)


app.include_router(
    api_router,
    prefix="/api/v1"
)


@app.get("/")
def root():

    return {
        "message": "Welcome to InsureAssist AI",
        "documentation": "/docs"
    }