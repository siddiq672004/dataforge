import pytest

from dataforge.storage.database import AsyncSessionFactory
from dataforge.storage.models import ETLJob
from dataforge.storage.repository import (
    create_retry_etl_job,
    get_etl_job,
    list_etl_jobs,
    update_job_source_file,
)


@pytest.mark.asyncio
async def test_get_etl_job_returns_existing_job():
    async with AsyncSessionFactory.begin() as session:
        job = ETLJob(
            source_file="customers.csv",
            status="completed",
        )
        session.add(job)
        await session.flush()
        job_id = job.id

    async with AsyncSessionFactory() as session:
        result = await get_etl_job(session, job_id)

        assert result is not None
        assert result.id == job_id
        assert result.source_file == "customers.csv"


@pytest.mark.asyncio
async def test_get_etl_job_returns_none_for_missing_job():
    async with AsyncSessionFactory() as session:
        result = await get_etl_job(session, 999999)

        assert result is None


@pytest.mark.asyncio
async def test_list_etl_jobs_returns_newest_first():
    async with AsyncSessionFactory.begin() as session:
        first = ETLJob(source_file="first.csv", status="completed")
        second = ETLJob(source_file="second.csv", status="completed")

        session.add_all([first, second])
        await session.flush()

        first_id = first.id
        second_id = second.id

    async with AsyncSessionFactory() as session:
        jobs = await list_etl_jobs(session)

        assert len(jobs) == 2
        assert jobs[0].id == second_id
        assert jobs[1].id == first_id


@pytest.mark.asyncio
async def test_list_etl_jobs_supports_limit_and_offset():
    async with AsyncSessionFactory.begin() as session:
        session.add_all(
            [
                ETLJob(source_file="first.csv", status="completed"),
                ETLJob(source_file="second.csv", status="completed"),
                ETLJob(source_file="third.csv", status="completed"),
            ]
        )

    async with AsyncSessionFactory() as session:
        jobs = await list_etl_jobs(session, limit=1, offset=1)

        assert len(jobs) == 1
        assert jobs[0].source_file == "second.csv"


@pytest.mark.asyncio
async def test_list_etl_jobs_rejects_invalid_limit():
    async with AsyncSessionFactory() as session:
        with pytest.raises(ValueError, match="limit"):
            await list_etl_jobs(session, limit=0)


@pytest.mark.asyncio
async def test_list_etl_jobs_rejects_negative_offset():
    async with AsyncSessionFactory() as session:
        with pytest.raises(ValueError, match="offset"):
            await list_etl_jobs(session, offset=-1)


@pytest.mark.asyncio
async def test_create_retry_etl_job_links_to_original():
    async with AsyncSessionFactory.begin() as session:
        original = ETLJob(
            source_file="customers.csv",
            status="failed",
            error_message="Invalid CSV format",
        )
        session.add(original)
        await session.flush()

        original_id = original.id

        retry = await create_retry_etl_job(session, original)

        assert retry.id is not None
        assert retry.source_file == original.source_file
        assert retry.status == "running"
        assert retry.parent_job_id == original_id


@pytest.mark.asyncio
async def test_create_retry_etl_job_does_not_modify_original():
    async with AsyncSessionFactory.begin() as session:
        original = ETLJob(
            source_file="customers.csv",
            status="failed",
            error_message="Invalid CSV format",
        )
        session.add(original)
        await session.flush()

        original_id = original.id

        await create_retry_etl_job(session, original)

        assert original.id == original_id
        assert original.status == "failed"
        assert original.error_message == "Invalid CSV format"


@pytest.mark.asyncio
async def test_update_job_source_file_changes_path():
    async with AsyncSessionFactory.begin() as session:
        job = ETLJob(
            source_file="data/uploads/temporary/test.csv",
            status="failed",
        )
        session.add(job)
        await session.flush()

        job_id = job.id

        updated = await update_job_source_file(
            session,
            job_id,
            "data/uploads/failed/test.csv",
        )

        assert updated is True
        assert job.source_file == "data/uploads/failed/test.csv"


@pytest.mark.asyncio
async def test_update_job_source_file_returns_false_for_missing_job():
    async with AsyncSessionFactory.begin() as session:
        updated = await update_job_source_file(
            session,
            999999,
            "data/uploads/failed/test.csv",
        )

        assert updated is False
