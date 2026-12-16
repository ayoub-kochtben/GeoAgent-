"""Schéma initial GeoAgent AI.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.geometry import Geometry

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def _ts(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    bind = op.get_bind()
    pg = bind.dialect.name == "postgresql"
    if pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "users",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False, server_default=""),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False, server_default="user"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        _ts("created_at"),
        sa.CheckConstraint("role in ('user','admin')", name="ck_users_role"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "projects",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("owner_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("study_area_geometry", Geometry(), nullable=True),
        sa.Column("crs", sa.String(40), nullable=False, server_default="EPSG:4326"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        _ts("created_at"), _ts("updated_at"),
    )
    op.create_index("ix_projects_owner_id", "projects", ["owner_id"])

    op.create_table(
        "data_layers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("layer_type", sa.String(10), nullable=False),
        sa.Column("source_type", sa.String(12), nullable=False),
        sa.Column("role", sa.String(20), nullable=False, server_default="other"),
        sa.Column("storage_key", sa.String(400), nullable=False),
        sa.Column("source_metadata", sa.JSON(), nullable=False),
        sa.Column("crs", sa.String(40), nullable=False),
        sa.Column("bounds", Geometry(), nullable=True),
        sa.Column("feature_count", sa.Integer(), nullable=True),
        _ts("created_at"),
        sa.CheckConstraint("layer_type in ('vector','raster')", name="ck_layers_type"),
    )
    op.create_index("ix_data_layers_project_id", "data_layers", ["project_id"])

    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("analysis_type", sa.String(40), nullable=False),
        sa.Column("algorithm_version", sa.String(20), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("progress", sa.Float(), nullable=False, server_default="0"),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("input_layer_ids", sa.JSON(), nullable=False),
        sa.Column("output_layer_ids", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false()),
        _ts("created_at"), _ts("started_at", True), _ts("completed_at", True),
        sa.CheckConstraint("status in ('queued','running','succeeded','failed','cancelled')", name="ck_runs_status"),
    )
    op.create_index("ix_analysis_runs_project_id", "analysis_runs", ["project_id"])
    op.create_index("ix_analysis_runs_user_id", "analysis_runs", ["user_id"])
    op.create_index("ix_analysis_runs_status", "analysis_runs", ["status"])
    op.create_index("ix_analysis_runs_created_at", "analysis_runs", ["created_at"])
    op.create_index("ix_analysis_runs_project_created", "analysis_runs", ["project_id", "created_at"])

    op.create_table(
        "agent_conversations",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        _ts("created_at"),
    )
    op.create_index("ix_agent_conversations_project_id", "agent_conversations", ["project_id"])
    op.create_index("ix_agent_conversations_user_id", "agent_conversations", ["user_id"])

    op.create_table(
        "agent_messages",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("conversation_id", sa.String(32), sa.ForeignKey("agent_conversations.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("role", sa.String(12), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tool_metadata", sa.JSON(), nullable=False),
        _ts("created_at"),
    )
    op.create_index("ix_agent_messages_conversation_id", "agent_messages", ["conversation_id"])

    op.create_table(
        "reports",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("analysis_run_id", sa.String(32), sa.ForeignKey("analysis_runs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("title", sa.String(200), nullable=False, server_default=""),
        sa.Column("question", sa.Text(), nullable=False, server_default=""),
        sa.Column("storage_key", sa.String(400), nullable=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        _ts("created_at"),
    )
    op.create_index("ix_reports_project_id", "reports", ["project_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(32), nullable=True),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("target_type", sa.String(30), nullable=False, server_default=""),
        sa.Column("target_id", sa.String(32), nullable=False, server_default=""),
        sa.Column("details", sa.JSON(), nullable=False),
        _ts("created_at"),
    )
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    if pg:
        op.create_index("ix_projects_study_area_gist", "projects", ["study_area_geometry"], postgresql_using="gist")
        op.create_index("ix_data_layers_bounds_gist", "data_layers", ["bounds"], postgresql_using="gist")


def downgrade() -> None:
    for table in ("audit_logs", "reports", "agent_messages", "agent_conversations", "analysis_runs", "data_layers",
                  "projects", "users"):
        op.drop_table(table)
