import csv
import io
import json

from dataforge.storage.database import AsyncSessionFactory
from dataforge.storage.repository import (
    get_etl_job,
    list_rejected_records,
)


async def export_rejected_records(job_id: int) -> str | None:
    """Export rejected records for an ETL job as CSV text."""

    async with AsyncSessionFactory() as session:
        job = await get_etl_job(session, job_id)

        if job is None:
            return None

        rejected_records = await list_rejected_records(session, job_id)

        output = io.StringIO(newline="")

        writer = csv.writer(output)

        writer.writerow(
            [
                "row_number",
                "raw_data",
                "error_message",
                "source_file",
            ]
        )

        for record in rejected_records:
            writer.writerow(
                [
                    record.row_number,
                    json.dumps(record.raw_data, ensure_ascii=False),
                    record.error_message,
                    record.source_file,
                ]
            )

        return output.getvalue()
