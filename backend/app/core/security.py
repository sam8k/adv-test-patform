"""Security utilities: JWT, password hashing, model format validation."""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

from .config import settings

logger = logging.getLogger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 8  # 8 hours

# ------------------------------------------------------------------
# Pickle magic bytes (first 2 bytes = 0x80 0x02..0x05 for protocols 2-5)
# or opcode MARK = 0x28, GLOBAL = 0x63 etc.  We use a conservative check.
# ------------------------------------------------------------------
_PICKLE_MAGIC: set[bytes] = {
    b"\x80\x02",
    b"\x80\x03",
    b"\x80\x04",
    b"\x80\x05",
    # protocol 0 starts with plain opcodes
    b"(c",
    b"ci",
}

# PyTorch checkpoint files are zip archives but may contain pickle streams
_PICKLE_EXTENSIONS = {".pkl", ".pickle", ".pt", ".pth"}

# Safe formats always allowed regardless of trust level
_SAFE_EXTENSIONS = {".onnx", ".h5", ".keras", ".pb", ".tflite", ".savedmodel"}


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def create_access_token(subject: str, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    payload = {"sub": subject, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        return payload.get("sub")
    except JWTError:
        return None


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class UnsafeModelError(ValueError):
    """Raised when a pickle-based model is uploaded in untrusted mode."""


def validate_model_bytes(filename: str, data: bytes) -> None:
    """
    Enforce model format security policy.

    In UNTRUSTED mode (default):
      - Reject files with pickle-associated extensions (.pkl, .pickle, .pt, .pth)
      - Reject files whose first bytes match known pickle magic bytes
    In TRUSTED mode:
      - Allow all formats (caller takes responsibility)

    Raises UnsafeModelError if the upload is rejected.
    """
    if settings.trusted_model_mode:
        logger.debug("Trusted mode: skipping pickle validation for %s", filename)
        return

    ext = Path(filename).suffix.lower()
    if ext in _PICKLE_EXTENSIONS:
        raise UnsafeModelError(
            f"File extension '{ext}' is associated with Python pickle serialization "
            "and is rejected in untrusted mode. Upload an ONNX, SavedModel, or Keras "
            "HDF5 file instead, or set TRUSTED_MODEL_MODE=true."
        )

    # Check magic bytes even if extension was renamed
    header = data[:4]
    for magic in _PICKLE_MAGIC:
        if header[: len(magic)] == magic:
            raise UnsafeModelError(
                "File header matches Python pickle magic bytes. "
                "Rejected in untrusted mode."
            )
