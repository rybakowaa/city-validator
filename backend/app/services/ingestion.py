import hashlib
import ipaddress
import socket
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

import httpx
import boto3
from fastapi import HTTPException
from PIL import Image
from sqlalchemy.orm import Session

from .. import models
from ..config import settings


MAX_IMAGE_BYTES = 12 * 1024 * 1024

IMAGE_CONTENT_TYPES = {
    "avif": "image/avif",
    "bmp": "image/bmp",
    "gif": "image/gif",
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
    "png": "image/png",
    "svg": "image/svg+xml",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "webp": "image/webp",
}


def inspect_image(content: bytes) -> tuple[int | None, int | None, str]:
    if content.lstrip().startswith(b"<svg"):
        return None, None, "svg"
    try:
        with Image.open(BytesIO(content)) as image:
            return image.width, image.height, (image.format or "jpg").lower()
    except Exception:
        # SVG and future codecs can still be retained as evidence.
        return None, None, "bin"


def ensure_public_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HTTPException(status_code=422, detail="source URL must use http or https")
    if settings.allow_private_source_urls or parsed.hostname.lower() in settings.allowed_private_source_host_list:
        return
    try:
        addresses = socket.getaddrinfo(parsed.hostname, None)
        for address in addresses:
            ip = ipaddress.ip_address(address[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise HTTPException(status_code=422, detail="private source URLs are disabled")
    except socket.gaierror:
        raise HTTPException(status_code=422, detail="source hostname cannot be resolved")


def store_bytes(content: bytes) -> tuple[str, str, int | None, int | None, str]:
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="image is larger than 12 MB")
    digest = hashlib.sha256(content).hexdigest()
    width, height, extension = inspect_image(content)
    key = f"evidence/{digest}.{extension}"
    if settings.storage_mode == "s3":
        client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
        )
        client.put_object(
            Bucket=settings.s3_bucket,
            Key=key,
            Body=content,
            ContentType=IMAGE_CONTENT_TYPES.get(extension, "application/octet-stream"),
        )
        return digest, key, width, height, extension
    storage = Path(settings.image_storage_path)
    storage.mkdir(parents=True, exist_ok=True)
    path = storage / f"{digest}.{extension}"
    if not path.exists():
        path.write_bytes(content)
    return digest, str(path), width, height, extension


def read_stored_bytes(storage_key: str) -> bytes:
    if settings.storage_mode == "s3":
        client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
        )
        return client.get_object(Bucket=settings.s3_bucket, Key=storage_key)["Body"].read()
    return Path(storage_key).read_bytes()


def frame_from_bytes(
    db: Session,
    camera: models.Camera,
    content: bytes,
    captured_at: datetime | None = None,
    metadata: dict | None = None,
) -> models.Frame:
    digest, storage_key, width, height, extension = store_bytes(content)
    if settings.storage_mode == "s3":
        image_url = f"{settings.s3_public_url.rstrip('/')}/{settings.s3_bucket}/{storage_key}"
    else:
        image_url = f"{settings.public_api_url}/evidence/{digest}.{extension}"
    frame = models.Frame(
        camera_id=camera.id,
        captured_at=captured_at or datetime.now(timezone.utc),
        image_url=image_url,
        storage_key=storage_key,
        content_sha256=digest,
        width=width,
        height=height,
        source_metadata=metadata or {},
    )
    db.add(frame)
    db.flush()
    return frame


def capture_camera(db: Session, camera: models.Camera) -> models.Frame:
    if not camera.source_url:
        raise HTTPException(status_code=422, detail="camera has no source_url")
    ensure_public_url(camera.source_url)
    try:
        with httpx.Client(timeout=15, follow_redirects=True) as client:
            response = client.get(camera.source_url, headers={"User-Agent": "CityValidator/0.1"})
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"camera source failed: {exc}")
    content_type = response.headers.get("content-type", "").split(";")[0]
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=422, detail=f"source returned {content_type or 'unknown content'}, not an image")
    return frame_from_bytes(db, camera, response.content, metadata={"source": camera.source_url, "content_type": content_type})
