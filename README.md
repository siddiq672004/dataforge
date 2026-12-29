# DataForge

**DataForge** is a Python-based batch ETL (Extract, Transform, Load) system that imports customer data from CSV files into PostgreSQL.

It processes records in configurable batches, validates and normalizes customer information, detects duplicate records, and tracks rejected data. It also provides REST API endpoints, a command-line interface, and a monitoring dashboard for managing and inspecting import jobs.

## Key Features

- **Batch CSV ingestion:** Processes large CSV files in configurable batches.
- **Data validation:** Validates customer names, email addresses, phone numbers, and company information.
- **Data normalization:** Standardizes customer data before storage.
- **Duplicate detection:** Prevents duplicate customer emails from being inserted.
- **Data quality reporting:** Tracks rejected records and rejection reasons.
- **Incremental imports:** Uses SHA-256 file checksums to identify previously imported files.
- **Failure recovery:** Supports retrying failed import jobs.
- **REST API:** Provides endpoints for uploads, job status, reporting, and rejected-record exports.
- **CLI:** Supports running and inspecting ETL jobs from the terminal.
- **Monitoring dashboard:** Displays job statistics and recent import activity.
- **Benchmarking:** Measures ingestion throughput and Python memory allocation.

## Technology Stack

- Python 3.12
- PostgreSQL 17
- SQLAlchemy (async)
- FastAPI
- Pydantic Settings
- Alembic
- Docker Compose
- uv
- pytest, Ruff, and mypy

## Architecture

DataForge follows a modular architecture that separates API handling, CSV ingestion, data processing, database operations, and reporting.

```text
                  CSV File
                     |
                     v
              CSV Batch Reader
                     |
                     v
             Customer Validation
                     |
              +------+------+
              |             |
           Valid          Invalid
              |             |
              v             v
          Normalize     Rejected Records
              |
              v
       Duplicate Detection
              |
              v
          PostgreSQL
              |
              v
       Reports & Dashboard
```

### Main Components

| Component | Responsibility |
|---|---|
| `ingestion` | Reads CSV files in batches |
| `processing` | Validates and normalizes customer records |
| `pipeline` | Coordinates the ETL workflow |
| `storage` | Defines database models and repository operations |
| `api` | Exposes REST endpoints and the dashboard |
| `cli` | Provides command-line operations |
| `services` | Generates reports and data quality summaries |
| `scripts` | Contains benchmarking utilities |

## Installation and Setup

### Prerequisites

- Python 3.12
- PostgreSQL 17 (Docker recommended)
- Docker Compose
- [uv](https://docs.astral.sh/uv/)

### 1. Clone the Repository

```bash
git clone https://github.com/siddiq672004/dataforge.git
cd dataforge
```

### 2. Install Dependencies

```bash
uv sync --locked --all-groups
```

### 3. Configure the Database

Create a `.env` file in the project root:

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5433/dataforge_db
```

### 4. Start PostgreSQL

```bash
docker compose up -d
```

### 5. Apply Database Migrations

```bash
uv run alembic upgrade head
```

### Running Data Imports

Import a CSV file:

```bash
uv run dataforge import data/sample_customers.csv
```

Check an import job:

```bash
uv run dataforge status 1
```

List recent import jobs:

```bash
uv run dataforge jobs --limit 10
```

Replace `1` with the actual job ID returned by your import.

### Running the API

Start the FastAPI development server:

```bash
uv run uvicorn dataforge.api.main:app --reload
```

Available interfaces:

- API: http://127.0.0.1:8000
- Interactive API documentation: http://127.0.0.1:8000/docs
- Monitoring dashboard: http://127.0.0.1:8000/dashboard

### Running Tests

```bash
uv run pytest
```

### Code Quality Checks

```bash
uv run ruff check src tests migrations
uv run ruff format --check src tests migrations
uv run mypy src
```

## REST API

DataForge exposes a REST API built with FastAPI.

Base URL: `http://127.0.0.1:8000`

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Check API health |
| GET | `/jobs` | List ETL jobs with pagination |
| GET | `/jobs/{job_id}` | Retrieve an ETL job |
| POST | `/jobs` | Upload a CSV file for processing |
| POST | `/jobs/{job_id}/retry` | Retry a failed import |
| GET | `/jobs/{job_id}/quality` | Retrieve data quality statistics |
| GET | `/jobs/{job_id}/rejected.csv` | Export rejected records as CSV |
| GET | `/dashboard/summary` | Retrieve dashboard metrics |
| GET | `/dashboard` | Open the monitoring dashboard |

Interactive API documentation is available at:

`http://127.0.0.1:8000/docs`

### Example: Upload a CSV

```bash
curl -X POST \
  -F "file=@data/sample_customers.csv" \
  http://127.0.0.1:8000/jobs
```

### Example: Retrieve Job Details

```bash
curl http://127.0.0.1:8000/jobs/1
```

### Example: Retrieve Data Quality Report

```bash
curl http://127.0.0.1:8000/jobs/1/quality
```

## Performance Benchmark

DataForge includes a benchmarking script that generates synthetic customer records and measures CSV ingestion performance.

### Benchmark Results

The following results were recorded in individual runs:

| Records | Batch Size | Execution Time | Throughput | Peak Python Memory |
|---:|---:|---:|---:|---:|
| 10,000 | 1,000 | 6.20 sec | 1,612 records/sec | 7.30 MB |
| 100,000 | 1,000 | 63.90 sec | 1,565 records/sec | 17.27 MB |
| 1,000,000 | 1,000 | 652.67 sec | 1,532 records/sec | 107.93 MB |

### Running the Benchmark

The benchmark requires a dedicated PostgreSQL database named `dataforge_benchmark_db`.

Run:

```bash
DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5433/dataforge_benchmark_db" \
BENCHMARK_RECORDS=100000 \
BENCHMARK_BATCH_SIZE=1000 \
uv run python scripts/benchmark.py
```

You can change the record count and batch size using environment variables.

### Measurement Notes

- Execution time measures the CSV import pipeline.
- Throughput is calculated as successfully processed records divided by elapsed time.
- Peak memory is measured using Python's `tracemalloc`.
- CSV generation and database reset happen outside the timed measurement.
- PostgreSQL server memory and total process memory are not measured.
- Results are individual runs and may vary with hardware and database conditions.

**Safety:** The benchmark truncates the `etl_jobs`, `customers`, and `rejected_records` tables in the configured database. Never run it against your development or test database.