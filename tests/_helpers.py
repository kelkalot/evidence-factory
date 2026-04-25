"""Shared helpers for tests — re-exports of validation functions from scripts."""

import json
import sys
from pathlib import Path

# Add repo root to path so we can import from scripts/
_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO_ROOT / "scripts"

# Import validate_governance_file from make_evidence_pack
# We do this by loading the module directly to avoid needing it as a package
import importlib.util

_spec = importlib.util.spec_from_file_location(
    "make_evidence_pack", _SCRIPTS / "make_evidence_pack.py"
)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

validate_governance_file = _mod.validate_governance_file
