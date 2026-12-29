import re
from typing import Any

from dataforge.config import settings

EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)

PHONE_PATTERN = re.compile(r"^\+?[0-9]{7,15}$")


def validate_customer(record: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    name = record.get("name")
    email = record.get("email")
    phone = record.get("phone")

    if not isinstance(name, str) or not name.strip():
        errors.append("Name is required")
    elif len(name.strip()) > settings.max_name_length:
        errors.append(f"Name must not exceed {settings.max_name_length} characters")

    if not isinstance(email, str) or not email.strip():
        errors.append("Email is required")
    else:
        normalized_email = email.strip()

        if len(normalized_email) > settings.max_email_length:
            errors.append(f"Email must not exceed {settings.max_email_length} characters")
        elif not EMAIL_PATTERN.fullmatch(normalized_email):
            errors.append("Invalid email format")

    if phone is not None and phone.strip():
        if len(phone) > settings.max_phone_length:
            errors.append(f"Phone must not exceed {settings.max_phone_length} characters")
        else:
            normalized_phone = re.sub(r"[\s()-]", "", phone)

            if not PHONE_PATTERN.fullmatch(normalized_phone):
                errors.append("Invalid phone number")

    company = record.get("company")

    if isinstance(company, str) and len(company.strip()) > settings.max_company_length:
        errors.append(f"Company must not exceed {settings.max_company_length} characters")

    return errors


def normalize_customer(record: dict[str, Any]) -> dict[str, str | None]:
    name_value = record.get("name")
    email_value = record.get("email")
    phone_value = record.get("phone")
    company_value = record.get("company")

    name = " ".join(name_value.split()) if isinstance(name_value, str) else ""

    email = email_value.strip().lower() if isinstance(email_value, str) else ""

    phone = (
        re.sub(r"[\s()-]", "", phone_value.strip())
        if isinstance(phone_value, str) and phone_value.strip()
        else None
    )

    company = company_value.strip() or None if isinstance(company_value, str) else None

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "company": company,
    }
