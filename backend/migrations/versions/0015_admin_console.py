"""administration console: account lifecycle, revocable sessions, invitations, password resets, API keys,
public data requests with fulfilment runs, throttling, and the system monitor tables

Revision ID: 0015
Revises: 0014

Existing accounts keep working: `status` is backfilled from `is_active`, and `email_verified_at` from
`created_at`, so nobody is asked to confirm an address an administrator already vouched for. The old `is_active`
column stays (with a default) so a process still running the previous release during a deploy keeps working;
a later migration can drop it.
"""
import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

TZ = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("users", sa.Column("status", sa.String(20), nullable=False, server_default="active"))
    op.add_column("users", sa.Column("organization", sa.String(200)))
    op.add_column("users", sa.Column("country", sa.String(3)))
    op.add_column("users", sa.Column("gender", sa.String(20)))
    op.add_column("users", sa.Column("language", sa.String(2), nullable=False, server_default="en"))
    op.add_column("users", sa.Column("session_version", sa.Integer, nullable=False, server_default="1"))
    op.add_column("users", sa.Column("email_verified_at", TZ))
    op.add_column("users", sa.Column("email_verification_token_hash", sa.String(64)))
    op.add_column("users", sa.Column("email_verification_expires_at", TZ))
    op.add_column("users", sa.Column("approved_at", TZ))
    op.execute("UPDATE users SET status = CASE WHEN is_active THEN 'active' ELSE 'disabled' END, "
               "email_verified_at = created_at, approved_at = created_at")
    op.alter_column("users", "is_active", server_default=sa.true(), nullable=True)
    op.create_index("ix_users_status", "users", ["status"])

    op.create_table("revoked_sessions",
                    sa.Column("jti", sa.String(64), primary_key=True),
                    sa.Column("user_id", sa.String(64)),
                    sa.Column("revoked_at", TZ, nullable=False),
                    sa.Column("expires_at", TZ, nullable=False))
    op.create_index("ix_revoked_sessions_expires_at", "revoked_sessions", ["expires_at"])

    op.create_table("password_reset_tokens",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
                    sa.Column("created_at", TZ, nullable=False),
                    sa.Column("expires_at", TZ, nullable=False),
                    sa.Column("used_at", TZ))
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])

    op.create_table("user_invitations",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("email", sa.String(200), nullable=False, unique=True),
                    sa.Column("role", sa.String(20), nullable=False),
                    sa.Column("invited_by", sa.String(64)),
                    sa.Column("subject", sa.String(200)),
                    sa.Column("message", sa.Text),
                    sa.Column("created_at", TZ, nullable=False),
                    sa.Column("last_sent_at", TZ),
                    sa.Column("send_count", sa.Integer, nullable=False),
                    sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
                    sa.Column("expires_at", TZ, nullable=False),
                    sa.Column("used_at", TZ),
                    sa.Column("registered_at", TZ))

    op.create_table("api_keys",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
                    sa.Column("prefix", sa.String(24), nullable=False),
                    sa.Column("label", sa.String(200), nullable=False),
                    sa.Column("organization", sa.String(200)),
                    sa.Column("contact_email", sa.String(200)),
                    sa.Column("rate_limit_per_hour", sa.Integer),
                    sa.Column("notes", sa.Text),
                    sa.Column("created_by", sa.String(64)),
                    sa.Column("created_at", TZ, nullable=False),
                    sa.Column("last_used_at", TZ),
                    sa.Column("revoked_at", TZ))
    op.create_index("ix_api_keys_prefix", "api_keys", ["prefix"])
    op.create_index("ix_api_keys_revoked_at", "api_keys", ["revoked_at"])
    op.create_table("api_key_usage",
                    sa.Column("key_id", sa.String(64), primary_key=True),
                    sa.Column("hour", TZ, primary_key=True),
                    sa.Column("count", sa.Integer, nullable=False))

    op.create_table("throttle_hits",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("bucket", sa.String(40), nullable=False),
                    sa.Column("key_hash", sa.String(64), nullable=False),
                    sa.Column("at", TZ, nullable=False))
    op.create_index("ix_throttle_bucket_key_at", "throttle_hits", ["bucket", "key_hash", "at"])

    op.execute("CREATE SEQUENCE IF NOT EXISTS data_request_number_seq")
    op.create_table("data_requests",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("number", sa.Integer, nullable=False, unique=True),
                    sa.Column("reference", sa.String(24), nullable=False, unique=True),
                    sa.Column("created_at", TZ, nullable=False),
                    sa.Column("name", sa.String(200), nullable=False),
                    sa.Column("email", sa.String(200), nullable=False),
                    sa.Column("organization", sa.String(200)),
                    sa.Column("role_title", sa.String(200)),
                    sa.Column("country", sa.String(3)),
                    sa.Column("contact_ok", sa.Boolean, nullable=False),
                    sa.Column("language", sa.String(2), nullable=False),
                    sa.Column("topic", sa.String(80)),
                    sa.Column("indicator_ids", sa.JSON, nullable=False),
                    sa.Column("country_codes", sa.JSON, nullable=False),
                    sa.Column("spatial_scope", sa.String(20)),
                    sa.Column("time_period", sa.String(120)),
                    sa.Column("period_start", sa.Date),
                    sa.Column("period_end", sa.Date),
                    sa.Column("format_preferred", sa.String(20)),
                    sa.Column("description", sa.Text, nullable=False),
                    sa.Column("seen_on_platform", sa.String(10)),
                    sa.Column("seen_link", sa.String(500)),
                    sa.Column("reason", sa.Text),
                    sa.Column("needed_by", sa.String(20)),
                    sa.Column("status", sa.String(30), nullable=False),
                    sa.Column("resolution", sa.String(30)),
                    sa.Column("assigned_to", sa.String(200)),
                    sa.Column("priority", sa.String(10), nullable=False),
                    sa.Column("target_date", sa.Date),
                    sa.Column("admin_note", sa.Text),
                    sa.Column("message_to_requester", sa.Text),
                    sa.Column("closed_at", TZ),
                    sa.CheckConstraint("status IN ('new','in_review','awaiting_clarification','in_progress','closed')",
                                       name="ck_data_requests_status"),
                    sa.CheckConstraint("resolution IS NULL OR resolution IN ('fulfilled','already_available',"
                                       "'unavailable','out_of_scope','withdrawn','duplicate','spam')",
                                       name="ck_data_requests_resolution"),
                    sa.CheckConstraint("priority IN ('low','normal','high','urgent')", name="ck_data_requests_priority"),
                    sa.CheckConstraint("(status = 'closed') = (resolution IS NOT NULL)",
                                       name="ck_data_requests_closed_has_resolution"))
    op.create_index("ix_data_requests_email", "data_requests", ["email"])
    op.create_index("ix_data_requests_status_created", "data_requests", ["status", "created_at"])
    op.create_table("data_request_events",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("request_id", sa.String(64), sa.ForeignKey("data_requests.id", ondelete="CASCADE"),
                              nullable=False),
                    sa.Column("created_at", TZ, nullable=False),
                    sa.Column("actor", sa.String(200), nullable=False),
                    sa.Column("event_type", sa.String(40), nullable=False),
                    sa.Column("old_value", sa.Text),
                    sa.Column("new_value", sa.Text),
                    sa.Column("note", sa.Text))
    op.create_index("ix_data_request_events_request_id", "data_request_events", ["request_id"])
    op.create_table("fulfil_runs",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("request_id", sa.String(64), sa.ForeignKey("data_requests.id", ondelete="CASCADE"),
                              nullable=False),
                    sa.Column("run_key", sa.String(24), nullable=False),
                    sa.Column("owner", sa.String(80), nullable=False),
                    sa.Column("requested_by", sa.String(200)),
                    sa.Column("status", sa.String(20), nullable=False),
                    sa.Column("started_at", TZ, nullable=False),
                    sa.Column("finished_at", TZ),
                    sa.Column("error", sa.Text),
                    sa.Column("params", sa.JSON, nullable=False),
                    sa.Column("files", sa.JSON, nullable=False),
                    sa.Column("withheld", sa.JSON, nullable=False))
    op.create_index("ix_fulfil_runs_request_id", "fulfil_runs", ["request_id"])

    op.create_table("system_issues",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("fingerprint", sa.String(32), nullable=False, unique=True),
                    sa.Column("title", sa.String(300), nullable=False),
                    sa.Column("source", sa.String(20), nullable=False),
                    sa.Column("route", sa.String(300)),
                    sa.Column("exception_type", sa.String(120)),
                    sa.Column("severity", sa.String(10), nullable=False),
                    sa.Column("status", sa.String(20), nullable=False),
                    sa.Column("first_seen", TZ, nullable=False),
                    sa.Column("last_seen", TZ, nullable=False),
                    sa.Column("count", sa.Integer, nullable=False),
                    sa.Column("assignee", sa.String(200)),
                    sa.Column("resolution_note", sa.Text),
                    sa.Column("resolved_at", TZ))
    op.create_table("system_events",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("at", TZ, nullable=False),
                    sa.Column("source", sa.String(20), nullable=False),
                    sa.Column("level", sa.String(10), nullable=False),
                    sa.Column("message", sa.Text, nullable=False),
                    sa.Column("route", sa.String(300)),
                    sa.Column("status_code", sa.Integer),
                    sa.Column("request_id", sa.String(64)),
                    sa.Column("exception_type", sa.String(120)),
                    sa.Column("stack", sa.Text),
                    sa.Column("release_sha", sa.String(40)),
                    sa.Column("frontend_sha", sa.String(40)),
                    sa.Column("issue_id", sa.String(64)))
    op.create_index("ix_system_events_at", "system_events", ["at"])
    op.create_index("ix_system_events_level_at", "system_events", ["level", "at"])
    op.create_index("ix_system_events_request_id", "system_events", ["request_id"])
    op.create_index("ix_system_events_issue_id", "system_events", ["issue_id"])
    op.create_table("deployments",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("sha", sa.String(40), nullable=False, unique=True),
                    sa.Column("environment", sa.String(20), nullable=False),
                    sa.Column("version", sa.String(40)),
                    sa.Column("booted_at", TZ, nullable=False))
    op.create_table("user_reports",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("created_at", TZ, nullable=False),
                    sa.Column("kind", sa.String(10), nullable=False),
                    sa.Column("category", sa.String(40)),
                    sa.Column("message", sa.Text, nullable=False),
                    sa.Column("page", sa.String(500)),
                    sa.Column("email", sa.String(200)),
                    sa.Column("user_id", sa.String(64)),
                    sa.Column("status", sa.String(10), nullable=False),
                    sa.Column("issue_id", sa.String(64)),
                    sa.Column("request_id", sa.String(64)))


def downgrade() -> None:
    for t in ("user_reports", "deployments", "system_events", "system_issues", "fulfil_runs", "data_request_events",
              "data_requests", "throttle_hits", "api_key_usage", "api_keys", "user_invitations",
              "password_reset_tokens", "revoked_sessions"):
        op.drop_table(t)
    op.execute("DROP SEQUENCE IF EXISTS data_request_number_seq")
    op.execute("UPDATE users SET is_active = (status = 'active')")
    op.alter_column("users", "is_active", nullable=False)
    op.drop_index("ix_users_status", "users")
    for c in ("approved_at", "email_verification_expires_at", "email_verification_token_hash", "email_verified_at",
              "session_version", "language", "gender", "country", "organization", "status"):
        op.drop_column("users", c)
