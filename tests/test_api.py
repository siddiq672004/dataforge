import csv
import json

from fastapi.testclient import TestClient

from dataforge.api.main import UPLOAD_DIRECTORY, app

client = TestClient(app)


def test_health_check() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_list_jobs_returns_empty_list() -> None:
    response = client.get("/jobs")

    assert response.status_code == 200
    assert response.json() == []


def test_list_jobs_rejects_invalid_limit() -> None:
    response = client.get("/jobs?limit=0")

    assert response.status_code == 400
    assert response.json()["detail"] == "Limit must be between 1 and 100."


def test_list_jobs_rejects_limit_over_100() -> None:
    response = client.get("/jobs?limit=101")

    assert response.status_code == 400


def test_list_jobs_rejects_negative_offset() -> None:
    response = client.get("/jobs?offset=-1")

    assert response.status_code == 400


def test_get_job_returns_404_for_missing_job() -> None:
    response = client.get("/jobs/999999")

    assert response.status_code == 404
    assert response.json()["detail"] == "ETL job not found."


def test_get_job_rejects_non_positive_id() -> None:
    response = client.get("/jobs/0")

    assert response.status_code == 400


from dataforge.storage.database import AsyncSessionFactory
from dataforge.storage.repository import (
    create_etl_job,
    insert_rejected_records,
)


def test_get_job_returns_existing_job() -> None:
    import asyncio

    async def create_job() -> int:
        async with AsyncSessionFactory() as session:
            job = await create_etl_job(session, "api_test.csv")
            job.total_records = 10
            job.processed_records = 8
            job.rejected_records = 2
            job.status = "completed"

            await session.commit()
            return job.id

    job_id = asyncio.run(create_job())

    response = client.get(f"/jobs/{job_id}")

    assert response.status_code == 200
    assert response.json()["source_file"] == "api_test.csv"
    assert response.json()["status"] == "completed"
    assert response.json()["success_rate"] == 80.0


