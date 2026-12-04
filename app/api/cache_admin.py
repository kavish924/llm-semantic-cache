import secrets

from fastapi import APIRouter, Depends, Header, HTTPException

from app.config import settings
from app.core.similarity import similarity_engine


async def require_admin_key(x_admin_key: str | None = Header(default=None)):
    """Checks X-Admin-Key when ADMIN_API_KEY is set. Unset means open (local use only)."""
    expected = settings.admin_api_key
    if not expected:
        return
    if not x_admin_key or not secrets.compare_digest(x_admin_key, expected):
        raise HTTPException(status_code=401, detail="Missing or wrong X-Admin-Key header.")


router = APIRouter(
    prefix="/api/cache",
    tags=["Cache Admin"],
    dependencies=[Depends(require_admin_key)],
)


@router.delete("/all")
async def invalidate_all():
    deleted = await similarity_engine.invalidate_all()

    return {
        "status": "success",
        "deleted": deleted,
    }


@router.delete("/namespace/{namespace}")
async def invalidate_namespace(namespace: str):

    deleted = await similarity_engine.invalidate_by_namespace(
        namespace
    )

    return {
        "status": "success",
        "namespace": namespace,
        "deleted": deleted,
    }


@router.delete("/model/{model}")
async def invalidate_model(model: str):

    deleted = await similarity_engine.invalidate_by_model(
        model
    )

    return {
        "status": "success",
        "model": model,
        "deleted": deleted,
    }


@router.delete("/prefix/{prefix}")
async def invalidate_prefix(prefix: str):

    deleted = await similarity_engine.invalidate_by_prefix(
        prefix
    )

    return {
        "status": "success",
        "prefix": prefix,
        "deleted": deleted,
    }