"""clean facts: the text hash and skip reason of a version, the address keys of a document

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


# New nullable columns only, so the deploy is expand-only.
def upgrade() -> None:
    # Null text_sha256 means that the version has no text we could index.
    op.execute("alter table document_versions add column text_sha256 text, add column skip_reason text")
    # url_key is equal for all spellings of one address; translation_key is that of the English page.
    op.execute("alter table documents add column url_key text, add column translation_key text")
    op.execute("create index document_versions_text_sha256_idx on document_versions (text_sha256)")
    op.execute("create index documents_url_key_idx on documents (url_key)")


# Remove the columns; their indexes go with them.
def downgrade() -> None:
    op.execute("alter table documents drop column url_key, drop column translation_key")
    op.execute("alter table document_versions drop column text_sha256, drop column skip_reason")
