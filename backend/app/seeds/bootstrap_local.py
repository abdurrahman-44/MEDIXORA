"""Local development bootstrapper: initializes schema (for local SQLite dev) and seeds full demo data.

Note: For PostgreSQL environments, run `alembic upgrade head` followed by `python -m app.seeds.seed_all`.
"""

import asyncio

import app.models  # noqa: F401
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.seeds.seed_all import seed_all_demo_data


async def bootstrap() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        raise RuntimeError("Local bootstrap is disabled in production.")

    if settings.async_database_url.startswith("sqlite"):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        summary = await seed_all_demo_data(session)
        print("MEDIXORA Local Bootstrap Complete:", summary)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(bootstrap())
