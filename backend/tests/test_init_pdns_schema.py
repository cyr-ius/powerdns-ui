"""Tests of the script that creates the PowerDNS MariaDB schema."""

import hashlib
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_script():
    """Import scripts/init_pdns_schema.py, which is not a package module."""
    spec = importlib.util.spec_from_file_location(
        "init_pdns_schema", ROOT / "backend" / "scripts" / "init_pdns_schema.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fallback_schema_is_the_one_of_the_image() -> None:
    """Outside the image, the script finds the schema of the repository: the image's own."""
    fallback = _load_script()._DEFAULT_SCHEMA_CANDIDATES[-1]
    assert fallback.is_file()

    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    image_digest = re.search(r"--checksum=sha256:([0-9a-f]{64})", dockerfile).group(1)
    assert hashlib.sha256(fallback.read_bytes()).hexdigest() == image_digest
