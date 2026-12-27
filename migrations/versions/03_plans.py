"""Optional per-plan AI controls. Empty map allows all uses within quota."""

import sqlalchemy as sa
from alembic import op

revision = "03_plans"
down_revision = "02_rls"


def upgrade():
    op.add_column(
        "controls",
        sa.Column("disabled", sa.JSON(), nullable=False, server_default="{}"),
    )


def downgrade():
    op.drop_column("controls", "disabled")
