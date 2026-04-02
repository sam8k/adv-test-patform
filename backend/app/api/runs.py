"""
POST /v1/runs              — create + queue run
GET  /v1/runs/{id}         — status + progress
GET  /v1/runs/{id}/events  — SSE stream
POST /v1/runs/{id}/cancel  — cancel job
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import AsyncGenerator

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models.db_models import Model, Run, Sample
from app.models.schemas import RunCreate, RunStatus

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/runs", tags=["runs"])

_CHANNEL_PREFIX = "run:events:"


@router.post(
    "",
    response_model=RunStatus,
    status_code=status.HTTP_201_CREATED,
    summary="Create and queue an adversarial run",
)
async def create_run(
    body: RunCreate,
    db: AsyncSession = Depends(get_db),
) -> RunStatus:
    # Validate model and sample exist
    model = (await db.execute(select(Model).where(Model.id == body.model_id))).scalar_one_or_none()
    if model is None:
        raise HTTPException(status_code=404, detail=f"Model {body.model_id!r} not found")

    sample = (await db.execute(select(Sample).where(Sample.id == body.sample_id))).scalar_one_or_none()
    if sample is None:
        raise HTTPException(status_code=404, detail=f"Sample {body.sample_id!r} not found")

    # Validate attacks exist in registry
    from app.registry.attacks import get_attack

    for ac in body.attacks:
        try:
            entry = get_attack(ac.attack_id)
        except KeyError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        if body.engine not in entry.supported_engines:
            raise HTTPException(
                status_code=422,
                detail=f"Attack {ac.attack_id!r} does not support engine {body.engine!r}. "
                f"Supported: {entry.supported_engines}",
            )

    run_id = str(uuid.uuid4())
    attack_configs = [
        {
            "attack_id": ac.attack_id,
            "params": ac.params,
            "epsilon_grid": ac.epsilon_grid.model_dump() if ac.epsilon_grid else None,
        }
        for ac in body.attacks
    ]

    db_run = Run(
        id=run_id,
        model_id=body.model_id,
        sample_id=body.sample_id,
        engine=body.engine,
        attack_configs=attack_configs,
        status="queued",
        progress=0,
    )
    db.add(db_run)
    await db.flush()

    # Enqueue to RQ
    try:
        job_id = await _enqueue_run(run_id)
        db_run.job_id = job_id
        await db.flush()
    except Exception as exc:
        logger.exception("Failed to enqueue run %s", run_id)
        raise HTTPException(status_code=503, detail=f"Job queue unavailable: {exc}")

    await db.refresh(db_run)
    return RunStatus.model_validate(db_run)


async def _enqueue_run(run_id: str) -> str:
    """Enqueue the run job to RQ via redis-py (sync in executor)."""
    import redis
    import rq

    loop = asyncio.get_event_loop()

    def _enqueue_sync() -> str:
        r = redis.from_url(settings.redis_url)
        q = rq.Queue(connection=r, default_timeout=settings.default_timeout_seconds)
        from app.worker import process_run
        job = q.enqueue(process_run, run_id, job_id=run_id)
        return job.id

    return await loop.run_in_executor(None, _enqueue_sync)


@router.get("", response_model=list[RunStatus], summary="List all runs")
async def list_runs(
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
) -> list[RunStatus]:
    result = await db.execute(select(Run).order_by(Run.created_at.desc()).limit(limit))
    return [RunStatus.model_validate(r) for r in result.scalars().all()]


@router.get("/{run_id}", response_model=RunStatus, summary="Get run status")
async def get_run(run_id: str, db: AsyncSession = Depends(get_db)) -> RunStatus:
    db_run = await _get_run_or_404(run_id, db)
    return RunStatus.model_validate(db_run)


@router.get(
    "/{run_id}/events",
    summary="Stream run progress events via SSE",
    response_class=StreamingResponse,
)
async def stream_run_events(run_id: str, request: Request) -> StreamingResponse:
    """
    Server-Sent Events stream.
    Events: run.started, attack.progress, run.completed, run.failed
    """
    return StreamingResponse(
        _sse_generator(run_id, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


async def _sse_generator(run_id: str, request: Request) -> AsyncGenerator[str, None]:
    channel = f"{_CHANNEL_PREFIX}{run_id}"
    r = aioredis.from_url(settings.redis_url)
    pubsub = r.pubsub()
    await pubsub.subscribe(channel)

    # Send a heartbeat comment to establish the connection
    yield ": connected\n\n"

    try:
        while True:
            if await request.is_disconnected():
                break

            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message is None:
                # Heartbeat to keep connection alive
                yield ": heartbeat\n\n"
                await asyncio.sleep(0.5)
                continue

            raw = message.get("data", b"")
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")

            try:
                payload = json.loads(raw)
                event_type = payload.get("event", "message")
                data = json.dumps(payload.get("data", {}))
                yield f"event: {event_type}\ndata: {data}\n\n"

                # Stop streaming after terminal events
                if event_type in ("run.completed", "run.failed"):
                    break
            except json.JSONDecodeError:
                yield f"data: {raw}\n\n"

    finally:
        await pubsub.unsubscribe(channel)
        await r.aclose()


@router.post("/{run_id}/cancel", response_model=RunStatus, summary="Cancel a queued or running run")
async def cancel_run(run_id: str, db: AsyncSession = Depends(get_db)) -> RunStatus:
    db_run = await _get_run_or_404(run_id, db)

    if db_run.status not in ("queued", "running"):
        raise HTTPException(
            status_code=409,
            detail=f"Run is in state {db_run.status!r} and cannot be cancelled.",
        )

    # Cancel the RQ job
    if db_run.job_id:
        try:
            await _cancel_job(db_run.job_id)
        except Exception:
            logger.warning("Failed to cancel RQ job %s", db_run.job_id, exc_info=True)

    from datetime import datetime, timezone

    db_run.status = "cancelled"
    db_run.finished_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(db_run)
    return RunStatus.model_validate(db_run)


async def _cancel_job(job_id: str) -> None:
    import redis
    import rq

    loop = asyncio.get_event_loop()

    def _cancel_sync() -> None:
        r = redis.from_url(settings.redis_url)
        try:
            job = rq.job.Job.fetch(job_id, connection=r)
            job.cancel()
        except Exception:
            pass  # Job may have already completed

    await loop.run_in_executor(None, _cancel_sync)


async def _get_run_or_404(run_id: str, db: AsyncSession) -> Run:
    result = await db.execute(select(Run).where(Run.id == run_id))
    db_run = result.scalar_one_or_none()
    if db_run is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")
    return db_run
