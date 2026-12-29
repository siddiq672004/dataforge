from pathlib import Path
from typing import Any

from dataforge.pipeline.csv_pipeline import run_csv_import
from dataforge.storage.database import AsyncSessionFactory
from dataforge.storage.repository import (
    create_retry_etl_job,
    get_etl_job,
)


class JobNotFoundError(Exception):
    """Raised when the requested ETL job does not exist."""


class JobNotRetryableError(Exception):
    """Raised when an ETL job is not in the failed state."""


class SourceFileNotFoundError(Exception):
    """Raised when the original CSV file is unavailable."""


async def retry_etl_job(job_id: int) -> dict[str, Any]:
    """Retry a failed ETL job using its original CSV file."""

    async with AsyncSessionFactory.begin() as session:
        original_job = await get_etl_job(session, job_id)

        if original_job is None:
            raise JobNotFoundError(f"ETL job {job_id} not found")

        if original_job.status != "failed":
            raise JobNotRetryableError(
                f"ETL job {job_id} cannot be retried because its status is '{original_job.status}'"
            )

        source_path = Path(original_job.source_file)

        if not source_path.is_file():
            raise SourceFileNotFoundError(f"Source CSV file is unavailable: {source_path}")

        retry_job = await create_retry_etl_job(session, original_job)
        retry_job_id = retry_job.id

    return await run_csv_import(
        source_path,
        existing_job_id=retry_job_id,
    )
