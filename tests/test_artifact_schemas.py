"""Tests for eval.json and train_meta.json schema validation."""

import json
from pathlib import Path

import importlib.util

# Load validate_json_file from scripts/make_evidence_pack.py
_REPO_ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "make_evidence_pack", _REPO_ROOT / "scripts" / "make_evidence_pack.py"
)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
validate_json_file = _mod.validate_json_file


# ── eval.json schema tests ──────────────────────────────────────────────


def _valid_eval() -> dict:
    """Return a minimal valid eval.json structure."""
    return {
        "schema_version": "1",
        "created_utc": "2026-01-01T00:00:00+00:00",
        "model_artifact": "model/model.joblib",
        "train_meta_artifact": "model/train_meta.json",
        "model_sha256": "a" * 64,
        "metrics": {"accuracy": 0.95, "roc_auc": 0.98},
        "n_test": 400,
    }


def test_valid_eval_passes(tmp_path: Path) -> None:
    f = tmp_path / "eval.json"
    f.write_text(json.dumps(_valid_eval()))
    assert not validate_json_file(f, "eval.schema.json")


def test_eval_missing_metrics_rejected(tmp_path: Path) -> None:
    data = _valid_eval()
    del data["metrics"]
    f = tmp_path / "eval.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "eval.schema.json")
    assert any("missing required field 'metrics'" in e for e in errors)


def test_eval_missing_accuracy_rejected(tmp_path: Path) -> None:
    data = _valid_eval()
    del data["metrics"]["accuracy"]
    f = tmp_path / "eval.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "eval.schema.json")
    assert any("missing required field 'accuracy'" in e for e in errors)


def test_eval_bad_model_sha256_rejected(tmp_path: Path) -> None:
    """SHA256 must be exactly 64 characters."""
    data = _valid_eval()
    data["model_sha256"] = "tooshort"
    f = tmp_path / "eval.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "eval.schema.json")
    assert any("too short" in e for e in errors)


def test_eval_accuracy_out_of_range_rejected(tmp_path: Path) -> None:
    data = _valid_eval()
    data["metrics"]["accuracy"] = 1.5
    f = tmp_path / "eval.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "eval.schema.json")
    assert any("maximum" in e for e in errors)


def test_eval_n_test_zero_rejected(tmp_path: Path) -> None:
    data = _valid_eval()
    data["n_test"] = 0
    f = tmp_path / "eval.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "eval.schema.json")
    assert any("minimum" in e for e in errors)


def test_eval_bad_schema_version_rejected(tmp_path: Path) -> None:
    data = _valid_eval()
    data["schema_version"] = "99"
    f = tmp_path / "eval.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "eval.schema.json")
    assert any("must be one of" in e for e in errors)


# ── train_meta.json schema tests ─────────────────────────────────────────


def _valid_train_meta() -> dict:
    """Return a minimal valid train_meta.json structure."""
    return {
        "schema_version": "1",
        "created_utc": "2026-01-01T00:00:00+00:00",
        "seed": 42,
        "dataset": {
            "type": "synthetic_make_classification",
            "n_samples": 2000,
            "n_features": 20,
        },
        "artifacts": {"model_path": "model.joblib"},
    }


def test_valid_train_meta_passes(tmp_path: Path) -> None:
    f = tmp_path / "train_meta.json"
    f.write_text(json.dumps(_valid_train_meta()))
    assert not validate_json_file(f, "train_meta.schema.json")


def test_train_meta_missing_seed_rejected(tmp_path: Path) -> None:
    data = _valid_train_meta()
    del data["seed"]
    f = tmp_path / "train_meta.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "train_meta.schema.json")
    assert any("missing required field 'seed'" in e for e in errors)


def test_train_meta_missing_dataset_type_rejected(tmp_path: Path) -> None:
    data = _valid_train_meta()
    del data["dataset"]["type"]
    f = tmp_path / "train_meta.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "train_meta.schema.json")
    assert any("missing required field 'type'" in e for e in errors)


def test_train_meta_missing_artifacts_rejected(tmp_path: Path) -> None:
    data = _valid_train_meta()
    del data["artifacts"]
    f = tmp_path / "train_meta.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "train_meta.schema.json")
    assert any("missing required field 'artifacts'" in e for e in errors)


def test_train_meta_seed_not_integer_rejected(tmp_path: Path) -> None:
    data = _valid_train_meta()
    data["seed"] = "not_a_number"
    f = tmp_path / "train_meta.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "train_meta.schema.json")
    assert any("must be an integer" in e for e in errors)


def test_train_meta_dataset_n_samples_zero_rejected(tmp_path: Path) -> None:
    data = _valid_train_meta()
    data["dataset"]["n_samples"] = 0
    f = tmp_path / "train_meta.json"
    f.write_text(json.dumps(data))
    errors = validate_json_file(f, "train_meta.schema.json")
    assert any("minimum" in e for e in errors)


def test_non_json_rejected(tmp_path: Path) -> None:
    f = tmp_path / "bad.json"
    f.write_text("not json at all")
    errors = validate_json_file(f, "eval.schema.json")
    assert any("failed to read/parse" in e for e in errors)
