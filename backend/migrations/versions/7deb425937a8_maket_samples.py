"""maket samples

Revision ID: 7deb425937a8
Revises: 0df88d6a66ae
Create Date: 2026-12-12 17:14:00.867251

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '7deb425937a8'
down_revision: Union[str, Sequence[str], None] = '0df88d6a66ae'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('maket_samples',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('fetched_at', sa.TIMESTAMP(timezone=True), nullable=False),
    sa.Column('mode', sa.Text(), nullable=False),
    sa.Column('control', sa.Text(), nullable=True),
    sa.Column('environment', sa.Text(), nullable=True),
    sa.Column('running', sa.Boolean(), nullable=False),
    sa.Column('sim_day', sa.Integer(), nullable=True),
    sa.Column('sim_minute', sa.Integer(), nullable=True),
    sa.Column('power_w', sa.Double(), nullable=True),
    sa.Column('voltage_v', sa.Double(), nullable=True),
    sa.Column('current_ma', sa.Double(), nullable=True),
    sa.Column('raw', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_maket_samples'))
    )
    op.create_index(op.f('ix_maket_samples_fetched_at'), 'maket_samples', ['fetched_at'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_maket_samples_fetched_at'), table_name='maket_samples')
    op.drop_table('maket_samples')
