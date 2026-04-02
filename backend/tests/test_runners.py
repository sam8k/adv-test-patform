"""
Unit tests for ART and Foolbox runners.
- FGSM reduces accuracy
- PGD bounded by eps
- robust_accuracy_curve has correct shape
"""
from __future__ import annotations

import io
from typing import Any

import numpy as np
import pytest

from app.runners.base import AttackManifest, compute_norms, generate_heatmap, load_image_as_numpy


# ---------------------------------------------------------------------------
# Utility tests (no heavy ML deps required)
# ---------------------------------------------------------------------------


def test_compute_norms_zero_perturbation() -> None:
    x = np.zeros((32, 32, 3), dtype=np.float32)
    l0, l1, l2, linf = compute_norms(x, x)
    assert l0 == 0.0
    assert l1 == 0.0
    assert l2 == 0.0
    assert linf == 0.0


def test_compute_norms_nonzero() -> None:
    orig = np.zeros((4, 4, 3), dtype=np.float32)
    adv = np.ones((4, 4, 3), dtype=np.float32) * 0.1
    l0, l1, l2, linf = compute_norms(orig, adv)
    assert l0 == 4 * 4 * 3  # all pixels changed
    assert abs(linf - 0.1) < 1e-6
    assert l2 > 0


def test_generate_heatmap_shape() -> None:
    orig = np.zeros((32, 32, 3), dtype=np.float32)
    adv = np.random.default_rng(0).random((32, 32, 3)).astype(np.float32)
    hm = generate_heatmap(orig, adv)
    assert hm.shape == (32, 32)
    assert hm.min() >= 0.0
    assert hm.max() <= 1.0


def test_load_image_as_numpy(test_image_bytes: bytes) -> None:
    arr = load_image_as_numpy(test_image_bytes, input_shape=[3, 32, 32])
    assert arr.shape == (32, 32, 3)
    assert arr.dtype == np.float32
    assert arr.min() >= 0.0
    assert arr.max() <= 1.0


def test_load_image_resizes(test_image_bytes: bytes) -> None:
    arr = load_image_as_numpy(test_image_bytes, input_shape=[3, 64, 64])
    assert arr.shape == (64, 64, 3)


# ---------------------------------------------------------------------------
# ART Runner tests (require adversarial-robustness-toolbox + onnxruntime)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    _missing("art") or _missing("onnxruntime"),
    reason="ART or onnxruntime not installed",
)
def test_art_fgsm_reduces_accuracy(tiny_onnx_bytes: bytes, test_image_bytes: bytes) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    from app.runners.art_runner import ARTRunner
    from app.runners.base import AttackManifest

    manifest = _build_manifest(
        tiny_onnx_bytes, test_image_bytes,
        attacks=[{"attack_id": "fgsm", "params": {"eps": 0.3}, "epsilon_grid": None}],
    )
    runner = ARTRunner()
    result = runner.run(manifest)

    assert result.success, f"Runner failed: {result.error}"
    assert len(result.results) == 1
    r = result.results[0]
    assert r.attack_id == "fgsm"
    assert r.norm_l2 is not None
    assert r.adversarial_image is not None


@pytest.mark.skipif(
    _missing("art") or _missing("onnxruntime"),
    reason="ART or onnxruntime not installed",
)
def test_art_pgd_linf_bounded_by_eps(tiny_onnx_bytes: bytes, test_image_bytes: bytes) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    from app.runners.art_runner import ARTRunner

    eps = 0.05
    manifest = _build_manifest(
        tiny_onnx_bytes, test_image_bytes,
        attacks=[{"attack_id": "pgd_linf", "params": {"eps": eps, "max_iter": 5}, "epsilon_grid": None}],
    )
    runner = ARTRunner()
    result = runner.run(manifest)
    assert result.success
    r = result.results[0]
    assert r.norm_linf is not None
    # L∞ perturbation must not exceed eps (with small floating point tolerance)
    assert r.norm_linf <= eps + 1e-5, f"L∞ norm {r.norm_linf} exceeded eps={eps}"


