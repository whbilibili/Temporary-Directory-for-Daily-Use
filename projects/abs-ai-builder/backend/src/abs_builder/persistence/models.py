from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    text,
)

metadata = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)

sessions = Table(
    "sessions",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("operator_id", String(64), nullable=False, index=True),
    Column("active_plan_version", Integer),
    Column("active_message_id", String(36)),
    Column("created_at", String(32), nullable=False),
    Column("updated_at", String(32), nullable=False),
)

messages = Table(
    "messages",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("session_id", ForeignKey("sessions.id"), nullable=False),
    Column("client_message_id", String(36)),
    Column("role", String(16), nullable=False),
    Column("status", String(24), nullable=False),
    Column("content", Text, nullable=False),
    Column("created_at", String(32), nullable=False),
    UniqueConstraint("session_id", "client_message_id"),
    Index("ix_messages_session_timeline", "session_id", "created_at", "id"),
)

plan_versions = Table(
    "plan_versions",
    metadata,
    Column("session_id", ForeignKey("sessions.id"), primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("schema_version", Integer, nullable=False),
    Column("plan_hash", String(64), nullable=False),
    Column("payload_json", JSON, nullable=False),
    Column("base_version", Integer),
    Column("diff_json", JSON),
    Column("source_message_id", ForeignKey("messages.id"), nullable=False),
    Column("created_at", String(32), nullable=False),
    ForeignKeyConstraint(
        ["session_id", "base_version"],
        ["plan_versions.session_id", "plan_versions.version"],
    ),
)

confirmations = Table(
    "confirmations",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("session_id", String(36), nullable=False),
    Column("version", Integer, nullable=False),
    Column("plan_hash", String(64), nullable=False),
    Column("operator_id", String(64), nullable=False),
    Column("target_fingerprint", String(64), nullable=False),
    Column("target_json", JSON, nullable=False),
    Column("confirmed_at", String(32), nullable=False),
    ForeignKeyConstraint(
        ["session_id", "version"], ["plan_versions.session_id", "plan_versions.version"]
    ),
    UniqueConstraint("session_id", "version", "target_fingerprint"),
)

build_runs = Table(
    "build_runs",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("session_id", ForeignKey("sessions.id"), nullable=False),
    Column(
        "confirmation_id", ForeignKey("confirmations.id"), nullable=False, unique=True
    ),
    Column("snapshot_json", JSON, nullable=False),
    Column("state", String(16), nullable=False),
    Column("last_seq", Integer, nullable=False, server_default="0"),
    Column("resume_request_id", String(36)),
    Column("result_json", JSON),
    Column("created_at", String(32), nullable=False),
    Column("updated_at", String(32), nullable=False),
    Index("ix_build_runs_state_created", "state", "created_at"),
    Index(
        "uq_build_runs_active_session",
        "session_id",
        unique=True,
        sqlite_where=text("state IN ('QUEUED', 'RUNNING', 'VERIFYING', 'PAUSED')"),
    ),
)

build_steps = Table(
    "build_steps",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("run_id", ForeignKey("build_runs.id"), nullable=False),
    Column("step_key", String(128), nullable=False),
    Column("position", Integer, nullable=False),
    Column("phase", String(32), nullable=False),
    Column("operation", String(32), nullable=False),
    Column("logical_ref", String(128), nullable=False),
    Column("input_digest", String(64), nullable=False),
    Column("dependency_keys", JSON, nullable=False),
    Column("status", String(16), nullable=False),
    Column("verification_json", JSON),
    UniqueConstraint("run_id", "step_key"),
    Index("ix_build_steps_run_position", "run_id", "position"),
)

step_attempts = Table(
    "step_attempts",
    metadata,
    Column("step_id", ForeignKey("build_steps.id"), primary_key=True),
    Column("attempt_no", Integer, primary_key=True),
    Column("dispatch_state", String(16), nullable=False),
    Column("operation_key", String(64), nullable=False, unique=True),
    Column("input_summary", JSON, nullable=False),
    Column("api_status", Integer),
    Column("api_request_id", String(128)),
    Column("api_receipt", JSON),
    Column("outcome", String(24)),
    Column("error_code", String(48)),
    Column("error_message", Text),
    Column("reconciliation_evidence", JSON),
    Column("started_at", String(32), nullable=False),
    Column("finished_at", String(32)),
)

resource_mappings = Table(
    "resource_mappings",
    metadata,
    Column("run_id", ForeignKey("build_runs.id"), primary_key=True),
    Column("kind", String(24), primary_key=True),
    Column("logical_ref", String(128), primary_key=True),
    Column("platform_id", String(128), nullable=False),
    Column("parent_platform_id", String(128)),
    Column("derived", Boolean, nullable=False, server_default=text("0")),
    Column("evidence_json", JSON),
    Column("verified_at", String(32)),
)

run_events = Table(
    "run_events",
    metadata,
    Column("run_id", ForeignKey("build_runs.id"), primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("event_type", String(36), nullable=False),
    Column("public_payload_json", JSON, nullable=False),
    Column("created_at", String(32), nullable=False),
)
