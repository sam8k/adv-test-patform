"""
API integration tests:
- Upload ONNX model + validate
- Upload image sample
- Create run with FGSM
- Poll run status
- Get results
- Pickle upload rejected in untrusted mode
"""
from __future__ import annotations

import io
import json

import pytest
import pytest_asyncio
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------


async def test_get_frameworks(client: AsyncClient) -> None:
    resp = await client.get("/v1/catalog/frameworks")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    ids = [f["id"] for f in data]
    assert "pytorch" in ids
    assert "onnx" in ids


async def test_get_attacks(client: AsyncClient) -> None:
    resp = await client.get("/v1/catalog/attacks")
    assert resp.status_code == 200
    attacks = resp.json()
    attack_ids = [a["id"] for a in attacks]
    # All 13 attacks must be present
    expected = [
        "fgsm", "pgd_linf", "pgd_l2", "deepfool", "cw_l2", "cw_linf",
        "hopskipjump", "boundary", "square", "zoo", "auto_attack",
        "universal_perturbation", "jsma",
    ]
    for aid in expected:
        assert aid in attack_ids, f"Attack {aid!r} missing from catalog"


async def test_attack_has_parameter_schema(client: AsyncClient) -> None:
    resp = await client.get("/v1/catalog/attacks")
    attacks = {a["id"]: a for a in resp.json()}
    fgsm = attacks["fgsm"]
    assert len(fgsm["parameter_schema"]) > 0
    param_names = [p["name"] for p in fgsm["parameter_schema"]]
    assert "eps" in param_names
    assert "targeted" in param_names


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


