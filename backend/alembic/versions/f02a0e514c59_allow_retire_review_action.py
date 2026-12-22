"""allow retire review action

Revision ID: f02a0e514c59
Revises: 106ce4a23cb8
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f02a0e514c59'
down_revision: Union[str, Sequence[str], None] = '106ce4a23cb8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD = "action IN ('approve','correct','comment','flag','reject')"
_NEW = "action IN ('approve','correct','comment','flag','reject','retire')"


def upgrade() -> None:
    """Allow a 'retire' review action."""
    op.drop_constraint('ck_clinical_reviews_action', 'clinical_reviews', type_='check')
    op.create_check_constraint('ck_clinical_reviews_action', 'clinical_reviews', _NEW)


def downgrade() -> None:
    """Restore the previous action set (fails if 'retire' rows exist)."""
    op.drop_constraint('ck_clinical_reviews_action', 'clinical_reviews', type_='check')
    op.create_check_constraint('ck_clinical_reviews_action', 'clinical_reviews', _OLD)
