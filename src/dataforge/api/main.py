from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from dataforge.pipeline.csv_pipeline import run_csv_import
from dataforge.services.exporting import export_rejected_records
from dataforge.services.reporting import (
    get_dashboard_summary,
    get_job_quality_report,
    get_job_report,
    get_recent_job_reports,
)
from dataforge.services.retrying import (
    JobNotFoundError,
    JobNotRetryableError,
    SourceFileNotFoundError,
    retry_etl_job,
)

app = FastAPI(
    title="DataForge API",
    description="A batch-oriented data processing and ETL engine.",
    version="0.1.0",
)

MAX_UPLOAD_SIZE = 10 * 1024 * 1024

UPLOAD_DIRECTORY = Path("data/uploads")
DASHBOARD_FILE = Path(__file__).resolve().parent / "static" / "dashboard.html"


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Check whether the API is running."""

    return {"status": "healthy"}


@app.get("/jobs")
async def list_jobs(
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """List recent ETL job reports."""

    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 100.",
        )

    if offset < 0:
        raise HTTPException(
            status_code=400,
            detail="Offset cannot be negative.",
        )

    return await get_recent_job_reports(
        limit=limit,
        offset=offset,
    )


@app.get("/jobs/{job_id}")
async def get_job(job_id: int) -> dict[str, Any]:
    """Retrieve one ETL job report."""

    if job_id < 1:
        raise HTTPException(
            status_code=400,
            detail="Job ID must be a positive integer.",
        )

    report = await get_job_report(job_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="ETL job not found.",
        )

    return report


@app.post("/jobs/{job_id}/retry")
async def retry_job(job_id: int) -> dict[str, Any]:
    """Retry a failed ETL job."""

    if job_id < 1:
        raise HTTPException(
            status_code=400,
            detail="Job ID must be a positive integer.",
        )

    try:
        return await retry_etl_job(job_id)

    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except (JobNotRetryableError, SourceFileNotFoundError) as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc


@app.get("/jobs/{job_id}/quality")
async def get_job_quality(job_id: int) -> dict[str, Any]:
    """Retrieve the data quality report for one ETL job."""

    if job_id < 1:
        raise HTTPException(
            status_code=400,
            detail="Job ID must be a positive integer.",
        )

    report = await get_job_quality_report(job_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="ETL job not found.",
        )

    return report


@app.get("/jobs/{job_id}/rejected.csv")
async def download_rejected_records(job_id: int) -> Response:
    """Download rejected records for one ETL job as a CSV file."""

    if job_id < 1:
        raise HTTPException(
            status_code=400,
            detail="Job ID must be a positive integer.",
        )

    csv_content = await export_rejected_records(job_id)

    if csv_content is None:
        raise HTTPException(
            status_code=404,
            detail="ETL job not found.",
        )

    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="job_{job_id}_rejected.csv"'},
    )


@app.post("/jobs")
async def upload_csv(file: UploadFile) -> dict[str, Any]:
    """Upload a CSV file and run its import pipeline."""

    if not file.filename or Path(file.filename).suffix.lower() != ".csv":
        raise HTTPException(
            status_code=400,
            detail="Only CSV files are accepted.",
        )

    UPLOAD_DIRECTORY.mkdir(parents=True, exist_ok=True)

    temporary_path: Path | None = None
    import_started = False
    import_succeeded = False
    total_size = 0

    try:
        with NamedTemporaryFile(
            mode="wb",
            suffix=".csv",
            dir=UPLOAD_DIRECTORY,
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

            while chunk := await file.read(1024 * 1024):
                total_size += len(chunk)

                if total_size > MAX_UPLOAD_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="File exceeds the 10 MB upload limit.",
                    )

                temporary_file.write(chunk)

        import_started = True
        result = await run_csv_import(temporary_path)
        import_succeeded = result["status"] in {"completed", "skipped"}

        return result

    finally:
        await file.close()

        if temporary_path is not None and (not import_started or import_succeeded):
            temporary_path.unlink(missing_ok=True)


@app.get("/dashboard/summary")
async def dashboard_summary() -> dict[str, Any]:
    """Return system-wide ETL monitoring statistics."""

    return await get_dashboard_summary()


@app.get("/dashboard", response_class=FileResponse)
async def dashboard() -> FileResponse:
    """Serve the ETL monitoring dashboard."""

    return FileResponse(
        DASHBOARD_FILE,
        media_type="text/html",
    )
