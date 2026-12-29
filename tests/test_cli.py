import asyncio
import json

import pytest

from dataforge.cli.main import (
    create_parser,
    handle_import,
    handle_jobs,
    handle_status,
)


def test_parser_import_command() -> None:
    parser = create_parser()

    args = parser.parse_args(["import", "customers.csv"])

    assert args.command == "import"
    assert args.file == "customers.csv"


def test_parser_status_command() -> None:
    parser = create_parser()

    args = parser.parse_args(["status", "12"])

    assert args.command == "status"
    assert args.job_id == 12


def test_parser_jobs_command() -> None:
    parser = create_parser()

    args = parser.parse_args(["jobs", "--limit", "5"])

    assert args.command == "jobs"
    assert args.limit == 5


def test_handle_import_rejects_missing_file() -> None:
    with pytest.raises(SystemExit) as exc_info:
        asyncio.run(handle_import("missing_customers.csv"))

    assert exc_info.value.code == 1


def test_handle_import_prints_result(
    tmp_path,
    monkeypatch,
    capsys,
) -> None:
    csv_file = tmp_path / "customers.csv"
    csv_file.write_text("name,email\nAlice,alice@example.com\n")

    async def fake_import(file_path):
        return {"job_id": 10, "status": "completed"}

    monkeypatch.setattr(
        "dataforge.cli.main.run_csv_import",
        fake_import,
    )

    asyncio.run(handle_import(str(csv_file)))

    output = json.loads(capsys.readouterr().out)

    assert output["job_id"] == 10
    assert output["status"] == "completed"


def test_handle_status_rejects_missing_job(
    monkeypatch,
) -> None:
    async def fake_get_report(job_id):
        return None

    monkeypatch.setattr(
        "dataforge.cli.main.get_job_report",
        fake_get_report,
    )

    with pytest.raises(SystemExit) as exc_info:
        asyncio.run(handle_status(999))

    assert exc_info.value.code == 1


def test_handle_status_prints_report(
    monkeypatch,
    capsys,
) -> None:
    async def fake_get_report(job_id):
        return {"job_id": job_id, "status": "completed"}

    monkeypatch.setattr(
        "dataforge.cli.main.get_job_report",
        fake_get_report,
    )

    asyncio.run(handle_status(12))

    output = json.loads(capsys.readouterr().out)

    assert output["job_id"] == 12
    assert output["status"] == "completed"


def test_handle_jobs_prints_reports(
    monkeypatch,
    capsys,
) -> None:
    async def fake_get_recent_reports(limit):
        return [{"job_id": 1}, {"job_id": 2}]

    monkeypatch.setattr(
        "dataforge.cli.main.get_recent_job_reports",
        fake_get_recent_reports,
    )

    asyncio.run(handle_jobs(10))

    output = json.loads(capsys.readouterr().out)

    assert len(output) == 2
    assert output[0]["job_id"] == 1
