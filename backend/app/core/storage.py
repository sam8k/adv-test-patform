"""Async-friendly S3/MinIO object storage helper."""
from __future__ import annotations

import asyncio
import io
import logging
from functools import lru_cache
from typing import BinaryIO

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from .config import settings

logger = logging.getLogger(__name__)

_PRESIGN_TTL = 3600  # 1 hour


@lru_cache(maxsize=1)
def _s3_client():
    kwargs: dict = {
        "aws_access_key_id": settings.storage_access_key,
        "aws_secret_access_key": settings.storage_secret_key,
        "config": Config(signature_version="s3v4"),
    }
    if settings.storage_endpoint:
        kwargs["endpoint_url"] = settings.storage_endpoint
    return boto3.client("s3", **kwargs)


def _ensure_bucket() -> None:
    client = _s3_client()
    try:
        client.head_bucket(Bucket=settings.storage_bucket)
    except ClientError:
        client.create_bucket(Bucket=settings.storage_bucket)
        logger.info("Created bucket %s", settings.storage_bucket)


async def upload_bytes(key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    """Upload raw bytes to object storage. Returns the storage key."""
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _upload_bytes_sync, key, data, content_type)
    return key


def _upload_bytes_sync(key: str, data: bytes, content_type: str) -> None:
    _ensure_bucket()
    _s3_client().put_object(
        Bucket=settings.storage_bucket,
        Key=key,
        Body=data,
        ContentType=content_type,
    )


async def upload_file(key: str, fileobj: BinaryIO, content_type: str = "application/octet-stream") -> str:
    data = fileobj.read()
    return await upload_bytes(key, data, content_type)


async def download_bytes(key: str) -> bytes:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _download_bytes_sync, key)


def _download_bytes_sync(key: str) -> bytes:
    response = _s3_client().get_object(Bucket=settings.storage_bucket, Key=key)
    return response["Body"].read()


async def presign_url(key: str, ttl: int = _PRESIGN_TTL) -> str:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _presign_url_sync, key, ttl)


def _presign_url_sync(key: str, ttl: int) -> str:
    return _s3_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.storage_bucket, "Key": key},
        ExpiresIn=ttl,
    )


async def delete_object(key: str) -> None:
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, lambda: _s3_client().delete_object(Bucket=settings.storage_bucket, Key=key))
