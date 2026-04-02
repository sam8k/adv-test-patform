"""SQLAlchemy ORM models for the adversarial testing platform."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Model artifact
# ---------------------------------------------------------------------------


class Model(Base):
    __tablename__ = "models"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    framework: Mapped[str] = mapped_column(String(64), nullable=False)  # pytorch / tensorflow / onnx / blackbox
    format: Mapped[str] = mapped_column(String(64), nullable=False)  # onnx / savedmodel / h5 / endpoint
    # stored as JSON list e.g. [3, 224, 224]
    input_shape: Mapped[Optional[list[int]]] = mapped_column(JSON, nullable=True)
    num_classes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    class_labels: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    # preprocessing: {mean, std, axis} or null
    preprocessing: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # bounds: [lb, ub]  default [0.0, 1.0]
    bounds: Mapped[list[float]] = mapped_column(JSON, nullable=False, default=lambda: [0.0, 1.0])
    # storage key for the model artifact
    artifact_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    artifact_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    artifact_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # blackbox endpoint for HTTP-based models
    endpoint_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    trust_level: Mapped[str] = mapped_column(String(16), nullable=False, default="untrusted")
    validated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    runs: Mapped[list["Run"]] = relationship("Run", back_populates="model", lazy="select")


# ---------------------------------------------------------------------------
# Image sample
# ---------------------------------------------------------------------------


class Sample(Base):
    __tablename__ = "samples"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False, default="image/png")
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    channels: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # user-supplied ground truth label index
    true_label: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    true_label_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    artifact_key: Mapped[str] = mapped_column(String(512), nullable=False)
    artifact_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    artifact_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    tags: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ---------------------------------------------------------------------------
# Adversarial run
# ---------------------------------------------------------------------------


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    model_id: Mapped[str] = mapped_column(String(36), ForeignKey("models.id", ondelete="CASCADE"), nullable=False)
    sample_id: Mapped[str] = mapped_column(String(36), ForeignKey("samples.id", ondelete="CASCADE"), nullable=False)
    # Framework engine: art | foolbox
    engine: Mapped[str] = mapped_column(String(32), nullable=False, default="art")
    # JSON list of attack configs e.g. [{id, params, epsilons}]
    attack_configs: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    # queued | running | completed | failed | cancelled
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # 0-100
    current_attack: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    job_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)  # RQ job ID
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    model: Mapped["Model"] = relationship("Model", back_populates="runs", lazy="select")
    sample: Mapped["Sample"] = relationship("Sample", lazy="select")
    results: Mapped[list["Result"]] = relationship("Result", back_populates="run", lazy="select")


# ---------------------------------------------------------------------------
# Per-attack result
# ---------------------------------------------------------------------------


class Result(Base):
    __tablename__ = "results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    attack_id: Mapped[str] = mapped_column(String(64), nullable=False)  # e.g. "fgsm"
    epsilon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # perturbation budget used

    # Aggregate metrics
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    clean_label: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    adv_label: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    clean_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    adv_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Perturbation norms
    norm_l0: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    norm_l1: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    norm_l2: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    norm_linf: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Robust accuracy curve: [{epsilon, robust_accuracy}]
    robust_accuracy_curve: Mapped[Optional[list[dict[str, float]]]] = mapped_column(JSON, nullable=True)

    # Artifact storage keys
    original_image_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    adversarial_image_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    heatmap_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    # Full params used for this attack run
    attack_params: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    epsilons_used: Mapped[Optional[list[float]]] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    run: Mapped["Run"] = relationship("Run", back_populates="results", lazy="select")
