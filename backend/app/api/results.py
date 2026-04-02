"""
GET /v1/runs/{run_id}/results            — list results per attack
GET /v1/results/{result_id}/artifacts    — signed URLs for images + heatmaps
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.storage import presign_url
from app.models.db_models import Result, Run
from app.models.schemas import ArtifactRef, ResultSummary, RobustAccuracyPoint

logger = logging.getLogger(__name__)

router = APIRouter(tags=["results"])


@router.get(
    "/v1/runs/{run_id}/results",
    response_model=list[ResultSummary],
    summary="List all attack results for a run",
)
async def list_results(run_id: str, db: AsyncSession = Depends(get_db)) -> list[ResultSummary]:
    # Verify run exists
    run = (await db.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")

    results_rows = (await db.execute(select(Result).where(Result.run_id == run_id))).scalars().all()

    summaries: list[ResultSummary] = []
    for r in results_rows:
        rac = None
        if r.robust_accuracy_curve:
            rac = [RobustAccuracyPoint(**pt) for pt in r.robust_accuracy_curve]
        summaries.append(
            ResultSummary(
                id=r.id,
                run_id=r.run_id,
                attack_id=r.attack_id,
                epsilon=r.epsilon,
                success=r.success,
                clean_label=r.clean_label,
                adv_label=r.adv_label,
                clean_confidence=r.clean_confidence,
                adv_confidence=r.adv_confidence,
                norm_l0=r.norm_l0,
                norm_l1=r.norm_l1,
                norm_l2=r.norm_l2,
                norm_linf=r.norm_linf,
                robust_accuracy_curve=rac,
                attack_params=r.attack_params,
                epsilons_used=r.epsilons_used,
                created_at=r.created_at,
            )
        )
    return summaries


@router.get(
    "/v1/results/{result_id}",
    response_model=ResultSummary,
    summary="Get a single result by ID",
)
async def get_result(result_id: str, db: AsyncSession = Depends(get_db)) -> ResultSummary:
    r = (await db.execute(select(Result).where(Result.id == result_id))).scalar_one_or_none()
    if r is None:
        raise HTTPException(status_code=404, detail=f"Result {result_id!r} not found")
    rac = None
    if r.robust_accuracy_curve:
        rac = [RobustAccuracyPoint(**pt) for pt in r.robust_accuracy_curve]
    return ResultSummary(
        id=r.id, run_id=r.run_id, attack_id=r.attack_id, epsilon=r.epsilon,
        success=r.success, clean_label=r.clean_label, adv_label=r.adv_label,
        clean_confidence=r.clean_confidence, adv_confidence=r.adv_confidence,
        norm_l0=r.norm_l0, norm_l1=r.norm_l1, norm_l2=r.norm_l2, norm_linf=r.norm_linf,
        robust_accuracy_curve=rac, attack_params=r.attack_params,
        epsilons_used=r.epsilons_used, created_at=r.created_at,
    )


@router.get(
    "/v1/results/{result_id}/artifacts",
    response_model=ArtifactRef,
    summary="Get presigned URLs for result artifacts",
)
async def get_artifacts(result_id: str, db: AsyncSession = Depends(get_db)) -> ArtifactRef:
    result = (await db.execute(select(Result).where(Result.id == result_id))).scalar_one_or_none()
    if result is None:
        raise HTTPException(status_code=404, detail=f"Result {result_id!r} not found")

    original_url: str | None = None
    adversarial_url: str | None = None
    heatmap_url: str | None = None

    try:
        if result.original_image_key:
            original_url = await presign_url(result.original_image_key)
        if result.adversarial_image_key:
            adversarial_url = await presign_url(result.adversarial_image_key)
        if result.heatmap_key:
            heatmap_url = await presign_url(result.heatmap_key)
    except Exception:
        logger.warning("Failed to generate presigned URLs for result %s", result_id, exc_info=True)

    return ArtifactRef(
        result_id=result_id,
        original_url=original_url,
        adversarial_url=adversarial_url,
        heatmap_url=heatmap_url,
    )