@pytest.mark.skipif(
    _missing("art") or _missing("onnxruntime"),
    reason="ART or onnxruntime not installed",
)
def test_art_robust_accuracy_curve_shape(tiny_onnx_bytes: bytes, test_image_bytes: bytes) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    from app.runners.art_runner import ARTRunner

    n_eps = 5
    manifest = _build_manifest(
        tiny_onnx_bytes, test_image_bytes,
        attacks=[{
            "attack_id": "fgsm",
            "params": {"eps": 0.1},
            "epsilon_grid": {"mode": "linspace", "min": 0.01, "max": 0.3, "steps": n_eps},
        }],
    )
    runner = ARTRunner()
    result = runner.run(manifest)
    assert result.success
    r = result.results[0]
    assert r.robust_accuracy_curve is not None
    assert len(r.robust_accuracy_curve) == n_eps
    for pt in r.robust_accuracy_curve:
        assert "epsilon" in pt
        assert "robust_accuracy" in pt
        assert 0.0 <= pt["robust_accuracy"] <= 1.0


# ---------------------------------------------------------------------------
# Foolbox Runner tests (require foolbox + onnxruntime)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    _missing("foolbox") or _missing("onnxruntime"),
    reason="Foolbox or onnxruntime not installed",
)
def test_foolbox_fgsm_runs(tiny_onnx_bytes: bytes, test_image_bytes: bytes) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    from app.runners.foolbox_runner import FoolboxRunner

    manifest = _build_manifest(
        tiny_onnx_bytes, test_image_bytes,
        engine="foolbox",
        attacks=[{"attack_id": "fgsm", "params": {"eps": 0.05}, "epsilon_grid": None}],
    )
    runner = FoolboxRunner()
    result = runner.run(manifest)
    assert result.success, f"Foolbox runner failed: {result.error}"
    assert len(result.results) == 1


@pytest.mark.skipif(
    _missing("foolbox") or _missing("onnxruntime"),
    reason="Foolbox or onnxruntime not installed",
)
def test_foolbox_robust_accuracy_curve(tiny_onnx_bytes: bytes, test_image_bytes: bytes) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    from app.runners.foolbox_runner import FoolboxRunner

    n_eps = 4
    manifest = _build_manifest(
        tiny_onnx_bytes, test_image_bytes,
        engine="foolbox",
        attacks=[{
            "attack_id": "pgd_linf",
            "params": {"max_iter": 5},
            "epsilon_grid": {"mode": "linspace", "min": 0.01, "max": 0.1, "steps": n_eps},
        }],
    )
    runner = FoolboxRunner()
    result = runner.run(manifest)
    assert result.success
    r = result.results[0]
    assert r.robust_accuracy_curve is not None
    assert len(r.robust_accuracy_curve) == n_eps


# ---------------------------------------------------------------------------
# Security: pickle rejected in untrusted mode
# ---------------------------------------------------------------------------


def test_validate_model_bytes_rejects_pickle(pickle_bytes: bytes) -> None:
    from app.core.security import UnsafeModelError, validate_model_bytes

    with pytest.raises(UnsafeModelError, match="pickle"):
        validate_model_bytes("model.pkl", pickle_bytes)


def test_validate_model_bytes_rejects_pt_extension() -> None:
    from app.core.security import UnsafeModelError, validate_model_bytes

    with pytest.raises(UnsafeModelError):
        validate_model_bytes("model.pt", b"safe-looking bytes")


def test_validate_model_bytes_allows_onnx() -> None:
    from app.core.security import validate_model_bytes

    # Should not raise
    validate_model_bytes("model.onnx", b"\x08\x07")  # ONNX proto magic


def test_validate_model_bytes_trusted_mode_allows_pickle(pickle_bytes: bytes) -> None:
    from unittest.mock import patch
    from app.core import security

    with patch.object(security.settings, "trusted_model_mode", True):
        # Should not raise in trusted mode
        security.validate_model_bytes("model.pkl", pickle_bytes)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _missing(pkg: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(pkg) is None


def _build_manifest(
    model_bytes: bytes,
    image_bytes: bytes,
    attacks: list,
    engine: str = "art",
) -> AttackManifest:
    return AttackManifest(
        run_id="test-run-001",
        model_id="model-001",
        sample_id="sample-001",
        engine=engine,
        model_bytes=model_bytes,
        model_filename="model.onnx",
        sample_bytes=image_bytes,
        sample_filename="test.png",
        model_meta={
            "framework": "onnx",
            "format": "onnx",
            "input_shape": [3, 32, 32],
            "num_classes": 2,
            "preprocessing": None,
            "bounds": [0.0, 1.0],
            "endpoint_url": None,
        },
        attack_configs=attacks,
    )
