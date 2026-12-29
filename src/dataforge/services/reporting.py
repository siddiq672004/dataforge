from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select

from dataforge.storage.database import AsyncSessionFactory
from dataforge.storage.models import ETLJob, RejectedRecord
from dataforge.storage.repository import get_etl_job, list_etl_jobs


def serialize_job(job: ETLJob) -> dict[str, Any]:
    """Convert an ETL job into a JSON-compatible report."""

    now = datetime.now(UTC)

    is_abandoned = job.error_message is not None and job.error_message.startswith(
        "Abandoned import:"
    )

    if is_abandoned:
        duration = None
    elif job.completed_at is not None:
        duration = max(
            0.0,
            (job.completed_at - job.created_at).total_seconds(),
        )
    elif job.status == "running":
        duration = max(
            0.0,
            (now - job.created_at).total_seconds(),
        )
    else:
        duration = None

    success_rate = (
        round(job.processed_records / job.total_records * 100, 2) if job.total_records > 0 else 0.0
    )

    return {
        "job_id": job.id,
        "source_file": job.source_file,
        "status": job.status,
        "total_records": job.total_records,
        "processed_records": job.processed_records,
        "rejected_records": job.rejected_records,
        "success_rate": success_rate,
        "created_at": job.created_at.isoformat(),
        "completed_at": (job.completed_at.isoformat() if job.completed_at is not None else None),
        "duration_seconds": (round(duration, 3) if duration is not None else None),
        "error_message": job.error_message,
    }


async def get_job_report(job_id: int) -> dict[str, Any] | None:
    """Retrieve a formatted report for one ETL job."""

    async with AsyncSessionFactory() as session:
        job = await get_etl_job(session, job_id)

        if job is None:
            return None

        return serialize_job(job)


async def get_recent_job_reports(
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Retrieve formatted reports for recent ETL jobs."""

    async with AsyncSessionFactory() as session:
        jobs = await list_etl_jobs(
            session,
            limit=limit,
            offset=offset,
        )

        return [serialize_job(job) for job in jobs]


REJECTION_CATEGORIES = {
    "Name is required": "missing_name",
    "Name must not exceed 200 characters": "name_too_long",
    "Email is required": "missing_email",
    "Email must not exceed 320 characters": "email_too_long",
    "Invalid email format": "invalid_email",
    "Phone must not exceed 30 characters": "phone_too_long",
    "Invalid phone number": "invalid_phone",
    "Company must not exceed 200 characters": "company_too_long",
    "Duplicate email in this CSV file": "duplicate_in_file",
    "Email already exists in the database": "duplicate_in_database",
}


async def get_job_quality_report(job_id: int) -> dict[str, Any] | None:
    """Generate a data quality report for one ETL job."""

    async with AsyncSessionFactory() as session:
        job = await get_etl_job(session, job_id)

        if job is None:
            return None

        result = await session.execute(
            select(
                RejectedRecord.error_message,
                func.count(RejectedRecord.id),
            )
            .where(RejectedRecord.job_id == job_id)
            .group_by(RejectedRecord.error_message)
        )

        rejection_counts: Counter[str] = Counter()

        for error_message, record_count in result:
            for reason in error_message.split("; "):
                category = REJECTION_CATEGORIES.get(reason, "other")
                rejection_counts[category] += record_count

        quality_score = (
            round(job.processed_records / job.total_records * 100, 2)
            if job.total_records > 0
            else 0.0
        )

        return {
            "job_id": job.id,
            "total_records": job.total_records,
            "processed_records": job.processed_records,
            "rejected_records": job.rejected_records,
            "quality_score": quality_score,
            "rejection_breakdown": dict(sorted(rejection_counts.items())),
        }


async def get_dashboard_summary() -> dict[str, Any]:
    """Generate system-wide ETL monitoring statistics."""

    async with AsyncSessionFactory() as session:
        result = await session.execute(
            select(
                ETLJob.status,
                func.count(ETLJob.id),
                func.coalesce(func.sum(ETLJob.total_records), 0),
                func.coalesce(func.sum(ETLJob.processed_records), 0),
                func.coalesce(func.sum(ETLJob.rejected_records), 0),
            ).group_by(ETLJob.status)
        )

        status_counts = {
            "running": 0,
            "completed": 0,
            "failed": 0,
            "skipped": 0,
        }

        total_jobs = 0
        total_records = 0
        processed_records = 0
        rejected_records = 0

        for status, count, total, processed, rejected in result:
            status_counts[status] = count

            total_jobs += count
            total_records += total
            processed_records += processed
            rejected_records += rejected

        rejection_rate = (
            round(rejected_records / total_records * 100, 2) if total_records > 0 else 0.0
        )

        return {
            "total_jobs": total_jobs,
            "status_counts": status_counts,
            "total_records": total_records,
            "processed_records": processed_records,
            "rejected_records": rejected_records,
            "rejection_rate": rejection_rate,
        }
