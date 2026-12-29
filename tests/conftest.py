import os

# Set this before importing DataForge's database modules.
os.environ["DATABASE_URL"] = (
    "postgresql+psycopg://postgres:postgres@localhost:5433/dataforge_test_db"
)

import pytest_asyncio

from dataforge.storage.database import engine
from dataforge.storage.models import Base


@pytest_asyncio.fixture(autouse=True)
async def prepare_test_database():
    """Create a clean database schema for every test."""
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)

    yield

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
