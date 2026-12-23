"""message branches

Revision ID: 7e4a1b9c6d08
Revises: 5c1d8e7f2b34
Create Date: 2026-12-24 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7e4a1b9c6d08'
down_revision: Union[str, Sequence[str], None] = '5c1d8e7f2b34'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('messages', sa.Column('parent_id', sa.Integer(), nullable=True))
    op.add_column('chats', sa.Column('active_leaf_id', sa.Integer(), nullable=True))
    # old chats are one straight line: every message follows the previous one
    op.execute(
        "UPDATE messages SET parent_id = (SELECT max(p.id) FROM messages p "
        "WHERE p.chat_id = messages.chat_id AND p.id < messages.id)"
    )


def downgrade() -> None:
    """Downgrade schema (messages of all branches stay, in the order they were written)."""
    op.drop_column('chats', 'active_leaf_id')
    op.drop_column('messages', 'parent_id')
