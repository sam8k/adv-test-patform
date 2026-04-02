"""
Foolbox engine runner.

Wraps uploaded model artifacts in Foolbox PyTorchModel / TensorFlowModel /
NumPyModel wrappers, runs attacks with epsilon sweeps, and returns structured
results including robust_accuracy_curve.
"""
from __future__ import annotations

import io
import logging
from typing import Any, Optional

import numpy as np

from app.registry.attacks import build_foolbox_attack, get_attack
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
# Model wrapping helpers
# ---------------------------------------------------------------------------


def _load_pytorch_foolbox(model_bytes: bytes, bounds: tuple[float, float], preprocessing: Optional[dict]) -> Any:
    import torch
    import foolbox as fb

    buffer = io.BytesIO(model_bytes)
    model = torch.jit.load(buffer, map_location="cpu")
    model.eval()

    pre = None
    if preprocessing:
        mean = torch.tensor(preprocessing.get("mean", [0.0, 0.0, 0.0]), dtype=torch.float32)[:, None, None]
        std = torch.tensor(preprocessing.get("std", [1.0, 1.0, 1.0]), dtype=torch.float32)[:, None, None]
        pre = dict(mean=mean, std=std, axis=-3)

    return fb.PyTorchModel(model, bounds=bounds, preprocessing=pre)


def _load_tensorflow_foolbox(model_bytes: bytes, bounds: tuple[float, float], preprocessing: Optional[dict]) -> Any:
    import os
    import tempfile

    import tensorflow as tf
    import foolbox as fb

    with tempfile.TemporaryDirectory() as tmp:
        model_path = os.path.join(tmp, "model.h5")
        with open(model_path, "wb") as f:
            f.write(model_bytes)
        model = tf.keras.models.load_model(model_path)

    pre = None
    if preprocessing:
        mean = np.array(preprocessing.get("mean", [0.0, 0.0, 0.0]), dtype=np.float32)
        std = np.array(preprocessing.get("std", [1.0, 1.0, 1.0]), dtype=np.float32)
        pre = (mean, std)

    return fb.TensorFlowModel(model, bounds=bounds, preprocessing=pre)


def _load_onnx_foolbox(model_bytes: bytes, bounds: tuple[float, float], input_shape: list[int], num_classes: int) -> Any:
    """Wrap ONNX model via NumPyModel."""
    import onnxruntime as ort
    import foolbox as fb

    sess = ort.InferenceSession(model_bytes, providers=["CPUExecutionProvider"])
    input_name = sess.get_inputs()[0].name

    class ONNXNumPyModel(fb.models.NumPyModel):
        def __call__(self, inputs: np.ndarray) -> np.ndarray:  # type: ignore[override]
            out = sess.run(None, {input_name: inputs.astype(np.float32)})[0]
            # Squeeze extra dims (e.g. SqueezeNet outputs (N, 1000, 1, 1))
            while out.ndim > 2:
                out = out.squeeze(-1)
            if out.ndim == 1:
                out = out[None]
            exp = np.exp(out - out.max(axis=1, keepdims=True))
            return (exp / exp.sum(axis=1, keepdims=True)).astype(np.float32)

    return ONNXNumPyModel(bounds=bounds, num_classes=num_classes or 1000)


def _load_foolbox_model(manifest: AttackManifest) -> Any:
    meta = manifest.model_meta
    framework = meta.get("framework", "onnx")
    bounds_list = meta.get("bounds", [0.0, 1.0])
    bounds = (float(bounds_list[0]), float(bounds_list[1]))
    preprocessing = meta.get("preprocessing")
    input_shape = meta.get("input_shape") or [3, 224, 224]
    num_classes = meta.get("num_classes") or 1000

    if framework == "pytorch":
        return _load_pytorch_foolbox(manifest.model_bytes, bounds, preprocessing)
    if framework == "tensorflow":
        return _load_tensorflow_foolbox(manifest.model_bytes, bounds, preprocessing)
    if framework == "onnx":
        return _load_onnx_foolbox(manifest.model_bytes, bounds, input_shape, num_classes)
    raise ValueError(f"Unsupported framework for Foolbox runner: {framework!r}")


# ---------------------------------------------------------------------------
# Image preparation
# ---------------------------------------------------------------------------


def _prepare_image_tensor(image_hwc: np.ndarray, meta: dict) -> Any:
    """Return (images_tensor, labels_tensor) for Foolbox (both are framework tensors)."""
    framework = meta.get("framework", "onnx")
    input_shape = meta.get("input_shape") or [3, 224, 224]

    if framework == "pytorch":
        import torch

        # HWC float32 -> CHW -> (1, C, H, W)
        x = torch.tensor(np.transpose(image_hwc, (2, 0, 1)), dtype=torch.float32).unsqueeze(0)
        return x
    else:
        # For TF / ONNX: keep HWC, add batch dim
        x = np.expand_dims(image_hwc, 0).astype(np.float32)
        return x


