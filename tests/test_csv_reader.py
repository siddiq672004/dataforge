from dataforge.ingestion.csv_reader import read_csv_batches


def test_csv_is_read_in_batches(tmp_path):
    csv_file = tmp_path / "customers.csv"
    csv_file.write_text(
        "name,email\nAlice,alice@example.com\nBob,bob@example.com\nCharlie,charlie@example.com\n",
        encoding="utf-8",
    )

    batches = list(read_csv_batches(csv_file, batch_size=2))

    assert len(batches) == 2
    assert len(batches[0]) == 2
    assert len(batches[1]) == 1
    assert batches[0][0]["name"] == "Alice"


def test_csv_rejects_zero_batch_size(tmp_path):
    csv_file = tmp_path / "customers.csv"
    csv_file.write_text("name,email\nAlice,alice@example.com\n")

    try:
        list(read_csv_batches(csv_file, batch_size=0))
    except ValueError as error:
        assert str(error) == "batch_size must be greater than zero"
    else:
        raise AssertionError("Expected ValueError")


import pytest


def test_empty_csv_is_rejected(tmp_path):
    csv_file = tmp_path / "empty.csv"
    csv_file.write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="empty or has no header"):
        list(read_csv_batches(csv_file))


def test_duplicate_headers_are_rejected(tmp_path):
    csv_file = tmp_path / "duplicate.csv"
    csv_file.write_text(
        "name,email,email\nAlice,alice@example.com,other@example.com\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="duplicate column headers"):
        list(read_csv_batches(csv_file))


def test_blank_header_is_rejected(tmp_path):
    csv_file = tmp_path / "blank_header.csv"
    csv_file.write_text(
        "name,,email\nAlice,Smith,alice@example.com\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="empty column header"):
        list(read_csv_batches(csv_file))


def test_extra_column_is_rejected(tmp_path):
    csv_file = tmp_path / "extra.csv"
    csv_file.write_text(
        "name,email\nAlice,alice@example.com,unexpected\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="expected 2"):
        list(read_csv_batches(csv_file))


def test_missing_column_value_is_rejected(tmp_path):
    csv_file = tmp_path / "missing.csv"
    csv_file.write_text(
        "name,email,company\nAlice,alice@example.com\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="expected 3"):
        list(read_csv_batches(csv_file))


def test_invalid_utf8_is_rejected(tmp_path):
    csv_file = tmp_path / "invalid_encoding.csv"
    csv_file.write_bytes(b"name,email\nAlice,\xff@example.com\n")

    with pytest.raises(UnicodeDecodeError):
        list(read_csv_batches(csv_file))


def test_blank_lines_are_skipped(tmp_path):
    csv_file = tmp_path / "blank_lines.csv"
    csv_file.write_text(
        "name,email\n\nAlice,alice@example.com\n\n",
        encoding="utf-8",
    )

    batches = list(read_csv_batches(csv_file))

    assert len(batches) == 1
    assert len(batches[0]) == 1
    assert batches[0][0]["name"] == "Alice"
