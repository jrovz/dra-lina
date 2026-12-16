"""Revisión humana antes de publicar un artículo del blog

Los artículos nuevos nacen como borrador; al publicar se guarda quién lo aprobó y cuándo.
Los artículos ya publicados siguen publicados, con la revisión vacía.

Revision ID: c3d4e5f6a7b8
Revises: b8c9d0e1f2a3
Create Date: 2026-12-15 16:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'c3d4e5f6a7b8'
down_revision = 'b8c9d0e1f2a3'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('blog_post', schema=None) as batch_op:
        batch_op.add_column(sa.Column('reviewed_by_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('reviewed_at', sa.DateTime(), nullable=True))
        batch_op.create_foreign_key(
            'fk_blog_post_reviewed_by_id_user', 'user', ['reviewed_by_id'], ['id']
        )


def downgrade():
    with op.batch_alter_table('blog_post', schema=None) as batch_op:
        batch_op.drop_constraint('fk_blog_post_reviewed_by_id_user', type_='foreignkey')
        batch_op.drop_column('reviewed_at')
        batch_op.drop_column('reviewed_by_id')
