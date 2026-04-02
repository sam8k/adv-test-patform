"""
pytest fixtures:
- async DB session backed by in-memory SQLite
- httpx AsyncClient for the FastAPI app
- tiny ONNX model fixture
- small test images (3x224x224 random tensors)
"""
from __future__ import annotations

import io
import struct
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

# ---------------------------------------------------------------------------
# Override settings BEFORE importing the app
# ---------------------------------------------------------------------------
import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("STORAGE_ENDPOINT", "")
os.environ.setdefault("TRUSTED_MODEL_MODE", "false")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("DEBUG", "true")


# ---------------------------------------------------------------------------
# In-memory SQLite engine for tests
# ---------------------------------------------------------------------------

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
TestSessionLocal = async_sessionmaker(test_engine, expire_on_commit=False)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def create_test_tables():
    from app.core.database import Base
    from app.models import db_models  # noqa: ensure models are registered

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()


# ---------------------------------------------------------------------------
# FastAPI test client with DB + storage overrides
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    from app.core.database import get_db
    from app.core.storage import upload_bytes, download_bytes, presign_url
    from app.main import app

    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    # Mock object storage to avoid real S3 calls
    _storage: dict[str, bytes] = {}

    async def _mock_upload(key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        _storage[key] = data
        return key

    async def _mock_download(key: str) -> bytes:
        if key not in _storage:
            raise FileNotFoundError(f"Key {key!r} not in mock storage")
        return _storage[key]

    async def _mock_presign(key: str, ttl: int = 3600) -> str:
        return f"http://localhost:9000/test-bucket/{key}?token=mock"

    with (
        patch("app.core.storage.upload_bytes", side_effect=_mock_upload),
        patch("app.core.storage.download_bytes", side_effect=_mock_download),
        patch("app.core.storage.presign_url", side_effect=_mock_presign),
        patch("app.api.models_router.upload_bytes", side_effect=_mock_upload),
        patch("app.api.models_router.delete_object", new_callable=AsyncMock),
        patch("app.api.models_router.download_bytes", side_effect=_mock_download),
        patch("app.api.samples.upload_bytes", side_effect=_mock_upload),
        patch("app.api.results.presign_url", side_effect=_mock_presign),
        patch("app.api.runs._enqueue_run", new_callable=AsyncMock, return_value="mock-job-id"),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Tiny ONNX model fixture (2-class linear classifier)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def tiny_onnx_bytes() -> bytes:
    """
    Builds a minimal ONNX graph:  input(1,3,32,32) -> Flatten -> Gemm -> output(1,2)
    Using raw onnx protobuf construction to avoid requiring torch at fixture time.
    """
    try:
        import onnx
        from onnx import TensorProto, helper

        n_in = 3 * 32 * 32  # 3072
        n_out = 2

        rng = np.random.default_rng(42)
        W = rng.standard_normal((n_out, n_in)).astype(np.float32)
        b = np.zeros(n_out, dtype=np.float32)

        W_init = helper.make_tensor("W", TensorProto.FLOAT, [n_out, n_in], W.flatten().tolist())
        b_init = helper.make_tensor("b", TensorProto.FLOAT, [n_out], b.tolist())

        node_flatten = helper.make_node("Flatten", inputs=["input"], outputs=["flat"], axis=1)
        node_gemm = helper.make_node("Gemm", inputs=["flat", "W", "b"], outputs=["output"])

        graph = helper.make_graph(
            [node_flatten, node_gemm],
            "tiny_model",
            [helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, 3, 32, 32])],
            [helper.make_tensor_value_info("output", TensorProto.FLOAT, [1, 2])],
            initializer=[W_init, b_init],
        )
        model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
        return model.SerializeToString()
    except ImportError:
        # Fallback: return a dummy bytes that signals "onnx not installed"
        return b""


@pytest.fixture(scope="session")
def test_image_bytes() -> bytes:
    """3×32×32 random uint8 PNG bytes."""
    rng = np.random.default_rng(0)
    arr = rng.integers(0, 255, (32, 32, 3), dtype=np.uint8)
    from PIL import Image

    img = Image.fromarray(arr, mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture(scope="session")
def test_image_array() -> np.ndarray:
    """Return (3, 224, 224) float32 numpy array in [0, 1]."""
    rng = np.random.default_rng(1)
    return rng.random((3, 224, 224)).astype(np.float32)


# ---------------------------------------------------------------------------
# Pickle bytes fixture (for security tests)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def pickle_bytes() -> bytes:
    import pickle

    return pickle.dumps({"malicious": True})
