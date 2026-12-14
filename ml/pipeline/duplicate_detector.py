"""SHA-256 duplicate detection for single and bulk resume uploads."""
import hashlib
from pathlib import Path
from typing import BinaryIO, Union


def compute_sha256_bytes(data: bytes) -> str:
    """Compute SHA-256 hex digest from raw bytes."""
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(file_obj: Union[str, Path, BinaryIO]) -> str:
    """Compute SHA-256 hex digest from a file path or binary file-like object."""
    hasher = hashlib.sha256()
    if isinstance(file_obj, (str, Path)):
        with open(file_obj, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    pos = file_obj.tell() if hasattr(file_obj, "tell") else None
    if hasattr(file_obj, "seek"):
        file_obj.seek(0)
    for chunk in iter(lambda: file_obj.read(65536), b""):
        hasher.update(chunk)
    if pos is not None and hasattr(file_obj, "seek"):
        file_obj.seek(pos)
    return hasher.hexdigest()
