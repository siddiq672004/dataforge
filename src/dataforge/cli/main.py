import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from dataforge.pipeline.csv_pipeline import run_csv_import
from dataforge.services.reporting import (
    get_job_report,
    get_recent_job_reports,
)


def print_result(result: Any) -> None:
    """Print a result as readable JSON."""
    print(json.dumps(result, indent=2, default=str))


async def handle_import(file_path: str) -> None:
    """Import customers from a CSV file."""
    path = Path(file_path)

    if not path.is_file():
        print(f"Error: file not found: {path}")
        raise SystemExit(1)

    result = await run_csv_import(path)
    print_result(result)


async def handle_status(job_id: int) -> None:
    """Display the report for one ETL job."""
    report = await get_job_report(job_id)

    if report is None:
        print(f"Error: ETL job {job_id} not found.")
        raise SystemExit(1)

    print_result(report)


async def handle_jobs(limit: int) -> None:
    """Display recent ETL jobs."""
    reports = await get_recent_job_reports(limit=limit)
    print_result(reports)


async def run_command(args: argparse.Namespace) -> None:
    """Run the selected CLI command."""
    if args.command == "import":
        await handle_import(args.file)

    elif args.command == "status":
        await handle_status(args.job_id)

    elif args.command == "jobs":
        await handle_jobs(args.limit)


def create_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="dataforge",
        description="DataForge batch data processing engine.",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    import_parser = subparsers.add_parser(
        "import",
        help="Import customers from a CSV file.",
    )
    import_parser.add_argument(
        "file",
        help="Path to the CSV file.",
    )

    status_parser = subparsers.add_parser(
        "status",
        help="Show the report for an ETL job.",
    )
    status_parser.add_argument(
        "job_id",
        type=int,
        help="The ETL job ID.",
    )

    jobs_parser = subparsers.add_parser(
        "jobs",
        help="List recent ETL jobs.",
    )
    jobs_parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Maximum number of jobs to display (default: 10).",
    )

    return parser


def main() -> None:
    """CLI entry point."""
    parser = create_parser()
    args = parser.parse_args()

    if args.command == "jobs" and not 1 <= args.limit <= 100:
        parser.error("--limit must be between 1 and 100.")

    if args.command == "status" and args.job_id < 1:
        parser.error("job_id must be a positive integer.")

    asyncio.run(run_command(args))


if __name__ == "__main__":
    main()
