"""add_business_purchasing_budget

Revision ID: c4a91f7e2d01
Revises: 3b3809836ebb
Create Date: 2026-12-24 11:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4a91f7e2d01"
down_revision: Union[str, Sequence[str], None] = "3b3809836ebb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "businesses",
        sa.Column("purchasing_budget", sa.Numeric(precision=14, scale=4), nullable=True),
    )
    op.create_check_constraint(
        "ck_business_budget_non_negative",
        "businesses",
        "purchasing_budget IS NULL OR purchasing_budget >= 0",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("ck_business_budget_non_negative", "businesses", type_="check")
    op.drop_column("businesses", "purchasing_budget")
