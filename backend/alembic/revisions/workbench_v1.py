"""SQLite snapshot of the pre-ownership workbench. Retain existing rows."""

from alembic import op
import sqlalchemy as sa

revision = "workbench_v1"
down_revision = "04ef70a18cc4"


def upgrade():
    connection = op.get_bind()
    if connection.dialect.name != "sqlite":
        raise RuntimeError("This baseline supports SQLite only.")
    inspector = sa.inspect(connection)
    for table, columns in REQUIRED_COLUMNS.items():
        if inspector.has_table(table):
            missing = set(columns.split()) - {c["name"] for c in inspector.get_columns(table)}
            if missing:
                raise RuntimeError(f"Unrecognized legacy schema for {table}. Missing {sorted(missing)}")
    for statement in SCHEMA:
        connection.exec_driver_sql(statement)


def downgrade():
    raise RuntimeError("Restore a database backup to return to a legacy installation.")


REQUIRED_COLUMNS = {
    "ai_models": "id name repo_id filename file_path format size_bytes quantization status error_message created_at updated_at",
    "documents": "id name file_path mime_type created_at",
    "notifications": "id title message type read metadata_json created_at",
    "settings": "id key data created_at updated_at",
    "users": "id name email password_hash created_at",
    "agents": "id owner_id name description instructions model_id model trigger schedule max_execution_time max_tool_calls concurrency retries created_at updated_at",
    "refresh_tokens": "id token user_id expires_at created_at revoked",
    "agent_actions": "id agent_id agent_name execution_id prompt final_output status tool_calls_count tool_calls execution_time_seconds created_at",
    "agent_documents": "agent_id document_id",
    "agent_tools": "agent_id tool_name",
    "conversations": "id user_id agent_id model_id title messages created_at updated_at",
    "runtime": "id agent_id status started_at last_heartbeat thread_name configuration",
    "agent_outputs": "id agent_id agent_name execution_id action_id title output_type file_path file_size mime_type content_preview created_at",
}

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS ai_models (
    id CHAR(32) NOT NULL,
    name VARCHAR(255) NOT NULL,
    repo_id VARCHAR(255) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    format VARCHAR(20) NOT NULL,
    size_bytes BIGINT,
    quantization VARCHAR(50),
    status VARCHAR(50) NOT NULL,
    error_message TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id)
)""",
    """CREATE INDEX IF NOT EXISTS ix_ai_models_repo_id ON ai_models (repo_id)""",
    """CREATE TABLE IF NOT EXISTS documents (
    id CHAR(32) NOT NULL,
    name VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    mime_type VARCHAR(100),
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id)
)""",
    """CREATE TABLE IF NOT EXISTS notifications (
    id CHAR(32) NOT NULL,
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    type VARCHAR(50) NOT NULL,
    read BOOLEAN NOT NULL,
    metadata_json TEXT,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id)
)""",
    """CREATE INDEX IF NOT EXISTS ix_notifications_created_at ON notifications (created_at)""",
    """CREATE TABLE IF NOT EXISTS settings (
    id CHAR(32) NOT NULL,
    "key" VARCHAR(100) NOT NULL,
    data JSON NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id)
)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ix_settings_key ON settings ("key")""",
    """CREATE TABLE IF NOT EXISTS users (
    id CHAR(32) NOT NULL,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id)
)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email)""",
    """CREATE TABLE IF NOT EXISTS agents (
    id CHAR(32) NOT NULL,
    owner_id CHAR(32) NOT NULL,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    instructions TEXT NOT NULL,
    model_id CHAR(32) NOT NULL,
    model VARCHAR(100),
    "trigger" VARCHAR(8) DEFAULT 'manual' NOT NULL,
    schedule VARCHAR(255),
    max_execution_time INTEGER DEFAULT '10' NOT NULL,
    max_tool_calls INTEGER DEFAULT '50' NOT NULL,
    concurrency INTEGER DEFAULT '1' NOT NULL,
    retries INTEGER DEFAULT '3' NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(owner_id) REFERENCES users (id),
    FOREIGN KEY(model_id) REFERENCES ai_models (id)
)""",
    """CREATE INDEX IF NOT EXISTS ix_agents_model_id ON agents (model_id)""",
    """CREATE INDEX IF NOT EXISTS ix_agents_owner_id ON agents (owner_id)""",
    """CREATE TABLE IF NOT EXISTS refresh_tokens (
    id CHAR(32) NOT NULL,
    token VARCHAR(512) NOT NULL,
    user_id CHAR(32) NOT NULL,
    expires_at DATETIME NOT NULL,
    created_at DATETIME NOT NULL,
    revoked BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ix_refresh_tokens_token ON refresh_tokens (token)""",
    """CREATE INDEX IF NOT EXISTS ix_refresh_tokens_user_id ON refresh_tokens (user_id)""",
    """CREATE TABLE IF NOT EXISTS agent_actions (
    id CHAR(32) NOT NULL,
    agent_id CHAR(32),
    agent_name VARCHAR(100),
    execution_id VARCHAR(64),
    prompt TEXT,
    final_output TEXT NOT NULL,
    status VARCHAR(50) NOT NULL,
    tool_calls_count INTEGER NOT NULL,
    tool_calls TEXT,
    execution_time_seconds FLOAT,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(agent_id) REFERENCES agents (id) ON DELETE CASCADE
)""",
    """CREATE INDEX IF NOT EXISTS ix_agent_actions_agent_id ON agent_actions (agent_id)""",
    """CREATE INDEX IF NOT EXISTS ix_agent_actions_created_at ON agent_actions (created_at)""",
    """CREATE INDEX IF NOT EXISTS ix_agent_actions_execution_id ON agent_actions (execution_id)""",
    """CREATE TABLE IF NOT EXISTS agent_documents (
    agent_id CHAR(32) NOT NULL,
    document_id CHAR(32) NOT NULL,
    PRIMARY KEY (agent_id, document_id),
    FOREIGN KEY(agent_id) REFERENCES agents (id),
    FOREIGN KEY(document_id) REFERENCES documents (id)
)""",
    """CREATE TABLE IF NOT EXISTS agent_tools (
    agent_id CHAR(32) NOT NULL,
    tool_name VARCHAR(100) NOT NULL,
    PRIMARY KEY (agent_id, tool_name),
    FOREIGN KEY(agent_id) REFERENCES agents (id)
)""",
    """CREATE TABLE IF NOT EXISTS conversations (
    id CHAR(32) NOT NULL,
    user_id CHAR(32) NOT NULL,
    agent_id CHAR(32),
    model_id CHAR(32),
    title VARCHAR(255),
    messages JSON NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id),
    FOREIGN KEY(agent_id) REFERENCES agents (id),
    FOREIGN KEY(model_id) REFERENCES ai_models (id)
)""",
    """CREATE INDEX IF NOT EXISTS ix_conversations_agent_id ON conversations (agent_id)""",
    """CREATE INDEX IF NOT EXISTS ix_conversations_model_id ON conversations (model_id)""",
    """CREATE INDEX IF NOT EXISTS ix_conversations_user_id ON conversations (user_id)""",
    """CREATE TABLE IF NOT EXISTS runtime (
    id CHAR(32) NOT NULL,
    agent_id CHAR(32) NOT NULL,
    status VARCHAR(50) NOT NULL,
    started_at DATETIME NOT NULL,
    last_heartbeat DATETIME NOT NULL,
    thread_name VARCHAR(100),
    configuration TEXT,
    PRIMARY KEY (id),
    FOREIGN KEY(agent_id) REFERENCES agents (id) ON DELETE CASCADE
)""",
    """CREATE INDEX IF NOT EXISTS ix_runtime_agent_id ON runtime (agent_id)""",
    """CREATE TABLE IF NOT EXISTS agent_outputs (
    id CHAR(32) NOT NULL,
    agent_id CHAR(32),
    agent_name VARCHAR(100),
    execution_id VARCHAR(64),
    action_id CHAR(32),
    title VARCHAR(255) NOT NULL,
    output_type VARCHAR(50) NOT NULL,
    file_path VARCHAR(500),
    file_size INTEGER,
    mime_type VARCHAR(100),
    content_preview TEXT,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(agent_id) REFERENCES agents (id) ON DELETE CASCADE,
    FOREIGN KEY(action_id) REFERENCES agent_actions (id) ON DELETE SET NULL
)""",
    """CREATE INDEX IF NOT EXISTS ix_agent_outputs_action_id ON agent_outputs (action_id)""",
    """CREATE INDEX IF NOT EXISTS ix_agent_outputs_agent_id ON agent_outputs (agent_id)""",
    """CREATE INDEX IF NOT EXISTS ix_agent_outputs_created_at ON agent_outputs (created_at)""",
    """CREATE INDEX IF NOT EXISTS ix_agent_outputs_execution_id ON agent_outputs (execution_id)""",
]