async def test_upload_onnx_model(client: AsyncClient, tiny_onnx_bytes: bytes) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    metadata = json.dumps({
        "name": "Test ResNet",
        "framework": "onnx",
        "format": "onnx",
        "input_shape": [3, 32, 32],
        "num_classes": 2,
        "bounds": [0.0, 1.0],
        "trust_level": "untrusted",
    })
    resp = await client.post(
        "/v1/models",
        data={"metadata": metadata},
        files={"file": ("model.onnx", io.BytesIO(tiny_onnx_bytes), "application/octet-stream")},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["framework"] == "onnx"
    assert body["validated"] is False
    return body["id"]


async def test_get_model(client: AsyncClient, tiny_onnx_bytes: bytes) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    model_id = await _upload_test_model(client, tiny_onnx_bytes)
    resp = await client.get(f"/v1/models/{model_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == model_id


async def test_model_not_found(client: AsyncClient) -> None:
    resp = await client.get("/v1/models/nonexistent-id")
    assert resp.status_code == 404
    assert "error" in resp.json()


async def test_delete_model(client: AsyncClient, tiny_onnx_bytes: bytes) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    model_id = await _upload_test_model(client, tiny_onnx_bytes)
    resp = await client.delete(f"/v1/models/{model_id}")
    assert resp.status_code == 204

    resp2 = await client.get(f"/v1/models/{model_id}")
    assert resp2.status_code == 404


async def test_pickle_rejected_in_untrusted_mode(client: AsyncClient, pickle_bytes: bytes) -> None:
    """Pickle upload must return 400 in untrusted mode."""
    metadata = json.dumps({
        "name": "Evil Model",
        "framework": "pytorch",
        "format": "onnx",  # lying about format
        "input_shape": [3, 32, 32],
        "num_classes": 2,
        "bounds": [0.0, 1.0],
        "trust_level": "untrusted",
    })
    resp = await client.post(
        "/v1/models",
        data={"metadata": metadata},
        files={"file": ("model.pkl", io.BytesIO(pickle_bytes), "application/octet-stream")},
    )
    assert resp.status_code == 400, resp.text
    body = resp.json()
    assert "error" in body
    assert "pickle" in body["error"]["message"].lower()


async def test_pickle_with_pt_extension_rejected(client: AsyncClient) -> None:
    """Even a .pt extension must be rejected in untrusted mode."""
    metadata = json.dumps({
        "name": "Torch Model",
        "framework": "pytorch",
        "format": "onnx",
        "input_shape": [3, 32, 32],
        "num_classes": 2,
        "bounds": [0.0, 1.0],
        "trust_level": "untrusted",
    })
    resp = await client.post(
        "/v1/models",
        data={"metadata": metadata},
        files={"file": ("model.pt", io.BytesIO(b"dummy"), "application/octet-stream")},
    )
    assert resp.status_code == 400, resp.text


# ---------------------------------------------------------------------------
# Samples
# ---------------------------------------------------------------------------


async def test_upload_sample(client: AsyncClient, test_image_bytes: bytes) -> None:
    resp = await client.post(
        "/v1/samples",
        data={"true_label": "0", "true_label_name": "cat"},
        files={"file": ("test.png", io.BytesIO(test_image_bytes), "image/png")},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["filename"] == "test.png"
    assert body["true_label"] == 0
    assert body["width"] == 32
    assert body["height"] == 32


async def test_upload_sample_invalid_type(client: AsyncClient) -> None:
    resp = await client.post(
        "/v1/samples",
        files={"file": ("malware.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
    )
    assert resp.status_code == 415
    assert "error" in resp.json()


async def test_get_sample(client: AsyncClient, test_image_bytes: bytes) -> None:
    sample_id = await _upload_test_sample(client, test_image_bytes)
    resp = await client.get(f"/v1/samples/{sample_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == sample_id


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------


async def test_create_run_fgsm(
    client: AsyncClient, tiny_onnx_bytes: bytes, test_image_bytes: bytes
) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    model_id = await _upload_test_model(client, tiny_onnx_bytes)
    sample_id = await _upload_test_sample(client, test_image_bytes)

    payload = {
        "model_id": model_id,
        "sample_id": sample_id,
        "engine": "art",
        "attacks": [
            {
                "attack_id": "fgsm",
                "params": {"eps": 0.03, "targeted": False},
            }
        ],
    }
    resp = await client.post("/v1/runs", json=payload)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "queued"
    assert body["engine"] == "art"
    return body["id"]


async def test_create_run_invalid_attack(
    client: AsyncClient, tiny_onnx_bytes: bytes, test_image_bytes: bytes
) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    model_id = await _upload_test_model(client, tiny_onnx_bytes)
    sample_id = await _upload_test_sample(client, test_image_bytes)

    payload = {
        "model_id": model_id,
        "sample_id": sample_id,
        "engine": "art",
        "attacks": [{"attack_id": "nonexistent_attack", "params": {}}],
    }
    resp = await client.post("/v1/runs", json=payload)
    assert resp.status_code == 422
    assert "error" in resp.json()


async def test_create_run_engine_mismatch(
    client: AsyncClient, tiny_onnx_bytes: bytes, test_image_bytes: bytes
) -> None:
    """JSMA only supports ART; requesting foolbox engine must fail."""
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    model_id = await _upload_test_model(client, tiny_onnx_bytes)
    sample_id = await _upload_test_sample(client, test_image_bytes)

    payload = {
        "model_id": model_id,
        "sample_id": sample_id,
        "engine": "foolbox",
        "attacks": [{"attack_id": "jsma", "params": {}}],
    }
    resp = await client.post("/v1/runs", json=payload)
    assert resp.status_code == 422


async def test_get_run_status(
    client: AsyncClient, tiny_onnx_bytes: bytes, test_image_bytes: bytes
) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    run_id = await _create_test_run(client, tiny_onnx_bytes, test_image_bytes)
    resp = await client.get(f"/v1/runs/{run_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == run_id
    assert body["status"] in ("queued", "running", "completed", "failed", "cancelled")


async def test_cancel_run(
    client: AsyncClient, tiny_onnx_bytes: bytes, test_image_bytes: bytes
) -> None:
    if not tiny_onnx_bytes:
        pytest.skip("onnx package not installed")

    run_id = await _create_test_run(client, tiny_onnx_bytes, test_image_bytes)
    resp = await client.post(f"/v1/runs/{run_id}/cancel")
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"


async def test_health_check(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _upload_test_model(client: AsyncClient, onnx_bytes: bytes) -> str:
    metadata = json.dumps({
        "name": "Test Model",
        "framework": "onnx",
        "format": "onnx",
        "input_shape": [3, 32, 32],
        "num_classes": 2,
        "bounds": [0.0, 1.0],
        "trust_level": "untrusted",
    })
    resp = await client.post(
        "/v1/models",
        data={"metadata": metadata},
        files={"file": ("model.onnx", io.BytesIO(onnx_bytes), "application/octet-stream")},
    )
    resp.raise_for_status()
    return resp.json()["id"]


async def _upload_test_sample(client: AsyncClient, img_bytes: bytes) -> str:
    resp = await client.post(
        "/v1/samples",
        data={"true_label": "0"},
        files={"file": ("test.png", io.BytesIO(img_bytes), "image/png")},
    )
    resp.raise_for_status()
    return resp.json()["id"]


async def _create_test_run(client: AsyncClient, onnx_bytes: bytes, img_bytes: bytes) -> str:
    model_id = await _upload_test_model(client, onnx_bytes)
    sample_id = await _upload_test_sample(client, img_bytes)
    payload = {
        "model_id": model_id,
        "sample_id": sample_id,
        "engine": "art",
        "attacks": [{"attack_id": "fgsm", "params": {"eps": 0.03}}],
    }
    resp = await client.post("/v1/runs", json=payload)
    resp.raise_for_status()
    return resp.json()["id"]
