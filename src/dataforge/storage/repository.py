from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from dataforge.storage.models import Customer, ETLJob, RejectedRecord


async def create_etl_job(
    session: AsyncSession,
    source_file: str,
) -> ETLJob:
    job = ETLJob(
        source_file=source_file,
        status="running",
    )

    session.add(job)
    await session.flush()

    return job


async def create_retry_etl_job(
    session: AsyncSession,
    original_job: ETLJob,
) -> ETLJob:
    """Create a new ETL job linked to the original job."""

    retry_job = ETLJob(
        source_file=original_job.source_file,
        status="running",
        parent_job_id=original_job.id,
    )

    session.add(retry_job)
    await session.flush()

    return retry_job


async def insert_customers(
    session: AsyncSession,
    job_id: int,
    records: list[dict[str, Any]],
) -> set[str]:
    if not records:
        return set()

    customer_records = [
        {
            **record,
            "source_job_id": job_id,
        }
        for record in records
    ]

    statement = (
        pg_insert(Customer)
        .values(customer_records)
        .on_conflict_do_nothing(index_elements=[Customer.email])
        .returning(Customer.email)
    )

    result = await session.execute(statement)
    return set(result.scalars().all())


async def insert_rejected_records(
    session: AsyncSession,
    job_id: int,
    source_file: str,
    records: list[dict[str, Any]],
) -> int:
    if not records:
        return 0

    rejected = [
        {
            "job_id": job_id,
            "source_file": source_file,
            "row_number": record["row_number"],
            "raw_data": record["raw_data"],
            "error_message": record["error_message"],
        }
        for record in records
    ]

    await session.execute(insert(RejectedRecord), rejected)

    return len(rejected)


def update_job_counts(
    session: AsyncSession,
    job: ETLJob,
    total: int,
    processed: int,
    rejected: int,
    status: str,
) -> None:
    job.total_records = total
    job.processed_records = processed
    job.rejected_records = rejected
    job.status = status


async def rollback_failed_job_records(
    session: AsyncSession,
    job_id: int,
) -> None:
    """Delete customer and rejected records created by a failed ETL job."""
    from sqlalchemy import delete

    await session.execute(delete(RejectedRecord).where(RejectedRecord.job_id == job_id))

    await session.execute(delete(Customer).where(Customer.source_job_id == job_id))


async def get_etl_job(
    session: AsyncSession,
    job_id: int,
) -> ETLJob | None:
    """Retrieve one ETL job by its ID."""

    return await session.get(ETLJob, job_id)


async def list_etl_jobs(
    session: AsyncSession,
    limit: int = 20,
    offset: int = 0,
) -> list[ETLJob]:
    """Retrieve ETL jobs, newest first, with pagination."""

    if limit <= 0:
        raise ValueError("limit must be greater than zero")

    if offset < 0:
        raise ValueError("offset cannot be negative")

    statement = (
        select(ETLJob)
        .order_by(ETLJob.created_at.desc(), ETLJob.id.desc())
        .limit(limit)
        .offset(offset)
    )

    result = await session.scalars(statement)

    return list(result.all())


async def list_rejected_records(
    session: AsyncSession,
    job_id: int,
) -> list[RejectedRecord]:
    """Retrieve rejected records for one ETL job, in CSV row order."""

    statement = (
        select(RejectedRecord)
        .where(RejectedRecord.job_id == job_id)
        .order_by(RejectedRecord.row_number, RejectedRecord.id)
    )

    result = await session.scalars(statement)

    return list(result.all())


async def update_job_source_file(
    session: AsyncSession,
    job_id: int,
    source_file: str,
) -> bool:
    """Update the source file path for an existing ETL job."""

    job = await session.get(ETLJob, job_id)

    if job is None:
        return False

    job.source_file = source_file
    return True
