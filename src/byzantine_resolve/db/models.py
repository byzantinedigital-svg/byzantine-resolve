"""SQLAlchemy database models for Byzantine Resolve."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from byzantine_resolve.db.base import Base


class InvestigationRecord(Base):
    """Persistent representation of an investigation."""

    __tablename__ = "investigations"

    __table_args__ = (
        ForeignKeyConstraint(
            ["root_cause_hypothesis_id", "id"],
            ["hypotheses.id", "hypotheses.investigation_id"],
            name="fk_investigation_root_cause",
            ondelete="RESTRICT",
            use_alter=True,
        ),
        CheckConstraint(
            "category IN ('it_support', 'cybersecurity')",
            name="valid_category",
        ),
        CheckConstraint(
    "investigation_type IN ('legacy', 'simulation', 'custom')",
    name="valid_investigation_type",
),
        CheckConstraint(
            "mode IN ('learning', 'professional')",
            name="valid_mode",
        ),
        CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved', 'closed')",
            name="valid_status",
        ),
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="valid_severity",
        ),
        CheckConstraint(
            "length(trim(title)) BETWEEN 1 AND 200",
            name="valid_title",
        ),
        CheckConstraint(
            "length(trim(description)) BETWEEN 1 AND 10000",
            name="valid_description",
        ),
        CheckConstraint(
            "updated_at >= created_at",
            name="valid_timestamp_order",
        ),
        CheckConstraint(
            "status NOT IN ('resolved', 'closed') OR "
            "(root_cause_hypothesis_id IS NOT NULL "
            "AND resolution_summary IS NOT NULL "
            "AND length(trim(resolution_summary)) > 0 "
            "AND resolved_by IS NOT NULL "
            "AND length(trim(resolved_by)) > 0 "
            "AND resolved_at IS NOT NULL)",
            name="required_resolution_details",
        ),
        CheckConstraint(
            "resolved_at IS NULL OR (resolved_at >= created_at AND resolved_at <= updated_at)",
            name="valid_resolution_timestamp",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    investigation_type: Mapped[str] = mapped_column(
    String(20),
    nullable=False,
    default="legacy",
    server_default="legacy",
)

    mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    root_cause_hypothesis_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    resolution_summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    resolved_by: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class EvidenceRecord(Base):
    """Persistent representation of investigation evidence."""

    __tablename__ = "evidence"

    __table_args__ = (
        UniqueConstraint(
            "id",
            "investigation_id",
            "status",
            name="uq_evidence_id_investigation_status",
        ),
        UniqueConstraint(
            "id",
            "investigation_id",
            name="uq_evidence_id_investigation_id",
        ),
        CheckConstraint(
            "source IN ('user_reported', 'command_output', "
            "'log_file', 'documentation', 'demo_simulation', "
            "'ai_generated')",
            name="valid_source",
        ),
        CheckConstraint(
            "status IN ('unverified', 'confirmed', 'contradicted')",
            name="valid_status",
        ),
        CheckConstraint(
            "length(trim(title)) BETWEEN 1 AND 200",
            name="valid_title",
        ),
        CheckConstraint(
            "length(trim(description)) BETWEEN 1 AND 10000",
            name="valid_description",
        ),
        CheckConstraint(
            "length(trim(source_reference)) BETWEEN 1 AND 500",
            name="valid_source_reference",
        ),
        CheckConstraint(
            "source != 'ai_generated' OR status = 'unverified'",
            name="prevent_ai_verification",
        ),
        CheckConstraint(
            "status = 'unverified' OR "
            "(verified_by IS NOT NULL "
            "AND length(trim(verified_by)) > 0 "
            "AND verification_notes IS NOT NULL "
            "AND length(trim(verification_notes)) > 0 "
            "AND verified_at IS NOT NULL)",
            name="required_verification_details",
        ),
        CheckConstraint(
            "verified_at IS NULL OR verified_at >= created_at",
            name="valid_verification_timestamp",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    source: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    source_reference: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    verified_by: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    verification_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class HypothesisRecord(Base):
    """Persistent representation of an investigation hypothesis."""

    __tablename__ = "hypotheses"

    __table_args__ = (
        UniqueConstraint(
            "id",
            "investigation_id",
            name="uq_hypotheses_id_investigation_id",
        ),
        CheckConstraint(
            "status IN ('proposed', 'under_investigation', 'supported', 'confirmed', 'eliminated')",
            name="valid_status",
        ),
        CheckConstraint(
            "length(trim(title)) BETWEEN 1 AND 200",
            name="valid_title",
        ),
        CheckConstraint(
            "length(trim(description)) BETWEEN 1 AND 5000",
            name="valid_description",
        ),
        CheckConstraint(
            "status NOT IN ('confirmed', 'eliminated') OR "
            "(resolution_notes IS NOT NULL "
            "AND length(trim(resolution_notes)) > 0 "
            "AND resolved_by IS NOT NULL "
            "AND length(trim(resolved_by)) > 0 "
            "AND resolved_at IS NOT NULL)",
            name="required_resolution_details",
        ),
        CheckConstraint(
            "resolved_at IS NULL OR resolved_at >= created_at",
            name="valid_resolution_timestamp",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    resolution_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    resolved_by: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class EvidenceAssociationRecord(Base):
    """Connect evidence to a supporting or contradicting hypothesis."""

    __tablename__ = "evidence_associations"

    __table_args__ = (
        ForeignKeyConstraint(
            ["evidence_id", "investigation_id", "evidence_status"],
            ["evidence.id", "evidence.investigation_id", "evidence.status"],
            name="fk_association_confirmed_evidence",
            ondelete="RESTRICT",
            onupdate="RESTRICT",
        ),
        CheckConstraint(
            "evidence_status = 'confirmed'",
            name="confirmed_evidence_only",
        ),
        ForeignKeyConstraint(
            ["hypothesis_id", "investigation_id"],
            ["hypotheses.id", "hypotheses.investigation_id"],
            ondelete="RESTRICT",
            name="fk_association_hypothesis_investigation",
        ),
        ForeignKeyConstraint(
            ["evidence_id", "investigation_id"],
            ["evidence.id", "evidence.investigation_id"],
            ondelete="RESTRICT",
            name="fk_association_evidence_investigation",
        ),
        CheckConstraint(
            "relationship IN ('supporting', 'contradicting')",
            name="valid_relationship",
        ),
    )

    hypothesis_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    evidence_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        index=True,
    )

    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    relationship: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    evidence_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="confirmed",
        server_default="confirmed",
    )


class ScenarioSessionRecord(Base):
    """Pin an investigation to a particular simulation version."""

    __tablename__ = "scenario_sessions"
    __table_args__ = (CheckConstraint("scenario_version >= 1", name="positive_version"),)
    investigation_id: Mapped[UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT"), primary_key=True
    )
    scenario_id: Mapped[str] = mapped_column(String(100), nullable=False)
    scenario_version: Mapped[int] = mapped_column(nullable=False)


class ScenarioActionRecord(Base):
    """Record a completed action and its same-investigation evidence."""

    __tablename__ = "scenario_actions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["evidence_id", "investigation_id"],
            ["evidence.id", "evidence.investigation_id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("investigation_id", "sequence"),
        UniqueConstraint("evidence_id"),
        CheckConstraint("sequence >= 1", name="positive_sequence"),
    )
    investigation_id: Mapped[UUID] = mapped_column(
        ForeignKey("scenario_sessions.investigation_id", ondelete="RESTRICT"),
        primary_key=True,
    )
    action_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    sequence: Mapped[int] = mapped_column(nullable=False)
    evidence_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ScenarioHypothesisRecord(Base):
    """Stable identity of a predefined hypothesis in a simulation."""

    __tablename__ = "scenario_hypotheses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["hypothesis_id", "investigation_id"],
            ["hypotheses.id", "hypotheses.investigation_id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("hypothesis_id"),
    )
    investigation_id: Mapped[UUID] = mapped_column(
        ForeignKey("scenario_sessions.investigation_id", ondelete="RESTRICT"),
        primary_key=True,
    )
    definition_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    hypothesis_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
