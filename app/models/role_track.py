from __future__ import annotations

from typing import Optional, Dict, Any, List
from sqlalchemy import String, SmallInteger, Boolean, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.models.base import UUIDPrimaryKeyMixin, TimestampMixin


class SandboxRoleTrack(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Canonical role/track taxonomy & subrole hierarchy stored in Postgres.
    Replaces hardcoded frontend simulation-taxonomy.ts so the Simulation Hub
    renders roles, subroles, and badges directly from a single DB query.
    """

    __tablename__ = "sandbox_role_tracks"

    role_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    short_title: Mapped[str] = mapped_column(String(100), nullable=False)
    badge: Mapped[str] = mapped_column(String(100), nullable=False)
    icon_name: Mapped[str] = mapped_column(String(50), default="Building2", nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    accent_color: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    subroles: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
