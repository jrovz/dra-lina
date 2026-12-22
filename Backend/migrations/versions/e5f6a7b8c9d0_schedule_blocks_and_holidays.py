"""Días sin atención: fechas bloqueadas y festivos

Los festivos nacionales se cierran para todos los médicos, salvo los que se marquen
como que atienden en festivo. Las citas ya registradas no cambian.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-22 15:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'e5f6a7b8c9d0'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'schedule_block',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=True),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
        sa.Column('reason', sa.String(length=100), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['doctor_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.add_column('doctor_profile', sa.Column('works_holidays', sa.Boolean(), nullable=False,
                                              server_default=sa.false()))


def downgrade():
    op.drop_column('doctor_profile', 'works_holidays')
    op.drop_table('schedule_block')
