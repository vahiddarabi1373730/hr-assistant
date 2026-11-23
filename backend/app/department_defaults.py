"""Initial department catalogue, seeded only when an organisation is created."""

from sqlalchemy.dialects.postgresql import insert

from app.people_models import Department

DEFAULT_DEPARTMENTS = (
    "منابع انسانی",
    "IT",
    "مالی",
    "عملیات",
    "فروش",
    "بازاریابی",
    "پشتیبانی",
    "فناوری",
)


async def seed_departments(session, org_id):
    await session.execute(
        insert(Department)
        .values([{"org_id": org_id, "name": name} for name in DEFAULT_DEPARTMENTS])
        .on_conflict_do_nothing(index_elements=["org_id", "name"])
    )
