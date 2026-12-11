"""solicitudes de los titulares (Ley 1581): data_request

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-12-11 17:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b8c9d0e1f2a3'
down_revision = 'a7b8c9d0e1f2'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'data_request',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('radicado', sa.String(length=20), nullable=True),
        sa.Column('type', sa.String(length=30), nullable=False),
        sa.Column('status', sa.String(length=20), server_default='recibida', nullable=False),
        sa.Column('requester_name', sa.String(length=100), nullable=False),
        sa.Column('requester_document', sa.String(length=30), nullable=False),
        sa.Column('acting_as', sa.String(length=20), nullable=False),
        sa.Column('on_behalf_of', sa.String(length=100), nullable=True),
        sa.Column('contact_channel', sa.String(length=10), nullable=False),
        sa.Column('contact_value', sa.String(length=120), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('policy_version', sa.String(length=40), nullable=False),
        sa.Column('ip_hash', sa.String(length=64), nullable=True),
        sa.Column('patient_id', sa.Integer(), nullable=True),
        sa.Column('received_at', sa.DateTime(), nullable=False),
        sa.Column('due_date', sa.Date(), nullable=False),
        sa.Column('extended_at', sa.DateTime(), nullable=True),
        sa.Column('extension_reason', sa.Text(), nullable=True),
        sa.Column('responded_at', sa.DateTime(), nullable=True),
        sa.Column('response_summary', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['patient_id'], ['patient.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('radicado'),
    )
    with op.batch_alter_table('data_request') as batch:
        batch.create_index('ix_data_request_status', ['status'])
        batch.create_index('ix_data_request_patient_id', ['patient_id'])


def downgrade():
    with op.batch_alter_table('data_request') as batch:
        batch.drop_index('ix_data_request_patient_id')
        batch.drop_index('ix_data_request_status')
    op.drop_table('data_request')
