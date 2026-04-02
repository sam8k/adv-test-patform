"""
GET /v1/catalog/frameworks  — available framework descriptors
GET /v1/catalog/attacks     — full attack registry with parameter schemas
"""
from __future__ import annotations

from fastapi import APIRouter

from app.models.schemas import AttackCatalogItem, AttackParamSchema, FrameworkInfo
from app.registry.attacks import list_attacks

router = APIRouter(prefix="/v1/catalog", tags=["catalog"])

_FRAMEWORKS: list[FrameworkInfo] = [
    FrameworkInfo(
        id="pytorch",
        display_name="PyTorch",
        supports_gradients=True,
        description="TorchScript serialised models (.pt). Full gradient access for white-box attacks.",
    ),
    FrameworkInfo(
        id="tensorflow",
        display_name="TensorFlow / Keras",
        supports_gradients=True,
        description="Keras HDF5 (.h5) or SavedModel. Full gradient access.",
    ),
    FrameworkInfo(
        id="onnx",
        display_name="ONNX",
        supports_gradients=False,
        description="ONNX format (.onnx). Score-based and decision-based attacks only.",
    ),
    FrameworkInfo(
        id="blackbox",
        display_name="Black-Box HTTP Endpoint",
        supports_gradients=False,
        description="External REST prediction endpoint. Only score-based / decision-based attacks.",
    ),
]


@router.get("/frameworks", response_model=list[FrameworkInfo], summary="List supported ML frameworks")
async def get_frameworks() -> list[FrameworkInfo]:
    return _FRAMEWORKS


@router.get("/attacks", response_model=list[AttackCatalogItem], summary="List all registered attacks")
async def get_attacks() -> list[AttackCatalogItem]:
    items: list[AttackCatalogItem] = []
    for entry in list_attacks():
        param_schemas = [
            AttackParamSchema(
                name=p.name,
                type=p.type,
                default=p.default,
                minimum=p.minimum,
                maximum=p.maximum,
                description=p.description,
                advanced=p.advanced,
            )
            for p in entry.params
        ]
        items.append(
            AttackCatalogItem(
                id=entry.id,
                display_name=entry.display_name,
                category=entry.category,
                threat_model=entry.threat_model,
                supported_engines=entry.supported_engines,
                supports_targeted=entry.supports_targeted,
                parameter_schema=param_schemas,
                description=entry.description,
            )
        )
    return items
