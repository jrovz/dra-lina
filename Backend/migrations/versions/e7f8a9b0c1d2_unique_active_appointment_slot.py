"""unique active appointment per doctor and start time

Revision ID: e7f8a9b0c1d2
Revises: d1e2f3a4b5c6
Create Date: 2026-12-10 13:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e7f8a9b0c1d2'
down_revision = 'd1e2f3a4b5c6'
branch_labels = None
depends_on = None

ACTIVE = sa.text("status != 'cancelada'")


def upgrade():
    # Si ya hubiera duplicados activos, esta migración fallará: resuélvelos antes
    # (cancelando una de las citas) y vuelve a ejecutarla.
    op.create_index(
        'uq_appointment_doctor_start_active', 'appointment', ['doctor_id', 'start_time'],
        unique=True, postgresql_where=ACTIVE, sqlite_where=ACTIVE,
    )


def downgrade():
    op.drop_index('uq_appointment_doctor_start_active', table_name='appointment')
