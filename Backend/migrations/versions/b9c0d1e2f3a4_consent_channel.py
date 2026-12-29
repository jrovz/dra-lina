"""Canal por el que se obtuvo la autorización y quién la registró

Todas las autorizaciones anteriores se dieron en el formulario de la web.

Revision ID: b9c0d1e2f3a4
Revises: a8b9c0d1e2f3
Create Date: 2026-12-29 16:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'b9c0d1e2f3a4'
down_revision = 'a8b9c0d1e2f3'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('consent_record', sa.Column('channel', sa.String(length=20), nullable=False, server_default='web'))
    op.add_column('consent_record', sa.Column('recorded_by_id', sa.Integer(), nullable=True))


def downgrade():
    op.drop_column('consent_record', 'recorded_by_id')
    op.drop_column('consent_record', 'channel')
