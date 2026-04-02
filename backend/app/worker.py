"""
RQ worker job: loads model artifact, validates format, dispatches to
ART or Foolbox runner, streams progress via Redis pub/sub, saves
artifacts to object storage, writes metrics to DB.
"""
from __future__ import annotations

import io
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import redis as redis_client
from PIL import Image

logger = logging.getLogger(__name__)

# Redis pub/sub channel prefix
_CHANNEL_PREFIX = "run:events:"


# ---------------------------------------------------------------------------
# Progress streaming via Redis pub/sub
# ---------------------------------------------------------------------------


def _publish_event(r: redis_client.Redis, run_id: str, event_type: str, data: dict) -> None:
    channel = f"{_CHANNEL_PREFIX}{run_id}"
    payload = json.dumps({"event": event_type, "data": data, "ts": datetime.now(timezone.utc).isoformat()})
    try:
        r.publish(channel, payload)
    except Exception:
        logger.warning("Failed to publish event to Redis", exc_info=True)


def _make_progress_callback(r: redis_client.Redis, run_id: str, total_attacks: int):
    def callback(attack_id: str, attack_index: int, total: int, epsilon: Optional[float], message: str) -> None:
        _publish_event(r, run_id, "attack.progress", {
            "run_id": run_id,
            "attack_id": attack_id,
            "attack_index": attack_index,
            "total_attacks": total,
            "epsilon": epsilon,
            "message": message,
        })
    return callback


# ---------------------------------------------------------------------------
# Artifact persistence helpers
# ---------------------------------------------------------------------------


def _numpy_to_png_bytes(arr: np.ndarray) -> bytes:
    """Convert HWC float32 [0,1] numpy array to PNG bytes."""
    arr_uint8 = (np.clip(arr, 0.0, 1.0) * 255).astype(np.uint8)
    if arr_uint8.ndim == 2:
        img = Image.fromarray(arr_uint8, mode="L")
    else:
        img = Image.fromarray(arr_uint8, mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _heatmap_to_png_bytes(heatmap: np.ndarray) -> bytes:
    """Convert a float32 HW heatmap to a colourised PNG using matplotlib."""
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(4, 4), dpi=72)
    im = ax.imshow(heatmap, cmap="viridis", vmin=0.0, vmax=1.0)
    ax.axis("off")
    plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", pad_inches=0)
    plt.close(fig)
    buf.seek(0)
    return buf.read()


# ---------------------------------------------------------------------------
# Main job entry point (called by RQ)
# ---------------------------------------------------------------------------


