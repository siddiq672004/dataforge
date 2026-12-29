import asyncio
from uuid import uuid4

from sqlalchemy import select

from dataforge.storage.database import AsyncSessionFactory, engine
from dataforge.storage.models import Customer
from dataforge.storage.repository import (
    create_etl_job,
    insert_customers,
    insert_rejected_records,
    update_job_counts,
)


async def main() -> None:
    test_suffix = uuid4().hex[:8]
    alice_email = f"alice.{test_suffix}@example.com"
    bob_email = f"bob.{test_suffix}@example.com"

    try:
        async with AsyncSessionFactory.begin() as session:
            job = await create_etl_job(session, "storage_test.csv")
            job_id = job.id

            inserted = await insert_customers(
                session,
                job_id,
                [
                    {
                        "name": "Alice Example",
                        "email": alice_email,
                        "phone": None,
                        "company": "Example Ltd",
                    },
                    {
                        "name": "Bob Example",
                        "email": bob_email,
                        "phone": None,
                        "company": "Example Ltd",
                    },
                ],
            )

            rejected = await insert_rejected_records(
                session,
                job_id,
                "storage_test.csv",
                [
                    {
                        "row_number": 4,
                        "raw_data": {
                            "name": "",
                            "email": "invalid-email",
                        },
                        "error_message": "Name is required; Email address is invalid",
                    }
                ],
            )

            update_job_counts(
                session,
                job,
                total=3,
                processed=inserted,
                rejected=rejected,
                status="completed",
            )

        async with AsyncSessionFactory() as session:
            result = await session.execute(select(Customer).where(Customer.email == alice_email))
            customer = result.scalar_one()

            print(f"Stored customer: {customer.name}")
            print(f"Job ID: {job_id}")
            print(f"Inserted customers: {inserted}")
            print(f"Rejected records: {rejected}")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
