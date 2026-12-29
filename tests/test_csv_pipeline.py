import asyncio

import pytest
from sqlalchemy import select

from dataforge.pipeline.csv_pipeline import run_csv_import
from dataforge.storage.database import AsyncSessionFactory
from dataforge.storage.models import Customer, ETLJob, RejectedRecord

SAMPLE_CSV = """name,email,phone,company
Alice Smith,alice@example.com,9876543210,Acme
Bob Jones,bob@example.com,9876543211,Globex
Charlie Brown,invalid-email,9876543212,Initech
David Miller,david@example.com,9876543213,Acme
Alice Duplicate,alice@example.com,9876543214,Acme
,missingname@example.com,9876543215,Globex
"""


async def get_job(job_id: int) -> ETLJob:
    async with AsyncSessionFactory() as session:
        job = await session.get(ETLJob, job_id)

        assert job is not None
        return job


@pytest.mark.asyncio
async def test_first_import_inserts_valid_customers(tmp_path):
    csv_file = tmp_path / "customers.csv"
    csv_file.write_text(SAMPLE_CSV, encoding="utf-8")

    result = await run_csv_import(csv_file)

    assert result["status"] == "completed"
    assert result["total"] == 6
    assert result["processed"] == 3
    assert result["rejected"] == 3

    async with AsyncSessionFactory() as session:
        customers = (await session.scalars(select(Customer))).all()
        rejected = (await session.scalars(select(RejectedRecord))).all()

        assert len(customers) == 3
        assert len(rejected) == 3

        assert {customer.email for customer in customers} == {
            "alice@example.com",
            "bob@example.com",
            "david@example.com",
        }

        assert {record.row_number for record in rejected} == {4, 6, 7}

        job = await session.get(ETLJob, result["job_id"])
        assert job is not None
        assert job.status == "completed"


@pytest.mark.asyncio
async def test_second_import_skips_identical_file(tmp_path):
    csv_file = tmp_path / "customers.csv"
    csv_file.write_text(SAMPLE_CSV, encoding="utf-8")

    first_result = await run_csv_import(csv_file)
    second_result = await run_csv_import(csv_file)

    assert first_result["status"] == "completed"
    assert first_result["processed"] == 3

    assert second_result["status"] == "skipped"
    assert second_result["total"] == 0
    assert second_result["processed"] == 0
    assert second_result["rejected"] == 0


@pytest.mark.asyncio
async def test_changed_file_rejects_existing_customers(tmp_path):
    first_file = tmp_path / "customers_first.csv"
    second_file = tmp_path / "customers_second.csv"

    first_file.write_text(SAMPLE_CSV, encoding="utf-8")
    changed_csv = SAMPLE_CSV + "\n"
    second_file.write_text(changed_csv, encoding="utf-8")

    first_result = await run_csv_import(first_file)
    second_result = await run_csv_import(second_file)

    assert first_result["processed"] == 3

    assert second_result["status"] == "completed"
    assert second_result["processed"] == 0
    assert second_result["rejected"] == 6


@pytest.mark.asyncio
async def test_malformed_csv_marks_job_failed(tmp_path):
    csv_file = tmp_path / "malformed.csv"

    csv_file.write_text(
        "name,email\nAlice,alice@example.com,unexpected-column\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        await run_csv_import(csv_file)

    async with AsyncSessionFactory() as session:
        jobs = (await session.scalars(select(ETLJob))).all()

        assert len(jobs) == 1
        assert jobs[0].status == "failed"


@pytest.mark.asyncio
async def test_failed_import_does_not_prevent_retry(tmp_path):
    csv_file = tmp_path / "customers.csv"

    malformed_csv = "name,email\nAlice,alice@example.com,extra\n"
    csv_file.write_text(malformed_csv, encoding="utf-8")

    with pytest.raises(ValueError):
        await run_csv_import(csv_file)

    with pytest.raises(ValueError):
        await run_csv_import(csv_file)

    from sqlalchemy import select

    from dataforge.storage.database import AsyncSessionFactory
    from dataforge.storage.models import ETLJob

    async with AsyncSessionFactory() as session:
        result = await session.scalars(select(ETLJob).order_by(ETLJob.id))
        jobs = list(result.all())

    assert len(jobs) == 2
    assert all(job.status == "failed" for job in jobs)
    assert jobs[0].file_hash == jobs[1].file_hash


@pytest.mark.asyncio
async def test_partial_batch_failure_rolls_back_job_records(
    tmp_path,
    monkeypatch,
):
    from dataforge.config import settings

    monkeypatch.setattr(settings, "batch_size", 2)

    csv_file = tmp_path / "partial_failure.csv"
    csv_file.write_text(
        "name,email\n"
        "Alice,alice@example.com\n"
        "Bob,bob@example.com\n"
        "Charlie,charlie@example.com,unexpected\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        await run_csv_import(csv_file)

    async with AsyncSessionFactory() as session:
        customers = (await session.scalars(select(Customer))).all()
        rejected = (await session.scalars(select(RejectedRecord))).all()
        jobs = (await session.scalars(select(ETLJob))).all()

        assert len(customers) == 0

        assert len(rejected) == 0

        assert len(jobs) == 1
        assert jobs[0].status == "failed"
        assert jobs[0].file_hash is not None
        assert jobs[0].error_message is not None


@pytest.mark.asyncio
async def test_concurrent_identical_imports_process_file_only_once(tmp_path):
    csv_file = tmp_path / "concurrent_import.csv"
    csv_file.write_text(
        "name,email\nAlice,alice@example.com\nBob,bob@example.com\n",
        encoding="utf-8",
    )

    results = await asyncio.gather(
        run_csv_import(csv_file),
        run_csv_import(csv_file),
    )

    statuses = sorted(result["status"] for result in results)

    assert statuses == ["completed", "skipped"]

    async with AsyncSessionFactory() as session:
        customers = (await session.scalars(select(Customer))).all()
        jobs = (await session.scalars(select(ETLJob))).all()

        assert len(customers) == 2
        assert len(jobs) == 2
        assert sum(job.status == "completed" for job in jobs) == 1
        assert sum(job.status == "skipped" for job in jobs) == 1