def process_run(run_id: str) -> None:
    """
    Entry point executed by an RQ worker process.

    Steps:
    1. Load run + model + sample from DB
    2. Validate model format (security check)
    3. Download model + sample bytes from object storage
    4. Dispatch to ART or Foolbox runner
    5. Persist results + artifacts
    6. Update run status in DB
    """
    # Lazy imports to avoid loading everything at import time in the web process
    import asyncio

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.core.config import settings
    from app.core.security import UnsafeModelError, validate_model_bytes
    from app.core.storage import download_bytes, upload_bytes
    from app.models.db_models import Model, Result, Run, Sample
    from app.runners.art_runner import ARTRunner
    from app.runners.foolbox_runner import FoolboxRunner
    from app.runners.base import AttackManifest

    # Synchronous SQLAlchemy engine for worker (RQ workers are sync)
    sync_url = settings.database_url.replace("+asyncpg", "")
    engine = create_engine(sync_url, pool_pre_ping=True)

    r = redis_client.from_url(settings.redis_url)

    logger.info("Worker processing run %s", run_id)

    with Session(engine) as db:
        run: Optional[Run] = db.get(Run, run_id)
        if run is None:
            logger.error("Run %s not found", run_id)
            return

        # Mark as running
        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        db.commit()
        _publish_event(r, run_id, "run.started", {
            "run_id": run_id,
            "total_attacks": len(run.attack_configs),
        })

        model: Optional[Model] = db.get(Model, run.model_id)
        sample: Optional[Sample] = db.get(Sample, run.sample_id)

        if model is None or sample is None:
            _fail_run(db, r, run, "Model or sample not found")
            return

        # ---------------------------------------------------------------
        # Security: validate model bytes
        # ---------------------------------------------------------------
        try:
            model_bytes = asyncio.run(download_bytes(model.artifact_key))
            validate_model_bytes(model.artifact_key, model_bytes)
        except UnsafeModelError as exc:
            _fail_run(db, r, run, f"SECURITY: {exc}")
            return
        except Exception as exc:
            _fail_run(db, r, run, f"Failed to download model: {exc}")
            return

        try:
            sample_bytes = asyncio.run(download_bytes(sample.artifact_key))
        except Exception as exc:
            _fail_run(db, r, run, f"Failed to download sample: {exc}")
            return

        # ---------------------------------------------------------------
        # Build manifest
        # ---------------------------------------------------------------
        model_meta = {
            "framework": model.framework,
            "format": model.format,
            "input_shape": model.input_shape,
            "num_classes": model.num_classes,
            "preprocessing": model.preprocessing,
            "bounds": model.bounds,
            "endpoint_url": model.endpoint_url,
        }

        total_attacks = len(run.attack_configs)
        progress_cb = _make_progress_callback(r, run_id, total_attacks)

        manifest = AttackManifest(
            run_id=run_id,
            model_id=run.model_id,
            sample_id=run.sample_id,
            engine=run.engine,
            model_bytes=model_bytes,
            model_filename=model.artifact_key.split("/")[-1],
            sample_bytes=sample_bytes,
            sample_filename=sample.filename,
            model_meta=model_meta,
            attack_configs=run.attack_configs,
        )

        # ---------------------------------------------------------------
        # Dispatch to runner
        # ---------------------------------------------------------------
        if run.engine == "foolbox":
            runner = FoolboxRunner(progress_callback=progress_cb)
        else:
            runner = ARTRunner(progress_callback=progress_cb)

        try:
            run_result = runner.run(manifest)
        except Exception as exc:
            logger.exception("Runner raised unhandled exception for run %s", run_id)
            _fail_run(db, r, run, str(exc))
            return

        if not run_result.success:
            _fail_run(db, r, run, run_result.error or "Runner failed")
            return

        # ---------------------------------------------------------------
        # Persist artifacts + results
        # ---------------------------------------------------------------
        for per_result in run_result.results:
            orig_key = adv_key = heat_key = None

            if per_result.original_image is not None:
                orig_key = f"runs/{run_id}/{per_result.attack_id}/original.png"
                asyncio.run(upload_bytes(orig_key, _numpy_to_png_bytes(per_result.original_image), "image/png"))

            if per_result.adversarial_image is not None:
                adv_key = f"runs/{run_id}/{per_result.attack_id}/adversarial.png"
                asyncio.run(upload_bytes(adv_key, _numpy_to_png_bytes(per_result.adversarial_image), "image/png"))

            if per_result.heatmap is not None:
                heat_key = f"runs/{run_id}/{per_result.attack_id}/heatmap.png"
                asyncio.run(upload_bytes(heat_key, _heatmap_to_png_bytes(per_result.heatmap), "image/png"))

            # Serialise robust_accuracy_curve
            rac = None
            if per_result.robust_accuracy_curve:
                rac = per_result.robust_accuracy_curve

            result = Result(
                run_id=run_id,
                attack_id=per_result.attack_id,
                epsilon=per_result.epsilon,
                success=per_result.success,
                clean_label=per_result.clean_label,
                adv_label=per_result.adv_label,
                clean_confidence=per_result.clean_confidence,
                adv_confidence=per_result.adv_confidence,
                norm_l0=per_result.norm_l0,
                norm_l1=per_result.norm_l1,
                norm_l2=per_result.norm_l2,
                norm_linf=per_result.norm_linf,
                robust_accuracy_curve=rac,
                original_image_key=orig_key,
                adversarial_image_key=adv_key,
                heatmap_key=heat_key,
                attack_params=per_result.attack_params,
                epsilons_used=per_result.epsilons_used,
            )
            db.add(result)

        run.status = "completed"
        run.progress = 100
        run.finished_at = datetime.now(timezone.utc)
        db.commit()

        _publish_event(r, run_id, "run.completed", {
            "run_id": run_id,
            "status": "completed",
            "message": f"Completed {total_attacks} attack(s)",
        })
        logger.info("Run %s completed successfully", run_id)


def _fail_run(db: Any, r: redis_client.Redis, run: Any, error: str) -> None:
    """Mark a run as failed and publish the failure event."""
    run.status = "failed"
    run.error_message = error[:4096]
    run.finished_at = datetime.now(timezone.utc)
    db.commit()
    _publish_event(r, run.id, "run.failed", {
        "run_id": run.id,
        "status": "failed",
        "message": error,
    })
    logger.error("Run %s failed: %s", run.id, error)
