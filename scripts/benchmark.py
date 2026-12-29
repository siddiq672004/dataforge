import asyncio
import csv
import os
import time
import tracemalloc
from pathlib import Path
from urllib.parse import urlparse

DATABASE_URL = os.environ.get("DATABASE_URL", "")
database_name = urlparse(DATABASE_URL).path.lstrip("/")

if database_name != "dataforge_benchmark_db":
    raise RuntimeError("Benchmark refused: DATABASE_URL must point to dataforge_benchmark_db.")

from sqlalchemy import text

from dataforge.config import settings
from dataforge.pipeline.csv_pipeline import run_csv_import
from dataforge.storage.database import engine

RECORD_COUNT = int(os.environ.get("BENCHMARK_RECORDS", "100000"))
BATCH_SIZES = [int(os.environ.get("BENCHMARK_BATCH_SIZE", "1000"))]
CSV_PATH = Path("data/benchmark_customers.csv")


def generate_csv() -> None:
    """Create a CSV containing unique, valid customer records."""
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)

    with CSV_PATH.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["name", "email", "phone", "company"])

        for number in range(1, RECORD_COUNT + 1):
            writer.writerow(
                [
                    f"Benchmark Customer {number}",
                    f"customer{number}@benchmark.example",
                    f"90000{number:05d}",
                    "Benchmark Company",
                ]
            )


async def reset_benchmark_tables() -> None:
    """Clear benchmark data without deleting migration history."""
    async with engine.begin() as connection:
        await connection.execute(
            text("TRUNCATE TABLE rejected_records, customers, etl_jobs RESTART IDENTITY CASCADE")
        )


async def run_benchmark(batch_size: int) -> dict[str, float]:
    """Run one import and measure its time and Python memory usage."""
    await reset_benchmark_tables()

    # The pipeline reads this setting when it starts an import.
    settings.batch_size = batch_size

    tracemalloc.start()
    start_time = time.perf_counter()

    try:
        result = await run_csv_import(CSV_PATH)
        elapsed = time.perf_counter() - start_time
        _, peak_memory = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    processed = result["processed"]
    rejected = result["rejected"]

    if result["status"] != "completed":
        raise RuntimeError(f"Import did not complete: {result}")

    if processed != RECORD_COUNT or rejected != 0:
        raise RuntimeError(f"Unexpected import counts: processed={processed}, rejected={rejected}")

    return {
        "batch_size": batch_size,
        "seconds": elapsed,
        "records_per_second": processed / elapsed,
        "peak_memory_mb": peak_memory / (1024 * 1024),
    }


async def main() -> None:
    generate_csv()

    try:
        print(f"Benchmarking {RECORD_COUNT:,} customer records")
        print("-" * 76)
        print(f"{'Batch size':>12} {'Seconds':>12} {'Records/sec':>15} {'Peak Python MB':>17}")
        print("-" * 76)

        for batch_size in BATCH_SIZES:
            result = await run_benchmark(batch_size)

            print(
                f"{int(result['batch_size']):>12,} "
                f"{result['seconds']:>12.2f} "
                f"{result['records_per_second']:>15,.0f} "
                f"{result['peak_memory_mb']:>17.2f}"
            )

        print("-" * 76)
        print("Benchmark completed successfully.")

    finally:
        CSV_PATH.unlink(missing_ok=True)
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