def test_upload_csv_success() -> None:
    csv_content = "name,email,phone,company\nAlice,alice@example.com,1234567890,Acme\n"

    response = client.post(
        "/jobs",
        files={"file": ("customers.csv", csv_content, "text/csv")},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"


def test_upload_rejects_non_csv_file() -> None:
    response = client.post(
        "/jobs",
        files={"file": ("customers.txt", "some text", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Only CSV files are accepted."


def test_upload_rejects_oversized_file(tmp_path, monkeypatch) -> None:
    from dataforge.api import main

    upload_directory = tmp_path / "uploads"
    monkeypatch.setattr(main, "UPLOAD_DIRECTORY", upload_directory)

    oversized_content = b"a" * (main.MAX_UPLOAD_SIZE + 1)

    response = client.post(
        "/jobs",
        files={
            "file": (
                "large.csv",
                oversized_content,
                "text/csv",
            )
        },
    )

    assert response.status_code == 413
    assert response.json()["detail"] == ("File exceeds the 10 MB upload limit.")

    assert list(upload_directory.iterdir()) == []


def test_upload_removes_temporary_file() -> None:
    csv_content = "name,email,phone,company\nAlice,alice@example.com,1234567890,Acme\n"

    existing_files = set(UPLOAD_DIRECTORY.glob("*.csv"))

    response = client.post(
        "/jobs",
        files={"file": ("customers.csv", csv_content, "text/csv")},
    )

    assert response.status_code == 200

    remaining_files = set(UPLOAD_DIRECTORY.glob("*.csv"))

    assert remaining_files == existing_files


def test_upload_retains_file_when_import_fails(monkeypatch) -> None:
    from dataforge.api import main

    async def failing_import(file_path):
        raise ValueError("Simulated import failure")

    monkeypatch.setattr(main, "run_csv_import", failing_import)

    UPLOAD_DIRECTORY.mkdir(parents=True, exist_ok=True)
    existing_files = set(UPLOAD_DIRECTORY.glob("*.csv"))

    csv_content = "name,email,phone,company\nAlice,alice@example.com,1234567890,Acme\n"

    try:
        client.post(
            "/jobs",
            files={"file": ("customers.csv", csv_content, "text/csv")},
        )
    except ValueError:
        pass

    new_files = set(UPLOAD_DIRECTORY.glob("*.csv")) - existing_files

    assert len(new_files) == 1

    retained_file = new_files.pop()
    assert retained_file.read_text(encoding="utf-8") == csv_content

    retained_file.unlink()


def test_get_job_quality_returns_report() -> None:
    import asyncio

    async def create_job() -> int:
        async with AsyncSessionFactory() as session:
            job = await create_etl_job(session, "quality_api.csv")
            job.total_records = 10
            job.processed_records = 8
            job.rejected_records = 2
            job.status = "completed"

            await session.commit()
            return job.id

    job_id = asyncio.run(create_job())

    response = client.get(f"/jobs/{job_id}/quality")

    assert response.status_code == 200
    assert response.json()["job_id"] == job_id
    assert response.json()["total_records"] == 10
    assert response.json()["processed_records"] == 8
    assert response.json()["rejected_records"] == 2
    assert response.json()["quality_score"] == 80.0
    assert response.json()["rejection_breakdown"] == {}


def test_get_job_quality_returns_404_for_missing_job() -> None:
    response = client.get("/jobs/999999/quality")

    assert response.status_code == 404
    assert response.json()["detail"] == "ETL job not found."


def test_get_job_quality_rejects_non_positive_id() -> None:
    response = client.get("/jobs/0/quality")

    assert response.status_code == 400
    assert response.json()["detail"] == "Job ID must be a positive integer."


def test_download_rejected_records_returns_csv() -> None:
    import asyncio

    async def create_job_with_rejections() -> int:
        async with AsyncSessionFactory() as session:
            job = await create_etl_job(session, "rejected_test.csv")

            job.status = "completed"
            job.total_records = 2
            job.processed_records = 1
            job.rejected_records = 1

            await insert_rejected_records(
                session,
                job.id,
                job.source_file,
                [
                    {
                        "row_number": 2,
                        "raw_data": {
                            "name": "Bob",
                            "email": "invalid-email",
                        },
                        "error_message": "Invalid email format",
                    }
                ],
            )

            await session.commit()
            return job.id

    job_id = asyncio.run(create_job_with_rejections())

    response = client.get(f"/jobs/{job_id}/rejected.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert f'filename="job_{job_id}_rejected.csv"' in response.headers["content-disposition"]

    rows = list(csv.DictReader(response.text.splitlines()))

    assert len(rows) == 1
    assert rows[0]["row_number"] == "2"
    assert json.loads(rows[0]["raw_data"]) == {
        "name": "Bob",
        "email": "invalid-email",
    }
    assert rows[0]["error_message"] == "Invalid email format"


def test_download_rejected_records_returns_headers_when_empty() -> None:
    import asyncio

    async def create_job() -> int:
        async with AsyncSessionFactory() as session:
            job = await create_etl_job(session, "no_rejections.csv")
            job.status = "completed"

            await session.commit()
            return job.id

    job_id = asyncio.run(create_job())

    response = client.get(f"/jobs/{job_id}/rejected.csv")

    assert response.status_code == 200
    assert response.text.strip() == ("row_number,raw_data,error_message,source_file")


def test_download_rejected_records_returns_404_for_missing_job() -> None:
    response = client.get("/jobs/999999/rejected.csv")

    assert response.status_code == 404
    assert response.json()["detail"] == "ETL job not found."


def test_retry_job_returns_retry_result(monkeypatch) -> None:
    from dataforge.api import main

    async def fake_retry(job_id: int) -> dict:
        return {
            "job_id": 25,
            "status": "completed",
            "total": 10,
            "processed": 9,
            "rejected": 1,
        }

    monkeypatch.setattr(main, "retry_etl_job", fake_retry)

    response = client.post("/jobs/10/retry")

    assert response.status_code == 200
    assert response.json() == {
        "job_id": 25,
        "status": "completed",
        "total": 10,
        "processed": 9,
        "rejected": 1,
    }


def test_retry_job_returns_404_for_missing_job() -> None:
    response = client.post("/jobs/999999/retry")

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_retry_job_returns_409_for_non_failed_job() -> None:
    import asyncio

    async def create_job() -> int:
        async with AsyncSessionFactory() as session:
            job = await create_etl_job(session, "completed.csv")
            job.status = "completed"

            await session.commit()
            return job.id

    job_id = asyncio.run(create_job())

    response = client.post(f"/jobs/{job_id}/retry")

    assert response.status_code == 409
    assert "cannot be retried" in response.json()["detail"]


def test_retry_job_returns_409_when_source_file_is_missing(
    tmp_path,
) -> None:
    import asyncio

    missing_file = tmp_path / "missing.csv"

    async def create_failed_job() -> int:
        async with AsyncSessionFactory() as session:
            job = await create_etl_job(session, str(missing_file))
            job.status = "failed"

            await session.commit()
            return job.id

    job_id = asyncio.run(create_failed_job())

    response = client.post(f"/jobs/{job_id}/retry")

    assert response.status_code == 409
    assert "unavailable" in response.json()["detail"].lower()


def test_retry_job_rejects_non_positive_id() -> None:
    response = client.post("/jobs/0/retry")

    assert response.status_code == 400
    assert response.json()["detail"] == "Job ID must be a positive integer."


def test_failed_upload_can_be_retried_through_api(tmp_path, monkeypatch) -> None:
    import asyncio
    import csv

    import pytest
    from sqlalchemy import select

    from dataforge.api import main
    from dataforge.storage.models import Customer, ETLJob

    upload_directory = tmp_path / "uploads"
    monkeypatch.setattr(main, "UPLOAD_DIRECTORY", upload_directory)

    invalid_csv = 'name,email,phone,company\nAlice,"alice@example.com,1234567890,Acme\n'

    with pytest.raises(csv.Error):
        client.post(
            "/jobs",
            files={
                "file": (
                    "customers.csv",
                    invalid_csv,
                    "text/csv",
                )
            },
        )

    async def get_failed_job() -> tuple[int, str]:
        async with AsyncSessionFactory() as session:
            job = await session.scalar(select(ETLJob).where(ETLJob.status == "failed"))

            assert job is not None

            return job.id, job.source_file

    original_job_id, source_file = asyncio.run(get_failed_job())

    from pathlib import Path

    source_path = Path(source_file)

    assert source_path.is_file()

    source_path.write_text(
        "name,email,phone,company\nAlice,alice@example.com,1234567890,Acme\n",
        encoding="utf-8",
    )

    response = client.post(f"/jobs/{original_job_id}/retry")

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "completed"
    assert result["processed"] == 1
    assert result["rejected"] == 0
    assert result["job_id"] != original_job_id

    async def verify_database() -> None:
        async with AsyncSessionFactory() as session:
            original = await session.get(ETLJob, original_job_id)
            retry_job = await session.get(ETLJob, result["job_id"])

            assert original is not None
            assert retry_job is not None

            assert original.status == "failed"
            assert retry_job.status == "completed"
            assert retry_job.parent_job_id == original_job_id

            customer = await session.scalar(
                select(Customer).where(Customer.email == "alice@example.com")
            )

            assert customer is not None
            assert customer.source_job_id == retry_job.id

    asyncio.run(verify_database())


def test_dashboard_summary_returns_empty_statistics() -> None:
    response = client.get("/dashboard/summary")

    assert response.status_code == 200

    assert response.json() == {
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


def test_dashboard_summary_after_csv_import() -> None:
    response = client.post(
        "/jobs",
        files={
            "file": (
                "customers.csv",
                "name,email\nAlice,alice@example.com\n",
                "text/csv",
            )
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"

    response = client.get("/dashboard/summary")

    assert response.status_code == 200

    summary = response.json()

    assert summary["total_jobs"] == 1
    assert summary["status_counts"]["completed"] == 1
    assert summary["total_records"] == 1
    assert summary["processed_records"] == 1
    assert summary["rejected_records"] == 0
    assert summary["rejection_rate"] == 0.0
