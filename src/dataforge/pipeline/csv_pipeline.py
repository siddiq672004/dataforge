from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

from dataforge.config import settings
from dataforge.ingestion.csv_reader import read_csv_batches
from dataforge.processing.checksum import calculate_file_hash
from dataforge.processing.customer import normalize_customer, validate_customer
from dataforge.storage.database import AsyncSessionFactory
from dataforge.storage.locks import file_import_lock
from dataforge.storage.models import ETLJob
from dataforge.storage.repository import (
    create_etl_job,
    insert_customers,
    insert_rejected_records,
    rollback_failed_job_records,
    update_job_counts,
)


async def mark_job_failed(
    job_id: int,
    total: int,
    error: Exception,
) -> None:
    """Clean up records and mark an ETL job as failed."""

    async with AsyncSessionFactory.begin() as session:
        await rollback_failed_job_records(session, job_id)

        job_record = await session.get(ETLJob, job_id)

        if job_record is not None:
            update_job_counts(
                session,
                job_record,
                total=total,
                processed=0,
                rejected=0,
                status="failed",
            )
            job_record.completed_at = datetime.now(UTC)
            job_record.error_message = str(error)


async def run_csv_import(
    file_path: str | Path,
    *,
    existing_job_id: int | None = None,
) -> dict[str, Any]:
    path = Path(file_path)

    total = 0
    processed = 0
    rejected = 0
    seen_emails: set[str] = set()

    async with AsyncSessionFactory.begin() as session:
        if existing_job_id is None:
            job = await create_etl_job(session, str(path))
        else:
            existing_job = await session.get(ETLJob, existing_job_id)

            if existing_job is None:
                raise ValueError(f"ETL job {existing_job_id} does not exist")

            if existing_job.status != "running":
                raise ValueError(f"ETL job {existing_job_id} is not running")

            if Path(existing_job.source_file) != path:
                raise ValueError(f"ETL job {existing_job_id} has a different source file")

            job = existing_job

        job_id = job.id
    try:
        file_hash = calculate_file_hash(path)
    except Exception as exc:
        await mark_job_failed(job_id, total, exc)
        raise

    async with file_import_lock(file_hash):
        try:
            async with AsyncSessionFactory.begin() as session:
                job_record = await session.get(ETLJob, job_id)

                if job_record is None:
                    raise RuntimeError(f"ETL job {job_id} disappeared")

                job_record.file_hash = file_hash

                previous_job_id = await session.scalar(
                    select(ETLJob.id).where(
                        ETLJob.file_hash == file_hash,
                        ETLJob.status == "completed",
                        ETLJob.id != job_id,
                    )
                )

                if previous_job_id is not None:
                    update_job_counts(
                        session,
                        job_record,
                        total=0,
                        processed=0,
                        rejected=0,
                        status="skipped",
                    )
                    job_record.completed_at = datetime.now(UTC)
                    job_record.error_message = None

                    return {
                        "job_id": job_id,
                        "status": "skipped",
                        "total": 0,
                        "processed": 0,
                        "rejected": 0,
                    }

            batches = read_csv_batches(path, batch_size=settings.batch_size)
            row_number = 2

            for batch in batches:
                valid_records: list[dict[str, str | None]] = []
                valid_sources: dict[
                    str,
                    tuple[int, dict[str, str | None]],
                ] = {}
                rejected_records: list[dict[str, Any]] = []

                for raw_record in batch:
                    current_row = row_number
                    row_number += 1
                    total += 1

                    errors = validate_customer(raw_record)

                    email_value = raw_record.get("email")
                    email = email_value.strip().lower() if isinstance(email_value, str) else ""

                    if errors:
                        rejected_records.append(
                            {
                                "row_number": current_row,
                                "raw_data": raw_record,
                                "error_message": "; ".join(errors),
                            }
                        )
                        continue

                    if email in seen_emails:
                        rejected_records.append(
                            {
                                "row_number": current_row,
                                "raw_data": raw_record,
                                "error_message": "Duplicate email in this CSV file",
                            }
                        )
                        continue

                    seen_emails.add(email)

                    normalized = normalize_customer(raw_record)
                    valid_records.append(normalized)
                    valid_sources[email] = (current_row, raw_record)

                async with AsyncSessionFactory.begin() as session:
                    inserted_emails = await insert_customers(
                        session,
                        job_id,
                        valid_records,
                    )

                    for record in valid_records:
                        normalized_email = record["email"]

                        if normalized_email is not None and normalized_email not in inserted_emails:
                            source_row, original_record = valid_sources[normalized_email]

                            rejected_records.append(
                                {
                                    "row_number": source_row,
                                    "raw_data": original_record,
                                    "error_message": ("Email already exists in the database"),
                                }
                            )

                    await insert_rejected_records(
                        session,
                        job_id,
                        str(path),
                        rejected_records,
                    )

                    processed += len(inserted_emails)
                    rejected += len(rejected_records)

                    job_record = await session.get(ETLJob, job_id)

                    if job_record is None:
                        raise RuntimeError(f"ETL job {job_id} disappeared")

                    update_job_counts(
                        session,
                        job_record,
                        total=total,
                        processed=processed,
                        rejected=rejected,
                        status="running",
                    )

            async with AsyncSessionFactory.begin() as session:
                job_record = await session.get(ETLJob, job_id)

                if job_record is None:
                    raise RuntimeError(f"ETL job {job_id} disappeared")

                update_job_counts(
                    session,
                    job_record,
                    total=total,
                    processed=processed,
                    rejected=rejected,
                    status="completed",
                )
                job_record.completed_at = datetime.now(UTC)
                job_record.error_message = None

        except Exception as exc:
            # Cleanup happens before the advisory lock is released.
            await mark_job_failed(job_id, total, exc)
            raise

    return {
        "job_id": job_id,
        "status": "completed",
        "total": total,
        "processed": processed,
        "rejected": rejected,
    }
