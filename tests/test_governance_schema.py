"""Tests for governance file schema validation."""

import json
from pathlib import Path

from tests._helpers import validate_governance_file

REPO_ROOT = Path(__file__).resolve().parent.parent
GOVERNANCE_DIR = REPO_ROOT / "governance"


# ── Tests against real governance files ──────────────────────────────────


def test_real_governance_files_pass_validation() -> None:
    """Every governance/*.json file in the repo must pass schema validation."""
    gov_files = sorted(GOVERNANCE_DIR.glob("*.json"))
    assert gov_files, "No governance files found"
    for gf in gov_files:
        errors = validate_governance_file(gf)
        assert not errors, f"{gf.name} failed validation: {errors}"


# ── Tests against synthetic invalid inputs ───────────────────────────────


def test_missing_required_field(tmp_path: Path) -> None:
    """A governance file missing 'body' must fail validation."""
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"schema_version": "1", "title": "Test"}))
    errors = validate_governance_file(bad)
    assert any("missing required field 'body'" in e for e in errors)


def test_empty_title_rejected(tmp_path: Path) -> None:
    """A governance file with an empty title must fail validation."""
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps({"schema_version": "1", "title": "", "body": "x" * 30})
    )
    errors = validate_governance_file(bad)
    assert any("'title' too short" in e for e in errors)


def test_body_too_short_rejected(tmp_path: Path) -> None:
    """A governance file with a body under 20 chars must fail validation."""
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps({"schema_version": "1", "title": "Test", "body": "short"})
    )
    errors = validate_governance_file(bad)
    assert any("'body' too short" in e for e in errors)


def test_unknown_schema_version_rejected(tmp_path: Path) -> None:
    """A governance file with an unrecognized schema_version must fail."""
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(
            {"schema_version": "99", "title": "Test", "body": "x" * 30}
        )
    )
    errors = validate_governance_file(bad)
    assert any("must be one of" in e for e in errors)


def test_extra_fields_rejected(tmp_path: Path) -> None:
    """A governance file with unexpected fields must fail validation."""
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "title": "Test",
                "body": "x" * 30,
                "secret_field": "oops",
            }
        )
    )
    errors = validate_governance_file(bad)
    assert any("unexpected fields" in e for e in errors)


def test_non_json_rejected(tmp_path: Path) -> None:
    """A non-JSON file must fail validation with a parse error."""
    bad = tmp_path / "bad.json"
    bad.write_text("this is not json")
    errors = validate_governance_file(bad)
    assert any("failed to read/parse" in e for e in errors)


def test_valid_governance_file(tmp_path: Path) -> None:
    """A well-formed governance file must pass validation."""
    good = tmp_path / "good.json"
    good.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "title": "Intended purpose",
                "body": "Low-risk proof-of-concept. Synthetic data only.",
            }
        )
    )
    errors = validate_governance_file(good)
    assert not errors
