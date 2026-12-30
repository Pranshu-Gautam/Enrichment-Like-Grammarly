"""Adopt the legacy schema without dropping existing tables or prospect records.

The snapshot is frozen here; future model changes require a new revision.
"""
from alembic import op
import sqlalchemy as sa
import sqlmodel

revision = 'b8c10dcfce9f'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    if not sa.inspect(bind).has_table('workspace'):
        op.create_table('workspace', sa.Column('id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('name', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('slug', sa.String(), nullable=True), sa.Column('settings_json', sa.JSON(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.PrimaryKeyConstraint('id'))
        op.create_index(op.f('ix_workspace_slug'), 'workspace', ['slug'], unique=True)
    if not sa.inspect(bind).has_table('user'):
        op.create_table('user', sa.Column('id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('workspace_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('email', sa.String(), nullable=False), sa.Column('full_name', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('hashed_password', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index(op.f('ix_user_email'), 'user', ['email'], unique=True)
        op.create_index(op.f('ix_user_workspace_id'), 'user', ['workspace_id'], unique=False)
    if not sa.inspect(bind).has_table('lookup'):
        op.create_table('lookup', sa.Column('id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('workspace_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('user_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('selected_text', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('page_url', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('page_title', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('context_snippet', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('resolved_status', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('quick_status', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('deep_status', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('hubspot_status', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('selected_candidate_id', sqlmodel.sql.sqltypes.AutoString(), nullable=True), sa.Column('quick_brief_json', sa.JSON(), nullable=False), sa.Column('deep_dossier_json', sa.JSON(), nullable=False), sa.Column('deep_job_id', sqlmodel.sql.sqltypes.AutoString(), nullable=True), sa.Column('last_error', sa.Text(), nullable=True), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False), sa.ForeignKeyConstraint(['user_id'], ['user.id']), sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index(op.f('ix_lookup_deep_status'), 'lookup', ['deep_status'], unique=False)
        op.create_index(op.f('ix_lookup_hubspot_status'), 'lookup', ['hubspot_status'], unique=False)
        op.create_index(op.f('ix_lookup_quick_status'), 'lookup', ['quick_status'], unique=False)
        op.create_index(op.f('ix_lookup_resolved_status'), 'lookup', ['resolved_status'], unique=False)
        op.create_index(op.f('ix_lookup_selected_candidate_id'), 'lookup', ['selected_candidate_id'], unique=False)
        op.create_index(op.f('ix_lookup_user_id'), 'lookup', ['user_id'], unique=False)
        op.create_index(op.f('ix_lookup_workspace_id'), 'lookup', ['workspace_id'], unique=False)
    if not sa.inspect(bind).has_table('candidate'):
        op.create_table('candidate', sa.Column('id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('lookup_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('full_name', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('role', sqlmodel.sql.sqltypes.AutoString(), nullable=True), sa.Column('company', sqlmodel.sql.sqltypes.AutoString(), nullable=True), sa.Column('linkedin_url', sqlmodel.sql.sqltypes.AutoString(), nullable=True), sa.Column('summary', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('confidence', sa.Float(), nullable=False), sa.Column('is_selected', sa.Boolean(), nullable=False), sa.Column('provider', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.ForeignKeyConstraint(['lookup_id'], ['lookup.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index(op.f('ix_candidate_lookup_id'), 'candidate', ['lookup_id'], unique=False)
    if not sa.inspect(bind).has_table('contactmethod'):
        op.create_table('contactmethod', sa.Column('id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('lookup_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('kind', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('value', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('confidence_tier', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('provider', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('source_url', sqlmodel.sql.sqltypes.AutoString(), nullable=True), sa.Column('notes', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.ForeignKeyConstraint(['lookup_id'], ['lookup.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index(op.f('ix_contactmethod_lookup_id'), 'contactmethod', ['lookup_id'], unique=False)
    if not sa.inspect(bind).has_table('crmexport'):
        op.create_table('crmexport', sa.Column('id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('lookup_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('target', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('status', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('external_object_id', sqlmodel.sql.sqltypes.AutoString(), nullable=True), sa.Column('payload_json', sa.JSON(), nullable=False), sa.Column('result_json', sa.JSON(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False), sa.ForeignKeyConstraint(['lookup_id'], ['lookup.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index(op.f('ix_crmexport_lookup_id'), 'crmexport', ['lookup_id'], unique=False)
    if not sa.inspect(bind).has_table('researchfinding'):
        op.create_table('researchfinding', sa.Column('id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('lookup_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('category', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('title', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('detail', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('citations_json', sa.JSON(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.ForeignKeyConstraint(['lookup_id'], ['lookup.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index(op.f('ix_researchfinding_lookup_id'), 'researchfinding', ['lookup_id'], unique=False)
    if not sa.inspect(bind).has_table('sourcedocument'):
        op.create_table('sourcedocument', sa.Column('id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('lookup_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('title', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('url', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('snippet', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('source_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('provider', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('credibility', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.ForeignKeyConstraint(['lookup_id'], ['lookup.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index(op.f('ix_sourcedocument_lookup_id'), 'sourcedocument', ['lookup_id'], unique=False)
    if not sa.inspect(bind).has_table('workspaceintegration'):
        op.create_table('workspaceintegration', sa.Column('workspace_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('token_ciphertext', sqlmodel.sql.sqltypes.AutoString(), nullable=False), sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False), sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']), sa.PrimaryKeyConstraint('workspace_id'))
    foreign_keys = sa.inspect(bind).get_foreign_keys('lookup')
    if not any(fk['constrained_columns'] == ['selected_candidate_id'] for fk in foreign_keys):
        with op.batch_alter_table('lookup') as batch:
            batch.create_foreign_key('fk_lookup_selected_candidate', 'candidate', ['selected_candidate_id'], ['id'])

def downgrade():
    raise RuntimeError('Baseline downgrade is intentionally disabled. Restore a verified backup instead.')
