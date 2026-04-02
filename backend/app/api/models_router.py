"""
POST   /v1/models              — upload model artifact + metadata
POST   /v1/models/{id}/validate — load + forward pass check
GET    /v1/models/{id}         — model metadata
DELETE /v1/models/{id}         — delete model
"""
from __future__ import annotations

import json
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import UnsafeModelError, compute_sha256, validate_model_bytes
from app.core.storage import delete_object, upload_bytes
from app.models.db_models import Model
from app.models.schemas import ModelMeta, ModelValidateResult

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/models", tags=["models"])


@router.post("", response_model=ModelMeta, status_code=status.HTTP_201_CREATED, summary="Upload a model artifact")
async def upload_model(
    file: Optional[UploadFile] = File(None),
    metadata: str = Form(..., description="JSON-encoded ModelCreate payload"),
    db: AsyncSession = Depends(get_db),
) -> ModelMeta:
    from app.models.schemas import ModelCreate

    try:
        meta_obj = ModelCreate(**json.loads(metadata))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid metadata: {exc}")

    model_id = str(uuid.uuid4())
    artifact_key: Optional[str] = None
    sha256: Optional[str] = None
    size_bytes: Optional[int] = None

    if file is not None:
        data = await file.read()
        try:
            validate_model_bytes(file.filename or "", data)
        except UnsafeModelError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        sha256 = compute_sha256(data)
        size_bytes = len(data)
        artifact_key = f"models/{model_id}/{file.filename}"
        await upload_bytes(artifact_key, data, file.content_type or "application/octet-stream")
    elif meta_obj.framework != "blackbox":
        raise HTTPException(status_code=400, detail="A model file is required for non-blackbox frameworks.")

    db_model = Model(
        id=model_id,
        name=meta_obj.name,
        description=meta_obj.description,
        framework=meta_obj.framework,
        format=meta_obj.format,
        input_shape=meta_obj.input_shape,
        num_classes=meta_obj.num_classes,
        class_labels=meta_obj.class_labels,
        preprocessing=meta_obj.preprocessing.model_dump() if meta_obj.preprocessing else None,
        bounds=meta_obj.bounds,
        artifact_key=artifact_key,
        artifact_sha256=sha256,
        artifact_size_bytes=size_bytes,
        endpoint_url=meta_obj.endpoint_url,
        trust_level=meta_obj.trust_level,
        validated=False,
    )
    db.add(db_model)
    await db.flush()
    await db.refresh(db_model)
    return ModelMeta.model_validate(db_model)


@router.post("/{model_id}/validate", response_model=ModelValidateResult, summary="Validate model with forward pass")
async def validate_model(
    model_id: str,
    db: AsyncSession = Depends(get_db),
) -> ModelValidateResult:
    from app.core.storage import download_bytes

    db_model = await _get_model_or_404(model_id, db)

    if db_model.framework == "blackbox":
        # Just check the endpoint is reachable
        import numpy as np
        import urllib.request, json as _json

        try:
            dummy = np.zeros([1] + (db_model.input_shape or [3, 224, 224]), dtype=np.float32)
            payload = _json.dumps({"instances": dummy.tolist()}).encode()
            req = urllib.request.Request(
                db_model.endpoint_url,
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = _json.loads(resp.read())
            output_shape = [len(result.get("predictions", []))]
            msg = "Endpoint reachable and returned predictions"
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Endpoint validation failed: {exc}")
    else:
        try:
            model_bytes = await download_bytes(db_model.artifact_key)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Failed to download model: {exc}")

        try:
            import asyncio

            output_shape, msg = await asyncio.get_event_loop().run_in_executor(
                None,
                _validate_model_forward_pass,
                db_model.framework,
                model_bytes,
                db_model.input_shape or [3, 224, 224],
                db_model.num_classes or 1000,
            )
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Forward pass failed: {exc}")

    db_model.validated = True
    await db.flush()
    return ModelValidateResult(model_id=model_id, success=True, output_shape=output_shape, message=msg)


def _validate_model_forward_pass(
    framework: str, model_bytes: bytes, input_shape: list, num_classes: int
) -> tuple[list, str]:
    import numpy as np

    dummy = np.zeros([1] + input_shape, dtype=np.float32)

    if framework == "onnx":
        import onnxruntime as ort

        sess = ort.InferenceSession(model_bytes, providers=["CPUExecutionProvider"])
        input_name = sess.get_inputs()[0].name
        out = sess.run(None, {input_name: dummy})[0]
        return list(out.shape), f"ONNX forward pass OK. Output shape: {list(out.shape)}"

    if framework == "pytorch":
        import io
        import torch

        model = torch.jit.load(io.BytesIO(model_bytes), map_location="cpu")
        model.eval()
        with torch.no_grad():
            out = model(torch.tensor(dummy))
        return list(out.shape), f"PyTorch forward pass OK. Output shape: {list(out.shape)}"

    if framework == "tensorflow":
        import os, tempfile, tensorflow as tf

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "model.h5")
            with open(path, "wb") as f:
                f.write(model_bytes)
            model = tf.keras.models.load_model(path)
        out = model(dummy)
        shape = list(out.shape)
        return shape, f"TensorFlow forward pass OK. Output shape: {shape}"

    raise ValueError(f"Unsupported framework: {framework}")


@router.get("", response_model=list[ModelMeta], summary="List all models")
async def list_models(db: AsyncSession = Depends(get_db)) -> list[ModelMeta]:
    result = await db.execute(select(Model).order_by(Model.created_at.desc()))
    return [ModelMeta.model_validate(m) for m in result.scalars().all()]


@router.get("/{model_id}", response_model=ModelMeta, summary="Get model metadata")
async def get_model(model_id: str, db: AsyncSession = Depends(get_db)) -> ModelMeta:
    db_model = await _get_model_or_404(model_id, db)
    return ModelMeta.model_validate(db_model)


@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a model", response_model=None)
async def delete_model(model_id: str, db: AsyncSession = Depends(get_db)) -> None:
    db_model = await _get_model_or_404(model_id, db)
    if db_model.artifact_key:
        try:
            await delete_object(db_model.artifact_key)
        except Exception:
            logger.warning("Failed to delete artifact for model %s", model_id, exc_info=True)
    await db.delete(db_model)


async def _get_model_or_404(model_id: str, db: AsyncSession) -> Model:
    result = await db.execute(select(Model).where(Model.id == model_id))
    db_model = result.scalar_one_or_none()
    if db_model is None:
        raise HTTPException(status_code=404, detail=f"Model {model_id!r} not found")
    return db_model
