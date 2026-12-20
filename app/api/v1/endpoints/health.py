import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check():

    return {
        "status": "healthy",
        "application": "InsureAssist AI"
    }


@router.get("/health/ready")
def readiness_check(db: Session = Depends(get_db)):

    try:
        db.execute(text("SELECT 1"))

        return {
            "status": "ready",
            "database": "connected"
        }

    except Exception as exc:
        logger.exception("Readiness check failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Database connection unavailable"
        ) from exc