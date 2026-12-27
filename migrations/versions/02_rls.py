"""PostgreSQL defense in depth for personal content tables."""

from alembic import op

revision = "02_rls"
down_revision = "011e9ba6cf7a"
tables = ("records", "revisions", "ai_cache")


def upgrade():
    if op.get_bind().dialect.name == "postgresql":
        for table in tables:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"""CREATE POLICY personal ON {table}
                USING (user_id = NULLIF(current_setting('app.user_id',true),'')::int)
                WITH CHECK (user_id = NULLIF(current_setting('app.user_id',true),'')::int)""")


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        for table in tables:
            op.execute(f"DROP POLICY personal ON {table}")
            op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
