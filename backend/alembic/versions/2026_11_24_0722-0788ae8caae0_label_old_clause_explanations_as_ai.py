"""label old clause explanations as ai

Step 8.3 (found while testing the migrations): clauses explained before step 6.6 have plain_english but no
plain_english_source, so the contract page and reports showed them with NO label at all, neither "AI-written" nor
"Your explanation". Before 6.6 only the analysis (or the demo seed, which stands for one) could write an explanation,
so they are all marked "ai". Data only: the schema doesn't change.

Downgrade: nothing to undo. The rows were unlabelled before, and after a downgrade to 836b7ddbadbc the column is
dropped anyway by the next step down.

Revision ID: 0788ae8caae0
Revises: b8ca5249048d
Create Date: 2026-11-24 07:22:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0788ae8caae0'
down_revision: Union[str, Sequence[str], None] = 'b8ca5249048d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Every explanation without a source was written by the analysis."""
    op.execute("UPDATE clauses SET plain_english_source = 'ai' WHERE plain_english IS NOT NULL AND plain_english_source IS NULL")


def downgrade() -> None:
    """Data only, nothing to undo (see the module docstring)."""
