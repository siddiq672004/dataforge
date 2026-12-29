from dataforge.config import settings
from dataforge.processing.customer import (
    normalize_customer,
    validate_customer,
)


def test_valid_customer():
    record = {
        "name": "Alice Smith",
        "email": "alice@example.com",
        "phone": "9876543210",
        "company": "Acme",
    }

    assert validate_customer(record) == []


def test_missing_name_is_rejected():
    record = {
        "name": " ",
        "email": "alice@example.com",
    }

    assert "Name is required" in validate_customer(record)


def test_missing_email_is_rejected():
    record = {
        "name": "Alice",
        "email": "",
    }

    assert "Email is required" in validate_customer(record)


def test_invalid_email_is_rejected():
    record = {
        "name": "Alice",
        "email": "invalid-email",
    }

    assert "Invalid email format" in validate_customer(record)


def test_optional_fields_can_be_missing():
    record = {
        "name": "Alice",
        "email": "alice@example.com",
    }

    normalized = normalize_customer(record)

    assert normalized["phone"] is None
    assert normalized["company"] is None


def test_name_whitespace_is_normalized():
    record = {
        "name": "  Alice    Smith  ",
        "email": "alice@example.com",
    }

    normalized = normalize_customer(record)

    assert normalized["name"] == "Alice Smith"


def test_email_is_lowercase():
    record = {
        "name": "Alice",
        "email": "ALICE@EXAMPLE.COM",
    }

    normalized = normalize_customer(record)

    assert normalized["email"] == "alice@example.com"


def test_email_with_surrounding_whitespace_is_valid():
    record = {
        "name": "Alice",
        "email": " alice@example.com ",
    }

    assert validate_customer(record) == []


def test_name_over_200_characters_is_rejected():
    record = {
        "name": "A" * 201,
        "email": "alice@example.com",
    }

    assert "Name must not exceed 200 characters" in validate_customer(record)


def test_email_over_320_characters_is_rejected():
    record = {
        "name": "Alice",
        "email": ("a" * 310) + "@example.com",
    }

    assert "Email must not exceed 320 characters" in validate_customer(record)


def test_phone_formatting_is_normalized():
    record = {
        "name": "Alice",
        "email": "alice@example.com",
        "phone": "+91 98765-43210",
    }

    normalized = normalize_customer(record)

    assert normalized["phone"] == "+919876543210"


def test_invalid_phone_is_rejected():
    record = {
        "name": "Alice",
        "email": "alice@example.com",
        "phone": "98765ABC",
    }

    assert "Invalid phone number" in validate_customer(record)


def test_company_over_200_characters_is_rejected():
    record = {
        "name": "Alice",
        "email": "alice@example.com",
        "company": "A" * 201,
    }

    assert "Company must not exceed 200 characters" in validate_customer(record)


def test_custom_name_length_limit(monkeypatch):
    monkeypatch.setattr(settings, "max_name_length", 5)

    record = {
        "name": "Siddiq",
        "email": "siddiq@example.com",
    }

    assert "Name must not exceed 5 characters" in validate_customer(record)


def test_custom_email_length_limit(monkeypatch):
    monkeypatch.setattr(settings, "max_email_length", 10)

    record = {
        "name": "Alice",
        "email": "alice@example.com",
    }

    assert "Email must not exceed 10 characters" in validate_customer(record)


def test_custom_phone_length_limit(monkeypatch):
    monkeypatch.setattr(settings, "max_phone_length", 10)

    record = {
        "name": "Alice",
        "email": "alice@example.com",
        "phone": "+91 98765-43210",
    }

    assert "Phone must not exceed 10 characters" in validate_customer(record)


def test_custom_company_length_limit(monkeypatch):
    monkeypatch.setattr(settings, "max_company_length", 5)

    record = {
        "name": "Alice",
        "email": "alice@example.com",
        "company": "OpenAI",
    }

    assert "Company must not exceed 5 characters" in validate_customer(record)
