import hashlib
from pathlib import Path


def calculate_file_hash(file_path: str | Path) -> str:
    """Calculate a SHA-256 checksum without loading the entire file."""

    path = Path(file_path)
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()
