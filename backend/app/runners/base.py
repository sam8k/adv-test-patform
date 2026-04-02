"""Abstract base class and shared utilities for attack runners."""
from __future__ import annotations

import abc
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class AttackManifest:
    """Everything a runner needs to execute an adversarial run."""
    run_id: str
    model_id: str
    sample_id: str
    engine: str
    model_bytes: bytes
    model_filename: str
    sample_bytes: bytes
    sample_filename: str
    model_meta: dict[str, Any]
    attack_configs: list[dict[str, Any]]  # [{attack_id, params, epsilons}]


@dataclass
class PerAttackResult:
    attack_id: str
    epsilon: Optional[float]
    success: bool
    clean_label: Optional[int] = None
    adv_label: Optional[int] = None
    clean_confidence: Optional[float] = None
    adv_confidence: Optional[float] = None
    norm_l0: Optional[float] = None
    norm_l1: Optional[float] = None
    norm_l2: Optional[float] = None
    norm_linf: Optional[float] = None
    robust_accuracy_curve: Optional[list[dict[str, float]]] = None
    original_image: Optional[np.ndarray] = None      # HWC float32 [0,1]
    adversarial_image: Optional[np.ndarray] = None   # HWC float32 [0,1]
    heatmap: Optional[np.ndarray] = None             # HW float32
    attack_params: dict[str, Any] = field(default_factory=dict)
    epsilons_used: list[float] = field(default_factory=list)
    error: Optional[str] = None


@dataclass
class RunResult:
    run_id: str
    success: bool
    results: list[PerAttackResult] = field(default_factory=list)
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Progress callback type
# ---------------------------------------------------------------------------

ProgressCallback = Callable[[str, int, int, Optional[float], str], None]
# args: (attack_id, attack_index, total_attacks, epsilon, message)


# ---------------------------------------------------------------------------
# Metric utilities
# ---------------------------------------------------------------------------


def compute_norms(original: np.ndarray, adversarial: np.ndarray) -> tuple[float, float, float, float]:
    """Return (L0, L1, L2, Linf) perturbation norms."""
    delta = adversarial.astype(np.float64) - original.astype(np.float64)
    flat = delta.flatten()
    l0 = float(np.count_nonzero(flat))
    l1 = float(np.sum(np.abs(flat)))
    l2 = float(np.linalg.norm(flat, ord=2))
    linf = float(np.max(np.abs(flat)))
    return l0, l1, l2, linf


def compute_robust_accuracy_curve(
    originals: np.ndarray,
    adversarials: np.ndarray,  # shape (n_eps, n_samples, ...)
    epsilons: list[float],
    clean_labels: np.ndarray,
    predict_fn: Callable[[np.ndarray], np.ndarray],
) -> list[dict[str, float]]:
    """
    For each epsilon, compute the fraction of samples where the adversarial
    example is still correctly classified (robust accuracy).
    """
    curve = []
    for i, eps in enumerate(epsilons):
        adv_batch = adversarials[i]
        preds = predict_fn(adv_batch)  # (n_samples,) predicted labels
        ra = float(np.mean(preds == clean_labels))
        curve.append({"epsilon": eps, "robust_accuracy": ra})
    return curve


def generate_heatmap(original: np.ndarray, adversarial: np.ndarray) -> np.ndarray:
    """Generate a per-pixel perturbation magnitude heatmap (HW)."""
    delta = np.abs(adversarial.astype(np.float64) - original.astype(np.float64))
    if delta.ndim == 3:
        # Collapse channels by taking the max across channels
        heatmap = np.max(delta, axis=-1)
    else:
        heatmap = delta
    # Normalise to [0, 1]
    mx = heatmap.max()
    if mx > 0:
        heatmap = heatmap / mx
    return heatmap.astype(np.float32)


def load_image_as_numpy(image_bytes: bytes, input_shape: Optional[list[int]] = None) -> np.ndarray:
    """
    Load image bytes to a numpy array with shape (H, W, C) float32 in [0,1].
    Optionally resizes to the spatial dims of input_shape.
    """
    from io import BytesIO

    import numpy as np
    from PIL import Image

    img = Image.open(BytesIO(image_bytes)).convert("RGB")
    if input_shape is not None:
        # input_shape is (C, H, W) for PyTorch or (H, W, C) for TF
        if len(input_shape) == 3:
            if input_shape[0] in (1, 3, 4):  # CHW
                h, w = input_shape[1], input_shape[2]
            else:  # HWC
                h, w = input_shape[0], input_shape[1]
            img = img.resize((w, h), Image.BILINEAR)
    arr = np.array(img, dtype=np.float32) / 255.0
    return arr  # HWC


# ---------------------------------------------------------------------------
# Abstract runner
# ---------------------------------------------------------------------------


class BaseRunner(abc.ABC):
    """Common interface for ART and Foolbox runners."""

    def __init__(self, progress_callback: Optional[ProgressCallback] = None) -> None:
        self.progress_callback = progress_callback or self._noop_callback

    @staticmethod
    def _noop_callback(
        attack_id: str, attack_index: int, total: int, epsilon: Optional[float], message: str
    ) -> None:
        logger.debug("Progress [%s] %d/%d eps=%s: %s", attack_id, attack_index, total, epsilon, message)

    @abc.abstractmethod
    def run(self, manifest: AttackManifest) -> RunResult:
        """Execute all attacks in the manifest and return aggregated results."""
        ...

    def _emit(
        self,
        attack_id: str,
        attack_index: int,
        total: int,
        epsilon: Optional[float] = None,
        message: str = "",
    ) -> None:
        try:
            self.progress_callback(attack_id, attack_index, total, epsilon, message)
        except Exception:
            logger.exception("Progress callback raised an exception")
