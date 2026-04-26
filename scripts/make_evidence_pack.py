import argparse, hashlib, json, os, shutil, sys, tarfile
from datetime import datetime, timezone
from pathlib import Path

# Resolve schemas/ relative to repo root (one level up from scripts/)
_SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schemas"


def _load_schema(name: str) -> dict:
    """Load a JSON schema from the schemas/ directory."""
    path = _SCHEMA_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"schema not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def validate_json_file(path: Path, schema_name: str) -> list[str]:
    """Validate a JSON file against a schema in schemas/.

    Returns a list of error strings (empty = valid). Checks required keys,
    string types/lengths/enums, number ranges, integer types, and nested
    objects with their own required keys.
    """
    schema = _load_schema(schema_name)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return [f"{path.name}: failed to read/parse: {exc}"]

    if not isinstance(data, dict):
        return [f"{path.name}: expected JSON object, got {type(data).__name__}"]

    return _validate_object(data, schema, path.name)


def _validate_object(data: dict, schema: dict, prefix: str) -> list[str]:
    """Validate a dict against an object schema. Returns error list."""
    errors: list[str] = []

    # Required keys
    for key in schema.get("required", []):
        if key not in data:
            errors.append(f"{prefix}: missing required field '{key}'")

    # Property constraints
    props = schema.get("properties", {})
    for key, spec in props.items():
        if key not in data:
            continue
        val = data[key]
        field = f"{prefix}.{key}"

        expected_type = spec.get("type")
        if expected_type == "string":
            if not isinstance(val, str):
                errors.append(f"{field}: must be a string")
                continue
            min_len = spec.get("minLength", 0)
            max_len = spec.get("maxLength")
            if len(val) < min_len:
                errors.append(f"{field}: too short ({len(val)} < {min_len} chars)")
            if max_len is not None and len(val) > max_len:
                errors.append(f"{field}: too long ({len(val)} > {max_len} chars)")
            if "enum" in spec and val not in spec["enum"]:
                errors.append(
                    f"{field}: must be one of {spec['enum']}, got '{val}'"
                )
        elif expected_type == "number":
            if not isinstance(val, (int, float)):
                errors.append(f"{field}: must be a number")
                continue
            if "minimum" in spec and val < spec["minimum"]:
                errors.append(f"{field}: {val} < minimum {spec['minimum']}")
            if "maximum" in spec and val > spec["maximum"]:
                errors.append(f"{field}: {val} > maximum {spec['maximum']}")
        elif expected_type == "integer":
            if not isinstance(val, int) or isinstance(val, bool):
                errors.append(f"{field}: must be an integer")
                continue
            if "minimum" in spec and val < spec["minimum"]:
                errors.append(f"{field}: {val} < minimum {spec['minimum']}")
        elif expected_type == "object":
            if not isinstance(val, dict):
                errors.append(f"{field}: must be an object")
                continue
            errors.extend(_validate_object(val, spec, field))

    # Additional properties check
    if schema.get("additionalProperties") is False:
        allowed = set(props.keys())
        extra = set(data.keys()) - allowed
        if extra:
            errors.append(f"{prefix}: unexpected fields: {sorted(extra)}")

    return errors


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build-dir", default="build")
    ap.add_argument("--governance-dir", default="governance")
    ap.add_argument("--evidence-dir", default="evidence")
    ap.add_argument("--out-tgz", default="evidence/evidence-pack.tgz")
    ap.add_argument("--git-sha", default=None, help="Git commit SHA (e.g. from CI); omitted if not set")
    ap.add_argument("--ci-run-url", default=None, help="URL of the CI run that produced this pack; omitted if not set")
    args = ap.parse_args()

    build_dir = Path(args.build_dir)
    governance_dir = Path(args.governance_dir)
    evidence_dir = Path(args.evidence_dir)

    # Only remove what this script owns; leave e.g. sbom.spdx.json / trivy.sarif from CI
    evidence_dir.mkdir(parents=True, exist_ok=True)
    if (evidence_dir / "model").exists():
        shutil.rmtree(evidence_dir / "model")
    if (evidence_dir / "governance").exists():
        shutil.rmtree(evidence_dir / "governance")
    if (evidence_dir / "eval.json").exists():
        (evidence_dir / "eval.json").unlink()

    # validate and copy model artifacts
    train_meta_errors = validate_json_file(
        build_dir / "train_meta.json", "train_meta.schema.json"
    )
    if train_meta_errors:
        print("train_meta.json validation failed:", file=sys.stderr)
        for e in train_meta_errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)

    (evidence_dir / "model").mkdir(parents=True)
    shutil.copy2(build_dir / "model.joblib", evidence_dir / "model" / "model.joblib")
    shutil.copy2(build_dir / "train_meta.json", evidence_dir / "model" / "train_meta.json")
    shutil.copy2(build_dir / "test_set.npz", evidence_dir / "model" / "test_set.npz")

    # validate and copy eval
    eval_errors = validate_json_file(build_dir / "eval.json", "eval.schema.json")
    if eval_errors:
        print("eval.json validation failed:", file=sys.stderr)
        for e in eval_errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)
    shutil.copy2(build_dir / "eval.json", evidence_dir / "eval.json")

    # copy governance (these are your governance artifacts)
    shutil.copytree(governance_dir, evidence_dir / "governance")

    # NOTE: SBOM and Trivy outputs are expected to already exist in evidence_dir root
    # when running in CI. Locally you can skip them; CI will add them.

    # build manifest over everything currently in evidence_dir (excluding manifest itself and tgz)
    files = []
    for p in sorted(evidence_dir.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(evidence_dir).as_posix()
        if rel in {"manifest.json", "evidence-pack.tgz"}:
            continue
        files.append({
            "path": rel,
            "sha256": sha256_file(p),
            "bytes": p.stat().st_size,
        })

    manifest = {
        "schema_version": "1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "files": files,
    }
    if args.git_sha is not None:
        manifest["git_sha"] = args.git_sha
    if args.ci_run_url is not None:
        manifest["ci_run_url"] = args.ci_run_url

    with (evidence_dir / "manifest.json").open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)

    # tar it
    out_tgz = Path(args.out_tgz)
    out_tgz.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(out_tgz, "w:gz") as tf:
        tf.add(evidence_dir, arcname="evidence")

    print(f"Wrote {out_tgz}")


if __name__ == "__main__":
    main()