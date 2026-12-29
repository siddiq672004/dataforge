import csv
from pathlib import Path

import pytest
from sqlalchemy import select

from dataforge.pipeline.csv_pipeline import run_csv_import
from dataforge.services import retrying
from dataforge.services.retrying import (
    JobNotFoundError,
    JobNotRetryableError,
    SourceFileNotFoundError,
    retry_etl_job,
)
from dataforge.storage.database import AsyncSessionFactory
from dataforge.storage.models import Customer, ETLJob
from dataforge.storage.repository import create_etl_job


@pytest.mark.asyncio
async def test_retry_rejects_missing_job() -> None:
    with pytest.raises(JobNotFoundError):
        await retry_etl_job(999999)


@pytest.mark.asyncio
async def test_retry_rejects_job_that_is_not_failed() -> None:
    async with AsyncSessionFactory() as session:
        job = await create_etl_job(session, "customers.csv")
        job.status = "completed"

        await session.commit()
        job_id = job.id

    with pytest.raises(JobNotRetryableError):
        await retry_etl_job(job_id)


@pytest.mark.asyncio
async def test_retry_rejects_missing_source_file(
    tmp_path: Path,
) -> None:
    missing_file = tmp_path / "missing.csv"

    async with AsyncSessionFactory() as session:
        job = await create_etl_job(session, str(missing_file))
        job.status = "failed"

        await session.commit()
        job_id = job.id

    with pytest.raises(SourceFileNotFoundError):
        await retry_etl_job(job_id)


@pytest.mark.asyncio
async def test_retry_creates_linked_job_and_runs_pipeline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_file = tmp_path / "customers.csv"
    source_file.write_text(
        "name,email,phone,company\nAlice,alice@example.com,1234567890,Acme\n",
        encoding="utf-8",
    )

    async with AsyncSessionFactory() as session:
        original_job = await create_etl_job(session, str(source_file))
        original_job.status = "failed"
        original_job.error_message = "Previous import failed"

        await session.commit()
        original_job_id = original_job.id

    pipeline_calls: list[tuple[Path, int | None]] = []

    async def fake_run_csv_import(
        file_path: str | Path,
        *,
        existing_job_id: int | None = None,
    ) -> dict:
        pipeline_calls.append((Path(file_path), existing_job_id))

        return {
            "job_id": existing_job_id,
            "status": "completed",
            "total": 1,
            "processed": 1,
            "rejected": 0,
        }

    monkeypatch.setattr(
        retrying,
        "run_csv_import",
        fake_run_csv_import,
    )

    result = await retry_etl_job(original_job_id)

    assert result["status"] == "completed"
    assert len(pipeline_calls) == 1

    pipeline_file, retry_job_id = pipeline_calls[0]

    assert pipeline_file == source_file
    assert retry_job_id is not None
    assert retry_job_id != original_job_id

    async with AsyncSessionFactory() as session:
        original = await session.get(ETLJob, original_job_id)
        retry_job = await session.get(ETLJob, retry_job_id)

        assert original is not None
        assert retry_job is not None

        assert original.status == "failed"
        assert original.error_message == "Previous import failed"

        assert retry_job.parent_job_id == original_job_id
        assert retry_job.status == "running"
        assert retry_job.source_file == str(source_file)


@pytest.mark.asyncio
async def test_failed_import_can_be_retried_successfully(
    tmp_path: Path,
) -> None:
    source_file = tmp_path / "customers.csv"

    source_file.write_text(
        'name,email,phone,company\nAlice,"alice@example.com,1234567890,Acme\n',
        encoding="utf-8",
    )

    with pytest.raises(csv.Error):
        await run_csv_import(source_file)

    async with AsyncSessionFactory() as session:
        original_job = await session.scalar(
            select(ETLJob).where(
                ETLJob.source_file == str(source_file),
            )
        )

        assert original_job is not None
        assert original_job.status == "failed"

        original_job_id = original_job.id
        original_error = original_job.error_message

    source_file.write_text(
        "name,email,phone,company\nAlice,alice@example.com,1234567890,Acme\n",
        encoding="utf-8",
    )

    result = await retry_etl_job(original_job_id)

    assert result["status"] == "completed"
    assert result["processed"] == 1
    assert result["rejected"] == 0

    async with AsyncSessionFactory() as session:
        original = await session.get(ETLJob, original_job_id)

        retry_job = await session.scalar(
            select(ETLJob).where(
                ETLJob.parent_job_id == original_job_id,
            )
        )

        assert original is not None
        assert retry_job is not None

        assert original.status == "failed"
        assert original.error_message == original_error

        assert retry_job.id == result["job_id"]
        assert retry_job.status == "completed"
        assert retry_job.parent_job_id == original_job_id
        assert retry_job.processed_records == 1

        customer = await session.scalar(
            select(Customer).where(
                Customer.email == "alice@example.com",
            )
        )

        assert customer is not None
        assert customer.source_job_id == retry_job.id
