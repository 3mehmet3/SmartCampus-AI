"""fan, mode and rule_changes

Revision ID: 0df88d6a66ae
Revises: 05433e3c3623
Create Date: 2026-12-10 21:05:16.139254

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '0df88d6a66ae'
down_revision: Union[str, Sequence[str], None] = '05433e3c3623'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHECKS = [
    # table, constraint, old condition, new condition
    (
        'devices',
        'device_type_valid',
        "device_type IN ('light', 'ac', 'projector', 'other')",
        "device_type IN ('light', 'fan', 'ac', 'projector', 'other')",
    ),
    (
        'automation_rules',
        'target_type_valid',
        "target_type IN ('light', 'ac', 'any')",
        "target_type IN ('light', 'fan', 'ac', 'any')",
    ),
    (
        'sensors',
        'sensor_type_valid',
        "sensor_type IN ('motion', 'temperature', 'light', 'humidity', 'power')",
        "sensor_type IN ('motion', 'temperature', 'light', 'humidity', 'power', 'mode')",
    ),
]


def _replace_checks(new: bool) -> None:
    for table, name, old_condition, new_condition in CHECKS:
        op.drop_constraint(op.f(f'ck_{table}_{name}'), table, type_='check')
        op.create_check_constraint(name, table, new_condition if new else old_condition)


def upgrade() -> None:
    """Upgrade schema."""
    _replace_checks(new=True)
    op.create_table('rule_changes',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('rule_id', sa.BigInteger(), nullable=False),
    sa.Column('old_params', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('new_params', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('suggestion', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('llm_interaction_id', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('approved_at', sa.TIMESTAMP(timezone=True), nullable=True),
    sa.Column('rejected_at', sa.TIMESTAMP(timezone=True), nullable=True),
    sa.Column('reverted_at', sa.TIMESTAMP(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['llm_interaction_id'], ['llm_interactions.id'], name=op.f('fk_rule_changes_llm_interaction_id_llm_interactions')),
    sa.ForeignKeyConstraint(['rule_id'], ['automation_rules.id'], name=op.f('fk_rule_changes_rule_id_automation_rules')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rule_changes'))
    )


def downgrade() -> None:
    """Downgrade schema. Fails while fan devices, fan rules or mode sensors exist."""
    op.drop_table('rule_changes')
    _replace_checks(new=False)
