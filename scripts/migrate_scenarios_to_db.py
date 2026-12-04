"""
Idempotent database migration script that pushes all roles, subroles, scenarios,
documents, ER canonical truths, and server evaluation rules from
`seeds/sandbox_catalog.json` into Supabase PostgreSQL (`sandbox_role_tracks` &
`sandbox_environments`).

Safe to re-run at any time (`ON CONFLICT DO UPDATE`). Never deletes existing sessions.
"""
import asyncio
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select, text
from app.database import AsyncSessionLocal, Base, engine, db_url
from app.models.environment import SandboxEnvironment
from app.models.role_track import SandboxRoleTrack
from app.services.environment_service import invalidate_environment_caches


async def migrate():
    seed_file = BACKEND_ROOT / "seeds" / "sandbox_catalog.json"
    if not seed_file.exists():
        print(f"ERROR: Missing {seed_file}. Run extract_catalog_seed.mjs first.")
        sys.exit(1)

    payload = json.loads(seed_file.read_text(encoding="utf-8"))
    roles = payload.get("roles", [])
    environments = payload.get("environments", [])

    # 1. Ensure schema & columns exist without touching existing session/submission data
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if "postgresql" in db_url:
            await conn.execute(
                text(
                    "ALTER TABLE sandbox_environments "
                    "ADD COLUMN IF NOT EXISTS ui_meta JSONB NOT NULL DEFAULT '{}'::jsonb"
                )
            )
            await conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_sandbox_env_cat_active_subrole "
                    "ON sandbox_environments (category, is_active, subrole_id)"
                )
            )

    # 2. Upsert role tracks & environments cleanly
    inserted_roles = 0
    updated_roles = 0
    inserted_envs = 0
    updated_envs = 0

    async with AsyncSessionLocal() as session:
        for role in roles:
            res = await session.execute(
                select(SandboxRoleTrack).where(SandboxRoleTrack.role_id == role["role_id"])
            )
            existing = res.scalar_one_or_none()
            if existing:
                existing.sort_order = role.get("sort_order", 0)
                existing.title = role["title"]
                existing.short_title = role.get("short_title", role["title"])
                existing.badge = role.get("badge", "")
                existing.icon_name = role.get("icon_name", "Building2")
                existing.description = role.get("description", "")
                existing.accent_color = role.get("accent_color", {})
                existing.subroles = role.get("subroles", [])
                existing.is_active = True
                updated_roles += 1
            else:
                session.add(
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
                inserted_roles += 1

        for item in environments:
            res = await session.execute(
                select(SandboxEnvironment).where(SandboxEnvironment.slug == item["slug"])
            )
            existing = res.scalar_one_or_none()
            if existing:
                existing.title = item["title"]
                existing.description = item.get("description")
                existing.category = item["category"]
                existing.department = item["department"]
                existing.role_title = item["role_title"]
                existing.subrole_id = item.get("subrole_id")
                existing.subrole_title = item.get("subrole_title")
                existing.difficulty = item.get("difficulty", "Intermediate")
                existing.estimated_minutes = item.get("estimated_minutes", 40)
                existing.ui_meta = item.get("ui_meta", {})
                existing.config = item.get("config", {})
                existing.evaluation_rules = item.get("evaluation_rules", {})
                existing.is_active = item.get("is_active", True)
                updated_envs += 1
            else:
                session.add(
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
                inserted_envs += 1

        await session.commit()

    invalidate_environment_caches()
    print(
        f"MIGRATION COMPLETE -> Roles: {inserted_roles} inserted, {updated_roles} updated | "
        f"Environments: {inserted_envs} inserted, {updated_envs} updated"
    )


if __name__ == "__main__":
    asyncio.run(migrate())
