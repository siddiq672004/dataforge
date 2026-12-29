from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text

from dataforge.storage.database import engine


@asynccontextmanager
async def file_import_lock(file_hash: str) -> AsyncIterator[None]:
    """Serialize imports of files with identical SHA-256 checksums."""

    lock_id = int.from_bytes(
        bytes.fromhex(file_hash[:16]),
        byteorder="big",
        signed=True,
    )

    async with engine.connect() as connection:
        await connection.execute(
            text("SELECT pg_advisory_lock(:lock_id)"),
            {"lock_id": lock_id},
        )

        try:
            yield
        finally:
            await connection.execute(
                text("SELECT pg_advisory_unlock(:lock_id)"),
                {"lock_id": lock_id},
            )