# ---------------------------------------------------------------------------
# Foolbox Runner
# ---------------------------------------------------------------------------


class FoolboxRunner(BaseRunner):
    """Execute adversarial attacks using Foolbox."""

    def __init__(self, progress_callback: Optional[ProgressCallback] = None) -> None:
        super().__init__(progress_callback)

    def run(self, manifest: AttackManifest) -> RunResult:
        logger.info("FoolboxRunner starting run %s", manifest.run_id)
        try:
            fmodel = _load_foolbox_model(manifest)
        except Exception as exc:
            logger.exception("Failed to load model for run %s", manifest.run_id)
            return RunResult(run_id=manifest.run_id, success=False, error=str(exc))

        input_shape = manifest.model_meta.get("input_shape") or [3, 224, 224]
        try:
            image_hwc = load_image_as_numpy(manifest.sample_bytes, input_shape)
        except Exception as exc:
            return RunResult(run_id=manifest.run_id, success=False, error=f"Image load failed: {exc}")

        x_tensor = _prepare_image_tensor(image_hwc, manifest.model_meta)

        # Clean prediction
        clean_label, clean_conf = self._clean_predict(fmodel, x_tensor, manifest.model_meta)

        total = len(manifest.attack_configs)
        results: list[PerAttackResult] = []

        for idx, attack_cfg in enumerate(manifest.attack_configs):
            attack_id = attack_cfg["attack_id"]
            params = dict(attack_cfg.get("params", {}))
            epsilon_cfg = attack_cfg.get("epsilon_grid")

            self._emit(attack_id, idx, total, None, f"Starting {attack_id}")

            epsilons = self._resolve_epsilons(epsilon_cfg, attack_id, params)

            per_result = self._run_attack(
                fmodel, attack_id, params, x_tensor, image_hwc,
                epsilons, clean_label, clean_conf, idx, total,
                manifest.model_meta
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
        eps = params.get("eps", 0.03)
        return [float(eps)]

    def _clean_predict(self, fmodel: Any, x_tensor: Any, meta: dict) -> tuple[Optional[int], Optional[float]]:
        framework = meta.get("framework", "onnx")
        try:
            if framework == "pytorch":
                import torch
                with torch.no_grad():
                    logits = fmodel(x_tensor)
                probs = torch.softmax(logits, dim=-1).cpu().numpy()[0]
            else:
                logits = fmodel(x_tensor)
                if hasattr(logits, "numpy"):
                    logits = logits.numpy()
                exp = np.exp(logits - logits.max(axis=-1, keepdims=True))
                probs = (exp / exp.sum(axis=-1, keepdims=True))[0]
            clean_label = int(np.argmax(probs))
            clean_conf = float(np.max(probs))
            return clean_label, clean_conf
        except Exception as exc:
            logger.warning("Clean prediction failed: %s", exc)
            return None, None

    def _run_attack(
        self,
        fmodel: Any,
        attack_id: str,
        params: dict,
        x_tensor: Any,
        image_hwc: np.ndarray,
        epsilons: list[float],
        clean_label: Optional[int],
        clean_conf: Optional[float],
        idx: int,
        total: int,
        meta: dict,
    ) -> PerAttackResult:
        """
        Run a Foolbox attack with an epsilon sweep using attack(fmodel, x, y, epsilons=[...]).
        Returns (raw, clipped, is_adv) per sample per epsilon.
        """
        framework = meta.get("framework", "onnx")

        try:
            attack = build_foolbox_attack(attack_id, params)
        except Exception as exc:
            return PerAttackResult(
                attack_id=attack_id, epsilon=epsilons[-1] if epsilons else None,
                success=False, clean_label=clean_label, clean_confidence=clean_conf,
                error=str(exc)
            )

        # Prepare labels
        if clean_label is None:
            return PerAttackResult(
                attack_id=attack_id, epsilon=epsilons[-1] if epsilons else None,
                success=False, error="Could not determine clean label"
            )

        try:
            y_tensor = self._make_label_tensor(clean_label, framework)
        except Exception as exc:
            return PerAttackResult(
                attack_id=attack_id, epsilon=epsilons[-1] if epsilons else None,
                success=False, error=f"Label tensor failed: {exc}"
            )

        # Run attack
        try:
            self._emit(attack_id, idx, total, None, f"Running {attack_id} with epsilons={epsilons}")
            raw_advs, clipped_advs, is_adv = attack(fmodel, x_tensor, y_tensor, epsilons=epsilons)
        except Exception as exc:
            logger.exception("Foolbox attack %s failed", attack_id)
            return PerAttackResult(
                attack_id=attack_id, epsilon=epsilons[-1] if epsilons else None,
                success=False, clean_label=clean_label, clean_confidence=clean_conf,
                error=str(exc)
            )

        # Build robust accuracy curve
        curve: list[dict[str, float]] = []
        last_adv_hwc: Optional[np.ndarray] = None
        last_is_adv = False
        last_eps = epsilons[-1] if epsilons else None

        for i, eps in enumerate(epsilons):
            is_adv_i = self._to_bool(is_adv, i, framework)
            ra = 0.0 if is_adv_i else 1.0
            curve.append({"epsilon": eps, "robust_accuracy": ra})
            self._emit(attack_id, idx, total, eps, f"eps={eps:.4f} adv={is_adv_i}")

            if i == len(epsilons) - 1:
                last_is_adv = bool(is_adv_i)
                last_eps = eps
                adv_tensor = self._index_eps(clipped_advs, i, framework)
                last_adv_hwc = self._tensor_to_hwc(adv_tensor, framework)

        if last_adv_hwc is None:
            last_adv_hwc = image_hwc.copy()

        l0, l1, l2, linf = compute_norms(image_hwc, last_adv_hwc)
        heatmap = generate_heatmap(image_hwc, last_adv_hwc)

        # Get adversarial prediction for last epsilon
        try:
            adv_t = self._numpy_to_tensor(last_adv_hwc[None], framework, meta)
            adv_label, adv_conf = self._clean_predict(fmodel, adv_t, meta)
        except Exception:
            adv_label, adv_conf = None, None

        return PerAttackResult(
            attack_id=attack_id,
            epsilon=last_eps,
            success=last_is_adv,
            clean_label=clean_label,
            adv_label=adv_label,
            clean_confidence=clean_conf,
            adv_confidence=adv_conf,
            norm_l0=l0, norm_l1=l1, norm_l2=l2, norm_linf=linf,
            robust_accuracy_curve=curve if len(epsilons) > 1 else None,
            original_image=image_hwc,
            adversarial_image=last_adv_hwc,
            heatmap=heatmap,
        )

    @staticmethod
    def _make_label_tensor(label: int, framework: str) -> Any:
        if framework == "pytorch":
            import torch
            return torch.tensor([label], dtype=torch.long)
        return np.array([label], dtype=np.int64)

    @staticmethod
    def _to_bool(is_adv: Any, eps_idx: int, framework: str) -> bool:
        """Extract scalar bool from Foolbox is_adv output."""
        try:
            if framework == "pytorch":
                import torch
                if isinstance(is_adv, torch.Tensor):
                    return bool(is_adv[eps_idx].item())
            val = is_adv[eps_idx]
            if hasattr(val, "numpy"):
                return bool(val.numpy())
            return bool(val)
        except Exception:
            return False

    @staticmethod
    def _index_eps(advs: Any, eps_idx: int, framework: str) -> Any:
        try:
            return advs[eps_idx]
        except Exception:
            return advs

    @staticmethod
    def _tensor_to_hwc(tensor: Any, framework: str) -> np.ndarray:
        """Convert adversarial tensor (1, C, H, W) or (1, H, W, C) -> HWC numpy."""
        if framework == "pytorch":
            import torch
            if isinstance(tensor, torch.Tensor):
                arr = tensor.detach().cpu().numpy()
            else:
                arr = np.array(tensor)
        else:
            if hasattr(tensor, "numpy"):
                arr = tensor.numpy()
            else:
                arr = np.array(tensor)

        if arr.ndim == 4:
            arr = arr[0]  # remove batch dim
        if arr.ndim == 3 and arr.shape[0] in (1, 3, 4) and arr.shape[0] < arr.shape[1]:
            arr = np.transpose(arr, (1, 2, 0))  # CHW -> HWC
        return np.clip(arr, 0.0, 1.0).astype(np.float32)

    @staticmethod
    def _numpy_to_tensor(arr: np.ndarray, framework: str, meta: dict) -> Any:
        """Convert numpy HWC (1, H, W, C) to the framework's tensor format."""
        if framework == "pytorch":
            import torch
            # HWC -> CHW
            x = arr[0]
            x = np.transpose(x, (2, 0, 1))
            return torch.tensor(x, dtype=torch.float32).unsqueeze(0)
        return arr.astype(np.float32)
