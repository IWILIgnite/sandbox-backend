from __future__ import annotations

import copy
import json
import time
from pathlib import Path
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import load_only

from app.models.environment import SandboxEnvironment
from app.models.role_track import SandboxRoleTrack
from app.core.exceptions import NotFoundException, ConflictException
from app.schemas.environment import CreateEnvironmentRequest, UpdateEnvironmentRequest


_SEED_PATH = Path(__file__).resolve().parent.parent.parent / "seeds" / "sandbox_catalog.json"
_CACHE_TTL_SECONDS = 300.0

# Lightweight in-process TTL caches (invalidated on any create/update/publish/delete)
_ENV_PUBLIC_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_CATALOG_CACHE: Optional[Tuple[float, Dict[str, Any]]] = None

# Keys inside scenario config that hold marking/answer metadata and must not leak to learner GET endpoints
_SPOILER_KEYS = {
    "markingGuide",
    "expectedDecisions",
    "expectedRules",
    "answerKey",
}


def invalidate_environment_caches(slug: Optional[str] = None) -> None:
    global _CATALOG_CACHE
    _CATALOG_CACHE = None
    if slug:
        _ENV_PUBLIC_CACHE.pop(slug, None)
    else:
        _ENV_PUBLIC_CACHE.clear()


def sanitize_public_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return a clean copy of scenario config with any hidden answer-key blocks stripped."""
    if not config or not isinstance(config, dict):
        return {}
    cleaned = copy.deepcopy(config)
    for k in _SPOILER_KEYS:
        cleaned.pop(k, None)
    return cleaned


def bump_semver(current: str, bump: str = "minor") -> str:
    parts = current.split(".")
    try:
        major, minor, patch = int(parts[0]), int(parts[1]), int(parts[2]) if len(parts) > 2 else 0
    except (ValueError, IndexError):
        major, minor, patch = 1, 0, 0

    if bump == "major":
        return f"{major + 1}.0.0"
    elif bump == "patch":
        return f"{major}.{minor}.{patch + 1}"
    return f"{major}.{minor + 1}.0"


def _load_seed_payload() -> Dict[str, Any]:
    if _SEED_PATH.exists():
        try:
            return json.loads(_SEED_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"roles": [], "environments": [], "interviewer": {}}


class EnvironmentService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_environments(self, include_inactive: bool = False) -> List[SandboxEnvironment]:
        """Fetch environment summaries using column projection (skips heavy config/evaluation_rules JSON)."""
        stmt = select(SandboxEnvironment).options(
            load_only(
                SandboxEnvironment.id,
                SandboxEnvironment.slug,
                SandboxEnvironment.title,
                SandboxEnvironment.description,
                SandboxEnvironment.category,
                SandboxEnvironment.department,
                SandboxEnvironment.role_title,
                SandboxEnvironment.subrole_id,
                SandboxEnvironment.subrole_title,
                SandboxEnvironment.difficulty,
                SandboxEnvironment.estimated_minutes,
                SandboxEnvironment.ui_meta,
                SandboxEnvironment.version,
                SandboxEnvironment.is_active,
            )
        )
        if not include_inactive:
            stmt = stmt.where(SandboxEnvironment.is_active == True)
        res = await self.db.execute(stmt)
        envs = list(res.scalars().all())
        if not envs and not include_inactive:
            await self.ensure_defaults()
            res_refreshed = await self.db.execute(stmt)
            envs = list(res_refreshed.scalars().all())
        return envs

    async def get_catalog(self) -> Dict[str, Any]:
        """
        Return full Simulation Hub catalog (roles -> subroles -> scenario summaries + interviewer JDs)
        from PostgreSQL in 2 lightweight queries, cached for 5 minutes.
        """
        global _CATALOG_CACHE
        now = time.monotonic()
        if _CATALOG_CACHE and (now - _CATALOG_CACHE[0]) < _CACHE_TTL_SECONDS:
            return _CATALOG_CACHE[1]

        role_stmt = (
            select(SandboxRoleTrack)
            .where(SandboxRoleTrack.is_active == True)
            .order_by(SandboxRoleTrack.sort_order.asc())
        )
        role_res = await self.db.execute(role_stmt)
        tracks = list(role_res.scalars().all())

        envs = await self.list_environments(include_inactive=False)
        if not tracks:
            await self.ensure_defaults()
            role_res = await self.db.execute(role_stmt)
            tracks = list(role_res.scalars().all())
            envs = await self.list_environments(include_inactive=False)

        env_by_slug = {e.slug: e for e in envs}
        interviewer_meta: Dict[str, Any] = {}
        roles_payload: List[Dict[str, Any]] = []

        for t in tracks:
            if t.role_id == "interviewer":
                interviewer_meta = t.accent_color or {}
                continue

            subroles_out: List[Dict[str, Any]] = []
            for sub in (t.subroles or []):
                sub_scenarios: List[Dict[str, Any]] = []
                # Attach scenarios from DB ordered by packNumber or existing slug list
                slug_order = sub.get("scenarioSlugs") or []
                seen = set()
                for slug in slug_order:
                    e = env_by_slug.get(slug)
                    if e:
                        seen.add(slug)
                        sub_scenarios.append(self._to_taxonomy_scenario(e, t.role_id, sub.get("id", "")))
                for e in envs:
                    if e.subrole_id == sub.get("id") and e.slug not in seen:
                        sub_scenarios.append(self._to_taxonomy_scenario(e, t.role_id, sub.get("id", "")))

                subroles_out.append({
                    "id": sub.get("id"),
                    "slug": sub.get("slug"),
                    "roleId": t.role_id,
                    "title": sub.get("title"),
                    "subroleNumber": sub.get("subroleNumber", 1),
                    "level": sub.get("level", "Intermediate"),
                    "department": sub.get("department", ""),
                    "description": sub.get("description", ""),
                    "coreCompetencies": sub.get("coreCompetencies", []),
                    "scenarios": sub_scenarios,
                })

            roles_payload.append({
                "id": t.role_id,
                "title": t.title,
                "shortTitle": t.short_title,
                "badge": t.badge,
                "iconName": t.icon_name,
                "description": t.description or "",
                "accentColor": t.accent_color or {},
                "subroles": subroles_out,
            })

        # Fetch interviewer env if configured
        interviewer_env = env_by_slug.get("ai-interviewer-default")
        interviewer_jds = interviewer_meta.get("jds", [])
        sample_resume = interviewer_meta.get("sample_resume_text", "")
        if interviewer_env:
            full_iv = await self.get_by_slug("ai-interviewer-default")
            interviewer_jds = full_iv.config.get("jds", interviewer_jds)
            sample_resume = full_iv.config.get("sample_resume_text", sample_resume)

        payload = {
            "roles": roles_payload,
            "interviewer_jds": interviewer_jds,
            "sample_resume_text": sample_resume,
        }
        _CATALOG_CACHE = (now, payload)
        return payload

    @staticmethod
    def _to_taxonomy_scenario(e: SandboxEnvironment, role_id: str, subrole_id: str) -> Dict[str, Any]:
        meta = e.ui_meta or {}
        return {
            "id": meta.get("id") or e.slug,
            "slug": e.slug,
            "subroleId": e.subrole_id or subrole_id,
            "roleId": role_id,
            "packNumber": meta.get("packNumber", 1),
            "title": meta.get("shortTitle") or e.title,
            "organization": meta.get("organization") or "Enterprise Simulation",
            "department": e.department,
            "difficulty": e.difficulty,
            "duration": meta.get("duration") or f"~{e.estimated_minutes} Mins",
            "summary": e.description or "",
            "competencies": meta.get("competencies") or [],
            "materials": meta.get("materials") or [],
            "actionLabel": meta.get("actionLabel") or f"Launch {e.category.upper()} Sandbox",
            "status": meta.get("status") or ("active" if e.is_active else "coming_soon"),
        }

    async def get_by_slug(self, slug: str) -> SandboxEnvironment:
        stmt = select(SandboxEnvironment).where(SandboxEnvironment.slug == slug)
        res = await self.db.execute(stmt)
        env = res.scalar_one_or_none()
        if not env:
            raise NotFoundException(f"Environment '{slug}' not found.")
        return env

    async def get_public_detail_by_slug(self, slug: str) -> Dict[str, Any]:
        """Return cached learner-safe scenario payload (strips evaluation_rules)."""
        now = time.monotonic()
        cached = _ENV_PUBLIC_CACHE.get(slug)
        if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
            return cached[1]

        env = await self.get_by_slug(slug)
        payload = {
            "id": env.id,
            "slug": env.slug,
            "title": env.title,
            "description": env.description,
            "category": env.category,
            "department": env.department,
            "role_title": env.role_title,
            "subrole_id": env.subrole_id,
            "subrole_title": env.subrole_title,
            "difficulty": env.difficulty,
            "estimated_minutes": env.estimated_minutes,
            "ui_meta": env.ui_meta or {},
            "config": sanitize_public_config(env.config),
            "version": env.version,
            "is_active": env.is_active,
        }
        _ENV_PUBLIC_CACHE[slug] = (now, payload)
        return payload

    async def create_environment(self, req: CreateEnvironmentRequest) -> SandboxEnvironment:
        stmt = select(SandboxEnvironment).where(SandboxEnvironment.slug == req.slug)
        res = await self.db.execute(stmt)
        existing = res.scalar_one_or_none()
        if existing:
            raise ConflictException(f"Environment with slug '{req.slug}' already exists.")

        env = SandboxEnvironment(
            slug=req.slug,
            title=req.title,
            description=req.description,
            category=req.category,
            department=req.department,
            role_title=req.role_title,
            subrole_id=req.subrole_id,
            subrole_title=req.subrole_title,
            difficulty=req.difficulty,
            estimated_minutes=req.estimated_minutes,
            ui_meta=req.ui_meta,
            config=req.config,
            evaluation_rules=req.evaluation_rules,
            is_active=True,
            version="1.0.0",
        )
        self.db.add(env)
        await self.db.flush()
        await self.db.refresh(env)
        invalidate_environment_caches(req.slug)
        return env

    async def update_environment(self, slug: str, req: UpdateEnvironmentRequest) -> SandboxEnvironment:
        env = await self.get_by_slug(slug)
        if req.title is not None:
            env.title = req.title
        if req.description is not None:
            env.description = req.description
        if req.department is not None:
            env.department = req.department
        if req.role_title is not None:
            env.role_title = req.role_title
        if req.subrole_id is not None:
            env.subrole_id = req.subrole_id
        if req.subrole_title is not None:
            env.subrole_title = req.subrole_title
        if req.difficulty is not None:
            env.difficulty = req.difficulty
        if req.estimated_minutes is not None:
            env.estimated_minutes = req.estimated_minutes
        if req.ui_meta is not None:
            env.ui_meta = req.ui_meta
        if req.config is not None:
            env.config = req.config
        if req.evaluation_rules is not None:
            env.evaluation_rules = req.evaluation_rules
        if req.is_active is not None:
            env.is_active = req.is_active

        await self.db.flush()
        await self.db.refresh(env)
        invalidate_environment_caches(slug)
        return env

    async def publish_version(
        self,
        slug: str,
        version_bump: str = "minor",
        release_notes: Optional[str] = None,
    ) -> SandboxEnvironment:
        env = await self.get_by_slug(slug)
        new_version = bump_semver(env.version, version_bump)
        env.version = new_version
        history = list((env.config or {}).get("_release_history", []))
        history.append({
            "version": new_version,
            "bump": version_bump,
            "release_notes": release_notes,
        })
        cfg = dict(env.config or {})
        cfg["_release_history"] = history
        env.config = cfg

        await self.db.flush()
        await self.db.refresh(env)
        invalidate_environment_caches(slug)
        return env

    async def delete_environment(self, slug: str, hard_delete: bool = False) -> bool:
        env = await self.get_by_slug(slug)
        if hard_delete:
            await self.db.delete(env)
        else:
            env.is_active = False
        await self.db.flush()
        invalidate_environment_caches(slug)
        return True

    async def ensure_defaults(self):
        """
        Bootstrap empty database (such as fresh SQLite unit tests or first-time setup)
        from `seeds/sandbox_catalog.json`. Skips immediately if roles & environments already exist.
        """
        env_count_res = await self.db.execute(select(func.count()).select_from(SandboxEnvironment))
        role_count_res = await self.db.execute(select(func.count()).select_from(SandboxRoleTrack))
        if (env_count_res.scalar() or 0) > 0 and (role_count_res.scalar() or 0) > 0:
            return

        payload = _load_seed_payload()
        for role in payload.get("roles", []):
            stmt_r = select(SandboxRoleTrack).where(SandboxRoleTrack.role_id == role["role_id"])
            res_r = await self.db.execute(stmt_r)
            if not res_r.scalar_one_or_none():
                self.db.add(
                    SandboxRoleTrack(
                        role_id=role["role_id"],
                        sort_order=role.get("sort_order", 0),
                        title=role["title"],
                        short_title=role.get("short_title", role["title"]),
                        badge=role.get("badge", ""),
                        icon_name=role.get("icon_name", "Building2"),
                        description=role.get("description", ""),
                        accent_color=role.get("accent_color", {}),
                        subroles=role.get("subroles", []),
                        is_active=True,
                    )
                )

        for item in payload.get("environments", []):
            stmt = select(SandboxEnvironment).where(SandboxEnvironment.slug == item["slug"])
            res = await self.db.execute(stmt)
            if not res.scalar_one_or_none():
                self.db.add(
                    SandboxEnvironment(
                        slug=item["slug"],
                        title=item["title"],
                        description=item.get("description"),
                        category=item["category"],
                        department=item["department"],
                        role_title=item["role_title"],
                        subrole_id=item.get("subrole_id"),
                        subrole_title=item.get("subrole_title"),
                        difficulty=item.get("difficulty", "Intermediate"),
                        estimated_minutes=item.get("estimated_minutes", 40),
                        ui_meta=item.get("ui_meta", {}),
                        config=item.get("config", {}),
                        evaluation_rules=item.get("evaluation_rules", {}),
                        is_active=item.get("is_active", True),
                        version=item.get("version", "1.0.0"),
                    )
                )

        await self.db.flush()
        invalidate_environment_caches()
