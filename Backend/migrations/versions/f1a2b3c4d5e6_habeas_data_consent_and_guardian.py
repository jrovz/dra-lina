"""habeas data: autorizaciones, responsable legal y señal de menor

Revision ID: f1a2b3c4d5e6
Revises: e7f8a9b0c1d2
Create Date: 2026-12-11 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f1a2b3c4d5e6'
down_revision = 'e7f8a9b0c1d2'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('appointment') as batch:
        batch.add_column(sa.Column('is_minor', sa.Boolean(), nullable=False, server_default=sa.false()))

    with op.batch_alter_table('patient') as batch:
        batch.alter_column('phone', existing_type=sa.String(length=20), nullable=True)

    op.create_table(
        'legal_guardian',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('appointment_id', sa.Integer(), sa.ForeignKey('appointment.id'), nullable=False, unique=True),
        sa.Column('full_name', sa.String(length=100), nullable=False),
        sa.Column('document_type', sa.String(length=5), nullable=False),
        sa.Column('document_number', sa.String(length=30), nullable=False),
        sa.Column('relationship', sa.String(length=30), nullable=False),
        sa.Column('relationship_detail', sa.String(length=60), nullable=True),
        sa.Column('phone', sa.String(length=20), nullable=False),
        sa.Column('email', sa.String(length=120), nullable=True),
        sa.Column('accompanies', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
    )

    op.create_table(
        'consent_record',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('patient_id', sa.Integer(), sa.ForeignKey('patient.id'), nullable=False),
        sa.Column('appointment_id', sa.Integer(), sa.ForeignKey('appointment.id'), nullable=True),
        sa.Column('policy_version', sa.String(length=40), nullable=False),
        sa.Column('scope_general', sa.Boolean(), nullable=False),
        sa.Column('scope_sensitive', sa.Boolean(), nullable=False),
        sa.Column('scope_reminders', sa.Boolean(), nullable=False),
        sa.Column('granted_by', sa.String(length=20), nullable=False),
        sa.Column('guardian_id', sa.Integer(), sa.ForeignKey('legal_guardian.id'), nullable=True),
        sa.Column('ip_hash', sa.String(length=64), nullable=True),
        sa.Column('user_agent', sa.String(length=200), nullable=True),
        sa.Column('text_hash', sa.String(length=64), nullable=False),
        sa.Column('granted_at', sa.DateTime(), nullable=False),
        sa.Column('revoked_at', sa.DateTime(), nullable=True),
    )
    op.create_index('ix_consent_record_patient_id', 'consent_record', ['patient_id'])


def downgrade():
    op.drop_index('ix_consent_record_patient_id', table_name='consent_record')
    op.drop_table('consent_record')
    op.drop_table('legal_guardian')
    # Los menores sin celular propio impiden volver a NOT NULL: se rellena con vacío
    op.execute("UPDATE patient SET phone = '' WHERE phone IS NULL")
    with op.batch_alter_table('patient') as batch:
        batch.alter_column('phone', existing_type=sa.String(length=20), nullable=False)
    with op.batch_alter_table('appointment') as batch:
        batch.drop_column('is_minor')
