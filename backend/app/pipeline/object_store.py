"""Content-addressed, write-once object store. Local filesystem in development; the interface maps
directly to an S3-compatible bucket (key = path) for deployment."""
import hashlib
from pathlib import Path

from app.config import get_settings


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def put_immutable(prefix: str, data: bytes, suffix: str = "") -> tuple[str, str]:
    """Store bytes under prefix/<sha256><suffix>. Never overwrites differing content. Returns (key, checksum)."""
    digest = sha256(data)
    key = f"{prefix.strip('/')}/{digest}{suffix}"
    path = _path(key)
    if path.exists():
        if sha256(path.read_bytes()) != digest:
            raise RuntimeError(f"Object store integrity failure at {key}")
        return key, digest
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    path.chmod(0o444)
    return key, digest


def get(key: str) -> bytes:
    return _path(key).read_bytes()


def exists(key: str) -> bool:
    return _path(key).exists()


def _path(key: str) -> Path:
    root = get_settings().object_store_dir
    p = (root / key).resolve()
    if root.resolve() not in p.parents:
        raise ValueError("invalid object key")
    return p
