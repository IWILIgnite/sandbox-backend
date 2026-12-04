import pytest
from pydantic import ValidationError
from app.services.environment_service import bump_semver, _load_seed_payload, sanitize_public_config
from app.schemas.environment import CreateEnvironmentRequest


def test_semver_bumping_rules():
    assert bump_semver("1.0.0", "patch") == "1.0.1"
    assert bump_semver("1.0.0", "minor") == "1.1.0"
    assert bump_semver("1.0.0", "major") == "2.0.0"
    assert bump_semver("2.4.1", "minor") == "2.5.0"
    assert bump_semver("2.4.1", "patch") == "2.4.2"
    assert bump_semver("2.4.1", "major") == "3.0.0"


def test_default_environments_schema_integrity():
    seed = _load_seed_payload()
    envs = seed.get("environments", [])
    roles = seed.get("roles", [])
    assert len(roles) >= 6
    assert len(envs) >= 40
    slugs = [e["slug"] for e in envs]
    assert "finance-ap-reconciliation" in slugs
    assert "hr-candidate-screening" in slugs
    assert "hr-disciplinary-investigation" in slugs
    assert "hr-complaint-investigation" in slugs
    assert "sde-bug-triage" in slugs

    for env in envs:
        assert "config" in env
        assert "evaluation_rules" in env
        assert env["estimated_minutes"] >= 15


def test_sanitize_public_config_strips_answer_keys():
    clean = sanitize_public_config({"tasks": [], "markingGuide": {"maxPoints": 20}, "answerKey": {"a": 1}})
    assert "tasks" in clean
    assert "markingGuide" not in clean
    assert "answerKey" not in clean


def test_create_environment_validation_rejects_invalid_slug():
    # Slug with spaces or uppercase must fail validation
    with pytest.raises(ValidationError):
        CreateEnvironmentRequest(
            slug="Invalid Slug With Spaces",
            title="Invalid Environment",
            category="finance",
            department="Finance",
            role_title="Specialist",
        )

    # Valid slug passes
    valid = CreateEnvironmentRequest(
        slug="sales-pipeline-audit",
        title="Sales Pipeline Audit",
        category="sales",
        department="Sales Operations",
        role_title="Sales Analyst",
    )
    assert valid.slug == "sales-pipeline-audit"


