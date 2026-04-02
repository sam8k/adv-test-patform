"""
POST /v1/samples  — upload image(s) + optional metadata
GET  /v1/samples/{id} — sample metadata
"""
from __future__ import annotations

import json
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import compute_sha256
from app.core.storage import upload_bytes
from app.models.db_models import Sample
from app.models.schemas import SampleMeta

router = APIRouter(prefix="/v1/samples", tags=["samples"])

_ALLOWED_IMAGE_TYPES = {
    "image/png", "image/jpeg", "image/jpg", "image/webp", "image/bmp", "image/tiff",
}


@router.post(
    "",
    response_model=SampleMeta,
    status_code=status.HTTP_201_CREATED,
    summary="Upload an image sample",
)
async def upload_sample(
    file: UploadFile = File(...),
    true_label: Optional[int] = Form(None),
    true_label_name: Optional[str] = Form(None),
    tags: Optional[str] = Form(None, description="JSON array of string tags"),
    db: AsyncSession = Depends(get_db),
) -> SampleMeta:
    content_type = file.content_type or "application/octet-stream"
    if content_type not in _ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported media type {content_type!r}. Allowed: {sorted(_ALLOWED_IMAGE_TYPES)}",
        )

    data = await file.read()
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    # Parse image dimensions
    width, height, channels = _get_image_dims(data)

    sample_id = str(uuid.uuid4())
    artifact_key = f"samples/{sample_id}/{file.filename}"
    await upload_bytes(artifact_key, data, content_type)

    parsed_tags: Optional[list[str]] = None
    if tags:
        try:
            parsed_tags = json.loads(tags)
        except Exception:
            parsed_tags = [t.strip() for t in tags.split(",") if t.strip()]

    db_sample = Sample(
        id=sample_id,
        filename=file.filename or "upload",
        content_type=content_type,
        width=width,
        height=height,
        channels=channels,
        true_label=true_label,
        true_label_name=true_label_name,
        artifact_key=artifact_key,
        artifact_sha256=compute_sha256(data),
        artifact_size_bytes=len(data),
        tags=parsed_tags,
    )
    db.add(db_sample)
    await db.flush()
    await db.refresh(db_sample)
    return SampleMeta.model_validate(db_sample)


@router.get("/{sample_id}", response_model=SampleMeta, summary="Get sample metadata")
async def get_sample(sample_id: str, db: AsyncSession = Depends(get_db)) -> SampleMeta:
    result = await db.execute(select(Sample).where(Sample.id == sample_id))
    db_sample = result.scalar_one_or_none()
    if db_sample is None:
        raise HTTPException(status_code=404, detail=f"Sample {sample_id!r} not found")
    return SampleMeta.model_validate(db_sample)


def _get_image_dims(data: bytes) -> tuple[Optional[int], Optional[int], Optional[int]]:
    try:
        from io import BytesIO
        from PIL import Image

        img = Image.open(BytesIO(data))
        width, height = img.size
        channels = len(img.getbands())
        return width, height, channels
    except Exception:
        return None, None, None
