from __future__ import annotations

import uuid
from typing import Optional, Dict, Any, List, TYPE_CHECKING
from sqlalchemy import String, SmallInteger, Boolean, Text, JSON, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.models.base import UUIDPrimaryKeyMixin, TimestampMixin, GUID

if TYPE_CHECKING:
    from app.models.session import SandboxSession


class SandboxEnvironment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Canonical environment definition for workplace sandbox assessments & simulations.
    Stores lightweight catalog metadata in `ui_meta` + full learner `config` +
    server-only `evaluation_rules` (never exposed to learners).
    """

    __tablename__ = "sandbox_environments"
    __table_args__ = (
        Index("ix_sandbox_env_cat_active_subrole", "category", "is_active", "subrole_id"),
    )

    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    department: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    role_title: Mapped[str] = mapped_column(String(100), nullable=False)
    subrole_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    subrole_title: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    difficulty: Mapped[str] = mapped_column(String(50), default="intermediate", nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(SmallInteger, default=40, nullable=False)

    # Lightweight hub card metadata (organization, duration, packNumber, competencies, materials, actionLabel, status)
    ui_meta: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # Full scenario payload: instructions, documents, codebase, candidate rows, ER case truth, tasks, questions
    config: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # Server-only rules, marking guides, and expected answer rubrics (NEVER sent on learner GET routes)
    evaluation_rules: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(20), default="1.0.0", nullable=False)

    external_simulation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        nullable=True,
        index=True,
    )

    sessions: Mapped[List[SandboxSession]] = relationship(
        "SandboxSession", back_populates="environment", cascade="all, delete-orphan"
    )
