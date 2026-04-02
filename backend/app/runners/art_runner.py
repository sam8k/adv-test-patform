"""
ART engine runner.

Wraps uploaded model artifacts in ART classifier estimators, executes
attacks from the registry, computes metrics, and returns structured results.
"""
from __future__ import annotations

import io
import logging
from typing import Any, Optional

import numpy as np

from app.registry.attacks import build_art_attack, get_attack
from .base import (
    AttackManifest,
    BaseRunner,
    PerAttackResult,
    ProgressCallback,
    RunResult,
    compute_norms,
    generate_heatmap,
    load_image_as_numpy,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Model loading helpers
# ---------------------------------------------------------------------------


def _load_onnx_estimator(model_bytes: bytes, input_shape: list[int], num_classes: int) -> Any:
    """Wrap an ONNX model in an ART BlackBoxClassifier using onnxruntime."""
    import onnxruntime as ort

    sess = ort.InferenceSession(model_bytes, providers=["CPUExecutionProvider"])
    input_name = sess.get_inputs()[0].name

    def predict(x: np.ndarray) -> np.ndarray:
        # x: (N, C, H, W) or (N, H, W, C) float32
        output = sess.run(None, {input_name: x.astype(np.float32)})
        logits = output[0]
        # Squeeze extra dimensions (e.g. SqueezeNet outputs (N, 1000, 1, 1))
        while logits.ndim > 2:
            logits = logits.squeeze(-1)
        if logits.ndim == 1:
            logits = logits[None]
        # Convert logits to probabilities
        exp = np.exp(logits - logits.max(axis=1, keepdims=True))
        return exp / exp.sum(axis=1, keepdims=True)

    from art.estimators.classification import BlackBoxClassifier

    nb_classes = num_classes or 1000
    clip_values = (0.0, 1.0)
    return BlackBoxClassifier(
        predict,
        input_shape=tuple(input_shape),
        nb_classes=nb_classes,
        clip_values=clip_values,
    )


def _load_pytorch_estimator(model_bytes: bytes, input_shape: list[int], num_classes: int) -> Any:
    """Load a TorchScript model and wrap it in ART PyTorchClassifier."""
    import torch
    from art.estimators.classification import PyTorchClassifier

    buffer = io.BytesIO(model_bytes)
    model = torch.jit.load(buffer, map_location="cpu")
    model.eval()

    import torch.nn as nn
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-4)

    return PyTorchClassifier(
        model=model,
        loss=nn.CrossEntropyLoss(),
        optimizer=optimizer,
        input_shape=tuple(input_shape),
        nb_classes=num_classes or 1000,
        clip_values=(0.0, 1.0),
    )


def _load_tensorflow_estimator(model_bytes: bytes, input_shape: list[int], num_classes: int) -> Any:
    """Load a Keras/SavedModel and wrap in ART TensorFlowV2Classifier."""
    import os
    import tempfile

    import tensorflow as tf
    from art.estimators.classification import TensorFlowV2Classifier

    with tempfile.TemporaryDirectory() as tmp:
        model_path = os.path.join(tmp, "model.h5")
        with open(model_path, "wb") as f:
            f.write(model_bytes)
        model = tf.keras.models.load_model(model_path)

    loss_fn = tf.keras.losses.CategoricalCrossentropy(from_logits=False)
    return TensorFlowV2Classifier(
        model=model,
        nb_classes=num_classes or 1000,
        input_shape=tuple(input_shape),
        loss_object=loss_fn,
        clip_values=(0.0, 1.0),
    )


