"""oauth2/oidc: clients + authorization_codes (Slice B)

Revision ID: 0002_oauth
Revises: 0001_initial
Create Date: 2026-12-17

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_oauth"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "clients",
        sa.Column("client_id", sa.String(100), primary_key=True),
        sa.Column("is_confidential", sa.Boolean(), nullable=False),
        sa.Column("redirect_uris", sa.ARRAY(sa.String()), nullable=False),
        sa.Column("allowed_scopes", sa.ARRAY(sa.String()), nullable=False),
        sa.Column("client_secret_hash", sa.String(255), nullable=True),
    )
    op.create_table(
        "authorization_codes",
        sa.Column("code", sa.String(255), primary_key=True),
        sa.Column("client_id", sa.String(100), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("redirect_uri", sa.String(2048), nullable=False),
        sa.Column("code_challenge", sa.String(255), nullable=False),
        sa.Column("code_challenge_method", sa.String(10), nullable=False),
        sa.Column("scope", sa.String(255), nullable=False),
        sa.Column("nonce", sa.String(255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_authorization_codes_client_id", "authorization_codes", ["client_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_authorization_codes_client_id", "authorization_codes")
    op.drop_table("authorization_codes")
    op.drop_table("clients")
