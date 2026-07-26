from fastapi import APIRouter

from app.core.similarity import similarity_engine

router = APIRouter(prefix="/api/cache", tags=["Cache Admin"])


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