def _load_blackbox_estimator(endpoint_url: str, input_shape: list[int], num_classes: int) -> Any:
    """Create an ART BlackBoxClassifier backed by an HTTP prediction endpoint."""
    import json

    import urllib.request
    from art.estimators.classification import BlackBoxClassifier

    def predict(x: np.ndarray) -> np.ndarray:
        payload = json.dumps({"instances": x.tolist()}).encode()
        req = urllib.request.Request(
            endpoint_url,
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
        return np.array(result.get("predictions", result))

    return BlackBoxClassifier(
        predict,
        input_shape=tuple(input_shape),
        nb_classes=num_classes or 1000,
        clip_values=(0.0, 1.0),
    )


def _load_estimator(manifest: AttackManifest) -> Any:
    meta = manifest.model_meta
    framework = meta.get("framework", "onnx")
    input_shape = meta.get("input_shape") or [3, 224, 224]
    num_classes = meta.get("num_classes") or 1000

    if framework == "onnx":
        return _load_onnx_estimator(manifest.model_bytes, input_shape, num_classes)
    if framework == "pytorch":
        return _load_pytorch_estimator(manifest.model_bytes, input_shape, num_classes)
    if framework == "tensorflow":
        return _load_tensorflow_estimator(manifest.model_bytes, input_shape, num_classes)
    if framework == "blackbox":
        endpoint_url = meta.get("endpoint_url", "")
        return _load_blackbox_estimator(endpoint_url, input_shape, num_classes)
    raise ValueError(f"Unsupported framework for ART runner: {framework!r}")


# ---------------------------------------------------------------------------
# Preprocessing helpers
# ---------------------------------------------------------------------------


def _preprocess_image(image: np.ndarray, meta: dict[str, Any]) -> np.ndarray:
    """
    Convert HWC float32 to the format expected by the model.
    PyTorch models expect CHW; TF models expect HWC or NHWC.
    """
    framework = meta.get("framework", "onnx")
    preprocessing = meta.get("preprocessing")

    if framework in ("pytorch", "onnx"):
        # HWC -> CHW
        x = np.transpose(image, (2, 0, 1))
    else:
        x = image.copy()

    if preprocessing:
        mean = np.array(preprocessing.get("mean", [0.0, 0.0, 0.0]), dtype=np.float32)
        std = np.array(preprocessing.get("std", [1.0, 1.0, 1.0]), dtype=np.float32)
        axis = preprocessing.get("axis", -3)
        if framework in ("pytorch", "onnx"):
            mean = mean[:, None, None]
            std = std[:, None, None]
        x = (x - mean) / std

    return x[None]  # add batch dim -> (1, C, H, W) or (1, H, W, C)


# ---------------------------------------------------------------------------
# ART Runner
# ---------------------------------------------------------------------------


class ARTRunner(BaseRunner):
    """Execute adversarial attacks using IBM's Adversarial Robustness Toolbox."""

    def __init__(self, progress_callback: Optional[ProgressCallback] = None) -> None:
        super().__init__(progress_callback)

    def run(self, manifest: AttackManifest) -> RunResult:
        logger.info("ARTRunner starting run %s", manifest.run_id)
        try:
            estimator = _load_estimator(manifest)
        except Exception as exc:
            logger.exception("Failed to load model for run %s", manifest.run_id)
            return RunResult(run_id=manifest.run_id, success=False, error=str(exc))

        # Load sample image
        input_shape = manifest.model_meta.get("input_shape") or [3, 224, 224]
        try:
            image_hwc = load_image_as_numpy(manifest.sample_bytes, input_shape)
        except Exception as exc:
            return RunResult(run_id=manifest.run_id, success=False, error=f"Image load failed: {exc}")

        x_input = _preprocess_image(image_hwc, manifest.model_meta)  # (1, C, H, W)

        # Clean prediction
        try:
            clean_probs = estimator.predict(x_input)  # (1, num_classes)
            clean_label = int(np.argmax(clean_probs[0]))
            clean_conf = float(np.max(clean_probs[0]))
        except Exception as exc:
            logger.warning("Clean prediction failed: %s", exc)
            clean_label, clean_conf = None, None

        total = len(manifest.attack_configs)
        results: list[PerAttackResult] = []

        for idx, attack_cfg in enumerate(manifest.attack_configs):
            attack_id = attack_cfg["attack_id"]
            params = dict(attack_cfg.get("params", {}))
            epsilon_cfg = attack_cfg.get("epsilon_grid")

            self._emit(attack_id, idx, total, None, f"Starting {attack_id}")

            epsilons = self._resolve_epsilons(epsilon_cfg, attack_id, params)

            if len(epsilons) > 1:
                # Run over epsilon sweep for robust accuracy curve
                per_result = self._run_epsilon_sweep(
                    estimator, attack_id, params, x_input, image_hwc,
                    epsilons, clean_label, clean_conf, idx, total
                )
            else:
                # Single epsilon run
                eps = epsilons[0] if epsilons else params.get("eps", 0.03)
                per_result = self._run_single(
                    estimator, attack_id, params, x_input, image_hwc,
                    eps, clean_label, clean_conf, idx, total
                )

            per_result.epsilons_used = epsilons
            per_result.attack_params = params
            results.append(per_result)
            self._emit(attack_id, idx + 1, total, per_result.epsilon, "Done")

        return RunResult(run_id=manifest.run_id, success=True, results=results)

    def _resolve_epsilons(
        self, epsilon_cfg: Optional[dict], attack_id: str, params: dict
    ) -> list[float]:
        if epsilon_cfg:
            from app.models.schemas import EpsilonGrid
            grid = EpsilonGrid(**epsilon_cfg)
            return grid.resolve()
        # Default: use eps from params or attack default
        eps = params.get("eps", 0.03)
        return [float(eps)]

    def _run_single(
        self,
        estimator: Any,
        attack_id: str,
        params: dict,
        x_input: np.ndarray,
        image_hwc: np.ndarray,
        eps: float,
        clean_label: Optional[int],
        clean_conf: Optional[float],
        idx: int,
        total: int,
    ) -> PerAttackResult:
        merged = {**params, "eps": eps} if "eps" in {p.name for p in get_attack(attack_id).params} else params

        try:
            attack = build_art_attack(attack_id, estimator, merged)
            self._emit(attack_id, idx, total, eps, f"Generating adversarial example (eps={eps:.4f})")
            x_adv = attack.generate(x=x_input)  # (1, C, H, W)
        except Exception as exc:
            logger.exception("Attack %s failed at eps=%s", attack_id, eps)
            return PerAttackResult(
                attack_id=attack_id, epsilon=eps, success=False,
                error=str(exc), clean_label=clean_label, clean_confidence=clean_conf
            )

        # Adversarial prediction
        try:
            adv_probs = estimator.predict(x_adv)
            adv_label = int(np.argmax(adv_probs[0]))
            adv_conf = float(np.max(adv_probs[0]))
        except Exception:
            adv_label, adv_conf = None, None

        success = (clean_label is not None and adv_label is not None and clean_label != adv_label)

        # Convert back to HWC for visualisation
        adv_hwc = self._to_hwc(x_adv[0], image_hwc.shape)
        l0, l1, l2, linf = compute_norms(image_hwc, adv_hwc)
        heatmap = generate_heatmap(image_hwc, adv_hwc)

        return PerAttackResult(
            attack_id=attack_id,
            epsilon=eps,
            success=success,
            clean_label=clean_label,
            adv_label=adv_label,
            clean_confidence=clean_conf,
            adv_confidence=adv_conf,
            norm_l0=l0, norm_l1=l1, norm_l2=l2, norm_linf=linf,
            original_image=image_hwc,
            adversarial_image=adv_hwc,
            heatmap=heatmap,
        )

    def _run_epsilon_sweep(
        self,
        estimator: Any,
        attack_id: str,
        params: dict,
        x_input: np.ndarray,
        image_hwc: np.ndarray,
        epsilons: list[float],
        clean_label: Optional[int],
        clean_conf: Optional[float],
        idx: int,
        total: int,
    ) -> PerAttackResult:
        """Run an attack for each epsilon and build robust accuracy curve."""
        curve: list[dict[str, float]] = []
        last_adv_hwc: Optional[np.ndarray] = None
        last_adv_label: Optional[int] = None
        last_adv_conf: Optional[float] = None

        for eps in epsilons:
            merged = {**params, "eps": eps}
            try:
                attack = build_art_attack(attack_id, estimator, merged)
                self._emit(attack_id, idx, total, eps, f"eps={eps:.4f}")
                x_adv = attack.generate(x=x_input)
                adv_probs = estimator.predict(x_adv)
                adv_label = int(np.argmax(adv_probs[0]))
                adv_conf = float(np.max(adv_probs[0]))
                robust_acc = 1.0 if adv_label == clean_label else 0.0
                curve.append({"epsilon": eps, "robust_accuracy": robust_acc})
                last_adv_hwc = self._to_hwc(x_adv[0], image_hwc.shape)
                last_adv_label = adv_label
                last_adv_conf = adv_conf
            except Exception as exc:
                logger.warning("Sweep eps=%s failed: %s", eps, exc)
                curve.append({"epsilon": eps, "robust_accuracy": 1.0})  # conservative

        if last_adv_hwc is None:
            return PerAttackResult(
                attack_id=attack_id, epsilon=epsilons[-1], success=False,
                clean_label=clean_label, clean_confidence=clean_conf,
                robust_accuracy_curve=curve, error="All epsilon runs failed"
            )

        l0, l1, l2, linf = compute_norms(image_hwc, last_adv_hwc)
        heatmap = generate_heatmap(image_hwc, last_adv_hwc)
        success = (clean_label is not None and last_adv_label is not None and clean_label != last_adv_label)

        return PerAttackResult(
            attack_id=attack_id,
            epsilon=epsilons[-1],
            success=success,
            clean_label=clean_label,
            adv_label=last_adv_label,
            clean_confidence=clean_conf,
            adv_confidence=last_adv_conf,
            norm_l0=l0, norm_l1=l1, norm_l2=l2, norm_linf=linf,
            robust_accuracy_curve=curve,
            original_image=image_hwc,
            adversarial_image=last_adv_hwc,
            heatmap=heatmap,
        )

    @staticmethod
    def _to_hwc(arr: np.ndarray, target_hwc_shape: tuple) -> np.ndarray:
        """Convert (C, H, W) or (H, W, C) tensor back to HWC float32 in [0,1]."""
        if arr.ndim == 3 and arr.shape[0] in (1, 3, 4) and arr.shape[0] < arr.shape[1]:
            # CHW -> HWC
            arr = np.transpose(arr, (1, 2, 0))
        arr = np.clip(arr, 0.0, 1.0).astype(np.float32)
        return arr
