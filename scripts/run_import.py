import asyncio

from dataforge.pipeline.csv_pipeline import run_csv_import
from dataforge.storage.database import engine


async def main() -> None:
    try:
        result = await run_csv_import("data/sample_customers.csv")

        print("\nImport summary")
        print("--------------")

        for key, value in result.items():
            print(f"{key}: {value}")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
