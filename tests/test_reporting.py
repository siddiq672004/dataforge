from datetime import UTC, datetime

import pytest

from dataforge.services.reporting import (
    get_job_quality_report,
    get_job_report,
    get_recent_job_reports,
)
from dataforge.storage.database import AsyncSessionFactory
from dataforge.storage.models import RejectedRecord
from dataforge.storage.repository import create_etl_job


@pytest.mark.asyncio
async def test_get_job_report_returns_job_details() -> None:
    async with AsyncSessionFactory() as session:
        job = await create_etl_job(session, "customers.csv")
        job.total_records = 10
        job.processed_records = 8
        job.rejected_records = 2
        job.status = "completed"

        await session.commit()
        job_id = job.id

    report = await get_job_report(job_id)

    assert report is not None
    assert report["source_file"] == "customers.csv"
    assert report["status"] == "completed"
    assert report["total_records"] == 10
    assert report["processed_records"] == 8
    assert report["rejected_records"] == 2
    assert report["success_rate"] == 80.0


@pytest.mark.asyncio
async def test_get_job_report_returns_none_for_missing_job() -> None:
    report = await get_job_report(999999)

    assert report is None


@pytest.mark.asyncio
async def test_get_recent_job_reports_returns_jobs() -> None:
    async with AsyncSessionFactory() as session:
        await create_etl_job(session, "first.csv")
        await create_etl_job(session, "second.csv")
        await session.commit()

    reports = await get_recent_job_reports(limit=10)

    assert len(reports) == 2
    assert all("job_id" in report for report in reports)
    assert all("duration_seconds" in report for report in reports)


@pytest.mark.asyncio
async def test_quality_report_counts_rejection_categories() -> None:
    async with AsyncSessionFactory() as session:
        job = await create_etl_job(session, "quality.csv")
        job.total_records = 5
        job.processed_records = 2
        job.rejected_records = 3
        job.status = "completed"

        session.add_all(
            [
                RejectedRecord(
                    job_id=job.id,
                    source_file="quality.csv",
                    row_number=2,
                    raw_data={"name": "", "email": ""},
                    error_message="Name is required; Email is required",
                ),
                RejectedRecord(
                    job_id=job.id,
                    source_file="quality.csv",
                    row_number=3,
                    raw_data={"name": "John", "email": "invalid"},
                    error_message="Invalid email format",
                ),
                RejectedRecord(
                    job_id=job.id,
                    source_file="quality.csv",
                    row_number=4,
                    raw_data={"name": "Jane", "email": "duplicate@example.com"},
                    error_message="Duplicate email in this CSV file",
                ),
            ]
        )

        await session.commit()
        job_id = job.id

    report = await get_job_quality_report(job_id)

    assert report is not None
    assert report["total_records"] == 5
    assert report["processed_records"] == 2
    assert report["rejected_records"] == 3
    assert report["quality_score"] == 40.0
    assert report["rejection_breakdown"] == {
        "duplicate_in_file": 1,
        "invalid_email": 1,
        "missing_email": 1,
        "missing_name": 1,
    }


@pytest.mark.asyncio
async def test_quality_report_returns_none_for_missing_job() -> None:
    report = await get_job_quality_report(999999)

    assert report is None


@pytest.mark.asyncio
async def test_quality_report_handles_job_without_rejections() -> None:
    async with AsyncSessionFactory() as session:
        job = await create_etl_job(session, "clean.csv")
        job.total_records = 10
        job.processed_records = 10
        job.rejected_records = 0
        job.status = "completed"

        await session.commit()
        job_id = job.id

    report = await get_job_quality_report(job_id)

    assert report is not None
    assert report["quality_score"] == 100.0
    assert report["rejection_breakdown"] == {}


@pytest.mark.asyncio
async def test_dashboard_summary_returns_zero_for_empty_database() -> None:
    from dataforge.services.reporting import get_dashboard_summary

    summary = await get_dashboard_summary()

    assert summary == {
        "total_jobs": 0,
        "status_counts": {
            "running": 0,
            "completed": 0,
            "failed": 0,
            "skipped": 0,
        },
        "total_records": 0,
        "processed_records": 0,
        "rejected_records": 0,
        "rejection_rate": 0.0,
    }


@pytest.mark.asyncio
async def test_dashboard_summary_aggregates_jobs() -> None:
    from dataforge.services.reporting import get_dashboard_summary

    async with AsyncSessionFactory() as session:
        completed = await create_etl_job(session, "customers.csv")
        completed.status = "completed"
        completed.total_records = 100
        completed.processed_records = 90
        completed.rejected_records = 10

        failed = await create_etl_job(session, "failed.csv")
        failed.status = "failed"

        await create_etl_job(session, "running.csv")

        skipped = await create_etl_job(session, "duplicate.csv")
        skipped.status = "skipped"

        await session.commit()

    summary = await get_dashboard_summary()

    assert summary["total_jobs"] == 4
    assert summary["status_counts"] == {
        "running": 1,
        "completed": 1,
        "failed": 1,
        "skipped": 1,
    }
    assert summary["total_records"] == 100
    assert summary["processed_records"] == 90
    assert summary["rejected_records"] == 10
    assert summary["rejection_rate"] == 10.0


@pytest.mark.asyncio
async def test_completed_job_without_timestamp_has_unknown_duration() -> None:
    async with AsyncSessionFactory() as session:
        job = await create_etl_job(session, "customers.csv")

        job.status = "completed"
        job.total_records = 10
        job.processed_records = 8
        job.rejected_records = 2

        await session.commit()

        job_id = job.id

    report = await get_job_report(job_id)

    assert report is not None
    assert report["status"] == "completed"
    assert report["duration_seconds"] is None
    assert report["success_rate"] == 80.0
    assert report["completed_at"] is None


@pytest.mark.asyncio
async def test_abandoned_job_has_unknown_duration() -> None:
    async with AsyncSessionFactory() as session:
        job = await create_etl_job(session, "abandoned.csv")

        job.status = "failed"
        job.created_at = datetime(2026, 12, 29, 4, 0, tzinfo=UTC)
        job.completed_at = datetime(2026, 12, 29, 4, 15, tzinfo=UTC)
        job.error_message = (
            "Abandoned import: original source file is missing; "
            "partial records were rolled back during cleanup."
        )

        await session.commit()
        job_id = job.id

    report = await get_job_report(job_id)

    assert report is not None
    assert report["status"] == "failed"
    assert report["completed_at"] is not None
    assert report["duration_seconds"] is None


@pytest.mark.asyncio
async def test_normal_completed_job_reports_duration() -> None:
    async with AsyncSessionFactory() as session:
        job = await create_etl_job(session, "normal.csv")

        job.status = "completed"
        job.created_at = datetime(2026, 12, 29, 4, 0, tzinfo=UTC)
        job.completed_at = datetime(2026, 12, 29, 4, 0, 12, 500000, tzinfo=UTC)

        await session.commit()
        job_id = job.id

    report = await get_job_report(job_id)

    assert report is not None
    assert report["duration_seconds"] == 12.5
