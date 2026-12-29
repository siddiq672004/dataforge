import csv
from collections.abc import Iterator
from pathlib import Path


def read_csv_batches(
    file_path: str | Path,
    batch_size: int = 1000,
) -> Iterator[list[dict[str, str | None]]]:
    """Read a CSV file incrementally and yield validated batches."""

    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    path = Path(file_path)

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, strict=True)

        headers = next(reader, None)

        if not headers:
            raise ValueError("CSV file is empty or has no header")

        if any(not header.strip() for header in headers):
            raise ValueError("CSV contains an empty column header")

        if len(headers) != len(set(headers)):
            raise ValueError("CSV contains duplicate column headers")

        batch: list[dict[str, str | None]] = []

        for row in reader:
            # Ignore completely blank lines.
            if not row:
                continue

            if len(row) != len(headers):
                raise ValueError(
                    f"CSV row ending at line {reader.line_num} has "
                    f"{len(row)} values; expected {len(headers)}"
                )

            record: dict[str, str | None] = {}

            for header, value in zip(headers, row, strict=True):
                record[header] = value

            batch.append(record)

            if len(batch) >= batch_size:
                yield batch
                batch = []

        if batch:
            yield batch
