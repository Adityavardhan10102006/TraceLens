"""Phase 05 Alerting and Incident Lifecycle Enhancements.

Revision ID: 0002_phase05_alerting_incidents
Revises: 0001_initial_schema
Create Date: 2026-12-09 11:45:00.000000

Adds Phase 05 columns to alert_rules and incidents:
- alert_rules: evaluation_interval_seconds, service_name, aggregation, runbook_id, last_error
- incidents: runbook_id
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.database import GUID

# revision identifiers, used by Alembic.
revision: str = "0002_phase05_alerting_incidents"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("alert_rules", schema=None) as batch_op:
        batch_op.add_column(sa.Column("evaluation_interval_seconds", sa.Integer(), nullable=False, server_default="60"))
        batch_op.add_column(sa.Column("service_name", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("aggregation", sa.String(length=20), nullable=False, server_default="avg"))
        batch_op.add_column(sa.Column("runbook_id", GUID(), nullable=True))
        batch_op.add_column(sa.Column("last_error", sa.Text(), nullable=True))

    with op.batch_alter_table("incidents", schema=None) as batch_op:
        batch_op.add_column(sa.Column("runbook_id", GUID(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("incidents", schema=None) as batch_op:
        batch_op.drop_column("runbook_id")

    with op.batch_alter_table("alert_rules", schema=None) as batch_op:
        batch_op.drop_column("last_error")
        batch_op.drop_column("runbook_id")
        batch_op.drop_column("aggregation")
        batch_op.drop_column("service_name")
        batch_op.drop_column("evaluation_interval_seconds")
