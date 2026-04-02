"""Pydantic v2 schemas for the adversarial testing platform API."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


# ---------------------------------------------------------------------------
# Shared / utility
# ---------------------------------------------------------------------------


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[dict[str, Any]] = None


class ErrorEnvelope(BaseModel):
    error: ErrorDetail


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------


class FrameworkInfo(BaseModel):
    id: str
    display_name: str
    supports_gradients: bool
    description: str


class AttackParamSchema(BaseModel):
    """JSON-Schema-like description of a single attack parameter."""
    name: str
    type: str  # number | integer | boolean | string
    default: Any
    minimum: Optional[float] = None
    maximum: Optional[float] = None
    description: str = ""
    advanced: bool = False


class AttackCatalogItem(BaseModel):
    id: str
    display_name: str
    category: str  # gradient | score | decision | universal
    threat_model: str  # whitebox | blackbox | agnostic
    supported_engines: list[str]
    supports_targeted: bool
    parameter_schema: list[AttackParamSchema]
    description: str = ""


# ---------------------------------------------------------------------------
# Model metadata
# ---------------------------------------------------------------------------


class PreprocessingConfig(BaseModel):
    mean: list[float] = Field(default_factory=lambda: [0.485, 0.456, 0.406])
    std: list[float] = Field(default_factory=lambda: [0.229, 0.224, 0.225])
    axis: int = -3  # channel-first = -3, channel-last = -1


class ModelCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    framework: str = Field(..., pattern="^(pytorch|tensorflow|onnx|blackbox)$")
    format: str = Field(..., pattern="^(onnx|savedmodel|h5|keras|tflite|endpoint)$")
    input_shape: Optional[list[int]] = None
    num_classes: Optional[int] = Field(None, ge=2)
    class_labels: Optional[list[str]] = None
    preprocessing: Optional[PreprocessingConfig] = None
    bounds: list[float] = Field(default_factory=lambda: [0.0, 1.0])
    endpoint_url: Optional[str] = None
    trust_level: str = Field("untrusted", pattern="^(trusted|untrusted)$")

    @field_validator("bounds")
    @classmethod
    def check_bounds(cls, v: list[float]) -> list[float]:
        if len(v) != 2 or v[0] >= v[1]:
            raise ValueError("bounds must be [lower, upper] with lower < upper")
        return v


class ModelMeta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str] = None
    framework: str
    format: str
    input_shape: Optional[list[int]] = None
    num_classes: Optional[int] = None
    class_labels: Optional[list[str]] = None
    preprocessing: Optional[dict[str, Any]] = None
    bounds: list[float]
    artifact_sha256: Optional[str] = None
    artifact_size_bytes: Optional[int] = None
    endpoint_url: Optional[str] = None
    trust_level: str
    validated: bool
    created_at: datetime
    updated_at: datetime


class ModelValidateResult(BaseModel):
    model_id: str
    success: bool
    output_shape: Optional[list[int]] = None
    message: str


# ---------------------------------------------------------------------------
# Sample metadata
# ---------------------------------------------------------------------------


class SampleMeta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    content_type: str
    width: Optional[int] = None
    height: Optional[int] = None
    channels: Optional[int] = None
    true_label: Optional[int] = None
    true_label_name: Optional[str] = None
    artifact_key: str
    artifact_sha256: Optional[str] = None
    artifact_size_bytes: Optional[int] = None
    tags: Optional[list[str]] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Attack configuration (inside a run)
# ---------------------------------------------------------------------------


class EpsilonGrid(BaseModel):
    mode: str = Field("linspace", pattern="^(single|linspace|custom)$")
    value: Optional[float] = None       # used when mode=single
    min: Optional[float] = None         # used when mode=linspace
    max: Optional[float] = None         # used when mode=linspace
    steps: Optional[int] = None         # used when mode=linspace
    values: Optional[list[float]] = None  # used when mode=custom

    def resolve(self) -> list[float]:
        import numpy as np
        if self.mode == "single":
            if self.value is None:
                raise ValueError("value required for mode=single")
            return [self.value]
        if self.mode == "linspace":
            if None in (self.min, self.max, self.steps):
                raise ValueError("min/max/steps required for mode=linspace")
            return list(np.linspace(self.min, self.max, self.steps).tolist())
        if self.mode == "custom":
            if not self.values:
                raise ValueError("values required for mode=custom")
            return sorted(self.values)
        raise ValueError(f"Unknown epsilon mode: {self.mode}")


class AttackConfig(BaseModel):
    attack_id: str
    params: dict[str, Any] = Field(default_factory=dict)
    epsilon_grid: Optional[EpsilonGrid] = None


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------


class RunCreate(BaseModel):
    model_id: str
    sample_id: str
    engine: str = Field("art", pattern="^(art|foolbox)$")
    attacks: list[AttackConfig] = Field(..., min_length=1)


class RunStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    model_id: str
    sample_id: str
    engine: str
    status: str
    progress: int
    current_attack: Optional[str] = None
    attack_configs: Optional[list[dict[str, Any]]] = None
    job_id: Optional[str] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------


class RobustAccuracyPoint(BaseModel):
    epsilon: float
    robust_accuracy: float


class ResultSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    attack_id: str
    epsilon: Optional[float] = None
    success: bool
    clean_label: Optional[int] = None
    adv_label: Optional[int] = None
    clean_confidence: Optional[float] = None
    adv_confidence: Optional[float] = None
    norm_l0: Optional[float] = None
    norm_l1: Optional[float] = None
    norm_l2: Optional[float] = None
    norm_linf: Optional[float] = None
    robust_accuracy_curve: Optional[list[RobustAccuracyPoint]] = None
    attack_params: Optional[dict[str, Any]] = None
    epsilons_used: Optional[list[float]] = None
    created_at: datetime


class ArtifactRef(BaseModel):
    result_id: str
    original_url: Optional[str] = None
    adversarial_url: Optional[str] = None
    heatmap_url: Optional[str] = None
    ttl_seconds: int = 3600


# ---------------------------------------------------------------------------
# SSE event payloads (serialised as JSON in the data field)
# ---------------------------------------------------------------------------


class SSERunStarted(BaseModel):
    run_id: str
    total_attacks: int


class SSEAttackProgress(BaseModel):
    run_id: str
    attack_id: str
    attack_index: int
    total_attacks: int
    epsilon: Optional[float] = None
    message: str = ""


class SSERunCompleted(BaseModel):
    run_id: str
    status: str  # completed | failed
    message: str = ""
