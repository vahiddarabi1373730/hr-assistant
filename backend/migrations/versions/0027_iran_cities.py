"""Seed the 1404 Statistical Center of Iran city catalog.

Source: https://github.com/Hameds/IranCountryDivisions/tree/37c01f5e776bdd330fbb9d196cff8bf6ceadcb25/data/1404
The snapshot includes division type 5 and its parent county and province.
"""

import csv
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade():
    cities = op.create_table(
        "iran_cities",
        sa.Column("code", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("filter_value", sa.Text(), nullable=False),
        sa.Column("province", sa.Text(), nullable=False),
        sa.Column("county", sa.Text(), nullable=False),
    )
    snapshot = Path(__file__).resolve().parents[1] / "data" / "iran_cities_1404.csv"
    with snapshot.open(encoding="utf-8", newline="") as source:
        op.bulk_insert(cities, list(csv.DictReader(source)))

    op.execute("revoke all on iran_cities from public")
    op.execute("grant select on iran_cities to hr_app")


def downgrade():
    op.drop_table("iran_cities")
