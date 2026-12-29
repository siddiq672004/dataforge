import hashlib

from dataforge.processing.checksum import calculate_file_hash


def test_calculates_correct_sha256_hash(tmp_path):
    file_path = tmp_path / "sample.csv"
    file_path.write_bytes(b"hello")

    expected_hash = hashlib.sha256(b"hello").hexdigest()

    assert calculate_file_hash(file_path) == expected_hash


def test_same_content_produces_same_hash(tmp_path):
    first_file = tmp_path / "first.csv"
    second_file = tmp_path / "second.csv"

    first_file.write_bytes(b"name,email\nAlice,alice@example.com\n")
    second_file.write_bytes(b"name,email\nAlice,alice@example.com\n")

    assert calculate_file_hash(first_file) == calculate_file_hash(second_file)


def test_changed_content_produces_different_hash(tmp_path):
    first_file = tmp_path / "first.csv"
    second_file = tmp_path / "second.csv"

    first_file.write_bytes(b"name,email\nAlice,alice@example.com\n")
    second_file.write_bytes(b"name,email\nBob,bob@example.com\n")

    assert calculate_file_hash(first_file) != calculate_file_hash(second_file)


def test_empty_file_has_valid_sha256_hash(tmp_path):
    file_path = tmp_path / "empty.csv"
    file_path.write_bytes(b"")

    expected_hash = hashlib.sha256(b"").hexdigest()

    assert calculate_file_hash(file_path) == expected_hash
