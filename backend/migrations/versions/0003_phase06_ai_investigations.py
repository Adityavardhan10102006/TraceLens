"""Phase 06 AI Investigations Enhancements.

Revision ID: 0003_phase06_ai_investigations
Revises: 0002_phase05_alerting_incidents
Create Date: 2026-12-09 12:00:00.000000

Adds redaction_summary and retry_count to ai_investigations.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.database import JSONType

# revision identifiers, used by Alembic.
revision: str = "0003_phase06_ai_investigations"
down_revision: Union[str, None] = "0002_phase05_alerting_incidents"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("ai_investigations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("redaction_summary", JSONType(), nullable=True))
        batch_op.add_column(sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("ai_investigations", schema=None) as batch_op:
        batch_op.drop_column("retry_count")
        batch_op.drop_column("redaction_summary")
