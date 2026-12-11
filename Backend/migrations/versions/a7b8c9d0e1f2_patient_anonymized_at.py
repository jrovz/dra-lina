"""supresión de datos: patient.anonymized_at

Revision ID: a7b8c9d0e1f2
Revises: f1a2b3c4d5e6
Create Date: 2026-12-11 15:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a7b8c9d0e1f2'
down_revision = 'f1a2b3c4d5e6'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('patient') as batch:
        batch.add_column(sa.Column('anonymized_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('patient') as batch:
        batch.drop_column('anonymized_at')
